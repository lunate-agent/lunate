using System.Runtime.CompilerServices;
using System.Text.Json.Nodes;
using Lunate.Ai;
using Microsoft.Extensions.AI;
using static Lunate.Agent.Tests.AgentTestSupport;

namespace Lunate.Agent.Tests;

public sealed class AgentLimitsTests
{
    [Fact]
    public async Task The_step_limit_ends_a_run_that_keeps_calling_tools()
    {
        ScriptedTool read = ReadTool("contents");
        var client = new ScriptedChatClient();
        for (int call = 1; call <= 3; call++)
        {
            client.Enqueue(
                LoopScripts.Call($"call_{call}", "read", LoopScripts.Args(("path", "a.txt"))),
                LoopScripts.ToolCalls()
            );
        }

        var harness = new AgentHarness(
            client,
            Registry(read),
            new AgentHarnessOptions { MaxSteps = 3 }
        );

        List<AgentEvent> events = await Run(harness);

        Assert.Empty(EventSequenceValidator.Validate(events));
        Assert.Equal(3, client.Requests.Count);
        Assert.Equal(3, events.OfType<ToolCallResult>().Count());
        StepLimitReached limit = Assert.Single(events.OfType<StepLimitReached>());
        Assert.Equal(3, limit.MaxSteps);
        RunFinished finished = Assert.IsType<RunFinished>(events[^1].Value);
        Assert.Equal(StopReasons.StepLimit, finished.StopReason);
        int lastToolResult = events.FindLastIndex(agentEvent => agentEvent is ToolCallResult);
        int stepLimit = events.FindIndex(agentEvent => agentEvent is StepLimitReached);
        Assert.True(lastToolResult < stepLimit && stepLimit < events.Count - 1);
    }

    [Fact]
    public void Max_nested_tool_depth_must_be_at_least_one()
    {
        var client = new ScriptedChatClient();

        ArgumentOutOfRangeException exception = Assert.Throws<ArgumentOutOfRangeException>(() =>
            new AgentHarness(
                client,
                new ToolRegistry(),
                new AgentHarnessOptions { MaxNestedToolDepth = 0 }
            )
        );

        Assert.Equal(nameof(AgentHarnessOptions.MaxNestedToolDepth), exception.ParamName);
    }

    [Fact]
    public async Task An_answer_on_the_last_allowed_call_finishes_with_stop()
    {
        ScriptedTool read = ReadTool("contents");
        var client = new ScriptedChatClient()
            .Enqueue(
                LoopScripts.Call("call_1", "read", LoopScripts.Args(("path", "a.txt"))),
                LoopScripts.ToolCalls()
            )
            .Enqueue(LoopScripts.Text("Done"), LoopScripts.Stop());
        var harness = new AgentHarness(
            client,
            Registry(read),
            new AgentHarnessOptions { MaxSteps = 2 }
        );

        List<AgentEvent> events = await Run(harness);

        Assert.Empty(EventSequenceValidator.Validate(events));
        Assert.Equal(2, client.Requests.Count);
        Assert.Empty(events.OfType<StepLimitReached>());
        Assert.Equal(StopReasons.Stop, Assert.IsType<RunFinished>(events[^1].Value).StopReason);
    }

    [Fact]
    public async Task The_cost_limit_triggers_exactly_at_the_boundary()
    {
        ModelInfo model = PricedModel();
        var client = new ScriptedChatClient().Enqueue(
            LoopScripts.Usage(1, 0),
            LoopScripts.Call("call_1", "read", LoopScripts.Args(("path", "a.txt"))),
            LoopScripts.ToolCalls()
        );
        var harness = new AgentHarness(
            client,
            Registry(ReadTool("contents")),
            new AgentHarnessOptions
            {
                Model = model,
                ModelId = model.Id,
                ModelCatalog = ModelCatalog.Single(model),
                MaxCostUsd = 1m,
            }
        );

        List<AgentEvent> events = await Run(harness);

        Assert.Empty(EventSequenceValidator.Validate(events));
        Assert.Single(client.Requests);
        Assert.Empty(events.OfType<ToolCallResult>());
        CostLimitReached limit = Assert.Single(events.OfType<CostLimitReached>());
        Assert.Equal(1m, limit.MaxCostUsd);
        Assert.Equal(1m, limit.SpendUsd);
        Assert.Equal(
            StopReasons.CostLimit,
            Assert.IsType<RunFinished>(events[^1].Value).StopReason
        );
    }

    [Fact]
    public async Task A_compaction_usage_that_reaches_the_cost_limit_prevents_the_chat_request()
    {
        using var temp = new TempDirectory();
        ModelInfo model = PricedModel();
        var compactionModel = new ModelInfo("compact-priced", "fixture", null, 1_000, true)
        {
            Pricing = new ModelPricing(Input: 1_000_000m, Output: 0m),
        };
        Session session = Session.Create(temp.File("s.jsonl"), "/work");
        session.AppendMessage(new ChatMessage(ChatRole.User, "one " + new string('x', 4_000)));
        session.AppendMessage(new ChatMessage(ChatRole.Assistant, "noted one"));
        session.AppendMessage(new ChatMessage(ChatRole.User, "two"));
        session.AppendMessage(new ChatMessage(ChatRole.Assistant, "noted two"));
        session.AppendMessage(new ChatMessage(ChatRole.User, "three"));
        session.AppendMessage(new ChatMessage(ChatRole.Assistant, "noted three"));
        session.AppendMessage(new ChatMessage(ChatRole.User, "four"));
        session.AppendMessage(new ChatMessage(ChatRole.Assistant, "noted four"));
        var chat = new ScriptedChatClient().Enqueue(LoopScripts.Text("Done"), LoopScripts.Stop());
        var compaction = new ScriptedChatClient().Enqueue(CompactionSummary(input: 1));
        var harness = new AgentHarness(
            chat,
            new ToolRegistry(),
            new AgentHarnessOptions
            {
                Session = session,
                Model = model,
                ModelId = model.Id,
                ModelCatalog = ModelCatalog.Single(model, compactionModel),
                MaxCostUsd = 1m,
                UsageModels = new Dictionary<string, UsageModelClient>(StringComparer.Ordinal)
                {
                    ["compaction"] = new(compaction, "compact-profile", "fixture", compactionModel),
                },
            }
        );

        List<AgentEvent> events = await Run(harness);

        // The summarization's one priced input token costs exactly the cap; the chat request it
        // preceded must not run.
        Assert.Empty(EventSequenceValidator.Validate(events));
        Assert.Single(compaction.Requests);
        Assert.Empty(chat.Requests);
        CostLimitReached limit = Assert.Single(events.OfType<CostLimitReached>());
        Assert.Equal(1m, limit.SpendUsd);
        Assert.Equal(
            StopReasons.CostLimit,
            Assert.IsType<RunFinished>(events[^1].Value).StopReason
        );
        SessionExtensionEntry recorded = Assert.Single(
            session.Entries.OfType<SessionExtensionEntry>()
        );
        Assert.Equal("ext/lunate/run-limit", recorded.ExtensionType);
        Assert.Equal("cost", recorded.Payload!["limit"]!.GetValue<string>());
    }

    [Fact]
    public async Task The_cost_limit_repairs_unstarted_calls_in_session_history()
    {
        using var temp = new TempDirectory();
        ModelInfo model = PricedModel();
        string path = temp.File("s.jsonl");
        Session session = Session.Create(
            path,
            "/work",
            new FixedTimeProvider(DateTimeOffset.UnixEpoch)
        );
        var client = new ScriptedChatClient().Enqueue(
            LoopScripts.Usage(1, 0),
            LoopScripts.Call("call_1", "read", LoopScripts.Args(("path", "a.txt"))),
            LoopScripts.ToolCalls()
        );
        var harness = new AgentHarness(
            client,
            Registry(ReadTool("contents")),
            new AgentHarnessOptions
            {
                Session = session,
                Model = model,
                ModelId = model.Id,
                ModelCatalog = ModelCatalog.Single(model),
                MaxCostUsd = 1m,
            }
        );

        List<AgentEvent> events = await Run(harness);

        // No tool started, so no tool event goes out; the persisted conversation still answers the
        // assistant's call, or a resumed provider request would be invalid.
        Assert.Empty(events.OfType<ToolCallStart>());
        Assert.Empty(events.OfType<ToolCallResult>());
        Assert.Equal(
            StopReasons.CostLimit,
            Assert.IsType<RunFinished>(events[^1].Value).StopReason
        );
        Session loaded = Session.Load(path);
        List<ChatMessage> history = loaded.ToHistory();
        int call = history.FindIndex(message =>
            message
                .Contents.OfType<FunctionCallContent>()
                .Any(content => content.CallId == "call_1")
        );
        Assert.True(call >= 0);
        Assert.Equal(ChatRole.Tool, history[call + 1].Role);
        FunctionResultContent repaired = Assert.Single(
            history[call + 1].Contents.OfType<FunctionResultContent>()
        );
        Assert.Equal("call_1", repaired.CallId);
        Assert.Contains("cost limit", repaired.Result!.ToString(), StringComparison.Ordinal);

        var resumedClient = new ScriptedChatClient().Enqueue(
            LoopScripts.Text("Done"),
            LoopScripts.Stop()
        );
        var resumed = new AgentHarness(
            resumedClient,
            new ToolRegistry(),
            new AgentHarnessOptions
            {
                Session = loaded,
                Model = model,
                ModelId = model.Id,
                ModelCatalog = ModelCatalog.Single(model),
                MaxCostUsd = 100m,
            }
        );

        await Run(resumed);

        ScriptedRequest request = Assert.Single(resumedClient.Requests);
        int resumedCall = request
            .Messages.ToList()
            .FindIndex(message =>
                message
                    .Contents.OfType<FunctionCallContent>()
                    .Any(content => content.CallId == "call_1")
            );
        Assert.True(resumedCall >= 0);
        Assert.Equal(ChatRole.Tool, request.Messages[resumedCall + 1].Role);
        Assert.Equal(
            "call_1",
            Assert
                .Single(request.Messages[resumedCall + 1].Contents.OfType<FunctionResultContent>())
                .CallId
        );
    }

    [Fact]
    public async Task The_time_limit_repairs_unstarted_calls_in_session_history()
    {
        using var temp = new TempDirectory();
        var clock = new ManualTimeProvider();
        string path = temp.File("s.jsonl");
        Session session = Session.Create(
            path,
            "/work",
            new FixedTimeProvider(DateTimeOffset.UnixEpoch)
        );
        var harness = new AgentHarness(
            new AdvancingCallChatClient(clock, TimeSpan.FromSeconds(5)),
            Registry(ReadTool("contents")),
            new AgentHarnessOptions
            {
                Session = session,
                MaxTime = TimeSpan.FromSeconds(5),
                TimeProvider = clock,
            }
        );

        List<AgentEvent> events = await Run(harness);

        // The timer fired just after the stream finished, so the limit is decided at the
        // post-response check: the call never started and its result names the time limit.
        Assert.Empty(events.OfType<ToolCallStart>());
        Assert.Equal(
            StopReasons.TimeLimit,
            Assert.IsType<RunFinished>(events[^1].Value).StopReason
        );
        List<ChatMessage> history = Session.Load(path).ToHistory();
        int call = history.FindIndex(message =>
            message
                .Contents.OfType<FunctionCallContent>()
                .Any(content => content.CallId == "call_1")
        );
        Assert.True(call >= 0);
        Assert.Equal(ChatRole.Tool, history[call + 1].Role);
        FunctionResultContent repaired = Assert.Single(
            history[call + 1].Contents.OfType<FunctionResultContent>()
        );
        Assert.Equal("call_1", repaired.CallId);
        Assert.Contains("time limit", repaired.Result!.ToString(), StringComparison.Ordinal);
    }

    [Fact]
    public async Task Spend_below_the_cost_limit_finishes_normally()
    {
        ModelInfo model = PricedModel();
        var client = new ScriptedChatClient().Enqueue(
            LoopScripts.Usage(1, 0),
            LoopScripts.Text("Done"),
            LoopScripts.Stop()
        );
        var harness = new AgentHarness(
            client,
            new ToolRegistry(),
            new AgentHarnessOptions
            {
                Model = model,
                ModelId = model.Id,
                ModelCatalog = ModelCatalog.Single(model),
                MaxCostUsd = 2m,
            }
        );

        List<AgentEvent> events = await Run(harness);

        Assert.Empty(events.OfType<CostLimitReached>());
        Assert.Equal(StopReasons.Stop, Assert.IsType<RunFinished>(events[^1].Value).StopReason);
    }

    [Fact]
    public async Task The_time_limit_triggers_exactly_at_the_boundary()
    {
        var clock = new ManualTimeProvider();
        var harness = new AgentHarness(
            new AdvancingChatClient(clock, TimeSpan.FromSeconds(5)),
            new ToolRegistry(),
            new AgentHarnessOptions { MaxTime = TimeSpan.FromSeconds(5), TimeProvider = clock }
        );

        List<AgentEvent> events = await Run(harness);

        Assert.Empty(EventSequenceValidator.Validate(events));
        TimeLimitReached limit = Assert.Single(events.OfType<TimeLimitReached>());
        Assert.Equal(TimeSpan.FromSeconds(5), limit.MaxTime);
        Assert.Equal(TimeSpan.FromSeconds(5), limit.Elapsed);
        Assert.Equal(
            StopReasons.TimeLimit,
            Assert.IsType<RunFinished>(events[^1].Value).StopReason
        );
    }

    [Fact]
    public async Task A_resumed_session_keeps_its_spend()
    {
        using var temp = new TempDirectory();
        ModelInfo model = PricedModel();
        string path = temp.File("s.jsonl");
        Session created = Session.Create(
            path,
            "/work",
            new FixedTimeProvider(DateTimeOffset.UnixEpoch)
        );
        created.AppendMessage(
            new ChatMessage(ChatRole.Assistant, "earlier"),
            model.Id,
            new SessionUsage(1, 0)
        );
        Session loaded = Session.Load(path);

        var client = new ScriptedChatClient();
        var harness = new AgentHarness(
            client,
            new ToolRegistry(),
            new AgentHarnessOptions
            {
                Session = loaded,
                Model = model,
                ModelId = model.Id,
                ModelCatalog = ModelCatalog.Single(model),
                MaxCostUsd = 1m,
            }
        );

        List<AgentEvent> events = await Run(harness);

        Assert.Empty(client.Requests);
        CostLimitReached limit = Assert.Single(events.OfType<CostLimitReached>());
        Assert.Equal(1m, limit.SpendUsd);
        SessionExtensionEntry record = Assert.Single(
            loaded.Entries.OfType<SessionExtensionEntry>()
        );
        Assert.Equal("ext/lunate/run-limit", record.ExtensionType);
        JsonNode payload = record.Payload!;
        Assert.Equal("cost", payload["limit"]!.GetValue<string>());
        Assert.Equal(1m, payload["maxCostUsd"]!.GetValue<decimal>());
        Assert.Equal(1m, payload["spendUsd"]!.GetValue<decimal>());
    }

    [Fact]
    public async Task A_time_limit_is_recorded_in_the_session()
    {
        using var temp = new TempDirectory();
        var clock = new ManualTimeProvider();
        Session session = Session.Create(
            temp.File("s.jsonl"),
            "/work",
            new FixedTimeProvider(DateTimeOffset.UnixEpoch)
        );
        var harness = new AgentHarness(
            new AdvancingChatClient(clock, TimeSpan.FromSeconds(5)),
            new ToolRegistry(),
            new AgentHarnessOptions
            {
                Session = session,
                MaxTime = TimeSpan.FromSeconds(5),
                TimeProvider = clock,
            }
        );

        List<AgentEvent> events = await Run(harness);

        Assert.Equal(
            StopReasons.TimeLimit,
            Assert.IsType<RunFinished>(events[^1].Value).StopReason
        );
        SessionExtensionEntry record = Assert.Single(
            session.Entries.OfType<SessionExtensionEntry>()
        );
        Assert.Equal("ext/lunate/run-limit", record.ExtensionType);
        JsonNode payload = record.Payload!;
        Assert.Equal("time", payload["limit"]!.GetValue<string>());
        Assert.Equal(5d, payload["maxTimeSeconds"]!.GetValue<double>());
        Assert.Equal(5d, payload["elapsedSeconds"]!.GetValue<double>());
    }

    [Fact]
    public void A_cost_limit_over_an_unpriced_model_refuses_to_start()
    {
        var model = new ModelInfo("freeform", "fixture", null, 1_000, true);

        ArgumentException exception = Assert.Throws<ArgumentException>(() =>
            new AgentHarness(
                new ScriptedChatClient(),
                new ToolRegistry(),
                new AgentHarnessOptions
                {
                    Model = model,
                    ModelId = model.Id,
                    ModelCatalog = ModelCatalog.Single(model),
                    MaxCostUsd = 1m,
                }
            )
        );

        Assert.Contains("freeform", exception.Message, StringComparison.Ordinal);
        Assert.Contains("AllowUnpricedCost", exception.Message, StringComparison.Ordinal);
    }

    [Fact]
    public async Task The_cost_limit_counts_a_usage_named_by_an_ambiguous_wire_id()
    {
        (ModelInfo selected, ModelInfo other) = SharedWireModels();
        ChatResponseUpdate usage = LoopScripts.Usage(1, 0);
        usage.ModelId = "priced-wire";
        var client = new ScriptedChatClient().Enqueue(
            usage,
            LoopScripts.Call("call_1", "read", LoopScripts.Args(("path", "a.txt"))),
            LoopScripts.ToolCalls()
        );
        var harness = new AgentHarness(
            client,
            Registry(ReadTool("contents")),
            new AgentHarnessOptions
            {
                Model = selected,
                ModelId = selected.Id,
                ModelCatalog = ModelCatalog.Single(selected, other),
                MaxCostUsd = 1m,
            }
        );

        List<AgentEvent> events = await Run(harness);

        // The record names only the wire id both presets serve; the selected preset prices it, so
        // the limit counts the same amount the JSON stream reports as costUsd.
        CostLimitReached limit = Assert.Single(events.OfType<CostLimitReached>());
        Assert.Equal(1m, limit.SpendUsd);
        Assert.Equal(
            StopReasons.CostLimit,
            Assert.IsType<RunFinished>(events[^1].Value).StopReason
        );
    }

    [Fact]
    public async Task A_resumed_session_keeps_the_spend_of_a_wire_id_usage()
    {
        using var temp = new TempDirectory();
        (ModelInfo selected, ModelInfo other) = SharedWireModels();
        Session created = Session.Create(
            temp.File("s.jsonl"),
            "/work",
            new FixedTimeProvider(DateTimeOffset.UnixEpoch)
        );
        created.AppendMessage(
            new ChatMessage(ChatRole.Assistant, "earlier"),
            "priced-wire",
            new SessionUsage(1, 0)
        );
        Session loaded = Session.Load(temp.File("s.jsonl"));

        var client = new ScriptedChatClient();
        var harness = new AgentHarness(
            client,
            new ToolRegistry(),
            new AgentHarnessOptions
            {
                Session = loaded,
                Model = selected,
                ModelId = selected.Id,
                ModelCatalog = ModelCatalog.Single(selected, other),
                MaxCostUsd = 1m,
            }
        );

        List<AgentEvent> events = await Run(harness);

        Assert.Empty(client.Requests);
        CostLimitReached limit = Assert.Single(events.OfType<CostLimitReached>());
        Assert.Equal(1m, limit.SpendUsd);
    }

    private static (ModelInfo Selected, ModelInfo Other) SharedWireModels() =>
        (
            new ModelInfo("fixture/priced", "fixture", null, 1_000, true)
            {
                WireId = "priced-wire",
                Pricing = new ModelPricing(Input: 1_000_000m, Output: 0m),
            },
            new ModelInfo("other/priced", "other", null, 1_000, true)
            {
                WireId = "priced-wire",
                Pricing = new ModelPricing(Input: 2_000_000m, Output: 0m),
            }
        );

    private static ModelInfo PricedModel() =>
        new("priced", "fixture", null, 1_000, true)
        {
            Pricing = new ModelPricing(Input: 1_000_000m, Output: 0m),
        };

    private static ChatResponseUpdate CompactionSummary(long input) =>
        new(
            ChatRole.Assistant,
            [
                new TextContent("Summary"),
                new UsageContent(
                    new UsageDetails { InputTokenCount = input, OutputTokenCount = 0 }
                ),
            ]
        )
        {
            FinishReason = ChatFinishReason.Stop,
        };

    /// <summary>
    /// Advances the clock while it streams a call and finishes the stream anyway, modelling a timer
    /// that fired just after the response: the limit is decided at the loop's post-response check.
    /// </summary>
    private sealed class AdvancingCallChatClient(ManualTimeProvider clock, TimeSpan advance)
        : IChatClient
    {
        public Task<ChatResponse> GetResponseAsync(
            IEnumerable<ChatMessage> messages,
            ChatOptions? options = null,
            CancellationToken cancellationToken = default
        ) => Task.FromResult(new ChatResponse());

        public async IAsyncEnumerable<ChatResponseUpdate> GetStreamingResponseAsync(
            IEnumerable<ChatMessage> messages,
            ChatOptions? options = null,
            [EnumeratorCancellation] CancellationToken cancellationToken = default
        )
        {
            clock.Advance(advance);
            yield return LoopScripts.Call("call_1", "read", LoopScripts.Args(("path", "a.txt")));
            yield return LoopScripts.ToolCalls();
            await Task.CompletedTask;
        }

        public object? GetService(Type serviceType, object? serviceKey = null) => null;

        public void Dispose() { }
    }

    private sealed class AdvancingChatClient(ManualTimeProvider clock, TimeSpan advance)
        : IChatClient
    {
        public Task<ChatResponse> GetResponseAsync(
            IEnumerable<ChatMessage> messages,
            ChatOptions? options = null,
            CancellationToken cancellationToken = default
        ) => Task.FromResult(new ChatResponse());

        public async IAsyncEnumerable<ChatResponseUpdate> GetStreamingResponseAsync(
            IEnumerable<ChatMessage> messages,
            ChatOptions? options = null,
            [EnumeratorCancellation] CancellationToken cancellationToken = default
        )
        {
            clock.Advance(advance);
            cancellationToken.ThrowIfCancellationRequested();
            yield return LoopScripts.Text("Done");
            yield return LoopScripts.Stop();
            await Task.CompletedTask;
        }

        public object? GetService(Type serviceType, object? serviceKey = null) => null;

        public void Dispose() { }
    }
}

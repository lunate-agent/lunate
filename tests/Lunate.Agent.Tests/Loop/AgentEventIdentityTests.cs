using static Lunate.Agent.Tests.AgentTestSupport;

namespace Lunate.Agent.Tests;

public sealed class AgentEventIdentityTests
{
    private static readonly DateTimeOffset Start = new(2026, 10, 7, 8, 0, 0, TimeSpan.Zero);

    [Fact]
    public async Task A_session_attached_run_stamps_every_event()
    {
        using var temp = new TempDirectory();
        Session session = Session.Create(
            temp.File("s.jsonl"),
            "/work",
            new FixedTimeProvider(Start)
        );
        var client = new ScriptedChatClient()
            .Enqueue(
                LoopScripts.Call("call_1", "read", LoopScripts.Args(("path", "a.txt"))),
                LoopScripts.ToolCalls()
            )
            .Enqueue(LoopScripts.Text("Done"), LoopScripts.Stop());
        var harness = new AgentHarness(
            client,
            Registry(ReadTool("contents")),
            new AgentHarnessOptions { Session = session }
        );

        List<AgentEvent> events = await Run(harness);

        Assert.NotEmpty(events);
        Assert.All(events, agentEvent => Assert.Equal(session.SessionId, agentEvent.SessionId));
    }

    [Fact]
    public async Task A_detached_run_leaves_the_session_id_null()
    {
        var client = new ScriptedChatClient().Enqueue(LoopScripts.Text("Done"), LoopScripts.Stop());
        var harness = new AgentHarness(client, new ToolRegistry());

        List<AgentEvent> events = await Run(harness);

        Assert.NotEmpty(events);
        Assert.All(events, agentEvent => Assert.Null(agentEvent.SessionId));
    }

    [Fact]
    public void Base_events_default_to_core_source_and_no_parents()
    {
        var started = new RunStarted("run_1");

        Assert.Equal("core", started.Source);
        Assert.Null(started.ParentRunId);
        Assert.Null(started.SessionId);
        Assert.Null(started.Timestamp);
    }

    [Fact]
    public void The_union_exposes_the_stamped_timestamp()
    {
        var timestamp = new DateTimeOffset(2026, 10, 7, 8, 0, 0, TimeSpan.Zero);
        AgentEvent started = new RunStarted("run_1") { Timestamp = timestamp };

        Assert.Equal(timestamp, started.Timestamp);
    }

    [Fact]
    public void Tool_events_carry_a_parent_tool_call_id()
    {
        const string parent = "call_0";
        var start = new ToolCallStart("run_1", "call_0/1", "read") { ParentToolCallId = parent };
        var args = new ToolCallArgs("run_1", "call_0/1", "{}") { ParentToolCallId = parent };
        var end = new ToolCallEnd("run_1", "call_0/1") { ParentToolCallId = parent };
        var result = new ToolCallResult("run_1", "call_0/1", "out", IsError: false)
        {
            ParentToolCallId = parent,
        };

        Assert.Equal(parent, start.ParentToolCallId);
        Assert.Equal(parent, args.ParentToolCallId);
        Assert.Equal(parent, end.ParentToolCallId);
        Assert.Equal(parent, result.ParentToolCallId);
    }

    [Fact]
    public void Tool_progress_update_carries_run_call_and_message()
    {
        var progress = new ToolProgressUpdate("run_1", "call_1", "half way");

        Assert.Equal(
            ("run_1", "call_1", "half way"),
            (progress.RunId, progress.CallId, progress.Message)
        );
        Assert.IsAssignableFrom<ExtensionEventBase>(progress);
    }

    [Fact]
    public async Task The_channel_stamps_only_events_without_a_session_id()
    {
        var channel = new AgentEventChannel("session_1");
        channel.Emit(new RunStarted("run_1"));
        channel.Emit(new RunStarted("run_1") { SessionId = "session_2" });
        channel.Complete();

        List<AgentEvent> received = [];
        await foreach (
            AgentEvent agentEvent in channel.ReadAllAsync(TestContext.Current.CancellationToken)
        )
        {
            received.Add(agentEvent);
        }

        Assert.Equal("session_1", received[0].SessionId);
        Assert.Equal("session_2", received[1].SessionId);
        Assert.All(received, agentEvent => Assert.NotNull(agentEvent.Timestamp));
    }

    [Fact]
    public async Task The_channel_stamps_a_utc_timestamp_and_never_moves_backwards()
    {
        var clock = new MutableClock(
            new DateTimeOffset(2026, 10, 7, 10, 0, 0, TimeSpan.FromHours(2))
        );
        var channel = new AgentEventChannel("session_1", clock);
        channel.Emit(new RunStarted("run_1"));
        clock.Set(new DateTimeOffset(2026, 10, 7, 9, 0, 0, TimeSpan.FromHours(2)));
        channel.Emit(new RunFinished("run_1", StopReasons.Stop));
        channel.Complete();

        List<AgentEvent> received = [];
        await foreach (
            AgentEvent agentEvent in channel.ReadAllAsync(TestContext.Current.CancellationToken)
        )
        {
            received.Add(agentEvent);
        }

        DateTimeOffset expected = new DateTimeOffset(2026, 10, 7, 8, 0, 0, TimeSpan.Zero);
        Assert.Equal(expected, received[0].Timestamp);
        Assert.Equal(expected, received[1].Timestamp);
        Assert.Equal(TimeSpan.Zero, received[0].Timestamp!.Value.Offset);
    }

    [Fact]
    public async Task Every_emitted_event_carries_a_non_decreasing_utc_timestamp()
    {
        var clock = new MutableClock(Start);
        var client = new ScriptedChatClient().Enqueue(LoopScripts.Text("Done"), LoopScripts.Stop());
        var harness = new AgentHarness(
            client,
            new ToolRegistry(),
            new AgentHarnessOptions { TimeProvider = clock }
        );

        List<AgentEvent> events = await Run(harness);

        Assert.NotEmpty(events);
        DateTimeOffset previous = DateTimeOffset.MinValue;
        foreach (AgentEvent agentEvent in events)
        {
            DateTimeOffset timestamp = agentEvent.Timestamp
                ?? throw new InvalidOperationException($"{agentEvent.Kind.Name} has no timestamp.");
            Assert.Equal(TimeSpan.Zero, timestamp.Offset);
            Assert.True(timestamp >= previous, $"{agentEvent.Kind.Name} moved backwards");
            previous = timestamp;
        }
    }

    [Fact]
    public async Task A_tool_calls_end_timestamp_follows_its_execution()
    {
        var clock = new MutableClock(Start);
        ScriptedTool tool = ReadTool("contents");
        tool.OnExecute = (_, _) =>
        {
            clock.Advance(TimeSpan.FromSeconds(2));
            return new ToolResult("contents", IsError: false);
        };
        var client = new ScriptedChatClient()
            .Enqueue(
                LoopScripts.Call("call_1", "read", LoopScripts.Args(("path", "a.txt"))),
                LoopScripts.ToolCalls()
            )
            .Enqueue(LoopScripts.Text("Done"), LoopScripts.Stop());
        var harness = new AgentHarness(
            client,
            Registry(tool),
            new AgentHarnessOptions { TimeProvider = clock }
        );

        List<AgentEvent> events = await Run(harness);

        ToolCallStart start = Assert.Single(events.OfType<ToolCallStart>());
        ToolCallEnd end = Assert.Single(events.OfType<ToolCallEnd>());
        ToolCallResult result = Assert.Single(events.OfType<ToolCallResult>());
        Assert.NotNull(start.Timestamp);
        Assert.NotNull(end.Timestamp);
        Assert.NotNull(result.Timestamp);
        Assert.True(end.Timestamp > start.Timestamp);
        Assert.True(end.Timestamp - start.Timestamp >= TimeSpan.FromSeconds(2));
        Assert.True(result.Timestamp >= end.Timestamp);
    }

    [Fact]
    public void A_consumer_ignores_an_event_kind_it_does_not_handle()
    {
        List<AgentEvent> stream =
        [
            new RunStarted("run_1"),
            new ToolProgressUpdate("run_1", "call_1", "half way"),
            new RunFinished("run_1", StopReasons.Stop),
        ];

        List<string> handled = [];
        foreach (AgentEvent agentEvent in stream)
        {
            if (Describe(agentEvent) is { } description)
            {
                handled.Add(description);
            }
        }

        Assert.Equal(["started", "finished"], handled);
    }

    private static string? Describe(AgentEvent agentEvent) =>
        agentEvent switch
        {
            RunStarted => "started",
            RunFinished => "finished",
            _ => null,
        };

    private sealed class MutableClock(DateTimeOffset now) : TimeProvider
    {
        private readonly object _gate = new();
        private DateTimeOffset _now = now;

        public override DateTimeOffset GetUtcNow()
        {
            lock (_gate)
            {
                return _now;
            }
        }

        public void Set(DateTimeOffset now)
        {
            lock (_gate)
            {
                _now = now;
            }
        }

        public void Advance(TimeSpan by)
        {
            lock (_gate)
            {
                _now += by;
            }
        }
    }
}

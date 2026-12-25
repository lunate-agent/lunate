using System.Text.Json;
using Lunate.Ai;
using Microsoft.Extensions.AI;
using static Lunate.Agent.Tests.AgentTestSupport;

namespace Lunate.Agent.Tests;

public sealed class AgentMalformedToolArgumentsTests
{
    [Fact]
    public async Task Trailing_text_after_the_object_is_repaired_and_executed()
    {
        ScriptedTool read = await RunBrokenReadAsync(
            """{"path":"a.txt"} I will read the file now."""
        );

        Assert.Equal("a.txt", read.ReceivedContext is null ? null : PathOf(read));
    }

    [Fact]
    public async Task A_single_quoted_object_is_repaired_and_executed()
    {
        ScriptedTool read = await RunBrokenReadAsync("""{'path':'a.txt'}""");

        Assert.Equal("a.txt", read.ReceivedContext is null ? null : PathOf(read));
    }

    [Fact]
    public async Task An_unescaped_newline_inside_a_string_is_repaired_and_executed()
    {
        const string arguments = "{\"path\":\"a.txt\",\"note\":\"line one\nline two\"}";
        ScriptedTool read = await RunBrokenReadAsync(arguments);

        Assert.NotNull(read.ReceivedContext);
        using JsonDocument document = JsonDocument.Parse(read.ReceivedArgsRaw!);
        Assert.Equal("line one\nline two", document.RootElement.GetProperty("note").GetString());
    }

    [Fact]
    public async Task A_call_wrapped_in_prose_is_repaired_and_executed()
    {
        ScriptedTool read = await RunBrokenReadAsync(
            """Sure, I will use the read tool with {"path":"a.txt"} now."""
        );

        Assert.Equal("a.txt", read.ReceivedContext is null ? null : PathOf(read));
    }

    [Fact]
    public async Task A_call_inside_a_code_fence_is_repaired_and_executed()
    {
        ScriptedTool read = await RunBrokenReadAsync(
            """
            Here is the call:
            ```json
            {"path":"a.txt"}
            ```
            """
        );

        Assert.Equal("a.txt", read.ReceivedContext is null ? null : PathOf(read));
    }

    [Fact]
    public async Task A_trailing_comma_is_repaired_and_executed()
    {
        ScriptedTool read = await RunBrokenReadAsync("""{"path":"a.txt",}""");

        Assert.Equal("a.txt", read.ReceivedContext is null ? null : PathOf(read));
    }

    [Fact]
    public async Task An_unsupported_escape_is_not_repaired_into_a_changed_value()
    {
        ScriptedTool read = ReadTool("contents");
        const string fragment = """{"path":"C:\work"}""";
        string parseError = ParseErrorOf(fragment);
        var provider = new ScriptedChatClient()
            .Enqueue(LoopScripts.CallFragment("call_1", "read", fragment), LoopScripts.ToolCalls())
            .Enqueue(
                LoopScripts.CallFragment("call_2", "read", """{"path":"C:\\work"}"""),
                LoopScripts.ToolCalls()
            )
            .Enqueue(LoopScripts.Text("Done"), LoopScripts.Stop());
        var harness = new AgentHarness(TestPipeline.Create(provider), Registry(read));

        List<AgentEvent> events = await Run(harness);

        Assert.Empty(EventSequenceValidator.Validate(events));
        List<ToolCallResult> results = [.. events.OfType<ToolCallResult>()];
        Assert.Equal(2, results.Count);
        Assert.True(results[0].IsError);
        Assert.Contains("read", results[0].Output, StringComparison.Ordinal);
        Assert.Contains(parseError, results[0].Output, StringComparison.Ordinal);
        Assert.Contains(fragment, results[0].Output, StringComparison.Ordinal);
        Assert.Contains("retry", results[0].Output, StringComparison.OrdinalIgnoreCase);
        Assert.False(results[1].IsError, results[1].Output);
        Assert.NotNull(read.ReceivedContext);
        using JsonDocument document = JsonDocument.Parse(read.ReceivedArgsRaw!);
        Assert.Equal(@"C:\work", document.RootElement.GetProperty("path").GetString());
    }

    [Fact]
    public async Task A_valid_call_is_untouched_by_the_repair_pass()
    {
        ScriptedTool read = ReadTool("contents");
        var client = new ScriptedChatClient()
            .Enqueue(
                LoopScripts.Call("call_1", "read", LoopScripts.Args(("path", "a.txt"))),
                LoopScripts.ToolCalls()
            )
            .Enqueue(LoopScripts.Text("Done"), LoopScripts.Stop());
        var harness = new AgentHarness(client, Registry(read));

        List<AgentEvent> events = await Run(harness);

        Assert.Equal("""{"path":"a.txt"}""", Assert.Single(events.OfType<ToolCallArgs>()).Args);
        Assert.Equal("""{"path":"a.txt"}""", read.ReceivedArgsRaw);
        Assert.False(Assert.Single(events.OfType<ToolCallResult>()).IsError);
    }

    [Fact]
    public async Task An_unrepairable_fragment_is_retried_once_and_then_fails_clearly()
    {
        ScriptedTool read = ReadTool("contents");
        const string firstFragment = "{\"path\": broken";
        const string secondFragment = "{\"path\": still broken";
        string firstParseError = ParseErrorOf(firstFragment);
        string secondParseError = ParseErrorOf(secondFragment);
        var provider = new ScriptedChatClient()
            .Enqueue(
                LoopScripts.CallFragment("call_1", "read", firstFragment),
                LoopScripts.ToolCalls()
            )
            .Enqueue(
                LoopScripts.CallFragment("call_2", "read", secondFragment),
                LoopScripts.ToolCalls()
            )
            .Enqueue(LoopScripts.Text("Done"), LoopScripts.Stop());
        var harness = new AgentHarness(TestPipeline.Create(provider), Registry(read));

        List<AgentEvent> events = await Run(harness);

        Assert.Empty(EventSequenceValidator.Validate(events));
        List<ToolCallResult> results = [.. events.OfType<ToolCallResult>()];
        Assert.Equal(2, results.Count);
        Assert.All(results, result => Assert.True(result.IsError));
        Assert.Contains(firstFragment, results[0].Output, StringComparison.Ordinal);
        Assert.Contains(firstParseError, results[0].Output, StringComparison.Ordinal);
        Assert.Contains("retry", results[0].Output, StringComparison.OrdinalIgnoreCase);
        Assert.Contains("read", results[0].Output, StringComparison.Ordinal);
        Assert.Contains("read", results[1].Output, StringComparison.Ordinal);
        Assert.Contains("Parse error", results[1].Output, StringComparison.Ordinal);
        Assert.Contains(secondParseError, results[1].Output, StringComparison.Ordinal);
        Assert.Contains(secondFragment, results[1].Output, StringComparison.Ordinal);
        Assert.DoesNotContain(
            "Fix the arguments and retry",
            results[1].Output,
            StringComparison.Ordinal
        );
        Assert.Null(read.ReceivedContext);
        Assert.Equal(3, provider.Requests.Count);
        Assert.Equal(
            2,
            provider
                .Requests[2]
                .Messages.Count(message =>
                    message.Role == ChatRole.Tool
                    && message.Contents.OfType<FunctionResultContent>().Any()
                )
        );
    }

    [Fact]
    public async Task A_repaired_edit_call_records_repaired_arguments_and_a_successful_result()
    {
        ScriptedTool edit = new(
            "edit",
            "Edits a file.",
            """{"type":"object","properties":{"path":{"type":"string"}}}""",
            ToolRisk.Write
        )
        {
            OnExecute = (_, _) => new ToolResult("edited", IsError: false),
        };
        var provider = new ScriptedChatClient()
            .Enqueue(
                LoopScripts.CallFragment("call_1", "edit", "{'path':'a.txt'}"),
                LoopScripts.ToolCalls()
            )
            .Enqueue(LoopScripts.Text("Done"), LoopScripts.Stop());
        var harness = new AgentHarness(TestPipeline.Create(provider), Registry(edit));

        List<AgentEvent> events = await Run(harness);

        ToolCallArgs args = Assert.Single(events.OfType<ToolCallArgs>());
        Assert.Equal("""{"path":"a.txt"}""", args.Args);
        Assert.False(Assert.Single(events.OfType<ToolCallResult>()).IsError);
        Assert.NotNull(edit.ReceivedContext);
        ChatMessage historyAssistant = Assert.Single(provider.Requests[1].Messages, message =>
            message.Role == ChatRole.Assistant
            && message.Contents.OfType<FunctionCallContent>().Any()
        );
        FunctionCallContent historyCall = Assert.Single(
            historyAssistant.Contents.OfType<FunctionCallContent>(),
            call => call.CallId == "call_1"
        );
        Assert.False(historyCall.Arguments!.ContainsKey(StreamAccumulator.ArgumentsFragmentKey));
        Assert.True(historyCall.Arguments.ContainsKey("path"));
    }

    [Fact]
    public async Task An_unrepaired_edit_call_records_a_failed_result()
    {
        ScriptedTool edit = new(
            "edit",
            "Edits a file.",
            """{"type":"object","properties":{"path":{"type":"string"}}}""",
            ToolRisk.Write
        )
        {
            OnExecute = (_, _) => new ToolResult("edited", IsError: false),
        };
        const string fragment = "{\"path\": broken";
        var provider = new ScriptedChatClient()
            .Enqueue(LoopScripts.CallFragment("call_1", "edit", fragment), LoopScripts.ToolCalls())
            .Enqueue(LoopScripts.Text("Done"), LoopScripts.Stop());
        var harness = new AgentHarness(TestPipeline.Create(provider), Registry(edit));

        List<AgentEvent> events = await Run(harness);

        ToolCallArgs args = Assert.Single(events.OfType<ToolCallArgs>());
        Assert.Equal(fragment, args.Args);
        ToolCallResult result = Assert.Single(events.OfType<ToolCallResult>());
        Assert.True(result.IsError);
        Assert.Contains("edit", result.Output, StringComparison.Ordinal);
        Assert.Contains(fragment, result.Output, StringComparison.Ordinal);
        Assert.Null(edit.ReceivedContext);
    }

    [Fact]
    public async Task A_repaired_call_executes_in_a_parallel_read_only_batch()
    {
        ScriptedTool read = ReadTool("contents");
        var provider = new ScriptedChatClient()
            .Enqueue(
                LoopScripts.Calls(
                    new FunctionCallContent(
                        "call_1",
                        "read",
                        new Dictionary<string, object?> { ["$arguments"] = "{'path':'a.txt'}" }
                    ),
                    new FunctionCallContent(
                        "call_2",
                        "read",
                        new Dictionary<string, object?> { ["$arguments"] = "{\"path\": broken" }
                    )
                ),
                LoopScripts.ToolCalls()
            )
            .Enqueue(LoopScripts.Text("Done"), LoopScripts.Stop());
        var harness = new AgentHarness(TestPipeline.Create(provider), Registry(read));

        List<AgentEvent> events = await Run(harness);

        Assert.Empty(EventSequenceValidator.Validate(events));
        Dictionary<string, ToolCallResult> results = events
            .OfType<ToolCallResult>()
            .ToDictionary(result => result.CallId, StringComparer.Ordinal);
        Assert.False(results["call_1"].IsError);
        Assert.True(results["call_2"].IsError);
        Assert.NotNull(read.ReceivedContext);
    }

    [Fact]
    public async Task Each_malformed_call_in_a_response_gets_its_own_retry()
    {
        ScriptedTool read = ReadTool("contents");
        var provider = new ScriptedChatClient()
            .Enqueue(
                LoopScripts.Calls(
                    new FunctionCallContent(
                        "call_1",
                        "read",
                        new Dictionary<string, object?> { ["$arguments"] = "{\"path\": bad1" }
                    ),
                    new FunctionCallContent(
                        "call_2",
                        "read",
                        new Dictionary<string, object?> { ["$arguments"] = "{\"path\": bad2" }
                    )
                ),
                LoopScripts.ToolCalls()
            )
            .Enqueue(
                LoopScripts.Calls(
                    new FunctionCallContent(
                        "call_3",
                        "read",
                        new Dictionary<string, object?> { ["$arguments"] = "{\"path\": bad3" }
                    ),
                    new FunctionCallContent(
                        "call_4",
                        "read",
                        new Dictionary<string, object?> { ["$arguments"] = "{\"path\": bad4" }
                    )
                ),
                LoopScripts.ToolCalls()
            )
            .Enqueue(LoopScripts.Text("Done"), LoopScripts.Stop());
        var harness = new AgentHarness(TestPipeline.Create(provider), Registry(read));

        List<AgentEvent> events = await Run(harness);

        Assert.Empty(EventSequenceValidator.Validate(events));
        List<ToolCallResult> results = [.. events.OfType<ToolCallResult>()];
        Assert.Equal(4, results.Count);
        Assert.All(results.Take(2), result =>
            Assert.Contains("retry", result.Output, StringComparison.OrdinalIgnoreCase)
        );
        Assert.All(results.Skip(2), result =>
            Assert.DoesNotContain(
                "Fix the arguments and retry",
                result.Output,
                StringComparison.Ordinal
            )
        );
        Assert.Null(read.ReceivedContext);
    }

    private static async Task<ScriptedTool> RunBrokenReadAsync(string arguments)
    {
        ScriptedTool read = ReadTool("contents");
        var provider = new ScriptedChatClient()
            .Enqueue(LoopScripts.CallFragment("call_1", "read", arguments), LoopScripts.ToolCalls())
            .Enqueue(LoopScripts.Text("Done"), LoopScripts.Stop());
        var harness = new AgentHarness(TestPipeline.Create(provider), Registry(read));

        List<AgentEvent> events = await Run(harness);

        Assert.Empty(EventSequenceValidator.Validate(events));
        ToolCallResult result = Assert.Single(events.OfType<ToolCallResult>());
        Assert.False(result.IsError, result.Output);
        Assert.NotNull(read.ReceivedContext);
        return read;
    }

    private static string ParseErrorOf(string raw)
    {
        try
        {
            using JsonDocument document = JsonDocument.Parse(raw);
            return string.Empty;
        }
        catch (JsonException exception)
        {
            return exception.Message;
        }
    }

    private static string? PathOf(ScriptedTool read)
    {
        using JsonDocument document = JsonDocument.Parse(read.ReceivedArgsRaw!);
        return document.RootElement.GetProperty("path").GetString();
    }
}

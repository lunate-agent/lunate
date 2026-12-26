using System.Text.Json;

namespace Lunate.Coding.Tests;

/// <summary>
/// A startup warning reaches a machine consumer as well as a person: with <c>--json</c> every
/// warning print mode emits before the run starts is the <c>lunate:</c> stderr line and one
/// <c>{"type":"warning"}</c> stream line. A notice raised during the run stays stderr-only, because
/// its event already carries it in the stream.
/// </summary>
public sealed class PrintStartupWarningTests
{
    [Fact]
    public async Task A_startup_warning_is_a_warning_line_before_run_started_and_a_stderr_line()
    {
        using var temp = new TempDirectory();
        var client = new ScriptedChatClient().Enqueue(Scripts.Text("ok"), Scripts.Stop());
        PrintModeOptions options = PrintModeTestSupport.BaseOptions(
            temp,
            new FakeChatClientFactory(client)
        ) with
        {
            Prompt = "Hi",
            Json = true,
            Yolo = true,
        };

        (int exitCode, string output, string errors) = await PrintModeTestSupport.RunAsync(options);

        Assert.Equal(0, exitCode);
        Assert.Contains("lunate: " + PrintMode.YoloWarning, errors, StringComparison.Ordinal);
        List<JsonElement> lines = PrintModeTestSupport.ParseLines(output);
        JsonElement warning = Assert.Single(lines, line =>
            PrintModeTestSupport.TypeOf(line) == "warning"
        );
        Assert.Equal(PrintMode.YoloWarning, warning.GetProperty("message").GetString());
        Assert.False(warning.TryGetProperty("runId", out _));
        // The warning precedes the run: it is written before the first event of the stream.
        int warningIndex = lines.FindIndex(line => PrintModeTestSupport.TypeOf(line) == "warning");
        int startedIndex = lines.FindIndex(line =>
            PrintModeTestSupport.TypeOf(line) == "run_started"
        );
        Assert.True(warningIndex < startedIndex);
    }

    [Fact]
    public async Task A_clean_json_run_carries_no_warning_line()
    {
        using var temp = new TempDirectory();
        var client = new ScriptedChatClient().Enqueue(Scripts.Text("ok"), Scripts.Stop());
        PrintModeOptions options = PrintModeTestSupport.BaseOptions(
            temp,
            new FakeChatClientFactory(client)
        ) with
        {
            Prompt = "Hi",
            Json = true,
        };

        (int exitCode, string output, _) = await PrintModeTestSupport.RunAsync(options);

        Assert.Equal(0, exitCode);
        List<JsonElement> lines = PrintModeTestSupport.ParseLines(output);
        Assert.DoesNotContain(lines, line => PrintModeTestSupport.TypeOf(line) == "warning");
    }

    [Fact]
    public async Task A_warning_raised_during_the_run_stays_off_the_stream()
    {
        using var temp = new TempDirectory();
        PrintModeOptions options = PrintModeTestSupport.BaseOptions(
            temp,
            new FakeChatClientFactory(new LoopingChatClient())
        ) with
        {
            Prompt = "Loop forever.",
            Json = true,
        };

        (int exitCode, string output, string errors) = await PrintModeTestSupport.RunAsync(options);

        Assert.Equal(2, exitCode);
        Assert.Contains("step limit reached", errors, StringComparison.Ordinal);
        List<JsonElement> lines = PrintModeTestSupport.ParseLines(output);
        Assert.DoesNotContain(lines, line => PrintModeTestSupport.TypeOf(line) == "warning");
        Assert.Contains(lines, line => PrintModeTestSupport.TypeOf(line) == "step_limit_reached");
    }

    [Fact]
    public void A_warning_line_carries_the_type_timestamp_and_message()
    {
        var timestamp = new DateTimeOffset(2026, 12, 26, 10, 11, 12, TimeSpan.Zero);
        string line = PrintEventJson.SerializeStartupWarning("a \"quoted\" message", timestamp);

        Assert.DoesNotContain('\n', line);
        using JsonDocument document = JsonDocument.Parse(line);
        Assert.Equal(3, document.RootElement.EnumerateObject().Count());
        Assert.Equal("warning", document.RootElement.GetProperty("type").GetString());
        Assert.Equal(
            "2026-12-26T10:11:12.0000000Z",
            document.RootElement.GetProperty("timestamp").GetString()
        );
        Assert.Equal(
            "a \"quoted\" message",
            document.RootElement.GetProperty("message").GetString()
        );
    }
}

using Lunate.Agent;

namespace Lunate.Coding.Tests;

/// <summary>
/// The layer record (ADR-0048 decision 5): a print run's session names the prompt layers it
/// composed, in order, as one <c>layers</c> prompt-section entry — the base, and <c>print</c> when
/// the <c>printOverlay</c> row selected it. A selection that changes on resume appends a new entry;
/// a replacement directive owns the prompt and leaves no layer record.
/// </summary>
public sealed class PrintLayerRecordTests
{
    [Fact]
    public async Task A_print_run_records_the_base_and_the_layer_the_row_selected()
    {
        using var temp = new TempDirectory();
        File.WriteAllText(
            temp.File("settings.json"),
            """{"schemaVersion":2,"printOverlay":true}"""
        );
        var client = new ScriptedChatClient().Enqueue(Scripts.Text("ok"), Scripts.Stop());

        (int exitCode, _, _) = await RunAsync(temp, client);

        Assert.Equal(0, exitCode);
        Assert.Equal("base\nprint", Assert.Single(LayerRecords(temp)));
        // The record names what composed: the message still ends with the section it records.
        Assert.EndsWith(PrintOverlay.Text(), client.Requests[0][0].Text, StringComparison.Ordinal);
    }

    [Fact]
    public async Task A_print_run_with_the_row_off_records_the_base_alone()
    {
        using var temp = new TempDirectory();
        var client = new ScriptedChatClient().Enqueue(Scripts.Text("ok"), Scripts.Stop());

        (int exitCode, _, _) = await RunAsync(temp, client);

        Assert.Equal(0, exitCode);
        Assert.Equal("base", Assert.Single(LayerRecords(temp)));
        Assert.DoesNotContain(
            "running unattended",
            client.Requests[0][0].Text,
            StringComparison.Ordinal
        );
    }

    [Fact]
    public async Task A_resumed_run_records_a_changed_selection_and_never_duplicates_it()
    {
        using var temp = new TempDirectory();
        (int firstExit, _, _) = await RunAsync(
            temp,
            new ScriptedChatClient().Enqueue(Scripts.Text("ok"), Scripts.Stop())
        );
        Assert.Equal(0, firstExit);

        // The row turns the layer on between the two runs: the resume recomposes from the current
        // binary and records the selection it now runs with.
        File.WriteAllText(
            temp.File("settings.json"),
            """{"schemaVersion":2,"printOverlay":true}"""
        );
        var resumed = new ScriptedChatClient().Enqueue(Scripts.Text("ok"), Scripts.Stop());
        (int secondExit, _, _) = await RunAsync(temp, resumed);
        Assert.Equal(0, secondExit);
        Assert.EndsWith(PrintOverlay.Text(), resumed.Requests[0][0].Text, StringComparison.Ordinal);
        Assert.Equal(["base", "base\nprint"], LayerRecords(temp));

        // The same selection on the next run appends nothing: the record says what composed.
        (int thirdExit, _, _) = await RunAsync(
            temp,
            new ScriptedChatClient().Enqueue(Scripts.Text("ok"), Scripts.Stop())
        );
        Assert.Equal(0, thirdExit);
        Assert.Equal(["base", "base\nprint"], LayerRecords(temp));
    }

    [Fact]
    public async Task A_replacement_directive_owns_the_prompt_and_records_no_layer()
    {
        using var temp = new TempDirectory();
        File.WriteAllText(
            temp.File("settings.json"),
            """{"schemaVersion":2,"printOverlay":true}"""
        );
        var client = new ScriptedChatClient().Enqueue(Scripts.Text("ok"), Scripts.Stop());

        (int exitCode, _, _) = await RunAsync(
            temp,
            client,
            new LaunchOptions { SessionId = "worker-run", SystemPrompt = "You are replaced." }
        );

        Assert.Equal(0, exitCode);
        Assert.Equal("You are replaced.", client.Requests[0][0].Text);
        Session session = Load(temp);
        Assert.DoesNotContain(session.Entries.OfType<SessionPromptSectionEntry>(), entry =>
            string.Equals(entry.Section, "layers", StringComparison.Ordinal)
        );
        Assert.Contains(session.Entries.OfType<SessionPromptSectionEntry>(), entry =>
            string.Equals(entry.Section, "system", StringComparison.Ordinal)
            && string.Equals(entry.Text, "You are replaced.", StringComparison.Ordinal)
        );
    }

    private static Task<(int ExitCode, string Output, string Errors)> RunAsync(
        TempDirectory temp,
        ScriptedChatClient client,
        LaunchOptions? launch = null
    ) =>
        PrintModeTestSupport.RunAsync(
            PrintModeTestSupport.BaseOptions(temp, new FakeChatClientFactory(client)) with
            {
                Prompt = "Hi",
                Launch = launch ?? new LaunchOptions { SessionId = "worker-run" },
            }
        );

    private static Session Load(TempDirectory temp) =>
        Session.Load(Path.Combine(temp.File("sessions"), "worker-run.jsonl"));

    private static string[] LayerRecords(TempDirectory temp) =>
        [
            .. Load(temp)
                .Entries.OfType<SessionPromptSectionEntry>()
                .Where(entry => string.Equals(entry.Section, "layers", StringComparison.Ordinal))
                .Select(entry => entry.Text),
        ];
}

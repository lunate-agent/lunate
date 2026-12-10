using Lunate.Agent;
using Lunate.Protocols;

namespace Lunate.Coding.Tests;

/// <summary>
/// The same launch directive must reach the model identically from the frontends that have a person
/// — the interactive session and ACP compose the base and nothing else — while a print run composes
/// that base plus the <c>print</c> mode overlay when its <c>printOverlay</c> setting enables the
/// layer (ADR-0048's mode layer, selected by name per #1110 decision 1).
/// </summary>
[Collection(SystemPromptDateCollection.Name)]
public sealed class SystemPromptParityTests
{
    [Fact]
    public async Task Interactive_and_acp_send_the_base_and_print_appends_the_overlay()
    {
        using var temp = new TempDirectory();
        using var pin = new DatePin("2026-01-15");
        string root = new Workspace(temp.Root).WorktreeRoot;
        // A catalog model keeps the harness creation independent of the developer's settings.
        var launch = new LaunchOptions
        {
            AppendSystemPrompt = "shared appendix",
            Model = "gpt-4o-mini",
        };
        // The expected list mirrors what the person-facing frontends register by default: the core
        // tools in registration order, then the question tool each frontend adds.
        string[] personTools =
        [
            "read",
            "write",
            "edit",
            "bash",
            "bash_output",
            "bash_kill",
            "todo",
            "remember",
            "web_search",
            "web_fetch",
            "ask_user",
        ];
        string expected = SystemPrompt.Compose(new Workspace(root), personTools, launch);
        // The print run offers the core set minus what its overlay withholds, so its base carries
        // the shorter tool line and the appended section.
        string expectedPrint = SystemPrompt.Compose(
            new Workspace(root),
            [.. personTools.Where(name => !PrintOverlay.Withholds(name))],
            PromptMode.Print,
            launch,
            printOverlay: true
        );

        string print = await PrintSystemMessageAsync(temp, root, launch);
        string interactive = await InteractiveSystemMessageAsync(root, launch);
        string acp = await AcpSystemMessageAsync(temp, root, launch);

        Assert.Equal(expected, interactive);
        Assert.Equal(expected, acp);
        Assert.Equal(expectedPrint, print);
        Assert.Contains("running unattended", print, StringComparison.Ordinal);
        Assert.DoesNotContain("ask_user", print, StringComparison.Ordinal);
    }

    private static async Task<string> PrintSystemMessageAsync(
        TempDirectory temp,
        string root,
        LaunchOptions launch
    )
    {
        // The overlay is off by default; this run selects it by name.
        File.WriteAllText(
            temp.File("settings.json"),
            """{"schemaVersion":2,"printOverlay":true}"""
        );
        var client = new ScriptedChatClient().Enqueue(Scripts.Text("ok"), Scripts.Stop());
        PrintModeOptions options = PrintModeTestSupport.BaseOptions(
            temp,
            new FakeChatClientFactory(client)
        ) with
        {
            Prompt = "Hi",
            WorkingDirectory = root,
            SessionDirectory = temp.File("print-sessions"),
            SessionsRoot = temp.File("print-sessions"),
            Launch = launch,
        };

        (int exitCode, _, _) = await PrintModeTestSupport.RunAsync(options);

        Assert.Equal(0, exitCode);
        return client.Requests[0][0].Text;
    }

    private static async Task<string> InteractiveSystemMessageAsync(
        string root,
        LaunchOptions launch
    )
    {
        using var host = new InteractiveSessionHost(workingDirectory: root, launch: launch);
        host.Client.Enqueue(Scripts.Text("ok"), Scripts.Stop());
        Task run = host.RunAsync();
        await host.WaitUntilAsync(() => host.Session.IsComposed);
        host.Console.SendText("Hi");
        host.Console.SendEnter();
        await host.Client.WaitForCallAsync(1);
        string message = host.Client.Requests[0][0].Text;
        host.Console.Complete();
        await run;
        return message;
    }

    private static async Task<string> AcpSystemMessageAsync(
        TempDirectory temp,
        string root,
        LaunchOptions launch
    )
    {
        var client = new ScriptedChatClient().Enqueue(Scripts.Text("ok"), Scripts.Stop());
        AgentHarness harness = AcpMode.CreateHarness(
            new AcpSessionContext(root, null, null),
            null,
            [],
            [],
            launch,
            new FakeChatClientFactory(client),
            temp.File("acp-sessions")
        );

        await foreach (
            AgentEvent _ in harness.RunAsync("Hi", TestContext.Current.CancellationToken)
        ) { }

        return client.Requests[0][0].Text;
    }

    private sealed class DatePin : IDisposable
    {
        private readonly string? _previous;

        public DatePin(string value)
        {
            _previous = Environment.GetEnvironmentVariable("LUNATE_DATE");
            Environment.SetEnvironmentVariable("LUNATE_DATE", value);
        }

        public void Dispose() => Environment.SetEnvironmentVariable("LUNATE_DATE", _previous);
    }
}

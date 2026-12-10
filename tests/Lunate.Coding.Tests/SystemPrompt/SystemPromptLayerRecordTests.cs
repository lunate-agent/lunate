using Lunate.Agent;
using Microsoft.Extensions.AI;

namespace Lunate.Coding.Tests;

/// <summary>
/// The session records the class layer it composed with (card #1111, ADR-0048 decision 5): a
/// <c>prompt-class</c> prompt section carrying the resolved class and whether the profile chose it
/// or the absent value defaulted it. The record rides the existing prompt-section entry, so it is
/// never replayed as instruction, and it is appended once per change rather than once per compose.
/// </summary>
public sealed class SystemPromptLayerRecordTests
{
    [Fact]
    public async Task A_chosen_class_is_recorded_with_the_composition()
    {
        using var temp = new TempDirectory();
        File.WriteAllText(temp.File("settings.json"), SmallClassSettings());
        ChatUsageProfileTestSupport.SaveProvider(temp);
        var client = new ScriptedChatClient().Enqueue(Scripts.Text("ok"), Scripts.Stop());
        PrintModeOptions options = PrintModeTestSupport.BaseOptions(
            temp,
            new FakeChatClientFactory(client)
        ) with
        {
            Prompt = "Hi",
            Environment = PrintModeTestSupport.Environment(model: null),
        };

        (int exitCode, _, string errors) = await PrintModeTestSupport.RunAsync(options);

        Assert.Equal(0, exitCode);
        Assert.Empty(errors);
        Assert.Contains(
            "find the file that owns it first",
            client.Requests[0][0].Text,
            StringComparison.Ordinal
        );
        Assert.Equal("small (chosen)", Assert.Single(LayerRecords(temp)));
    }

    [Fact]
    public async Task A_print_run_records_the_class_and_the_mode_layers_side_by_side()
    {
        using var temp = new TempDirectory();
        File.WriteAllText(temp.File("settings.json"), SmallClassSettings(printOverlay: true));
        ChatUsageProfileTestSupport.SaveProvider(temp);
        var client = new ScriptedChatClient().Enqueue(Scripts.Text("ok"), Scripts.Stop());
        PrintModeOptions options = PrintModeTestSupport.BaseOptions(
            temp,
            new FakeChatClientFactory(client)
        ) with
        {
            Prompt = "Hi",
            Environment = PrintModeTestSupport.Environment(model: null),
        };

        (int exitCode, _, string errors) = await PrintModeTestSupport.RunAsync(options);

        Assert.Equal(0, exitCode);
        Assert.Empty(errors);
        // ADR-0048's order: the base, then the class overlay, then the mode overlay.
        string composed = client.Requests[0][0].Text;
        Assert.True(
            composed.IndexOf("find the file that owns it first", StringComparison.Ordinal)
                < composed.IndexOf(PrintOverlay.Text(), StringComparison.Ordinal),
            "the print overlay must follow the class overlay"
        );
        Assert.EndsWith(PrintOverlay.Text(), composed, StringComparison.Ordinal);
        // The two records are separate entries of the same kind: neither replaces the other.
        Assert.Equal("small (chosen)", Assert.Single(LayerRecords(temp)));
        Assert.Equal(
            "base\nprint",
            Assert
                .Single(
                    Session
                        .Load(Assert.Single(Directory.GetFiles(temp.File("sessions"), "*.jsonl")))
                        .Entries.OfType<SessionPromptSectionEntry>(),
                    entry => string.Equals(entry.Section, "layers", StringComparison.Ordinal)
                )
                .Text
        );
    }

    [Fact]
    public async Task A_class_without_an_overlay_records_no_layer()
    {
        using var temp = new TempDirectory();
        var client = new ScriptedChatClient().Enqueue(Scripts.Text("ok"), Scripts.Stop());
        PrintModeOptions options = PrintModeTestSupport.BaseOptions(
            temp,
            new FakeChatClientFactory(client)
        ) with
        {
            Prompt = "Hi",
        };

        (int exitCode, _, _) = await PrintModeTestSupport.RunAsync(options);

        Assert.Equal(0, exitCode);
        Assert.DoesNotContain(
            "find the file that owns it first",
            client.Requests[0][0].Text,
            StringComparison.Ordinal
        );
        Assert.Empty(LayerRecords(temp));
    }

    [Fact]
    public void A_defaulted_class_layer_says_so()
    {
        using var temp = new TempDirectory();
        Session session = NewDetachedSession(temp);

        SystemPrompt.RecordLayer(
            session,
            new LaunchOptions(),
            new PromptClasses.Selection("small", false)
        );

        Assert.Equal("small (defaulted)", Assert.Single(LayerRecords(session)));
    }

    [Fact]
    public async Task A_replaced_prompt_records_no_class()
    {
        using var temp = new TempDirectory();
        var client = new ScriptedChatClient().Enqueue(Scripts.Text("ok"), Scripts.Stop());
        PrintModeOptions options = PrintModeTestSupport.BaseOptions(
            temp,
            new FakeChatClientFactory(client)
        ) with
        {
            Prompt = "Hi",
            Launch = new LaunchOptions { SystemPrompt = "the caller's contract" },
        };

        (int exitCode, _, _) = await PrintModeTestSupport.RunAsync(options);

        Assert.Equal(0, exitCode);
        Assert.Empty(LayerRecords(temp));
    }

    [Fact]
    public void A_recomposition_with_the_same_class_records_once()
    {
        using var temp = new TempDirectory();
        Session session = NewDetachedSession(temp);
        var chosen = new PromptClasses.Selection("small", true);

        SystemPrompt.RecordLayer(session, new LaunchOptions(), chosen);
        SystemPrompt.RecordLayer(session, new LaunchOptions(), chosen);

        Assert.Equal("small (chosen)", Assert.Single(LayerRecords(session)));
    }

    [Fact]
    public void A_different_layer_record_appends_the_new_one()
    {
        using var temp = new TempDirectory();
        Session session = NewDetachedSession(temp);

        SystemPrompt.RecordLayer(
            session,
            new LaunchOptions(),
            new PromptClasses.Selection("small", true)
        );
        SystemPrompt.RecordLayer(
            session,
            new LaunchOptions(),
            new PromptClasses.Selection("small", false)
        );

        Assert.Equal(["small (chosen)", "small (defaulted)"], LayerRecords(session));
    }

    [Fact]
    public void The_class_record_does_not_replace_a_mode_record()
    {
        using var temp = new TempDirectory();
        Session session = NewDetachedSession(temp);
        session.AppendPromptSection("layers", "base\nprint");

        SystemPrompt.RecordLayer(
            session,
            new LaunchOptions(),
            new PromptClasses.Selection("small", true)
        );

        Assert.Equal("small (chosen)", Assert.Single(LayerRecords(session)));
        SessionPromptSectionEntry mode = Assert.Single(
            session.Entries.OfType<SessionPromptSectionEntry>(),
            entry => string.Equals(entry.Section, "layers", StringComparison.Ordinal)
        );
        Assert.Equal("base\nprint", mode.Text);
    }

    [Fact]
    public async Task A_resumed_session_records_the_class_it_now_runs_with()
    {
        using var temp = new TempDirectory();
        string path = RecordedSession(temp, "remembered question", "small (chosen)");
        var client = new ScriptedChatClient().Enqueue(Scripts.Text("ok"), Scripts.Stop());
        PrintModeOptions options = PrintModeTestSupport.BaseOptions(
            temp,
            new FakeChatClientFactory(client)
        ) with
        {
            Prompt = "Hi",
            Launch = new LaunchOptions { Session = path },
        };

        (int exitCode, _, _) = await PrintModeTestSupport.RunAsync(options);

        Assert.Equal(0, exitCode);
        // The recorded class is instruction, not history: the resumed composition carries the base
        // prompt, and because no layer composes it records none either.
        Assert.DoesNotContain(
            "find the file that owns it first",
            client.Requests[0][0].Text,
            StringComparison.Ordinal
        );
        Assert.Equal(["small (chosen)"], LayerRecords(temp));
    }

    private static string SmallClassSettings(bool printOverlay = false) =>
        $$"""
            {
              "schemaVersion": 2,
              {{(printOverlay ? "\"printOverlay\": true," : "")}}
              "profiles": {
                "main": { "provider": "gateway", "model": "gpt-5", "promptClass": "small" }
              },
              "usages": { "chat": "main" }
            }
            """;

    /// <summary>A session a test records on without ever making it a run's session file.</summary>
    private static Session NewDetachedSession(TempDirectory temp)
    {
        string directory = temp.File("sessions");
        Directory.CreateDirectory(directory);
        return Session.Create(
            Path.Combine(directory, Path.GetRandomFileName()),
            new Workspace(temp.Root).WorktreeRoot,
            null,
            new Workspace(temp.Root).WorktreeRoot
        );
    }

    /// <summary>A loadable session file carrying one user message and one prompt-class record.</summary>
    private static string RecordedSession(TempDirectory temp, string text, string record)
    {
        Session created = NewDetachedSession(temp);
        created.AppendMessage(new ChatMessage(ChatRole.User, text));
        created.AppendPromptSection("prompt-class", record);
        string directory = temp.File("sessions");
        string path = Path.Combine(directory, SessionPaths.SessionFileName(created.SessionId));
        File.Move(created.Path, path);
        return path;
    }

    private static string[] LayerRecords(TempDirectory temp) =>
        LayerRecords(
            Session.Load(Assert.Single(Directory.GetFiles(temp.File("sessions"), "*.jsonl")))
        );

    private static string[] LayerRecords(Session session) =>
        [
            .. session
                .Entries.OfType<SessionPromptSectionEntry>()
                .Where(entry =>
                    string.Equals(entry.Section, "prompt-class", StringComparison.Ordinal)
                )
                .Select(entry => entry.Text),
        ];
}

using System.Runtime.InteropServices;

namespace Lunate.Coding.Tests;

public sealed class SystemPromptTests
{
    private static readonly string[] DefaultTools = ["read", "write", "edit", "bash"];

    [Fact]
    public void Composer_fills_every_named_token_with_runtime_facts()
    {
        using var temp = new TempDirectory();
        var workspace = new Workspace(temp.Root);
        DateTimeOffset now = new(2026, 10, 9, 12, 30, 0, TimeSpan.Zero);

        string prompt = SystemPrompt.Compose(
            workspace,
            DefaultTools,
            new ShellResolver("/bin/sh"),
            now
        );

        Assert.Contains($"at {workspace.WorktreeRoot}", prompt, StringComparison.Ordinal);
        Assert.Contains(RuntimeInformation.OSDescription, prompt, StringComparison.Ordinal);
        // /bin/sh is the platform-independent resolver branch: its display name is "/bin/sh"
        // on every OS, unlike "/bin/bash" which maps to "Git Bash" on Windows. This keeps the
        // assertion a real falsifier (a composer ignoring the resolver would print "bash" or
        // "Git Bash", never "/bin/sh") while staying deterministic on all three runners.
        Assert.Contains("shell: /bin/sh", prompt, StringComparison.Ordinal);
        Assert.Contains("date (UTC): 2026-10-09", prompt, StringComparison.Ordinal);
        Assert.Contains("Tools: read, write, edit, bash", prompt, StringComparison.Ordinal);
        Assert.DoesNotContain("{cwd}", prompt, StringComparison.Ordinal);
        Assert.DoesNotContain("{os}", prompt, StringComparison.Ordinal);
        Assert.DoesNotContain("{shell}", prompt, StringComparison.Ordinal);
        Assert.DoesNotContain("{tools}", prompt, StringComparison.Ordinal);
        Assert.DoesNotContain("{date}", prompt, StringComparison.Ordinal);
        Assert.DoesNotContain("{agents}", prompt, StringComparison.Ordinal);
    }

    [Fact]
    public void Composer_reports_no_tools_explicitly()
    {
        using var temp = new TempDirectory();
        var workspace = new Workspace(temp.Root);

        string prompt = SystemPrompt.Compose(workspace, [], new ShellResolver("/bin/bash"));

        Assert.Contains("Tools: none", prompt, StringComparison.Ordinal);
    }

    [Fact]
    public void Composed_prompt_stays_under_the_token_budget_with_an_empty_chain()
    {
        using var temp = new TempDirectory();
        var workspace = new Workspace(temp.Root);

        // Budget heuristic (design): English prose averages about four characters per
        // token; no tokenizer dependency. The ceiling covers Lunate's own text, so every shipped
        // class overlay is measured with the base it is composed onto (ADR-0048 decision 7).
        foreach (
            string? promptClass in PromptClasses
                .All.Prepend<string?>(null)
                .Concat(PromptClasses.Shipped)
        )
        {
            string prompt = SystemPrompt.Compose(
                workspace,
                DefaultTools,
                new ShellResolver("/bin/bash"),
                promptClass: promptClass
            );

            int estimatedTokens = prompt.Length / 4;
            Assert.True(
                estimatedTokens < 1000,
                $"class '{promptClass ?? "unset"}' estimated {estimatedTokens} tokens"
            );
            Assert.True(
                estimatedTokens < 750,
                $"class '{promptClass ?? "unset"}' estimated {estimatedTokens} tokens: headroom too small"
            );
        }
    }

    [Fact]
    public void The_class_overlay_follows_the_base_prompt()
    {
        using var temp = new TempDirectory();
        var workspace = new Workspace(temp.Root);

        string basePrompt = SystemPrompt.Compose(
            workspace,
            DefaultTools,
            new ShellResolver("/bin/bash")
        );
        string small = SystemPrompt.Compose(
            workspace,
            DefaultTools,
            new ShellResolver("/bin/bash"),
            promptClass: PromptClasses.Small
        );

        Assert.StartsWith(basePrompt, small, StringComparison.Ordinal);
        Assert.Contains(
            "find the file that owns it first",
            small,
            StringComparison.OrdinalIgnoreCase
        );
        Assert.DoesNotContain(
            "find the file that owns it first",
            basePrompt,
            StringComparison.OrdinalIgnoreCase
        );
        // The overlay is a section after the base, never merged into the rules above it.
        Assert.True(
            small.Length > basePrompt.Length,
            "the class overlay added no text to the composed prompt"
        );
        Assert.StartsWith(basePrompt + "\n\n", small, StringComparison.Ordinal);
    }

    [Fact]
    public void The_small_overlay_composes_locate_first_then_verify_before_finishing()
    {
        using var temp = new TempDirectory();
        var workspace = new Workspace(temp.Root);

        string small = SystemPrompt.Compose(
            workspace,
            DefaultTools,
            new ShellResolver("/bin/bash"),
            promptClass: PromptClasses.Small
        );
        string standard = SystemPrompt.Compose(
            workspace,
            DefaultTools,
            new ShellResolver("/bin/bash"),
            promptClass: PromptClasses.Standard
        );

        int locate = small.IndexOf(
            "find the file that owns it first",
            StringComparison.OrdinalIgnoreCase
        );
        int verify = small.IndexOf(
            "re-read the changed file or run the narrow check that demonstrates",
            StringComparison.OrdinalIgnoreCase
        );
        Assert.True(locate >= 0, "the small overlay must carry the locate-first instruction");
        Assert.True(
            verify >= 0,
            "the small overlay must carry the verify-before-finishing instruction"
        );
        Assert.True(locate < verify, "locate-first must come before verify-before-finishing");
        Assert.Contains("say which evidence you used", small, StringComparison.OrdinalIgnoreCase);
        Assert.Contains("what was not verified", small, StringComparison.OrdinalIgnoreCase);
        Assert.DoesNotContain(
            "find the file that owns it first",
            standard,
            StringComparison.OrdinalIgnoreCase
        );
        Assert.DoesNotContain(
            "re-read the changed file or run the narrow check that demonstrates",
            standard,
            StringComparison.OrdinalIgnoreCase
        );
    }

    [Fact]
    public void The_small_overlay_text_ships_in_an_embedded_resource()
    {
        string name = PromptClasses.ResourceName(PromptClasses.Small);
        using Stream? stream = typeof(SystemPrompt).Assembly.GetManifestResourceStream(name);
        Assert.NotNull(stream);
        using var reader = new StreamReader(stream);
        string overlay = reader.ReadToEnd();

        int locate = overlay.IndexOf(
            "find the file that owns it first",
            StringComparison.OrdinalIgnoreCase
        );
        int verify = overlay.IndexOf(
            "re-read the changed file or run the narrow check that demonstrates",
            StringComparison.OrdinalIgnoreCase
        );
        Assert.True(locate >= 0, "the embedded small overlay must carry the locate-first text");
        Assert.True(
            verify > locate,
            "the embedded small overlay must carry verify-before-finishing after locate-first"
        );
        Assert.Contains("say which evidence you used", overlay, StringComparison.OrdinalIgnoreCase);
        Assert.Contains("what was not verified", overlay, StringComparison.OrdinalIgnoreCase);
        Assert.Contains(
            "instead of asserting success",
            overlay,
            StringComparison.OrdinalIgnoreCase
        );
    }

    [Fact]
    public void The_small_class_prompt_stays_within_the_token_budget()
    {
        using var temp = new TempDirectory();
        var workspace = new Workspace(temp.Root);

        string prompt = SystemPrompt.Compose(
            workspace,
            DefaultTools,
            new ShellResolver("/bin/bash"),
            promptClass: PromptClasses.Small
        );

        int estimatedTokens = prompt.Length / 4;
        Assert.True(estimatedTokens < 1000, $"estimated {estimatedTokens} tokens");
        Assert.True(
            estimatedTokens < 750,
            $"estimated {estimatedTokens} tokens: headroom too small"
        );
    }

    [Fact]
    public void A_class_without_an_overlay_composes_the_base_alone()
    {
        using var temp = new TempDirectory();
        var workspace = new Workspace(temp.Root);

        string unset = SystemPrompt.Compose(
            workspace,
            DefaultTools,
            new ShellResolver("/bin/bash")
        );

        foreach (string promptClass in PromptClasses.All.Except(PromptClasses.Shipped))
        {
            Assert.Equal(
                unset,
                SystemPrompt.Compose(
                    workspace,
                    DefaultTools,
                    new ShellResolver("/bin/bash"),
                    promptClass: promptClass
                )
            );
        }
    }

    [Fact]
    public void Print_composition_appends_the_overlay_after_the_base()
    {
        using var temp = new TempDirectory();
        File.WriteAllText(Path.Combine(temp.Root, "AGENTS.md"), "repository rules");
        var workspace = new Workspace(temp.Root);
        var now = new DateTimeOffset(2026, 10, 9, 12, 0, 0, TimeSpan.Zero);

        string interactive = SystemPrompt.Compose(
            workspace,
            DefaultTools,
            PromptMode.Interactive,
            new ShellResolver("/bin/sh"),
            now
        );
        string print = SystemPrompt.Compose(
            workspace,
            DefaultTools,
            PromptMode.Print,
            new ShellResolver("/bin/sh"),
            now,
            printOverlay: true
        );

        Assert.Equal(interactive + "\n\n" + PrintOverlay.Text(), print);
        Assert.DoesNotContain(PrintOverlay.Text(), interactive, StringComparison.Ordinal);
        Assert.Contains("repository rules", print, StringComparison.Ordinal);
        Assert.True(
            print.IndexOf("repository rules", StringComparison.Ordinal)
                < print.IndexOf(PrintOverlay.Text(), StringComparison.Ordinal)
        );
        Assert.Contains("running unattended", print, StringComparison.Ordinal);
        Assert.Contains("Stop when the fix is verified", print, StringComparison.Ordinal);
        Assert.Contains("full suite", print, StringComparison.Ordinal);
    }

    [Fact]
    public void The_print_overlay_composes_after_the_class_overlay()
    {
        using var temp = new TempDirectory();
        var workspace = new Workspace(temp.Root);

        string composed = SystemPrompt.Compose(
            workspace,
            DefaultTools,
            PromptMode.Print,
            new ShellResolver("/bin/sh"),
            promptClass: PromptClasses.Small,
            printOverlay: true
        );

        int classAt = composed.IndexOf(
            "find the file that owns it first",
            StringComparison.Ordinal
        );
        Assert.True(classAt >= 0, "the class overlay did not compose");
        Assert.EndsWith(PrintOverlay.Text(), composed, StringComparison.Ordinal);
        Assert.True(
            classAt < composed.IndexOf(PrintOverlay.Text(), StringComparison.Ordinal),
            "the mode overlay must follow the class overlay"
        );
    }

    [Fact]
    public void Interactive_composition_is_the_public_composition_byte_for_byte()
    {
        using var temp = new TempDirectory();
        var workspace = new Workspace(temp.Root);
        var now = new DateTimeOffset(2026, 10, 9, 12, 0, 0, TimeSpan.Zero);

        string publicComposed = SystemPrompt.Compose(
            workspace,
            DefaultTools,
            new ShellResolver("/bin/bash"),
            now
        );
        string interactive = SystemPrompt.Compose(
            workspace,
            DefaultTools,
            PromptMode.Interactive,
            new ShellResolver("/bin/bash"),
            now
        );

        Assert.Equal(publicComposed, interactive);
        Assert.DoesNotContain(PrintOverlay.Text(), publicComposed, StringComparison.Ordinal);
    }

    [Fact]
    public void A_print_composition_with_the_overlay_off_is_the_public_composition_byte_for_byte()
    {
        using var temp = new TempDirectory();
        var workspace = new Workspace(temp.Root);
        var now = new DateTimeOffset(2026, 10, 9, 12, 0, 0, TimeSpan.Zero);

        string publicComposed = SystemPrompt.Compose(
            workspace,
            DefaultTools,
            new ShellResolver("/bin/sh"),
            now
        );
        // No settings row as well as an explicit false: nothing else turns the layer on.
        string printWithoutTheRow = SystemPrompt.Compose(
            workspace,
            DefaultTools,
            PromptMode.Print,
            new ShellResolver("/bin/sh"),
            now
        );

        Assert.Equal(publicComposed, printWithoutTheRow);
        Assert.DoesNotContain(PrintOverlay.Text(), printWithoutTheRow, StringComparison.Ordinal);
    }

    [Fact]
    public void An_interactive_composition_ignores_the_print_overlay_setting()
    {
        using var temp = new TempDirectory();
        var workspace = new Workspace(temp.Root);
        var now = new DateTimeOffset(2026, 10, 9, 12, 0, 0, TimeSpan.Zero);

        string publicComposed = SystemPrompt.Compose(
            workspace,
            DefaultTools,
            new ShellResolver("/bin/sh"),
            now
        );
        string interactiveWithTheRowOn = SystemPrompt.Compose(
            workspace,
            DefaultTools,
            PromptMode.Interactive,
            new ShellResolver("/bin/sh"),
            now,
            printOverlay: true
        );

        Assert.Equal(publicComposed, interactiveWithTheRowOn);
        Assert.DoesNotContain(
            PrintOverlay.Text(),
            interactiveWithTheRowOn,
            StringComparison.Ordinal
        );
    }

    [Fact]
    public void Print_composition_stays_under_the_token_budget()
    {
        using var temp = new TempDirectory();
        var workspace = new Workspace(temp.Root);

        string prompt = SystemPrompt.Compose(
            workspace,
            DefaultTools,
            PromptMode.Print,
            new ShellResolver("/bin/bash"),
            printOverlay: true
        );

        int estimatedTokens = prompt.Length / 4;
        Assert.True(estimatedTokens < 1000, $"estimated {estimatedTokens} tokens");
        Assert.True(
            estimatedTokens < 750,
            $"estimated {estimatedTokens} tokens: headroom too small"
        );
    }

    [Fact]
    public void A_replacement_directive_replaces_the_overlay_too()
    {
        using var temp = new TempDirectory();
        var workspace = new Workspace(temp.Root);
        var directives = new LaunchOptions { SystemPrompt = "only this" };

        string prompt = SystemPrompt.Compose(
            workspace,
            DefaultTools,
            PromptMode.Print,
            directives,
            printOverlay: true
        );

        Assert.Equal("only this", prompt);
    }

    [Fact]
    public void Braces_in_agents_content_are_not_treated_as_format_tokens()
    {
        using var temp = new TempDirectory();
        File.WriteAllText(Path.Combine(temp.Root, "AGENTS.md"), "Use {braces} and {} literally.");
        var workspace = new Workspace(temp.Root);

        string prompt = SystemPrompt.Compose(
            workspace,
            DefaultTools,
            new ShellResolver("/bin/bash")
        );

        Assert.Contains("Use {braces} and {} literally.", prompt, StringComparison.Ordinal);
    }

    [Fact]
    public void Agents_chain_is_appended_after_the_working_rules()
    {
        using var temp = new TempDirectory();
        Directory.CreateDirectory(Path.Combine(temp.Root, ".git"));
        File.WriteAllText(Path.Combine(temp.Root, "AGENTS.md"), "root rules");
        var workspace = new Workspace(temp.Root);

        string prompt = SystemPrompt.Compose(
            workspace,
            DefaultTools,
            new ShellResolver("/bin/bash")
        );

        int rulesIndex = prompt.IndexOf(
            "Read a file before you edit it.",
            StringComparison.Ordinal
        );
        int agentsIndex = prompt.IndexOf("root rules", StringComparison.Ordinal);
        Assert.True(rulesIndex >= 0 && agentsIndex > rulesIndex);
        Assert.Contains("### AGENTS.md (AGENTS.md)", prompt, StringComparison.Ordinal);
    }

    /// <summary>
    /// The ancestor file is the repository's, so a session launched from a subdirectory still gets
    /// it — headed by its repo-relative path, not by a bare name that would hide where it came from.
    /// </summary>
    [Fact]
    public void A_subdirectory_launch_reads_the_repository_agents_file()
    {
        using var temp = new TempDirectory();
        Directory.CreateDirectory(Path.Combine(temp.Root, ".git"));
        File.WriteAllText(Path.Combine(temp.Root, "AGENTS.md"), "repository rules");
        string subdirectory = Path.Combine(temp.Root, "src", "App");
        Directory.CreateDirectory(subdirectory);
        File.WriteAllText(Path.Combine(subdirectory, "AGENTS.md"), "app rules");
        var workspace = new Workspace(subdirectory);

        string prompt = SystemPrompt.Compose(
            workspace,
            DefaultTools,
            new ShellResolver("/bin/bash")
        );

        Assert.Contains("### AGENTS.md (AGENTS.md)", prompt, StringComparison.Ordinal);
        Assert.Contains("repository rules", prompt, StringComparison.Ordinal);
        Assert.Contains("### AGENTS.md (src/App/AGENTS.md)", prompt, StringComparison.Ordinal);
        Assert.Contains("app rules", prompt, StringComparison.Ordinal);
        Assert.True(
            prompt.IndexOf("repository rules", StringComparison.Ordinal)
                < prompt.IndexOf("app rules", StringComparison.Ordinal)
        );
    }
}

/// <summary>
/// The <c>LUNATE_DATE</c> pin: deterministic prompt dates keep a replay fixture's request digest
/// stable across days. Serialized because it sets a process environment variable.
/// </summary>
[CollectionDefinition(Name, DisableParallelization = true)]
public sealed class SystemPromptDateCollection
{
    public const string Name = "system-prompt-date";
}

[Collection(SystemPromptDateCollection.Name)]
public sealed class SystemPromptDateTests
{
    [Fact]
    public void Pinned_date_replaces_the_current_utc_date()
    {
        using var temp = new TempDirectory();
        var workspace = new Workspace(temp.Root);
        using var pin = new DatePin("2026-01-15");

        string prompt = SystemPrompt.Compose(workspace, ["read"], new ShellResolver("/bin/sh"));

        Assert.Contains("date (UTC): 2026-01-15", prompt, StringComparison.Ordinal);
    }

    [Fact]
    public void Explicit_now_wins_over_the_pin()
    {
        using var temp = new TempDirectory();
        var workspace = new Workspace(temp.Root);
        using var pin = new DatePin("2026-01-15");

        string prompt = SystemPrompt.Compose(
            workspace,
            ["read"],
            new ShellResolver("/bin/sh"),
            new DateTimeOffset(2026, 10, 9, 12, 0, 0, TimeSpan.Zero)
        );

        Assert.Contains("date (UTC): 2026-10-09", prompt, StringComparison.Ordinal);
    }

    [Fact]
    public void Invalid_pinned_date_fails_actionably()
    {
        using var temp = new TempDirectory();
        var workspace = new Workspace(temp.Root);
        using var pin = new DatePin("not-a-date");

        InvalidOperationException error = Assert.Throws<InvalidOperationException>(() =>
            SystemPrompt.Compose(workspace, ["read"], new ShellResolver("/bin/sh"))
        );

        Assert.Contains("LUNATE_DATE", error.Message, StringComparison.Ordinal);
        Assert.Contains("yyyy-MM-dd", error.Message, StringComparison.Ordinal);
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

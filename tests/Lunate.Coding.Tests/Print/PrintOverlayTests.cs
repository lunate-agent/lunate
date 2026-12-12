using Lunate.Agent;
using Lunate.Contracts;

namespace Lunate.Coding.Tests;

/// <summary>
/// The print mode overlay (ADR-0048): the section a headless run appends when the
/// <c>printOverlay</c> setting enables it, and the allowlist that says which model-facing tools the
/// mode always offers. A setting selects the section and never the tool set, and the interactive
/// session composes neither.
/// </summary>
public sealed class PrintOverlayTests
{
    [Fact]
    public void Only_the_four_work_tools_are_offered()
    {
        Assert.Equal(["read", "write", "edit", "bash"], PrintOverlay.OfferedToolNames);

        // Every one of these is a real tool a source can contribute today, and a print run with
        // nobody in it offers none of them: the person tools, the web, the bash job controls,
        // memory, the optional search tools, the image tool, a Roslyn tool and a source's own tool.
        string[] withheld =
        [
            "ask_user",
            "todo",
            "web_search",
            "web_fetch",
            "web_lookup",
            "bash_output",
            "bash_kill",
            "remember",
            "grep",
            "find",
            "ls",
            "semantic_search",
            "generate_image",
            "cs_outline",
            "decide",
            "mcp__docs__search",
        ];
        foreach (string name in withheld)
        {
            Assert.True(PrintOverlay.Withholds(name), $"'{name}' must be withheld");
        }

        foreach (string name in PrintOverlay.OfferedToolNames)
        {
            Assert.False(PrintOverlay.Withholds(name), $"'{name}' must be offered");
        }
    }

    [Fact]
    public void The_section_states_the_four_steps_in_order()
    {
        string text = PrintOverlay.Text();

        int reproduce = text.IndexOf("Reproduce the problem first", StringComparison.Ordinal);
        int fix = text.IndexOf("Fix it with the smallest change", StringComparison.Ordinal);
        int verify = text.IndexOf(
            "Verify with the targeted test that reproduces the issue",
            StringComparison.Ordinal
        );
        int stop = text.IndexOf("Stop when the fix is verified", StringComparison.Ordinal);
        Assert.True(reproduce >= 0, "the section must say to reproduce the problem first");
        Assert.True(fix > reproduce, "the fix must follow the reproduction");
        Assert.True(verify > fix, "the verification must follow the fix");
        Assert.True(stop > verify, "the stop must follow the verification");
    }

    [Fact]
    public void The_section_says_the_run_is_on_its_own_and_where_it_stops()
    {
        string text = PrintOverlay.Text();

        Assert.Contains("running unattended", text, StringComparison.Ordinal);
        Assert.Contains("nobody can answer a question", text, StringComparison.Ordinal);
        Assert.Contains("nobody watches a todo list", text, StringComparison.Ordinal);
        Assert.Contains("no web access", text, StringComparison.Ordinal);
        Assert.Contains("state any assumption", text, StringComparison.Ordinal);
        // "Verified" is defined for the case where the repository's full suite cannot run: the
        // targeted test is the verification.
        Assert.Contains("targeted test that reproduces the issue", text, StringComparison.Ordinal);
        Assert.Contains("full suite", text, StringComparison.Ordinal);
        Assert.Contains("do not try to make the full suite run", text, StringComparison.Ordinal);
        // And the stop is a stop: no work after the fix is verified.
        Assert.Contains("do not re-read the", text, StringComparison.Ordinal);
    }

    [Fact]
    public void A_source_tool_outside_the_four_is_withheld_from_a_print_composition_only()
    {
        using var temp = new TempDirectory();
        var webTool = new StubTool("web_lookup");
        var otherTool = new StubTool("ping");

        ToolRegistry print = PrintComposedTools(temp.Root, webTool, otherTool);
        ToolRegistry interactive = InteractiveComposedTools(temp.Root, webTool, otherTool);

        Assert.Null(print.Find("web_lookup"));
        Assert.Null(print.Find("ping"));
        Assert.NotNull(interactive.Find("web_lookup"));
        Assert.NotNull(interactive.Find("ping"));
    }

    private static ToolRegistry PrintComposedTools(string root, params ITool[] sourceTools) =>
        Compose(root, withheld: PrintOverlay.Withholds, sourceTools);

    private static ToolRegistry InteractiveComposedTools(string root, params ITool[] sourceTools) =>
        Compose(root, withheld: null, sourceTools);

    private static ToolRegistry Compose(
        string root,
        Func<string, bool>? withheld,
        IReadOnlyList<ITool> sourceTools
    ) =>
        HarnessFactory.CreateWorkspaceTools(
            extensionTools: _ => sourceTools,
            inheritedTools: [],
            withheld: withheld
        )(root);

    private sealed class StubTool(string name) : ITool
    {
        public string Name => name;

        public string Description => "A source's own tool.";

        public System.Text.Json.JsonElement ParametersSchema { get; } = Parse();

        public ToolRisk Risk => ToolRisk.Execute;

        public Task<ToolResult> ExecuteAsync(
            System.Text.Json.JsonElement args,
            ToolContext ctx,
            CancellationToken ct
        ) => Task.FromResult(new ToolResult("ok", IsError: false));

        private static System.Text.Json.JsonElement Parse()
        {
            using System.Text.Json.JsonDocument document = System.Text.Json.JsonDocument.Parse(
                "{}"
            );
            return document.RootElement.Clone();
        }
    }
}

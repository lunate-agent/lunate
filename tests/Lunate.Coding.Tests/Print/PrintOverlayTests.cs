using Lunate.Agent;
using Lunate.Contracts;

namespace Lunate.Coding.Tests;

/// <summary>
/// The print mode overlay (ADR-0048): the section a headless run appends when the
/// <c>printOverlay</c> setting enables it, and the table that says which model-facing tools the mode
/// always withholds. A setting selects the section and never the tool set, and the interactive
/// session composes neither.
/// </summary>
public sealed class PrintOverlayTests
{
    [Fact]
    public void The_withheld_table_is_the_person_tools_and_every_web_name()
    {
        Assert.True(PrintOverlay.Withholds("ask_user"));
        Assert.True(PrintOverlay.Withholds("todo"));
        Assert.True(PrintOverlay.Withholds("web_search"));
        Assert.True(PrintOverlay.Withholds("web_fetch"));
        // A source's own web tool cannot re-introduce the open-world call the mode removed.
        Assert.True(PrintOverlay.Withholds("web_lookup"));

        Assert.False(PrintOverlay.Withholds("read"));
        Assert.False(PrintOverlay.Withholds("write"));
        Assert.False(PrintOverlay.Withholds("edit"));
        Assert.False(PrintOverlay.Withholds("bash"));
        Assert.False(PrintOverlay.Withholds("remember"));
        Assert.False(PrintOverlay.Withholds("grep"));
        Assert.False(PrintOverlay.Withholds("semantic_search"));
        Assert.False(PrintOverlay.Withholds("web"));
        Assert.False(PrintOverlay.Withholds("cs_outline"));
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
        Assert.Contains("Stop when the fix is verified", text, StringComparison.Ordinal);
        // "Verified" is defined for the case where the repository's full suite cannot run: the
        // targeted test is the verification.
        Assert.Contains("targeted test that reproduces the issue", text, StringComparison.Ordinal);
        Assert.Contains("full suite", text, StringComparison.Ordinal);
        Assert.Contains("do not try to make the full suite run", text, StringComparison.Ordinal);
        // And the stop is a stop: no work after the fix is verified.
        Assert.Contains("stop", text, StringComparison.Ordinal);
    }

    [Fact]
    public void A_web_named_source_tool_is_withheld_from_a_print_composition_only()
    {
        using var temp = new TempDirectory();
        var extensionTool = new StubTool("web_lookup");

        ToolRegistry print = PrintComposedTools(temp.Root, extensionTool);
        ToolRegistry interactive = InteractiveComposedTools(temp.Root, extensionTool);

        Assert.Null(print.Find("web_lookup"));
        Assert.NotNull(interactive.Find("web_lookup"));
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

        public string Description => "A source's own web tool.";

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

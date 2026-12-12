using System.Text.Json;
using Lunate.Agent;

namespace Lunate.Coding.Tests;

/// <summary>
/// What an edit refused for a stale read carries: the current text around the target, numbered like
/// <c>read</c> numbers it, so the retry costs no read step (#1146).
/// </summary>
public sealed class EditStaleReadTests
{
    [Fact]
    public async Task A_stale_read_refusal_carries_the_numbered_excerpt_and_the_retry_applies()
    {
        using var temp = new TempDirectory();
        var path = temp.File("File.txt");
        File.WriteAllText(path, "alpha\nbeta\ngamma\n");
        var ledger = new ReadLedger();
        ledger.Record(path, "alpha\nbeta\ngamma\n", "read-1", "File.txt");
        File.WriteAllText(path, "alpha\nbeta two\ngamma\ndelta\n");

        var refused = await EditAsync(temp, ledger, "beta\ngamma", "beta\nGAMMA");

        Assert.True(refused.IsError);
        Assert.Equal(
            "File.txt changed after your last read (an edit, bash, or another process).\n"
                + "current text around the target (lines 2-3):\n"
                + "     2|beta two\n"
                + "     3|gamma\n"
                + "Base old_text on these lines and retry.",
            refused.Output
        );

        // The excerpt is the retry's old_text: no read of the file in between.
        var retried = await EditAsync(temp, ledger, "beta two\ngamma", "beta two\nGAMMA");

        Assert.False(retried.IsError, retried.Output);
        Assert.Equal(
            "edited File.txt lines 2\u20133 (match: exact); the file had changed after your "
                + "last read, so this matched it as it is now",
            retried.Output
        );
        Assert.Equal("alpha\nbeta two\nGAMMA\ndelta\n", File.ReadAllText(path));
    }

    [Fact]
    public async Task A_stale_refusal_shows_and_licenses_the_match_start_line_selected()
    {
        using var temp = new TempDirectory();
        var path = temp.File("File.txt");
        var readText = "head\nvalue  \nnext\na\nb\nc\nd\ne\nf\nvalue  \nnext\n";
        File.WriteAllText(path, readText);
        var ledger = new ReadLedger();
        ledger.Record(path, readText, "read-1", "File.txt");
        File.WriteAllText(path, "head\nvalue\nnext\na\nb\nc\nd\ne\nf\nvalue\nnext\n");

        // Both blocks match the stale old_text once normalized; `start_line` selects the second.
        var refused = await EditAsync(temp, ledger, "value  \nnext", "VALUE\nNEXT", startLine: 10);

        Assert.True(refused.IsError);
        Assert.Equal(
            "File.txt changed after your last read (an edit, bash, or another process).\n"
                + "current text around the target (lines 10-11):\n"
                + "    10|value\n"
                + "    11|next\n"
                + "Base old_text on these lines and retry.",
            refused.Output
        );

        // The excerpt is the selected block's, so retrying over it applies there — not at the
        // first match, which the stale view would have shown.
        var retried = await EditAsync(temp, ledger, "value\nnext", "VALUE\nNEXT", startLine: 10);

        Assert.False(retried.IsError, retried.Output);
        Assert.Equal(
            "edited File.txt lines 10\u201311 (match: exact); the file had changed after your "
                + "last read, so this matched it as it is now",
            retried.Output
        );
        Assert.Equal("head\nvalue\nnext\na\nb\nc\nd\ne\nf\nVALUE\nNEXT\n", File.ReadAllText(path));
    }

    [Fact]
    public async Task A_stale_read_that_stays_ambiguous_keeps_the_ambiguity_and_no_licence()
    {
        using var temp = new TempDirectory();
        var path = temp.File("File.txt");
        File.WriteAllText(path, "same  \ntail\nf\nf\nf\nf\nsame  \ntail\n");
        var ledger = new ReadLedger();
        ledger.Record(path, "same  \ntail\nf\nf\nf\nf\nsame  \ntail\n", "read-1", "File.txt");
        File.WriteAllText(path, "same\ntail\nf\nf\nf\nf\nsame\ntail\n");

        var refused = await EditAsync(temp, ledger, "same  \ntail", "OTHER");

        Assert.True(refused.IsError);
        Assert.Equal(
            "File.txt changed after your last read (an edit, bash, or another process).\n"
                + "old_text matches 2 places in File.txt at lines 1, 7; make it longer so it matches once\n"
                + "Re-read it and base old_text on the current text.",
            refused.Output
        );
        Assert.Equal("same\ntail\nf\nf\nf\nf\nsame\ntail\n", File.ReadAllText(path));

        // No candidate was handed out, so nothing is licensed: narrowing to the first block is
        // refused again with its own excerpt instead of applying.
        var retried = await EditAsync(temp, ledger, "same\ntail", "OTHER", startLine: 1);

        Assert.True(retried.IsError);
        Assert.Equal(
            "File.txt changed after your last read (an edit, bash, or another process).\n"
                + "current text around the target (lines 1-2):\n"
                + "     1|same\n"
                + "     2|tail\n"
                + "Base old_text on these lines and retry.",
            retried.Output
        );
        Assert.Equal("same\ntail\nf\nf\nf\nf\nsame\ntail\n", File.ReadAllText(path));
    }

    [Fact]
    public async Task An_edit_outside_the_excerpt_is_still_refused_after_the_licence()
    {
        using var temp = new TempDirectory();
        var path = temp.File("File.txt");
        File.WriteAllText(path, "alpha\nbeta\ngamma\n");
        var ledger = new ReadLedger();
        ledger.Record(path, "alpha\nbeta\ngamma\n", "read-1", "File.txt");
        File.WriteAllText(path, "alpha\nbeta two\ngamma\ndelta\n");

        var refused = await EditAsync(temp, ledger, "beta\ngamma", "beta\nGAMMA");
        Assert.True(refused.IsError);

        // `alpha` still matches the file exactly, but the model was shown lines 2-3, not line 1:
        // an outdated memory gets the excerpt, never a licence over the whole file.
        var outside = await EditAsync(temp, ledger, "alpha", "ALPHA");

        Assert.True(outside.IsError);
        Assert.Contains("File.txt changed after your last read", outside.Output);
        Assert.Equal("alpha\nbeta two\ngamma\ndelta\n", File.ReadAllText(path));
    }

    [Fact]
    public async Task The_excerpt_licence_does_not_survive_another_change_to_the_file()
    {
        using var temp = new TempDirectory();
        var path = temp.File("File.txt");
        File.WriteAllText(path, "alpha\nbeta\ngamma\n");
        var ledger = new ReadLedger();
        ledger.Record(path, "alpha\nbeta\ngamma\n", "read-1", "File.txt");
        File.WriteAllText(path, "alpha\nbeta two\ngamma\ndelta\n");
        Assert.True((await EditAsync(temp, ledger, "beta\ngamma", "beta\nGAMMA")).IsError);

        // The excerpt came from the previous version: it licenses nothing in this one.
        File.WriteAllText(path, "alpha\nbeta two\ngamma\ndelta\nepsilon\n");
        var retried = await EditAsync(temp, ledger, "beta two\ngamma", "beta two\nGAMMA");

        Assert.True(retried.IsError);
        Assert.Contains("changed after your last read", retried.Output);
        Assert.Equal("alpha\nbeta two\ngamma\ndelta\nepsilon\n", File.ReadAllText(path));
    }

    [Fact]
    public async Task A_stale_read_with_a_fuzzy_only_match_is_refused()
    {
        using var temp = new TempDirectory();
        var path = temp.File("File.txt");
        File.WriteAllText(path, "alpha\nbeta  \n");
        var ledger = new ReadLedger();
        ledger.Record(path, "alpha\nbeta  \n", "read-1", "File.txt");
        File.WriteAllText(path, "alpha\nbeta\ngamma\n");

        // The trailing whitespace is gone, so only the normalized tier matches: a fuzzy match from
        // an outdated view is not applied, the excerpt is handed over instead.
        var refused = await EditAsync(temp, ledger, "beta  ", "BETA");

        Assert.True(refused.IsError);
        Assert.Equal(
            "File.txt changed after your last read (an edit, bash, or another process).\n"
                + "current text around the target (lines 2-2):\n"
                + "     2|beta\n"
                + "Base old_text on these lines and retry.",
            refused.Output
        );
        Assert.Equal("alpha\nbeta\ngamma\n", File.ReadAllText(path));
    }

    [Fact]
    public async Task A_stale_read_with_nothing_resembling_old_text_asks_for_a_re_read()
    {
        using var temp = new TempDirectory();
        var path = temp.File("File.txt");
        File.WriteAllText(path, "one\ntwo\n");
        var ledger = new ReadLedger();
        ledger.Record(path, "one\ntwo\n", "read-1", "File.txt");
        File.WriteAllText(path, "completely\ndifferent\ntext\n");

        var refused = await EditAsync(temp, ledger, "red\nblue", "p\nq");

        Assert.True(refused.IsError);
        Assert.Equal(
            "File.txt changed after your last read (an edit, bash, or another process). "
                + "Re-read it and base old_text on the current text.",
            refused.Output
        );
        Assert.Equal("completely\ndifferent\ntext\n", File.ReadAllText(path));
    }

    private static Task<ToolResult> EditAsync(
        TempDirectory temp,
        IReadLedger ledger,
        string oldText,
        string newText,
        int? startLine = null
    )
    {
        var args = new Dictionary<string, object?>
        {
            ["path"] = "File.txt",
            ["old_text"] = oldText,
            ["new_text"] = newText,
        };
        if (startLine is int requestedStart)
        {
            args["start_line"] = requestedStart;
        }

        var context = new ToolContext("unused", new NullAgentEvents())
        {
            AgentState = new AgentToolContextState(null, ledger, null),
        };

        return new EditTool(new Workspace(temp.Root)).ExecuteAsync(
            JsonSerializer.SerializeToElement(args),
            context,
            CancellationToken.None
        );
    }
}

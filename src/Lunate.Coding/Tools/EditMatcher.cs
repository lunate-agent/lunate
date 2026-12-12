using System.Globalization;
using System.Text;

namespace Lunate.Coding;

/// <summary>An indent-tier match: the window's start index and the leading-whitespace offset to re-indent with.</summary>
internal readonly record struct IndentMatch(int Start, int Offset);

/// <summary>
/// Window matching for the edit tool: the exact, normalized and indent tiers, plus the refusals'
/// hints (the closest region, and the stale-read excerpt).
/// </summary>
internal static class EditMatcher
{
    private static readonly string[] WhitespaceSignificantExtensions =
    [
        ".py",
        ".yaml",
        ".yml",
        ".mk",
    ];

    public static bool IsWhitespaceSignificant(string path)
    {
        var extension = Path.GetExtension(path);
        if (WhitespaceSignificantExtensions.Contains(extension, StringComparer.OrdinalIgnoreCase))
        {
            return true;
        }

        return Path.GetFileName(path).Equals("Makefile", StringComparison.OrdinalIgnoreCase);
    }

    public static List<int> FindMatches(string[] lines, string[] pattern, bool normalized)
    {
        var matches = new List<int>();
        if (pattern.Length > lines.Length)
        {
            return matches;
        }

        outer:
        for (var start = 0; start <= lines.Length - pattern.Length; start++)
        {
            for (var offset = 0; offset < pattern.Length; offset++)
            {
                if (!LineEquals(lines[start + offset], pattern[offset], normalized))
                {
                    continue outer;
                }
            }

            matches.Add(start);
        }

        return matches;
    }

    /// <param name="uniform">
    /// Whether every non-blank line's leading-whitespace offset must be the same, which makes the
    /// window a uniformly shifted copy of <paramref name="pattern"/>: required where indentation is
    /// syntax, so a window with a different nesting inside it can never match.
    /// </param>
    public static List<IndentMatch> FindIndentMatches(
        string[] lines,
        string[] pattern,
        bool uniform
    )
    {
        var matches = new List<IndentMatch>();
        if (pattern.Length > lines.Length)
        {
            return matches;
        }

        for (var start = 0; start <= lines.Length - pattern.Length; start++)
        {
            if (IndentOffset(lines, pattern, start, uniform) is { } offset)
            {
                matches.Add(new IndentMatch(start, offset));
            }
        }

        return matches;
    }

    public static string[] IndentReplacement(string[] newLines, int offset)
    {
        if (offset == 0)
        {
            return newLines;
        }

        var result = new string[newLines.Length];
        for (var index = 0; index < newLines.Length; index++)
        {
            var line = newLines[index];
            if (string.IsNullOrWhiteSpace(line))
            {
                result[index] = line;
            }
            else if (offset > 0)
            {
                result[index] = new string(' ', offset) + line;
            }
            else
            {
                result[index] = line[Math.Min(LeadingWhitespace(line), -offset)..];
            }
        }

        return result;
    }

    public static string Ambiguity(List<int> matches, string relativePath)
    {
        var lines = string.Join(
            ", ",
            matches.Select(match => (match + 1).ToString(CultureInfo.InvariantCulture))
        );

        return string.Create(
            CultureInfo.InvariantCulture,
            $"old_text matches {matches.Count} places in {relativePath} at lines {lines}; make it longer so it matches once"
        );
    }

    public static string NotFound(string[] fileLines, string[] oldLines, string relativePath)
    {
        var (score, start) = ClosestWindow(fileLines, oldLines);
        if (score < 1)
        {
            return string.Create(
                CultureInfo.InvariantCulture,
                $"could not find old_text in {relativePath}"
            );
        }

        var header = string.Create(
            CultureInfo.InvariantCulture,
            $"could not find old_text in {relativePath}; closest region (lines {start + 1}-{start + oldLines.Length}):"
        );

        return header + "\n" + Numbered(fileLines, start, oldLines.Length);
    }

    /// <summary>
    /// The refusal a stale read returns, with the current text around <paramref name="start"/>
    /// appended: the lines the edit would touch as the file reads now, numbered like <c>read</c>
    /// numbers them, so the model rebases <c>old_text</c> on them instead of spending a read step
    /// first. A null <paramref name="start"/> is a file with nothing resembling the target.
    /// </summary>
    public static string StaleRead(
        string refusal,
        string[] fileLines,
        string[] oldLines,
        int? start
    )
    {
        if (start is not int found)
        {
            return refusal + " Re-read it and base old_text on the current text.";
        }

        return string.Create(
            CultureInfo.InvariantCulture,
            $"{refusal}\ncurrent text around the target (lines {found + 1}-{found + oldLines.Length}):\n{Numbered(fileLines, found, oldLines.Length)}\nBase old_text on these lines and retry."
        );
    }

    /// <summary>
    /// The refusal a stale read returns when several places still match: the ambiguity stands, and
    /// because one candidate's excerpt would licence an edit of a block the model never chose, no
    /// excerpt is handed out — the model re-reads instead.
    /// </summary>
    public static string StaleAmbiguity(string refusal, string ambiguity) =>
        $"{refusal}\n{ambiguity}\nRe-read it and base old_text on the current text.";

    /// <summary>Where the tiers would look for <paramref name="oldLines"/>, for an excerpt.</summary>
    public static int? LocateTarget(string[] fileLines, string[] oldLines)
    {
        var exact = FindMatches(fileLines, oldLines, normalized: false);
        if (exact.Count > 0)
        {
            return exact[0];
        }

        var normalized = FindMatches(fileLines, oldLines, normalized: true);
        if (normalized.Count > 0)
        {
            return normalized[0];
        }

        var indent = FindIndentMatches(fileLines, oldLines, uniform: false);
        if (indent.Count > 0)
        {
            return indent[0].Start;
        }

        var (score, start) = ClosestWindow(fileLines, oldLines);
        return score > 0 ? start : null;
    }

    /// <summary>The lines numbered the way <c>read</c> numbers them, so a retry can be copied off them.</summary>
    private static string Numbered(string[] lines, int start, int count)
    {
        var width = Math.Max(6, lines.Length.ToString(CultureInfo.InvariantCulture).Length);
        var output = new StringBuilder();
        for (var offset = 0; offset < count; offset++)
        {
            if (output.Length > 0)
            {
                output.Append('\n');
            }

            output
                .Append((start + offset + 1).ToString(CultureInfo.InvariantCulture).PadLeft(width))
                .Append('|')
                .Append(StripCarriageReturn(lines[start + offset]));
        }

        return output.ToString();
    }

    private static int? IndentOffset(string[] lines, string[] pattern, int start, bool uniform)
    {
        int? offset = null;
        for (var index = 0; index < pattern.Length; index++)
        {
            var patternLine = pattern[index];
            var fileLine = lines[start + index];
            if (!string.Equals(patternLine.Trim(), fileLine.Trim(), StringComparison.Ordinal))
            {
                return null;
            }

            if (string.IsNullOrWhiteSpace(patternLine))
            {
                continue;
            }

            var lineOffset = LeadingWhitespace(fileLine) - LeadingWhitespace(patternLine);
            if (offset is null)
            {
                offset = lineOffset;
            }
            else if (uniform && lineOffset != offset)
            {
                // The window's lines are not all shifted by the same amount, so the block's own
                // nesting differs from old_text's: where indentation is syntax this is another block.
                return null;
            }
        }

        return offset;
    }

    private static int LeadingWhitespace(string line)
    {
        var count = 0;
        while (count < line.Length && char.IsWhiteSpace(line[count]))
        {
            count++;
        }

        return count;
    }

    private static string StripCarriageReturn(string line) =>
        line.EndsWith('\r') ? line[..^1] : line;

    private static (int Score, int Start) ClosestWindow(string[] fileLines, string[] oldLines)
    {
        var best = (Score: 0, Start: 0);
        if (oldLines.Length > fileLines.Length)
        {
            return best;
        }

        for (var start = 0; start <= fileLines.Length - oldLines.Length; start++)
        {
            var score = 0;
            for (var offset = 0; offset < oldLines.Length; offset++)
            {
                if (fileLines[start + offset].Trim() == oldLines[offset].Trim())
                {
                    score++;
                }
            }

            if (score > best.Score)
            {
                best = (score, start);
            }
        }

        return best;
    }

    private static bool LineEquals(string line, string patternLine, bool normalized) =>
        normalized ? line.TrimEnd() == patternLine.TrimEnd() : line == patternLine;
}

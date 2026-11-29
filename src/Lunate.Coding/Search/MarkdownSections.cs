namespace Lunate.Coding;

/// <summary>
/// Splits Markdown by ATX heading: a section starts at a heading of level 1 to 3 and runs to the
/// line before the next one, so a requirement keeps its deeper scenario headings and a section is
/// never split. A heading counts at any indent Markdown allows, up to three spaces; four spaces make
/// the line an indented code block. A fenced code block never starts a section (a <c>#</c> line
/// inside a fence is a comment), text before the first heading is its own section, and the sections
/// cover the document whole.
/// </summary>
internal static class MarkdownSections
{
    internal const int MaxHeadingLevel = 3;

    /// <summary>The spaces a heading may be indented by before it is an indented code block.</summary>
    private const int MaxHeadingIndent = 3;

    /// <summary>One section as 1-based inclusive line numbers and its exact text.</summary>
    internal static IEnumerable<(int StartLine, int EndLine, string Text)> Of(string[] lines)
    {
        List<int> starts = [0];
        Fence fence = default;
        for (var index = 0; index < lines.Length; index++)
        {
            string line = lines[index];
            if (TogglesFence(line, ref fence) || fence.IsOpen)
            {
                continue;
            }

            if (index > 0 && HeadingLevel(line) is >= 1 and <= MaxHeadingLevel)
            {
                starts.Add(index);
            }
        }

        for (var index = 0; index < starts.Count; index++)
        {
            int start = starts[index];
            int end = index + 1 < starts.Count ? starts[index + 1] : lines.Length;
            string text = string.Join('\n', lines[start..end]);
            if (string.IsNullOrWhiteSpace(text))
            {
                continue;
            }

            yield return (start + 1, end, text);
        }
    }

    /// <summary>
    /// Tracks a fenced code block the way CommonMark reads one: a fence opens with a run of at least
    /// three backticks or tildes (a backtick fence's info string holds no backtick), and closes only
    /// on a line of the same marker whose run is at least as long as the opening run and is followed
    /// by nothing but spaces. Every other line between them is content, so <c>```not-a-closer</c>
    /// closes nothing and the <c>#</c> lines after it stay comments. A fence's indentation is not
    /// judged, because a fence in a list item starts at that item's margin rather than at column
    /// zero. Returns whether the line itself is a fence line.
    /// </summary>
    private static bool TogglesFence(string line, ref Fence fence)
    {
        var indent = 0;
        while (indent < line.Length && line[indent] == ' ')
        {
            indent++;
        }

        if (indent == line.Length)
        {
            return false;
        }

        char marker = line[indent];
        if (marker is not ('`' or '~'))
        {
            return false;
        }

        var markers = 0;
        while (indent + markers < line.Length && line[indent + markers] == marker)
        {
            markers++;
        }

        if (markers < 3)
        {
            return false;
        }

        string rest = line[(indent + markers)..];
        if (!fence.IsOpen)
        {
            if (marker == '`' && rest.Contains('`', StringComparison.Ordinal))
            {
                return false;
            }

            fence = new Fence(marker, markers);
            return true;
        }

        if (fence.Marker != marker || markers < fence.Length || rest.Trim().Length != 0)
        {
            return false;
        }

        fence = default;
        return true;
    }

    /// <summary>An open fenced code block: its marker and the length of its opening run.</summary>
    private readonly struct Fence(char marker, int length)
    {
        internal char Marker { get; } = marker;
        internal int Length { get; } = length;
        internal bool IsOpen => Marker != '\0';
    }

    /// <summary>
    /// The ATX heading level of a line, or 0 when the line is not a heading. A heading may be
    /// indented by up to three spaces, as Markdown allows; four or more spaces make the line an
    /// indented code block, whose <c>#</c> is a comment rather than a heading.
    /// </summary>
    private static int HeadingLevel(string line)
    {
        var indent = 0;
        while (indent < line.Length && line[indent] == ' ')
        {
            indent++;
        }

        if (indent > MaxHeadingIndent)
        {
            return 0;
        }

        var hashes = 0;
        while (indent + hashes < line.Length && line[indent + hashes] == '#')
        {
            hashes++;
        }

        if (hashes is < 1 or > 6)
        {
            return 0;
        }

        int after = indent + hashes;
        return after == line.Length || char.IsWhiteSpace(line[after]) ? hashes : 0;
    }
}

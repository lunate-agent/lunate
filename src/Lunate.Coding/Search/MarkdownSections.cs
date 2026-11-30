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

    /// <summary>
    /// The spaces a line may be indented by, beyond the list item it sits in, before Markdown reads
    /// it as an indented code block — the same three a heading may have.
    /// </summary>
    private const int MaxContentIndent = 3;

    /// <summary>One section as 1-based inclusive line numbers and its exact text.</summary>
    internal static IEnumerable<(int StartLine, int EndLine, string Text)> Of(string[] lines)
    {
        List<int> starts = [0];
        Containers containers = new();
        Fence fence = default;
        for (var index = 0; index < lines.Length; index++)
        {
            string line = lines[index];
            if (fence.IsOpen)
            {
                ClosesFence(line, ref fence);
                continue;
            }

            // A blank line neither opens a fence nor ends a list, so it carries no context.
            if (string.IsNullOrWhiteSpace(line))
            {
                continue;
            }

            int indent = LeadingSpaces(line);
            int margin = containers.Enter(line, indent);
            if (OpensFence(line, indent, margin, ref fence))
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
    /// Opens a fence the way CommonMark reads one: a run of at least three backticks or tildes (a
    /// backtick fence's info string holds no backtick) indented by at most three spaces beyond the
    /// list item it sits in. A line indented four or more spaces beyond that margin is an indented
    /// code block, so <c>    ``` </c> at column zero is code and opens nothing: a false opener would
    /// leave the fence open and swallow every later heading into one chunk. A fence in a list item
    /// starts at that item's content column, not at column zero, which is why the margin matters.
    /// </summary>
    private static bool OpensFence(string line, int indent, int margin, ref Fence fence)
    {
        int relative = indent - margin;
        if (relative is < 0 or > MaxContentIndent)
        {
            return false;
        }

        if (!MarkerRun(line, indent, out char marker, out int markers))
        {
            return false;
        }

        if (marker == '`' && line[(indent + markers)..].Contains('`', StringComparison.Ordinal))
        {
            return false;
        }

        fence = new Fence(marker, markers, margin);
        return true;
    }

    /// <summary>
    /// Closes an open fence on a line of the same marker whose run is at least as long as the opening
    /// run and is followed by nothing but spaces. A closing line may be outdented from the item that
    /// opened it or sit within three spaces of that item's margin; a line indented four or more
    /// spaces beyond it is the fence's content (an indented code sample inside the fence), so
    /// <c>```not-a-closer</c> closes nothing and the <c>#</c> lines after it stay comments.
    /// </summary>
    private static bool ClosesFence(string line, ref Fence fence)
    {
        int indent = LeadingSpaces(line);
        if (indent > fence.Margin + MaxContentIndent)
        {
            return false;
        }

        if (!MarkerRun(line, indent, out char marker, out int markers))
        {
            return false;
        }

        if (
            fence.Marker != marker
            || markers < fence.Length
            || line[(indent + markers)..].Trim().Length != 0
        )
        {
            return false;
        }

        fence = default;
        return true;
    }

    /// <summary>The marker character of a fence run and its length, or false when the line has none.</summary>
    private static bool MarkerRun(string line, int indent, out char marker, out int markers)
    {
        markers = 0;
        if (indent == line.Length)
        {
            marker = '\0';
            return false;
        }

        marker = line[indent];
        if (marker is not ('`' or '~'))
        {
            return false;
        }

        while (indent + markers < line.Length && line[indent + markers] == marker)
        {
            markers++;
        }

        return markers >= 3;
    }

    private static int LeadingSpaces(string line)
    {
        var indent = 0;
        while (indent < line.Length && line[indent] == ' ')
        {
            indent++;
        }

        return indent;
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

        if (indent > MaxContentIndent)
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

    /// <summary>
    /// The list items a line sits in, as the content column each item's text starts at, so a fence
    /// or an indented code block is judged against the item's margin rather than against column
    /// zero: a fence under <c>1. Step:</c> legitimately starts at column three.
    /// </summary>
    private sealed class Containers
    {
        private readonly List<int> _margins = [];

        /// <summary>
        /// Opens the item the line starts, closes the items the line is outdented from, and returns
        /// the content column of the innermost item still open — zero outside any list.
        /// </summary>
        internal int Enter(string line, int indent)
        {
            while (_margins.Count > 0 && _margins[^1] > indent)
            {
                _margins.RemoveAt(_margins.Count - 1);
            }

            if (ContentColumn(line, indent) is int margin)
            {
                _margins.Add(margin);
            }

            return _margins.Count > 0 ? _margins[^1] : 0;
        }

        /// <summary>
        /// The content column of the list item this line starts, or null when it starts none. A
        /// bullet is <c>-</c>, <c>*</c> or <c>+</c>; an ordered marker is up to nine digits and
        /// <c>.</c> or <c>)</c>. Both need a space after them, and the item's text starts after one
        /// to four of them, one column past the marker when the gap is wider or the item is empty.
        /// </summary>
        private static int? ContentColumn(string line, int indent)
        {
            if (indent == line.Length)
            {
                return null;
            }

            int after;
            if (line[indent] is '-' or '*' or '+')
            {
                after = indent + 1;
            }
            else
            {
                var digits = 0;
                while (indent + digits < line.Length && char.IsAsciiDigit(line[indent + digits]))
                {
                    digits++;
                }

                if (
                    digits is 0 or > 9
                    || indent + digits == line.Length
                    || line[indent + digits] is not ('.' or ')')
                )
                {
                    return null;
                }

                after = indent + digits + 1;
            }

            if (after == line.Length)
            {
                return after + 1;
            }

            if (line[after] != ' ')
            {
                return null;
            }

            var spaces = 0;
            while (after + spaces < line.Length && line[after + spaces] == ' ')
            {
                spaces++;
            }

            return spaces > 4 ? after + 1 : after + spaces;
        }
    }

    /// <summary>
    /// An open fenced code block: its marker, the length of its opening run and the content column
    /// of the list item it opened in.
    /// </summary>
    private readonly struct Fence(char marker, int length, int margin)
    {
        internal char Marker { get; } = marker;
        internal int Length { get; } = length;
        internal int Margin { get; } = margin;
        internal bool IsOpen => Marker != '\0';
    }
}

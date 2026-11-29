namespace Lunate.Coding;

/// <summary>
/// Splits Markdown by ATX heading: a section starts at a heading of level 1 to 3 and runs to the
/// line before the next one, so a requirement keeps its deeper scenario headings and a section is
/// never split. A fenced code block never starts a section (a <c>#</c> line inside a fence is a
/// comment), text before the first heading is its own section, and the sections cover the document
/// whole.
/// </summary>
internal static class MarkdownSections
{
    internal const int MaxHeadingLevel = 3;

    /// <summary>One section as 1-based inclusive line numbers and its exact text.</summary>
    internal static IEnumerable<(int StartLine, int EndLine, string Text)> Of(string[] lines)
    {
        List<int> starts = [0];
        var fence = '\0';
        for (var index = 0; index < lines.Length; index++)
        {
            string line = lines[index];
            if (TogglesFence(line, ref fence) || fence != '\0')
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
    /// Tracks a fenced code block: a line opening a ``` or ~~~ fence starts one, a line of the same
    /// marker closes it, and every line between them is content. Returns whether the line itself is
    /// a fence line.
    /// </summary>
    private static bool TogglesFence(string line, ref char fence)
    {
        string trimmed = line.TrimStart();
        if (trimmed.Length < 3 || trimmed[0] is not ('`' or '~'))
        {
            return false;
        }

        char marker = trimmed[0];
        var markers = 0;
        while (markers < trimmed.Length && trimmed[markers] == marker)
        {
            markers++;
        }

        if (markers < 3)
        {
            return false;
        }

        if (fence == '\0')
        {
            fence = marker;
            return true;
        }

        if (fence != marker)
        {
            return false;
        }

        fence = '\0';
        return true;
    }

    /// <summary>The ATX heading level of a line, or 0 when the line is not a heading.</summary>
    private static int HeadingLevel(string line)
    {
        var hashes = 0;
        while (hashes < line.Length && line[hashes] == '#')
        {
            hashes++;
        }

        if (hashes is < 1 or > 6)
        {
            return 0;
        }

        return hashes == line.Length || char.IsWhiteSpace(line[hashes]) ? hashes : 0;
    }
}

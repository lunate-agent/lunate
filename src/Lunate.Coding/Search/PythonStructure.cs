namespace Lunate.Coding;

/// <summary>Python indentation-delimited structural regions: module and class symbols become a tree
/// by `def`/`class` declarations, with gaps kept as region chunks.</summary>
internal static class PythonStructure
{
    internal static List<CodeRegion> Regions(string[] lines)
    {
        List<PythonSymbol> symbols = [];
        Stack<int> ancestors = new();
        for (var index = 0; index < lines.Length; index++)
        {
            string line = lines[index];
            string trimmed = line.TrimStart(' ', '\t');
            if (trimmed.Length == 0 || trimmed.StartsWith('#') || !IsPythonDefinition(trimmed))
            {
                continue;
            }

            int indent = IndentWidth(line);
            int start = index;
            for (var above = index - 1; above >= 0; above--)
            {
                string previous = lines[above].Trim();
                if (
                    previous.Length == 0
                    || !previous.StartsWith('@')
                    || IndentWidth(lines[above]) != indent
                )
                {
                    break;
                }

                start = above;
            }

            int end = index;
            for (var below = index + 1; below < lines.Length; below++)
            {
                string candidate = lines[below];
                string candidateTrimmed = candidate.Trim();
                if (candidateTrimmed.Length == 0 || candidateTrimmed.StartsWith('#'))
                {
                    continue;
                }

                if (IndentWidth(candidate) <= indent)
                {
                    break;
                }

                end = below;
            }

            int startLine = start + 1;
            int endLine = end + 1;
            while (
                ancestors.Count > 0
                && (
                    symbols[ancestors.Peek()].Indent >= indent
                    || startLine > symbols[ancestors.Peek()].EndLine
                )
            )
            {
                ancestors.Pop();
            }

            int? parent = ancestors.Count > 0 ? ancestors.Peek() : null;
            symbols.Add(new PythonSymbol(startLine, endLine, indent, parent));
            ancestors.Push(symbols.Count - 1);
        }

        if (symbols.Count == 0)
        {
            CodeRegion? whole = CodeStructure.Trim(1, lines.Length, lines, parts: null);
            return whole is null ? [] : [whole];
        }

        List<int>[] children = [.. symbols.Select(_ => new List<int>())];
        List<int> roots = [];
        for (var index = 0; index < symbols.Count; index++)
        {
            if (symbols[index].Parent is { } parent)
            {
                children[parent].Add(index);
            }
            else
            {
                roots.Add(index);
            }
        }

        return PartitionPython(1, lines.Length, roots, symbols, children, lines);
    }

    private static List<CodeRegion> PartitionPython(
        int start,
        int end,
        List<int> childIndices,
        List<PythonSymbol> symbols,
        List<int>[] children,
        string[] lines
    )
    {
        List<int> ordered = [.. childIndices.OrderBy(index => symbols[index].StartLine)];
        List<CodeRegion> regions = [];
        int cursor = start;
        foreach (int childIndex in ordered)
        {
            PythonSymbol child = symbols[childIndex];
            if (child.StartLine > cursor)
            {
                CodeStructure.AddTrimmed(regions, cursor, child.StartLine - 1, lines, parts: null);
            }

            List<CodeRegion> parts = PartitionPython(
                child.StartLine,
                child.EndLine,
                children[childIndex],
                symbols,
                children,
                lines
            );
            IReadOnlyList<CodeRegion>? childParts =
                parts.Count == 1
                && parts[0].Parts is null
                && parts[0].StartLine == child.StartLine
                && parts[0].EndLine == child.EndLine
                    ? null
                    : parts;
            CodeStructure.AddTrimmed(regions, child.StartLine, child.EndLine, lines, childParts);
            cursor = Math.Max(cursor, child.EndLine + 1);
        }

        if (cursor <= end)
        {
            CodeStructure.AddTrimmed(regions, cursor, end, lines, parts: null);
        }

        return regions;
    }

    private static bool IsPythonDefinition(string trimmed)
    {
        if (trimmed.StartsWith("async ", StringComparison.Ordinal))
        {
            trimmed = trimmed["async ".Length..].TrimStart();
        }

        return StartsWithWord(trimmed, "def") || StartsWithWord(trimmed, "class");
    }

    private static bool StartsWithWord(string text, string word) =>
        text.StartsWith(word, StringComparison.Ordinal)
        && (
            text.Length == word.Length
            || !(char.IsLetterOrDigit(text[word.Length]) || text[word.Length] == '_')
        );

    private static int IndentWidth(string line)
    {
        var width = 0;
        foreach (char character in line)
        {
            if (character == ' ')
            {
                width++;
            }
            else if (character == '\t')
            {
                width += 4 - (width % 4);
            }
            else
            {
                break;
            }
        }

        return width;
    }

    private sealed record PythonSymbol(int StartLine, int EndLine, int Indent, int? Parent);
}

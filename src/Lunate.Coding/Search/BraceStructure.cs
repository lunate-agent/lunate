namespace Lunate.Coding;

/// <summary>Brace-delimited structural regions: a tree of declaration blocks, with nested declaration
/// children so an oversized type splits at its members before falling back to line boundaries.</summary>
internal static class BraceStructure
{
    private static readonly HashSet<string> DeclarationWords = new(StringComparer.Ordinal)
    {
        "class",
        "struct",
        "interface",
        "enum",
        "record",
        "namespace",
        "module",
        "trait",
        "impl",
        "object",
        "extension",
        "protocol",
        "union",
        "func",
        "function",
        "fn",
        "fun",
        "constructor",
    };

    private static readonly HashSet<string> ControlWords = new(StringComparer.Ordinal)
    {
        "if",
        "else",
        "for",
        "foreach",
        "while",
        "switch",
        "try",
        "catch",
        "finally",
        "using",
        "lock",
        "fixed",
        "unsafe",
        "checked",
        "unchecked",
        "do",
        "with",
        "synchronized",
        "when",
        "return",
        "yield",
        "throw",
        "new",
        "case",
        "default",
        "elif",
        "except",
    };

    internal static List<CodeRegion> Regions(string[] lines)
    {
        List<BraceBlock> blocks = BraceScanner.Scan(lines);
        return Partition(1, lines.Length, parentOpenLine: 0, parentDepth: -1, lines, blocks, false);
    }

    private static List<CodeRegion> Partition(
        int start,
        int end,
        int parentOpenLine,
        int parentDepth,
        string[] lines,
        List<BraceBlock> blocks,
        bool requireDeclaration
    )
    {
        List<BraceBlock> children =
        [
            .. blocks
                .Where(block =>
                    block.Depth == parentDepth + 1
                    && block.OpenLine > parentOpenLine
                    && block.CloseLine <= end
                    && block.UnitStart >= start
                    && (!requireDeclaration || LooksLikeDeclaration(block.Header))
                )
                .OrderBy(block => block.UnitStart)
                .ThenBy(block => block.OpenLine),
        ];
        if (children.Count == 0)
        {
            CodeRegion? whole = CodeStructure.Trim(start, end, lines, parts: null);
            return whole is null ? [] : [whole];
        }

        List<CodeRegion> regions = [];
        int cursor = start;
        foreach (BraceBlock child in children)
        {
            if (child.CloseLine < cursor)
            {
                continue;
            }

            int childStart = Math.Clamp(child.UnitStart, cursor, child.OpenLine);
            if (childStart > cursor)
            {
                CodeStructure.AddTrimmed(regions, cursor, childStart - 1, lines, parts: null);
            }

            List<CodeRegion> parts = Partition(
                childStart,
                child.CloseLine,
                child.OpenLine,
                child.Depth,
                lines,
                blocks,
                requireDeclaration: true
            );
            IReadOnlyList<CodeRegion>? childParts =
                parts.Count == 1
                && parts[0].Parts is null
                && parts[0].StartLine == childStart
                && parts[0].EndLine == child.CloseLine
                    ? null
                    : parts;
            CodeStructure.AddTrimmed(regions, childStart, child.CloseLine, lines, childParts);
            cursor = Math.Max(cursor, child.CloseLine + 1);
        }

        if (cursor <= end)
        {
            CodeStructure.AddTrimmed(regions, cursor, end, lines, parts: null);
        }

        return regions;
    }

    private static bool LooksLikeDeclaration(string header)
    {
        foreach (string word in DeclarationWords)
        {
            if (ContainsWord(header, word))
            {
                return true;
            }
        }

        if (header.TrimStart().StartsWith('}'))
        {
            return false;
        }

        string? first = FirstIdentifier(header);
        if (first is not null && ControlWords.Contains(first))
        {
            return false;
        }

        return header.Contains('(', StringComparison.Ordinal)
                && header.Contains(')', StringComparison.Ordinal)
            || header.Contains("=>", StringComparison.Ordinal);
    }

    private static bool ContainsWord(string text, string word)
    {
        var start = 0;
        while (start < text.Length)
        {
            int found = text.IndexOf(word, start, StringComparison.Ordinal);
            if (found < 0)
            {
                return false;
            }

            bool before =
                found == 0 || !(char.IsLetterOrDigit(text[found - 1]) || text[found - 1] == '_');
            int after = found + word.Length;
            bool afterOk =
                after >= text.Length || !(char.IsLetterOrDigit(text[after]) || text[after] == '_');
            if (before && afterOk)
            {
                return true;
            }

            start = found + word.Length;
        }

        return false;
    }

    private static string? FirstIdentifier(string header)
    {
        foreach (string line in header.Split('\n'))
        {
            string trimmed = line.Trim();
            if (trimmed.Length == 0 || BraceScanner.IsCommentOrAttribute(trimmed))
            {
                continue;
            }

            var index = 0;
            while (
                index < trimmed.Length && !(char.IsLetter(trimmed[index]) || trimmed[index] == '_')
            )
            {
                index++;
            }

            int start = index;
            while (
                index < trimmed.Length
                && (char.IsLetterOrDigit(trimmed[index]) || trimmed[index] == '_')
            )
            {
                index++;
            }

            return index > start ? trimmed[start..index] : null;
        }

        return null;
    }
}

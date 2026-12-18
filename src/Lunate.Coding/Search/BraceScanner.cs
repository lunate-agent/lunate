namespace Lunate.Coding;

/// <summary>One matched brace block with the line its unit header starts on.</summary>
internal sealed record BraceBlock(
    int OpenLine,
    int CloseLine,
    int Depth,
    int UnitStart,
    string Header
);

/// <summary>The brace scanner shared by the structural chunker: emits matched brace blocks with
/// their unit header start, ignoring braces inside comments and strings.</summary>
internal static class BraceScanner
{
    internal static List<BraceBlock> Scan(string[] lines)
    {
        List<BraceBlock> blocks = [];
        Stack<(int OpenLine, int Depth)> stack = new();
        var depth = 0;
        var inBlockComment = false;
        var state = LexState.Normal;
        char quote = '\0';
        var verbatim = false;
        var rawQuotes = 0;
        var escaped = false;

        for (var lineIndex = 0; lineIndex < lines.Length; lineIndex++)
        {
            string line = lines[lineIndex];
            int lineNumber = lineIndex + 1;
            for (var index = 0; index < line.Length; index++)
            {
                char current = line[index];
                char next = index + 1 < line.Length ? line[index + 1] : '\0';
                if (inBlockComment)
                {
                    if (current == '*' && next == '/')
                    {
                        inBlockComment = false;
                        index++;
                    }

                    continue;
                }

                if (state == LexState.String)
                {
                    if (verbatim)
                    {
                        if (current == '"' && next == '"')
                        {
                            index++;
                        }
                        else if (current == '"')
                        {
                            state = LexState.Normal;
                            verbatim = false;
                        }

                        continue;
                    }

                    if (rawQuotes > 0)
                    {
                        if (current == '"')
                        {
                            var run = 0;
                            while (index + run < line.Length && line[index + run] == '"')
                            {
                                run++;
                            }

                            if (run >= rawQuotes)
                            {
                                state = LexState.Normal;
                                rawQuotes = 0;
                                index += run - 1;
                            }
                            else
                            {
                                index += run - 1;
                            }
                        }

                        continue;
                    }

                    if (escaped)
                    {
                        escaped = false;
                        continue;
                    }

                    if (current == '\\')
                    {
                        escaped = true;
                        continue;
                    }

                    if (current == quote)
                    {
                        state = LexState.Normal;
                        quote = '\0';
                    }

                    continue;
                }

                if (current == '/' && next == '/')
                {
                    break;
                }

                if (current == '/' && next == '*')
                {
                    inBlockComment = true;
                    index++;
                    continue;
                }

                if (current == '@')
                {
                    int quoteIndex =
                        next == '"' ? index + 1
                        : next == '$' && index + 2 < line.Length && line[index + 2] == '"'
                            ? index + 2
                        : -1;
                    if (quoteIndex >= 0)
                    {
                        state = LexState.String;
                        verbatim = true;
                        index = quoteIndex;
                        continue;
                    }
                }

                if (current is '"' or '\'' or '`')
                {
                    if (current == '"')
                    {
                        var run = 0;
                        while (index + run < line.Length && line[index + run] == '"')
                        {
                            run++;
                        }

                        if (run >= 3)
                        {
                            state = LexState.String;
                            rawQuotes = run;
                            index += run - 1;
                            continue;
                        }
                    }

                    state = LexState.String;
                    quote = current;
                    verbatim = false;
                    rawQuotes = 0;
                    escaped = false;
                    continue;
                }

                if (current == '{')
                {
                    stack.Push((lineNumber, depth));
                    depth++;
                }
                else if (current == '}' && depth > 0)
                {
                    depth--;
                    (int openLine, int openDepth) = stack.Pop();
                    if (openLine < lineNumber)
                    {
                        blocks.Add(MakeBlock(openLine, lineNumber, openDepth, lines));
                    }
                }
            }

            if (state == LexState.String && rawQuotes == 0 && !verbatim && quote != '`')
            {
                state = LexState.Normal;
                quote = '\0';
                escaped = false;
            }
        }

        return blocks;
    }

    private static BraceBlock MakeBlock(int openLine, int closeLine, int depth, string[] lines)
    {
        int unitStart = FindUnitStart(lines, openLine);
        List<string> header = [];
        for (var line = unitStart; line < openLine; line++)
        {
            header.Add(lines[line - 1]);
        }

        string openText = lines[openLine - 1];
        int brace = openText.IndexOf('{');
        header.Add(brace >= 0 ? openText[..brace] : openText);
        return new BraceBlock(openLine, closeLine, depth, unitStart, string.Join('\n', header));
    }

    private static int FindUnitStart(string[] lines, int openLine)
    {
        int index = openLine - 1;
        while (index > 0)
        {
            string trimmed = lines[index - 1].Trim();
            if (trimmed.Length == 0)
            {
                break;
            }

            if (IsCommentOrAttribute(trimmed))
            {
                index--;
                continue;
            }

            char last = trimmed[^1];
            if (last is ';' or '{' or '}' || trimmed.StartsWith('#'))
            {
                break;
            }

            index--;
        }

        return index + 1;
    }

    internal static bool IsCommentOrAttribute(string trimmed) =>
        trimmed.StartsWith("//", StringComparison.Ordinal)
        || trimmed.StartsWith("/*", StringComparison.Ordinal)
        || trimmed.StartsWith("*", StringComparison.Ordinal)
        || trimmed.StartsWith("*/", StringComparison.Ordinal)
        || trimmed.StartsWith('@')
        || trimmed.StartsWith('[');

    private enum LexState
    {
        Normal,
        String,
    }
}

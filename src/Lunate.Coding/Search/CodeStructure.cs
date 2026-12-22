namespace Lunate.Coding;

/// <summary>One structural region, with its nested parts when it is a symbol that can be split.</summary>
internal sealed record CodeRegion(int StartLine, int EndLine, IReadOnlyList<CodeRegion>? Parts);

/// <summary>
/// A lightweight, dependency-free structural view of a source file: brace-delimited declarations
/// become a symbol tree for C-like languages, and Python's indentation-delimited definitions become
/// a symbol tree for Python. Plain text and unknown files return no regions and keep line windows.
/// The scanner ignores braces in comments and strings so a brace in a literal never creates a false
/// symbol; unusual syntax degrades to a line-boundary split within the token limit.
/// </summary>
internal static class CodeStructure
{
    private static readonly HashSet<string> BraceExtensions = new(StringComparer.OrdinalIgnoreCase)
    {
        ".cs",
        ".csx",
        ".java",
        ".kt",
        ".kts",
        ".scala",
        ".swift",
        ".m",
        ".mm",
        ".c",
        ".h",
        ".cc",
        ".cpp",
        ".cxx",
        ".hpp",
        ".hh",
        ".hxx",
        ".js",
        ".jsx",
        ".mjs",
        ".cjs",
        ".ts",
        ".tsx",
        ".go",
        ".rs",
        ".dart",
        ".php",
        ".groovy",
        ".gradle",
        ".sh",
        ".bash",
    };

    private static readonly HashSet<string> PythonExtensions = new(StringComparer.OrdinalIgnoreCase)
    {
        ".py",
        ".pyi",
    };

    internal static bool IsStructured(string path)
    {
        string extension = Path.GetExtension(path);
        return BraceExtensions.Contains(extension) || PythonExtensions.Contains(extension);
    }

    internal static List<CodeRegion> Regions(string path, string[] lines)
    {
        if (lines.Length == 0)
        {
            return [];
        }

        string extension = Path.GetExtension(path);
        return PythonExtensions.Contains(extension)
            ? PythonStructure.Regions(lines)
            : BraceStructure.Regions(lines);
    }

    internal static void AddTrimmed(
        List<CodeRegion> regions,
        int start,
        int end,
        string[] lines,
        IReadOnlyList<CodeRegion>? parts
    )
    {
        if (Trim(start, end, lines, parts) is { } region)
        {
            regions.Add(region);
        }
    }

    internal static CodeRegion? Trim(
        int start,
        int end,
        string[] lines,
        IReadOnlyList<CodeRegion>? parts
    )
    {
        while (start <= end && string.IsNullOrWhiteSpace(lines[start - 1]))
        {
            start++;
        }

        while (end >= start && string.IsNullOrWhiteSpace(lines[end - 1]))
        {
            end--;
        }

        return start > end ? null : new CodeRegion(start, end, parts);
    }
}

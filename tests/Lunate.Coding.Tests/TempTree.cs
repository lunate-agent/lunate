namespace Lunate.Coding.Tests;

/// <summary>
/// The temp tree as a secret-containment test reads it: every file's text. A writer claim
/// (<c>*.lock</c>) is skipped, because it is an open handle rather than content — the session store
/// holds it exclusively for the life of the process, so reading one is refused, and nothing is ever
/// written into it for a secret to hide in.
/// </summary>
internal static class TempTree
{
    /// <summary>Every file under <paramref name="root"/> with its text, in a stable order.</summary>
    internal static IEnumerable<(string Path, string Text)> Files(string root) =>
        Directory
            .EnumerateFiles(root, "*", SearchOption.AllDirectories)
            .Where(path => !IsWriterClaim(path))
            .Select(path => (path, File.ReadAllText(path)));

    /// <summary>Whether the file is a writer claim taken by a store rather than a file with content.</summary>
    internal static bool IsWriterClaim(string path) =>
        path.EndsWith(".lock", StringComparison.Ordinal);
}

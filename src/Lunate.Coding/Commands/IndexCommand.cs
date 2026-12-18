using System.Globalization;
using Lunate.Ai;

namespace Lunate.Coding;

/// <summary>
/// <c>lunate index status</c> and <c>lunate index clear</c>: the SQLite semantic index cache the
/// <c>semantic_search</c> tool keeps under the state root, reported and deleted for the workspace
/// the command runs in. Neither command resolves a profile or sends an embeddings request, so both
/// work without a credential and neither builds an index: they only read or delete the databases a
/// warm session already wrote.
/// <para>
/// The cache database is named by the workspace root's hash and the model's hash, so the workspace
/// prefix finds the cache of every model it was ever built with, including one the user switched
/// away from. Another workspace's cache never matches that prefix and is never deleted.
/// </para>
/// Exit codes: 0 nothing failed, 1 the store could not be read or deleted, 2 usage.
/// </summary>
internal static class IndexCommand
{
    internal const int ExitOk = 0;
    internal const int ExitFailure = 1;
    internal const int ExitUsage = 2;

    internal const string Usage = "Usage: lunate index <status|clear>";

    internal static int Run(
        string[] args,
        string? workingDirectory,
        TextWriter output,
        TextWriter errors
    )
    {
        if (args.Length != 1 || args[0] is not ("status" or "clear"))
        {
            errors.WriteLine(Usage);
            return ExitUsage;
        }

        string command = args[0];

        try
        {
            var workspace = new Workspace(workingDirectory ?? Environment.CurrentDirectory);
            // Both commands address the store this workspace's sessions use; a store inside the
            // workspace answers to the repository, so it is refused before anything is read or
            // deleted, the way `lunate cache prune` refuses it.
            LunateHome.StoreOutsideWorkspace(workspace.WorktreeRoot, workspace.RepoRoot);
            return command == "status" ? Status(workspace, output) : Clear(workspace, output);
        }
        catch (Exception exception) when (exception is not OperationCanceledException)
        {
            errors.WriteLine($"lunate: {exception.Message}");
            return ExitFailure;
        }
    }

    private static int Status(Workspace workspace, TextWriter output)
    {
        IReadOnlyList<string> files = SemanticIndex.CacheFilesFor(workspace.WorktreeRoot);
        if (files.Count == 0)
        {
            output.WriteLine(
                $"index: no cached index for {workspace.WorktreeRoot}; a search or a session start builds one"
            );
            return ExitOk;
        }

        output.WriteLine($"index: {workspace.WorktreeRoot}");
        foreach (string file in files)
        {
            SemanticIndexCacheInfo cache = SemanticIndex.DescribeCache(file);
            output.WriteLine(
                cache.Model is { Length: > 0 } model
                    ? string.Create(
                        CultureInfo.InvariantCulture,
                        $"  {model}  {cache.Chunks} chunks  {FormatBytes(cache.Bytes)}  "
                            + $"input limit {cache.InputTokenLimit}  {cache.FilePath}"
                    )
                    : string.Create(
                        CultureInfo.InvariantCulture,
                        $"  unreadable  {FormatBytes(cache.Bytes)}  {cache.FilePath}"
                    )
            );
        }

        return ExitOk;
    }

    private static int Clear(Workspace workspace, TextWriter output)
    {
        IReadOnlyList<string> files = SemanticIndex.CacheFilesFor(workspace.WorktreeRoot);
        foreach (string file in files)
        {
            File.Delete(file);
        }

        output.WriteLine(
            files.Count == 0
                ? $"index: nothing to clear for {workspace.WorktreeRoot}"
                : string.Create(
                    CultureInfo.InvariantCulture,
                    $"index: cleared {files.Count} {(files.Count == 1 ? "cache" : "caches")} for {workspace.WorktreeRoot}"
                )
        );
        return ExitOk;
    }

    /// <summary>
    /// A byte count as the status line shows it: bytes below one KiB, then one decimal of KiB or
    /// MiB, always invariant so the line is identical under any machine culture.
    /// </summary>
    internal static string FormatBytes(long bytes)
    {
        if (bytes < 1024)
        {
            return string.Create(CultureInfo.InvariantCulture, $"{bytes} B");
        }

        double kibibytes = bytes / 1024d;
        return kibibytes < 1024
            ? string.Create(CultureInfo.InvariantCulture, $"{kibibytes:0.#} KiB")
            : string.Create(CultureInfo.InvariantCulture, $"{kibibytes / 1024d:0.#} MiB");
    }
}

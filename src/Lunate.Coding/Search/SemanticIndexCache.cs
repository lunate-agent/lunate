using System.Security.Cryptography;
using System.Text;
using System.Text.Json;
using Lunate.Ai;

namespace Lunate.Coding;

/// <summary>One cache file as <c>lunate index status</c> reports it; a null model means unreadable.</summary>
internal sealed record SemanticIndexCacheInfo(
    string FilePath,
    long Bytes,
    string? Model,
    int InputTokenLimit,
    int Chunks
);

/// <summary>
/// The semantic index's cache format and its location under the Lunate state root's
/// <c>cache/semantic-index</c> directory: one file per workspace root and embeddings model, named by
/// the SHA-256 prefixes of both, holding the model, the input token limit it was built with and the
/// chunks' path, text digest and vector. Every read of a missing, unreadable or malformed file is
/// "no cache"; the index rebuilds, because the cache is an optimisation and never state.
/// </summary>
internal static class SemanticIndexCache
{
    /// <summary>The cache format version; a different version is treated as no cache.</summary>
    internal const int Version = 2;

    private static readonly UTF8Encoding Utf8 = new(encoderShouldEmitUTF8Identifier: false);

    /// <summary>The directory every workspace's semantic index cache lives in.</summary>
    internal static string Root =>
        Path.Combine(Path.Combine(LunateHome.Store, "cache", "semantic-index"));

    /// <summary>
    /// The workspace a cache is keyed by: the root a session resolves, with symlinks resolved
    /// (ADR-0016's canonical path), so the spelling a caller passes cannot name a second cache. On
    /// macOS a temp root is reached through <c>/var</c>, a link into <c>/private/var</c>, and hashing
    /// the two spellings separately reddened <c>verify (macos-latest, 1/2)</c> in run 48004469306
    /// (#1117, #1119).
    /// </summary>
    private static string CanonicalRoot(string workspaceRoot) =>
        Workspace.Canonicalize(workspaceRoot);

    /// <summary>The cache file for a workspace and resolved embeddings model.</summary>
    internal static string FileFor(string workspaceRoot, string modelId) =>
        Path.Combine(
            Root,
            string.Concat(Hash8(CanonicalRoot(workspaceRoot)), "-", Hash8(modelId), ".json")
        );

    /// <summary>
    /// Every cache file of one workspace, in deterministic order. The model is hashed into the name,
    /// so the workspace's prefix finds the cache of every model it was built with. An absent cache
    /// directory is an empty list; one the process cannot read throws instead, because
    /// <see cref="Directory.Exists(string)"/> answers false for both and the command must not report
    /// "no cache" for a directory it was denied.
    /// </summary>
    internal static IReadOnlyList<string> FilesFor(string workspaceRoot)
    {
        string prefix = Hash8(CanonicalRoot(workspaceRoot)) + "-";
        try
        {
            return
            [
                .. Directory
                    .EnumerateFiles(Root, "*.json")
                    .Where(file =>
                        Path.GetFileName(file).StartsWith(prefix, StringComparison.Ordinal)
                    )
                    .Order(StringComparer.Ordinal),
            ];
        }
        catch (DirectoryNotFoundException)
        {
            // The directory is not there at all — a workspace with no cache, not a failure.
            return [];
        }
    }

    /// <summary>
    /// The cached vectors of a workspace, keyed by path and text digest, or an empty map when the
    /// file is missing, unreadable, malformed, a different version, a different model or a different
    /// input token limit. A chunk with no vector is not a cache entry: it was skipped, not embedded.
    /// </summary>
    internal static Dictionary<(string Path, string Digest), float[]> Load(
        string cacheFile,
        string modelId,
        int inputTokenLimit
    )
    {
        var entries = new Dictionary<(string Path, string Digest), float[]>();
        CacheDocument? document = Read(cacheFile);
        if (
            document is not { Version: Version }
            || !string.Equals(document.Model, modelId, StringComparison.Ordinal)
            || document.InputTokenLimit != inputTokenLimit
            || document.Chunks is null
        )
        {
            return entries;
        }

        foreach (CacheChunk chunk in document.Chunks)
        {
            if (
                chunk.Path is { Length: > 0 }
                && chunk.Digest is { Length: > 0 }
                && chunk.Vector is { Length: > 0 }
            )
            {
                entries[(chunk.Path, chunk.Digest)] = chunk.Vector;
            }
        }

        return entries;
    }

    /// <summary>
    /// Writes the chunks that have a vector, through a temp file and a move so a failed write leaves
    /// the previous cache usable. A write failure is swallowed: the cache is an optimisation and the
    /// in-memory index serves the call.
    /// </summary>
    internal static void Save(
        string cacheFile,
        string modelId,
        int inputTokenLimit,
        IEnumerable<(string Path, string Digest, float[] Vector)> chunks
    )
    {
        try
        {
            string? directory = Path.GetDirectoryName(cacheFile);
            if (!string.IsNullOrEmpty(directory))
            {
                Directory.CreateDirectory(directory);
            }

            var document = new CacheDocument(
                Version,
                modelId,
                inputTokenLimit,
                [.. chunks.Select(chunk => new CacheChunk(chunk.Path, chunk.Digest, chunk.Vector))]
            );
            string temporary = cacheFile + ".tmp";
            File.WriteAllText(temporary, JsonSerializer.Serialize(document), Utf8);
            File.Move(temporary, cacheFile, overwrite: true);
        }
        catch (Exception exception)
            when (exception is IOException or UnauthorizedAccessException or NotSupportedException)
        {
            // Previous cache stays; this call still answers from memory.
        }
    }

    /// <summary>One cache file as the status command reports it; an unreadable file has a null model.</summary>
    internal static SemanticIndexCacheInfo Describe(string cacheFile)
    {
        long bytes = 0;
        try
        {
            bytes = new FileInfo(cacheFile).Length;
        }
        catch (Exception exception)
            when (exception is IOException or UnauthorizedAccessException or NotSupportedException)
        {
            // A file that vanished or cannot be stat-ed is still reported by its path and zero bytes.
        }

        CacheDocument? document = Read(cacheFile);
        return document is null
            ? new SemanticIndexCacheInfo(cacheFile, bytes, null, 0, 0)
            : new SemanticIndexCacheInfo(
                cacheFile,
                bytes,
                document.Model,
                document.InputTokenLimit,
                document.Chunks?.Count ?? 0
            );
    }

    private static CacheDocument? Read(string cacheFile)
    {
        try
        {
            if (!File.Exists(cacheFile))
            {
                return null;
            }

            return JsonSerializer.Deserialize<CacheDocument>(File.ReadAllText(cacheFile, Utf8));
        }
        catch (Exception exception)
            when (exception
                    is IOException
                        or UnauthorizedAccessException
                        or JsonException
                        or NotSupportedException
            )
        {
            return null;
        }
    }

    private static string Hash8(string value) =>
        Convert.ToHexStringLower(SHA256.HashData(Utf8.GetBytes(value)))[..8];

    private sealed record CacheDocument(
        int Version,
        string Model,
        int InputTokenLimit,
        List<CacheChunk>? Chunks
    );

    private sealed record CacheChunk(string Path, string Digest, float[]? Vector);
}

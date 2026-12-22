using System.Globalization;
using System.Security.Cryptography;
using System.Text;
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

/// <summary>One cached chunk as the SQLite store holds it.</summary>
internal sealed record CachedChunk(
    string Path,
    int StartLine,
    int EndLine,
    string Digest,
    string Text,
    float[] Vector
);

/// <summary>
/// The semantic index's SQLite cache and its location under the Lunate state root's
/// <c>cache/semantic-index</c> directory: one database per canonical workspace root and embeddings
/// model, named by the SHA-256 prefixes of both. The database records its format version, the model
/// and the input token limit in a meta table and each chunk's path, line range, digest, text and
/// vector in a chunks table. Every read of a missing, unreadable or malformed database is "no
/// cache"; the index rebuilds, because the cache is an optimisation and never state.
/// </summary>
internal static class SemanticIndexCache
{
    /// <summary>The cache format version; a different version is treated as no cache.</summary>
    internal const int Version = 3;

    private static readonly UTF8Encoding Utf8 = new(encoderShouldEmitUTF8Identifier: false);

    /// <summary>The directory every workspace's semantic index cache lives in.</summary>
    internal static string Root =>
        Path.Combine(Path.Combine(LunateHome.Store, "cache", "semantic-index"));

    /// <summary>
    /// The workspace a cache is keyed by: the root a session resolves, with symlinks resolved
    /// (ADR-0016's canonical path), so the spelling a caller passes cannot name a second cache.
    /// </summary>
    private static string CanonicalRoot(string workspaceRoot) =>
        Workspace.Canonicalize(workspaceRoot);

    /// <summary>The SQLite cache file for a workspace and resolved embeddings model.</summary>
    internal static string FileFor(string workspaceRoot, string modelId) =>
        Path.Combine(
            Root,
            string.Concat(Hash8(CanonicalRoot(workspaceRoot)), "-", Hash8(modelId), ".sqlite")
        );

    /// <summary>
    /// Every SQLite cache file of one workspace, in deterministic order. The model is hashed into
    /// the name, so the workspace's prefix finds the cache of every model it was built with. An
    /// absent cache directory is an empty list; one the process cannot read throws instead, because
    /// <c>Directory.Exists</c> answers false for both and the command must not report "no cache"
    /// for a directory it was denied.
    /// </summary>
    internal static IReadOnlyList<string> FilesFor(string workspaceRoot)
    {
        string prefix = Hash8(CanonicalRoot(workspaceRoot)) + "-";
        try
        {
            return
            [
                .. Directory
                    .EnumerateFiles(Root, "*.sqlite")
                    .Where(file =>
                        Path.GetFileName(file).StartsWith(prefix, StringComparison.Ordinal)
                    )
                    .Order(StringComparer.Ordinal),
            ];
        }
        catch (DirectoryNotFoundException)
        {
            return [];
        }
    }

    /// <summary>
    /// The cached vectors of a workspace, keyed by path and text digest, or an empty map when the
    /// database is missing, unreadable, malformed, a different version, model or input token limit.
    /// </summary>
    internal static Dictionary<(string Path, string Digest), float[]> Load(
        string cacheFile,
        string modelId,
        int inputTokenLimit
    )
    {
        var entries = new Dictionary<(string Path, string Digest), float[]>();
        foreach (CachedChunk chunk in LoadChunks(cacheFile, modelId, inputTokenLimit))
        {
            entries[(chunk.Path, chunk.Digest)] = chunk.Vector;
        }

        return entries;
    }

    /// <summary>
    /// The cached chunks of a workspace, or an empty list when the database is missing, unreadable,
    /// malformed, a different version, model or input token limit.
    /// </summary>
    internal static List<CachedChunk> LoadChunks(
        string cacheFile,
        string modelId,
        int inputTokenLimit
    )
    {
        try
        {
            if (!File.Exists(cacheFile))
            {
                return [];
            }

            using SqliteConnection connection = SqliteConnection.Open(cacheFile, readOnly: true);
            CacheHeader? header = ReadHeader(connection);
            if (
                header is not { Version: Version }
                || !string.Equals(header.Model, modelId, StringComparison.Ordinal)
                || header.InputTokenLimit != inputTokenLimit
            )
            {
                return [];
            }

            List<CachedChunk> chunks = [];
            using SqliteStatement select = connection.Prepare(
                "SELECT path, start_line, end_line, digest, text, vector FROM chunks ORDER BY id"
            );
            while (select.Step())
            {
                string? path = select.ColumnText(0);
                string? digest = select.ColumnText(3);
                string? text = select.ColumnText(4);
                byte[]? bytes = select.ColumnBlob(5);
                if (
                    path is not { Length: > 0 }
                    || digest is not { Length: > 0 }
                    || text is null
                    || bytes is not { Length: > 0 }
                    || bytes.Length % sizeof(float) != 0
                )
                {
                    continue;
                }

                float[] vector = new float[bytes.Length / sizeof(float)];
                Buffer.BlockCopy(bytes, 0, vector, 0, bytes.Length);
                chunks.Add(
                    new CachedChunk(
                        path,
                        checked((int)select.ColumnInt64(1)),
                        checked((int)select.ColumnInt64(2)),
                        digest,
                        text,
                        vector
                    )
                );
            }

            return chunks;
        }
        catch (Exception exception) when (IsCacheFailure(exception))
        {
            return [];
        }
    }

    /// <summary>
    /// Writes the chunks that have a vector, through a temporary SQLite database and a file replace,
    /// so a failed write leaves the previous cache usable. A write failure is swallowed: the cache is
    /// an optimisation and the in-memory index serves the call.
    /// </summary>
    internal static void Save(
        string cacheFile,
        string modelId,
        int inputTokenLimit,
        IEnumerable<(string Path, string Digest, float[] Vector)> chunks
    ) =>
        Save(
            cacheFile,
            modelId,
            inputTokenLimit,
            chunks.Select(chunk => new CachedChunk(
                chunk.Path,
                0,
                0,
                chunk.Digest,
                string.Empty,
                chunk.Vector
            ))
        );

    /// <summary>
    /// Writes the cached chunks into a temporary SQLite database and replaces the cache file in one
    /// step. A write failure is swallowed and the previous cache stays usable.
    /// </summary>
    internal static void Save(
        string cacheFile,
        string modelId,
        int inputTokenLimit,
        IEnumerable<CachedChunk> chunks
    )
    {
        string temporary = $"{cacheFile}.{Environment.ProcessId}.{Guid.NewGuid():N}.tmp";
        try
        {
            string? directory = Path.GetDirectoryName(cacheFile);
            if (!string.IsNullOrEmpty(directory))
            {
                Directory.CreateDirectory(directory);
            }

            using (SqliteConnection connection = SqliteConnection.Open(temporary, readOnly: false))
            {
                connection.Execute("PRAGMA journal_mode = DELETE");
                connection.Execute(
                    """
                    CREATE TABLE meta (
                        id INTEGER PRIMARY KEY CHECK (id = 1),
                        version INTEGER NOT NULL,
                        model TEXT NOT NULL,
                        input_token_limit INTEGER NOT NULL
                    )
                    """
                );
                connection.Execute(
                    """
                    CREATE TABLE chunks (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        path TEXT NOT NULL,
                        start_line INTEGER NOT NULL,
                        end_line INTEGER NOT NULL,
                        digest TEXT NOT NULL,
                        text TEXT NOT NULL,
                        vector BLOB NOT NULL
                    )
                    """
                );
                connection.Execute("CREATE INDEX idx_chunks_path_digest ON chunks (path, digest)");
                connection.Execute("BEGIN IMMEDIATE");
                try
                {
                    using (
                        SqliteStatement meta = connection.Prepare(
                            "INSERT INTO meta (id, version, model, input_token_limit) VALUES (1, ?, ?, ?)"
                        )
                    )
                    {
                        meta.BindInt64(1, Version)
                            .BindText(2, modelId)
                            .BindInt64(3, inputTokenLimit);
                        meta.Step();
                    }

                    using (
                        SqliteStatement insert = connection.Prepare(
                            "INSERT INTO chunks (path, start_line, end_line, digest, text, vector) VALUES (?, ?, ?, ?, ?, ?)"
                        )
                    )
                    {
                        foreach (CachedChunk chunk in chunks)
                        {
                            insert
                                .BindText(1, chunk.Path)
                                .BindInt64(2, chunk.StartLine)
                                .BindInt64(3, chunk.EndLine)
                                .BindText(4, chunk.Digest)
                                .BindText(5, chunk.Text)
                                .BindBlob(6, VectorBytes(chunk.Vector));
                            insert.Step();
                            insert.Reset();
                        }
                    }

                    connection.Execute("COMMIT");
                }
                catch
                {
                    TryRollback(connection);
                    throw;
                }
            }

            File.Move(temporary, cacheFile, overwrite: true);
        }
        catch (Exception exception) when (IsCacheFailure(exception))
        {
            // Previous cache stays; this call still answers from memory.
        }
        finally
        {
            TryDelete(temporary);
            TryDelete(temporary + "-journal");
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

        try
        {
            using SqliteConnection connection = SqliteConnection.Open(cacheFile, readOnly: true);
            CacheHeader? header = ReadHeader(connection);
            if (header is not { Version: Version })
            {
                return new SemanticIndexCacheInfo(cacheFile, bytes, null, 0, 0);
            }

            long count = 0;
            using (SqliteStatement select = connection.Prepare("SELECT COUNT(*) FROM chunks"))
            {
                if (select.Step())
                {
                    count = select.ColumnInt64(0);
                }
            }

            return new SemanticIndexCacheInfo(
                cacheFile,
                bytes,
                header.Model,
                header.InputTokenLimit,
                checked((int)count)
            );
        }
        catch (Exception exception) when (IsCacheFailure(exception))
        {
            return new SemanticIndexCacheInfo(cacheFile, bytes, null, 0, 0);
        }
    }

    private static CacheHeader? ReadHeader(SqliteConnection connection)
    {
        using SqliteStatement select = connection.Prepare(
            "SELECT version, model, input_token_limit FROM meta WHERE id = 1"
        );
        if (!select.Step())
        {
            return null;
        }

        string? model = select.ColumnText(1);
        return model is null
            ? null
            : new CacheHeader(
                checked((int)select.ColumnInt64(0)),
                model,
                checked((int)select.ColumnInt64(2))
            );
    }

    private static byte[] VectorBytes(float[] vector)
    {
        byte[] bytes = new byte[vector.Length * sizeof(float)];
        Buffer.BlockCopy(vector, 0, bytes, 0, bytes.Length);
        return bytes;
    }

    private static void TryRollback(SqliteConnection connection)
    {
        try
        {
            connection.Execute("ROLLBACK");
        }
        catch (SqliteException) { }
    }

    private static void TryDelete(string path)
    {
        try
        {
            File.Delete(path);
        }
        catch (IOException) { }
        catch (UnauthorizedAccessException) { }
    }

    private static bool IsCacheFailure(Exception exception) =>
        exception
            is SqliteException
                or IOException
                or UnauthorizedAccessException
                or NotSupportedException
                or DllNotFoundException
                or EntryPointNotFoundException
                or BadImageFormatException
                or TypeInitializationException
                or OverflowException;

    private static string Hash8(string value) =>
        Convert.ToHexStringLower(SHA256.HashData(Utf8.GetBytes(value)))[..8];

    private sealed record CacheHeader(int Version, string Model, int InputTokenLimit);
}

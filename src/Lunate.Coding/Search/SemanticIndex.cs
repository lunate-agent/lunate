using System.Globalization;
using System.Security.Cryptography;
using System.Text;
using Lunate.Ai;
using Microsoft.Extensions.AI;

namespace Lunate.Coding;

/// <summary>One indexed region, as the search tool renders it.</summary>
internal sealed record SemanticHit(
    string Path,
    int StartLine,
    int EndLine,
    string Snippet,
    double Score
);

/// <summary>One chunk the provider could not embed, and why, as the search tool reports it.</summary>
internal sealed record SemanticSkip(string Path, int StartLine, int EndLine, string Reason);

/// <summary>
/// How far a warm-up in progress has got: the chunks that have a vector, and the chunks discovered
/// once the workspace walk finished (<see cref="Total"/> is null while it is still walking).
/// </summary>
internal sealed record SemanticIndexProgress(int Embedded, int? Total);

/// <summary>
/// The index caps a search hit: the code chunk cap (<c>tools.semanticSearch.maxChunks</c>) and the
/// fixed Markdown budget, each zero when that budget was not reached.
/// </summary>
internal sealed record SemanticIndexCap(int CodeChunks, int MarkdownChunks);

/// <summary>The ranked hits of one search, the display cap, the index cap and the skipped chunks.</summary>
internal sealed record SemanticSearchResult(
    IReadOnlyList<SemanticHit> Hits,
    bool Truncated,
    SemanticIndexCap? IndexCap,
    IReadOnlyList<SemanticSkip> Skipped,
    SemanticIndexProgress? Progress = null
);

/// <summary>
/// The workspace index behind <c>semantic_search</c>: structure-aware code chunks, Markdown sections
/// or bounded text chunks and their embeddings, kept in a rebuildable SQLite cache under the Lunate
/// state root's <c>cache</c> directory — never in the workspace, never in a session. A chunk is
/// reused while its path and text digest are unchanged, so an edit re-embeds one file and deleting
/// the cache costs only the re-embedding. The walk is the search tools' walk: the <c>.gitignore</c>
/// chain, no <c>.git</c>, no directory symlink, binary files and files above 256 KiB skipped.
/// <para>
/// A session starts the warm-up in the background (<see cref="WarmAsync"/>) and a recursive file
/// watcher then reconciles edits, creates, deletes and renames in the background, embedding only
/// changed or new chunks. The warm-up publishes each embedded batch as it completes, so a search
/// during the warm-up ranks what is ready and reports how far the index has got instead of waiting.
/// Once the warm-up is over — or when it failed, or was never started — a search walks the workspace
/// and re-embeds changed chunks synchronously, so an edit is indexed even if a watcher event was
/// missed.
/// </para>
/// </summary>
internal sealed class SemanticIndex(
    string root,
    string cacheFile,
    string modelId,
    int inputTokenLimit = EmbeddingLimits.DefaultInputTokenLimit,
    int maxChunks = SemanticSearchSettings.DefaultMaxChunks
) : IDisposable
{
    internal const int ChunkLines = SemanticChunks.ChunkLines;
    internal const int MaxChunks = SemanticSearchSettings.DefaultMaxChunks;
    internal const int MaxMarkdownChunks = 20_000;
    internal const int MaxFileBytes = 256 * 1024;
    internal const int BatchSize = 64;
    internal const int DefaultInputTokenLimit = EmbeddingLimits.DefaultInputTokenLimit;
    private const int ProbeBytes = 8192;

    private static readonly UTF8Encoding Utf8 = new(encoderShouldEmitUTF8Identifier: false);

    private readonly string _root = Path.GetFullPath(root);
    private readonly string _cacheFile = cacheFile;
    private readonly string _modelId = modelId;
    private readonly int _inputTokenLimit = EmbeddingLimits.FromContextWindow(inputTokenLimit);
    private readonly int _maxChunks = maxChunks >= 1 ? maxChunks : MaxChunks;

    private readonly Lock _gate = new();
    private readonly SemaphoreSlim _sync = new(1, 1);
    private readonly List<IndexChunk> _ready = [];
    private readonly List<SemanticSkip> _warmSkips = [];
    private Task? _warm;
    private SemanticIndexWatcher? _watcher;
    private int _disposed;
    private int _watcherReconciles;
    private WarmState _state;
    private int _discovered;
    private SemanticIndexCap? _warmCap;

    private enum WarmState
    {
        None,
        Running,
        Completed,
        Failed,
    }

    /// <summary>The code chunk cap this index was built with.</summary>
    internal int CodeChunkCap => _maxChunks;

    /// <summary>How many watcher reconciles completed; tests wait on this signal.</summary>
    internal int WatcherReconciles
    {
        get
        {
            lock (_gate)
            {
                return _watcherReconciles;
            }
        }
    }

    /// <summary>The cache file for a workspace and resolved embeddings model.</summary>
    internal static string CacheFile(string workspaceRoot, string modelId) =>
        SemanticIndexCache.FileFor(workspaceRoot, modelId);

    /// <summary>The directory every workspace's semantic index cache lives in.</summary>
    internal static string CacheDirectory => SemanticIndexCache.Root;

    /// <summary>Every cache file of one workspace, in deterministic order.</summary>
    internal static IReadOnlyList<string> CacheFilesFor(string workspaceRoot) =>
        SemanticIndexCache.FilesFor(workspaceRoot);

    /// <summary>One cache file as <c>lunate index status</c> reports it.</summary>
    internal static SemanticIndexCacheInfo DescribeCache(string cacheFile) =>
        SemanticIndexCache.Describe(cacheFile);

    /// <summary>
    /// Starts the background warm-up once. Called by the frontends at session start; a second call
    /// returns the first task. The task never faults: a cancellation or a provider failure records
    /// <see cref="WarmState.Failed"/> and stays silent, so the next search rebuilds synchronously
    /// and reports the provider's reason through the tool's own error path.
    /// </summary>
    internal Task WarmAsync(
        IEmbeddingsClient client,
        Action<UsageDetails>? onUsage,
        CancellationToken cancellationToken
    )
    {
        ArgumentNullException.ThrowIfNull(client);
        lock (_gate)
        {
            if (_warm is not null)
            {
                return _warm;
            }

            _state = WarmState.Running;
            _warm = Task.Run(() => WarmCoreAsync(client, onUsage, cancellationToken));
            return _warm;
        }
    }

    /// <summary>
    /// Builds or refreshes the index and ranks the workspace regions against the query. Every
    /// embeddings request reports its usage through <paramref name="onUsage"/> so the run charges
    /// it like any other model call.
    /// </summary>
    internal async Task<SemanticSearchResult> SearchAsync(
        IEmbeddingsClient client,
        string query,
        int maxResults,
        Action<UsageDetails>? onUsage,
        CancellationToken cancellationToken
    )
    {
        ArgumentNullException.ThrowIfNull(client);
        (
            WarmState state,
            List<IndexChunk> ready,
            int discovered,
            SemanticIndexCap? cap,
            List<SemanticSkip> skips
        ) = Snapshot();
        if (state != WarmState.Running)
        {
            (List<IndexChunk> chunks, SemanticIndexCap? indexCap, List<SemanticSkip> skipped) =
                await EnsureAsync(client, onUsage, cancellationToken).ConfigureAwait(false);
            return await RankAsync(
                    client,
                    query,
                    maxResults,
                    chunks,
                    indexCap,
                    skipped,
                    progress: null,
                    onUsage,
                    cancellationToken
                )
                .ConfigureAwait(false);
        }

        SemanticIndexProgress progress = new(ready.Count, discovered == 0 ? null : discovered);
        return await RankAsync(
                client,
                query,
                maxResults,
                ready,
                cap,
                skips,
                progress,
                onUsage,
                cancellationToken
            )
            .ConfigureAwait(false);
    }

    private (
        WarmState State,
        List<IndexChunk> Ready,
        int Discovered,
        SemanticIndexCap? Cap,
        List<SemanticSkip> Skips
    ) Snapshot()
    {
        lock (_gate)
        {
            return (_state, [.. _ready], _discovered, _warmCap, [.. _warmSkips]);
        }
    }

    private async Task WarmCoreAsync(
        IEmbeddingsClient client,
        Action<UsageDetails>? onUsage,
        CancellationToken cancellationToken
    )
    {
        try
        {
            cancellationToken.ThrowIfCancellationRequested();
            await _sync.WaitAsync(cancellationToken).ConfigureAwait(false);
            try
            {
                StartWatcher(client, cancellationToken);
                await ReconcileCoreAsync(
                        client,
                        onUsage,
                        cancellationToken,
                        publishProgress: true,
                        forceSave: false
                    )
                    .ConfigureAwait(false);
                lock (_gate)
                {
                    _state = WarmState.Completed;
                }
            }
            finally
            {
                _sync.Release();
            }
        }
        catch (Exception)
        {
            // A warm-up is an optimisation and it may be cancelled by the session that started it.
            // Either way the previous cache stays usable; the next search rebuilds synchronously,
            // where its failure is reported with the provider's reason.
            lock (_gate)
            {
                _state = WarmState.Failed;
            }
        }
    }

    private async Task<(
        List<IndexChunk> Chunks,
        SemanticIndexCap? Cap,
        List<SemanticSkip> Skipped
    )> ReconcileCoreAsync(
        IEmbeddingsClient client,
        Action<UsageDetails>? onUsage,
        CancellationToken cancellationToken,
        bool publishProgress,
        bool forceSave
    )
    {
        (List<ChunkSource> sources, SemanticIndexCap? cap) = CollectSources(cancellationToken);
        Dictionary<(string Path, string Digest), float[]> cached = SemanticIndexCache.Load(
            _cacheFile,
            _modelId,
            _inputTokenLimit
        );

        var chunks = new List<IndexChunk>(sources.Count);
        var pending = new List<IndexChunk>();
        var ready = new List<IndexChunk>();
        foreach (ChunkSource source in sources)
        {
            if (cached.TryGetValue((source.Path, source.Digest), out float[]? vector))
            {
                var hit = new IndexChunk(source, vector);
                chunks.Add(hit);
                ready.Add(hit);
                continue;
            }

            var chunk = new IndexChunk(source, []);
            chunks.Add(chunk);
            pending.Add(chunk);
        }

        if (publishProgress)
        {
            lock (_gate)
            {
                _discovered = sources.Count;
                _warmCap = cap;
                _ready.Clear();
                _warmSkips.Clear();
                _ready.AddRange(ready);
            }
        }

        var skippedChunks = new List<SemanticSkip>();
        for (var offset = 0; offset < pending.Count; offset += BatchSize)
        {
            cancellationToken.ThrowIfCancellationRequested();
            List<IndexChunk> batch = pending.GetRange(
                offset,
                Math.Min(BatchSize, pending.Count - offset)
            );
            var skippedBatch = new List<SemanticSkip>();
            await EmbedBatchAsync(client, batch, skippedBatch, onUsage, cancellationToken)
                .ConfigureAwait(false);
            skippedChunks.AddRange(skippedBatch);
            if (publishProgress)
            {
                lock (_gate)
                {
                    _ready.AddRange(batch.Where(chunk => chunk.Vector.Length > 0));
                    _warmSkips.AddRange(skippedBatch);
                }
            }
        }

        bool needSave = forceSave || pending.Count > 0 || !File.Exists(_cacheFile);
        if (needSave)
        {
            SaveCache(chunks);
        }

        ApplySnapshot(chunks, cap, skippedChunks, sources.Count);
        return (chunks, cap, skippedChunks);
    }

    private void ApplySnapshot(
        List<IndexChunk> chunks,
        SemanticIndexCap? cap,
        List<SemanticSkip> skipped,
        int discovered
    )
    {
        lock (_gate)
        {
            _ready.Clear();
            _ready.AddRange(chunks.Where(chunk => chunk.Vector.Length > 0));
            _warmSkips.Clear();
            _warmSkips.AddRange(skipped);
            _warmCap = cap;
            _discovered = discovered;
            _state = WarmState.Completed;
        }
    }

    /// <summary>
    /// Ranks the given chunks against the query and bounds the result to <paramref name="maxResults"/>.
    /// A search with no chunk to rank returns at once, without spending a query embedding.
    /// </summary>
    private async Task<SemanticSearchResult> RankAsync(
        IEmbeddingsClient client,
        string query,
        int maxResults,
        IReadOnlyList<IndexChunk> chunks,
        SemanticIndexCap? indexCap,
        IReadOnlyList<SemanticSkip> skipped,
        SemanticIndexProgress? progress,
        Action<UsageDetails>? onUsage,
        CancellationToken cancellationToken
    )
    {
        if (chunks.Count == 0)
        {
            return new SemanticSearchResult([], Truncated: false, indexCap, skipped, progress);
        }

        EmbeddingsResponse response = await client
            .EmbedAsync([query], cancellationToken)
            .ConfigureAwait(false);
        if (response.Usage is { } usage)
        {
            onUsage?.Invoke(usage);
        }

        if (response.Vectors is not [float[] queryVector, ..])
        {
            throw new InvalidDataException(
                $"the embeddings model '{_modelId}' returned no vector for the query"
            );
        }

        List<SemanticHit> hits = [];
        foreach (IndexChunk chunk in chunks)
        {
            double score = Cosine(queryVector, chunk.Vector);
            if (double.IsNaN(score))
            {
                continue;
            }

            hits.Add(
                new SemanticHit(
                    chunk.Path,
                    chunk.StartLine,
                    chunk.EndLine,
                    BestSnippet(chunk.Text, query),
                    score
                )
            );
        }

        hits.Sort(
            static (left, right) =>
            {
                int byScore = right.Score.CompareTo(left.Score);
                if (byScore != 0)
                {
                    return byScore;
                }

                int byPath = string.CompareOrdinal(left.Path, right.Path);
                return byPath != 0 ? byPath : left.StartLine.CompareTo(right.StartLine);
            }
        );
        bool truncated = hits.Count > maxResults;
        if (truncated)
        {
            hits.RemoveRange(maxResults, hits.Count - maxResults);
        }

        return new SemanticSearchResult(hits, truncated, indexCap, skipped, progress);
    }

    private async Task<(
        List<IndexChunk> Chunks,
        SemanticIndexCap? Cap,
        List<SemanticSkip> Skipped
    )> EnsureAsync(
        IEmbeddingsClient client,
        Action<UsageDetails>? onUsage,
        CancellationToken cancellationToken
    )
    {
        await _sync.WaitAsync(cancellationToken).ConfigureAwait(false);
        try
        {
            (List<IndexChunk> chunks, SemanticIndexCap? cap, List<SemanticSkip> skipped) =
                await ReconcileCoreAsync(
                        client,
                        onUsage,
                        cancellationToken,
                        publishProgress: false,
                        forceSave: false
                    )
                    .ConfigureAwait(false);
            StartWatcher(client, cancellationToken);
            return (chunks, cap, skipped);
        }
        finally
        {
            _sync.Release();
        }
    }

    private void StartWatcher(IEmbeddingsClient client, CancellationToken cancellationToken)
    {
        if (Volatile.Read(ref _disposed) != 0)
        {
            return;
        }

        lock (_gate)
        {
            if (_watcher is not null)
            {
                return;
            }
        }

        SemanticIndexWatcher watcher;
        try
        {
            watcher = new SemanticIndexWatcher(
                _root,
                changed => OnWatched(changed, client, cancellationToken),
                cancellationToken
            );
        }
        catch (Exception exception)
            when (exception
                    is IOException
                        or UnauthorizedAccessException
                        or PlatformNotSupportedException
                        or ArgumentException
                        or NotSupportedException
            )
        {
            return;
        }

        lock (_gate)
        {
            if (Volatile.Read(ref _disposed) != 0 || _watcher is not null)
            {
                watcher.Dispose();
                return;
            }

            _watcher = watcher;
        }
    }

    private void OnWatched(
        IReadOnlySet<string>? changedPaths,
        IEmbeddingsClient client,
        CancellationToken cancellationToken
    )
    {
        if (Volatile.Read(ref _disposed) != 0)
        {
            return;
        }

        _ = Task.Run(() => ReconcileFromWatcherAsync(changedPaths, client, cancellationToken));
    }

    private async Task ReconcileFromWatcherAsync(
        IReadOnlySet<string>? changedPaths,
        IEmbeddingsClient client,
        CancellationToken cancellationToken
    )
    {
        try
        {
            if (!IsWatcherRelevant(changedPaths))
            {
                lock (_gate)
                {
                    _watcherReconciles++;
                }

                return;
            }

            await _sync.WaitAsync(cancellationToken).ConfigureAwait(false);
            try
            {
                if (Volatile.Read(ref _disposed) != 0)
                {
                    return;
                }

                await ReconcileCoreAsync(
                        client,
                        onUsage: null,
                        cancellationToken,
                        publishProgress: false,
                        forceSave: true
                    )
                    .ConfigureAwait(false);
                lock (_gate)
                {
                    _watcherReconciles++;
                }
            }
            finally
            {
                _sync.Release();
            }
        }
        catch (Exception)
        {
            // A failed watch reconcile leaves the previous index and cache usable; the next search
            // rebuilds synchronously and reports the provider reason.
        }
    }

    private bool IsWatcherRelevant(IReadOnlySet<string>? changedPaths)
    {
        if (changedPaths is null)
        {
            return true;
        }

        foreach (string fullPath in changedPaths)
        {
            string relative = Path.GetRelativePath(_root, fullPath).Replace('\\', '/');
            if (
                relative is "." or ".."
                || relative.StartsWith("../", StringComparison.Ordinal)
                || Path.IsPathRooted(relative)
            )
            {
                continue;
            }

            if (Directory.Exists(fullPath) || FileIndex.IsVisibleFile(_root, relative))
            {
                return true;
            }

            lock (_gate)
            {
                if (
                    _ready.Any(chunk =>
                        chunk.Path == relative
                        || chunk.Path.StartsWith(relative + "/", StringComparison.Ordinal)
                    )
                )
                {
                    return true;
                }
            }
        }

        return false;
    }

    /// <summary>
    /// Embeds one batch. A 400 that names the input length is retried in halves, so one oversized
    /// chunk costs its own vector and not the batch; a single chunk that still fails is recorded as
    /// a skip and the run continues. Every other failure keeps its old meaning: the search fails,
    /// so an authentication or transport problem is never turned into a workspace of skips.
    /// </summary>
    private async Task EmbedBatchAsync(
        IEmbeddingsClient client,
        List<IndexChunk> batch,
        List<SemanticSkip> skipped,
        Action<UsageDetails>? onUsage,
        CancellationToken cancellationToken
    )
    {
        try
        {
            EmbeddingsResponse response = await client
                .EmbedAsync([.. batch.Select(chunk => chunk.Text)], cancellationToken)
                .ConfigureAwait(false);
            if (response.Usage is { } usage)
            {
                onUsage?.Invoke(usage);
            }

            if (response.Vectors.Count != batch.Count)
            {
                throw new InvalidDataException(
                    $"the embeddings model '{_modelId}' returned {response.Vectors.Count.ToString(CultureInfo.InvariantCulture)} vectors for "
                        + $"{batch.Count.ToString(CultureInfo.InvariantCulture)} inputs"
                );
            }

            for (var index = 0; index < batch.Count; index++)
            {
                batch[index].Vector = response.Vectors[index];
            }
        }
        catch (OperationCanceledException)
        {
            throw;
        }
        catch (Exception exception)
            when (batch.Count > 1 && ProviderErrorDetails.IsInputLength(exception))
        {
            int half = batch.Count / 2;
            await EmbedBatchAsync(
                    client,
                    batch.GetRange(0, half),
                    skipped,
                    onUsage,
                    cancellationToken
                )
                .ConfigureAwait(false);
            await EmbedBatchAsync(
                    client,
                    batch.GetRange(half, batch.Count - half),
                    skipped,
                    onUsage,
                    cancellationToken
                )
                .ConfigureAwait(false);
        }
        catch (Exception exception)
            when (batch.Count == 1 && ProviderErrorDetails.IsInputLength(exception))
        {
            IndexChunk chunk = batch[0];
            skipped.Add(
                new SemanticSkip(
                    chunk.Path,
                    chunk.StartLine,
                    chunk.EndLine,
                    ProviderErrorDetails.Describe(exception)
                )
            );
        }
    }

    /// <summary>
    /// The workspace's chunks in deterministic path order: the search tools' walk, a binary probe,
    /// the size cap and the two chunk caps. Markdown has its own budget, because the docs are what
    /// the prose questions are asked against; a file whose own budget is spent is skipped without
    /// stopping the walk, so one kind never hides the other. Files other than Markdown are capped at
    /// <see cref="CodeChunkCap"/>.
    /// </summary>
    internal (List<ChunkSource> Sources, SemanticIndexCap? Cap) CollectSources(CancellationToken ct)
    {
        List<ChunkSource> sources = [];
        SemanticIndexCap? cap = null;

        void NoteCap(bool markdown)
        {
            cap ??= new SemanticIndexCap(CodeChunks: 0, MarkdownChunks: 0);
            cap = markdown
                ? cap with
                {
                    MarkdownChunks = MaxMarkdownChunks,
                }
                : cap with
                {
                    CodeChunks = _maxChunks,
                };
        }

        var otherChunks = 0;
        var markdownChunks = 0;
        IReadOnlyList<WorkspaceEntry> entries;
        try
        {
            entries = FileIndex.VisibleEntries(new SystemWorkspaceFiles(_root));
        }
        catch (Exception exception) when (exception is IOException or UnauthorizedAccessException)
        {
            return (sources, cap);
        }

        foreach (WorkspaceEntry entry in entries)
        {
            ct.ThrowIfCancellationRequested();
            if (entry.IsDirectory)
            {
                continue;
            }

            bool markdown = SemanticChunks.IsMarkdown(entry.Path);
            int taken = markdown ? markdownChunks : otherChunks;
            int limit = markdown ? MaxMarkdownChunks : _maxChunks;
            if (taken >= limit)
            {
                NoteCap(markdown);
                continue;
            }

            string absolute = Path.Combine(
                _root,
                entry.Path.Replace('/', Path.DirectorySeparatorChar)
            );
            string? text = ReadText(absolute);
            if (text is null)
            {
                continue;
            }

            List<ChunkSource> chunks =
            [
                .. SemanticChunks.Of(entry.Path, text, limit - taken, _inputTokenLimit),
            ];
            sources.AddRange(chunks);
            if (markdown)
            {
                markdownChunks += chunks.Count;
                if (markdownChunks >= MaxMarkdownChunks)
                {
                    NoteCap(markdown: true);
                }
            }
            else
            {
                otherChunks += chunks.Count;
                if (otherChunks >= _maxChunks)
                {
                    NoteCap(markdown: false);
                }
            }
        }

        return (sources, cap);
    }

    /// <summary>The conservative token estimate the chunk caps use: UTF-8 bytes at 3 bytes/token.</summary>
    internal static int EstimatedTokens(string text) => SemanticChunks.EstimatedTokens(text);

    /// <summary>
    /// The chunk line that best names the query: the line matching the most query words, ties going
    /// to the earlier line, falling back to the first non-blank line. The model reads this as the
    /// hit's excerpt, so it should be the line the query is about rather than the chunk's first.
    /// </summary>
    internal static string BestSnippet(string chunkText, string query)
    {
        string[] terms =
        [
            .. query.Split(
                [' ', '\t', '\n', '.', ',', ':', ';', '(', ')', '[', ']', '{', '}', '"', '\''],
                StringSplitOptions.RemoveEmptyEntries | StringSplitOptions.TrimEntries
            ),
        ];
        string? best = null;
        var bestMatches = 0;
        foreach (string line in TextFile.SplitLines(chunkText))
        {
            string trimmed = line.Trim();
            if (trimmed.Length == 0)
            {
                continue;
            }

            int matches = terms.Count(term =>
                trimmed.Contains(term, StringComparison.OrdinalIgnoreCase)
            );
            if (best is null || matches > bestMatches)
            {
                best = trimmed;
                bestMatches = matches;
            }

            if (matches == terms.Length)
            {
                break;
            }
        }

        string snippet = best ?? string.Empty;
        return snippet.Length <= 160 ? snippet : Truncate(snippet, 160) + "…";
    }

    /// <summary>Cuts at a UTF-16 boundary, never between a surrogate pair.</summary>
    private static string Truncate(string value, int length) =>
        char.IsHighSurrogate(value[length - 1]) ? value[..(length - 1)] : value[..length];

    private static string? ReadText(string absolute)
    {
        try
        {
            var info = new FileInfo(absolute);
            if (!info.Exists || info.Length == 0 || info.Length > MaxFileBytes)
            {
                return null;
            }

            byte[] bytes = File.ReadAllBytes(absolute);
            int probe = Math.Min(bytes.Length, ProbeBytes);
            if (Array.IndexOf(bytes, (byte)0, 0, probe) >= 0)
            {
                return null;
            }

            return Utf8.GetString(bytes);
        }
        catch (Exception exception)
            when (exception is IOException or UnauthorizedAccessException or NotSupportedException)
        {
            return null;
        }
    }

    private void SaveCache(IReadOnlyList<IndexChunk> chunks) =>
        SemanticIndexCache.Save(
            _cacheFile,
            _modelId,
            _inputTokenLimit,
            chunks
                .Where(chunk => chunk.Vector.Length > 0)
                .Select(chunk => new CachedChunk(
                    chunk.Path,
                    chunk.StartLine,
                    chunk.EndLine,
                    chunk.Digest,
                    chunk.Text,
                    chunk.Vector
                ))
        );

    /// <summary>
    /// Stops the background watcher; searches still work synchronously after disposal. The session
    /// cancellation token also stops the watcher, so a session never leaves one behind.
    /// </summary>
    public void Dispose()
    {
        if (Interlocked.Exchange(ref _disposed, 1) != 0)
        {
            return;
        }

        SemanticIndexWatcher? watcher;
        lock (_gate)
        {
            watcher = _watcher;
            _watcher = null;
        }

        watcher?.Dispose();
    }

    private static double Cosine(float[] left, float[] right)
    {
        if (left.Length != right.Length || left.Length == 0)
        {
            return double.NaN;
        }

        double dot = 0;
        double leftNorm = 0;
        double rightNorm = 0;
        for (var index = 0; index < left.Length; index++)
        {
            dot += left[index] * right[index];
            leftNorm += left[index] * left[index];
            rightNorm += right[index] * right[index];
        }

        return leftNorm == 0 || rightNorm == 0
            ? double.NaN
            : dot / (Math.Sqrt(leftNorm) * Math.Sqrt(rightNorm));
    }

    internal static string Digest(string text) =>
        Convert.ToHexStringLower(SHA256.HashData(Utf8.GetBytes(text)));

    /// <summary>One chunk as read from the workspace, before its vector is known.</summary>
    internal sealed record ChunkSource(
        string Path,
        int StartLine,
        int EndLine,
        string Text,
        string Digest
    );

    private sealed class IndexChunk(ChunkSource source, float[] vector)
    {
        internal string Path => source.Path;
        internal int StartLine => source.StartLine;
        internal int EndLine => source.EndLine;
        internal string Text => source.Text;
        internal string Digest => source.Digest;
        internal float[] Vector { get; set; } = vector;
    }
}

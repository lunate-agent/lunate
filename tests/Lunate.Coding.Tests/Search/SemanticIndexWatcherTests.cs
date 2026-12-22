using System.Globalization;
using Microsoft.Extensions.AI;

namespace Lunate.Coding.Tests;

/// <summary>
/// The file watcher behind the semantic index: a background reconcile indexes edits, creates and
/// deletes, ignores excluded files and coalesces bursts while embedding only what changed.
/// </summary>
public sealed class SemanticIndexWatcherTests
{
    private static readonly string[] Vocabulary = ["alpha", "beta", "gamma"];

    [Fact]
    public async Task A_watched_edit_is_indexed_without_a_search()
    {
        using var fixture = new WatcherFixture();
        File.WriteAllText(
            fixture.Workspace.File("a.cs"),
            "class A { string One() { return \"alpha 1\"; } }\n"
        );
        File.WriteAllText(
            fixture.Workspace.File("b.cs"),
            "class B { string Two() { return \"beta 2\"; } }\n"
        );
        var client = new RecordingClient(Vocabulary);
        SemanticIndex index = fixture.Create(client);
        await index.WarmAsync(client, onUsage: null, fixture.Token);

        client.ChunkRequests.Clear();
        int reconciles = index.WatcherReconciles;
        File.WriteAllText(
            fixture.Workspace.File("a.cs"),
            "class A { string One() { return \"alpha 3\"; } }\n"
        );
        await WaitUntilAsync(() => index.WatcherReconciles > reconciles, fixture.Token);

        SemanticSearchResult result = await SearchAsync(index, client, "alpha");
        Assert.Contains(result.Hits, hit => hit.Path == "a.cs");
        Assert.Single(client.ChunkRequests, request =>
            request.Any(text => text.Contains("alpha 3", StringComparison.Ordinal))
        );
        Assert.DoesNotContain(client.ChunkRequests, request =>
            request.Any(text => text.Contains("beta 2", StringComparison.Ordinal))
        );
    }

    [Fact]
    public async Task A_watched_create_adds_chunks_and_a_watched_delete_removes_them()
    {
        using var fixture = new WatcherFixture();
        File.WriteAllText(
            fixture.Workspace.File("keep.cs"),
            "class Keep { string One() { return \"alpha 1\"; } }\n"
        );
        var client = new RecordingClient(Vocabulary);
        SemanticIndex index = fixture.Create(client);
        await index.WarmAsync(client, onUsage: null, fixture.Token);
        client.ChunkRequests.Clear();

        int reconciles = index.WatcherReconciles;
        File.WriteAllText(
            fixture.Workspace.File("new.cs"),
            "class New { string Added() { return \"gamma 5\"; } }\n"
        );
        await WaitUntilAsync(() => index.WatcherReconciles > reconciles, fixture.Token);
        Assert.Contains(
            SemanticIndexCache.LoadChunks(fixture.CacheFile, "fake/embed", 8_192),
            chunk => chunk.Path == "new.cs"
        );

        reconciles = index.WatcherReconciles;
        File.Delete(fixture.Workspace.File("new.cs"));
        await WaitUntilAsync(() => index.WatcherReconciles > reconciles, fixture.Token);
        Assert.DoesNotContain(
            SemanticIndexCache.LoadChunks(fixture.CacheFile, "fake/embed", 8_192),
            chunk => chunk.Path == "new.cs"
        );
        Assert.DoesNotContain(client.ChunkRequests, request =>
            request.Any(text => text.Contains("alpha 1", StringComparison.Ordinal))
        );
        SemanticSearchResult result = await SearchAsync(index, client, "alpha");
        Assert.DoesNotContain(result.Hits, hit => hit.Path == "new.cs");
        Assert.Contains(result.Hits, hit => hit.Path == "keep.cs");
    }

    [Fact]
    public async Task The_watcher_ignores_excluded_binary_and_oversized_files()
    {
        using var fixture = new WatcherFixture();
        File.WriteAllText(fixture.Workspace.File(".gitignore"), "bin/\n");
        File.WriteAllText(
            fixture.Workspace.File("keep.cs"),
            "class Keep { string One() { return \"alpha 1\"; } }\n"
        );
        var client = new RecordingClient(Vocabulary);
        SemanticIndex index = fixture.Create(client);
        await index.WarmAsync(client, onUsage: null, fixture.Token);
        client.ChunkRequests.Clear();

        int reconciles = index.WatcherReconciles;
        Directory.CreateDirectory(fixture.Workspace.File("bin"));
        File.WriteAllText(
            fixture.Workspace.File("bin").TrimEnd() + "/ignored.cs",
            "class Ignored { int X() { return 2; } }\n"
        );
        await WaitUntilAsync(() => index.WatcherReconciles > reconciles, fixture.Token);

        reconciles = index.WatcherReconciles;
        File.WriteAllBytes(fixture.Workspace.File("blob.bin"), [.. "alpha"u8, 0, .. "tail"u8]);
        await WaitUntilAsync(() => index.WatcherReconciles > reconciles, fixture.Token);

        reconciles = index.WatcherReconciles;
        File.WriteAllText(fixture.Workspace.File("big.txt"), new string('a', 300 * 1024));
        await WaitUntilAsync(() => index.WatcherReconciles > reconciles, fixture.Token);

        Assert.Empty(client.ChunkRequests);
        List<CachedChunk> chunks = SemanticIndexCache.LoadChunks(
            fixture.CacheFile,
            "fake/embed",
            8_192
        );
        Assert.All(chunks, chunk =>
            Assert.True(chunk.Path is "keep.cs" or ".gitignore", chunk.Path)
        );
    }

    [Fact]
    public async Task A_burst_of_changes_coalesces_to_the_final_content()
    {
        using var fixture = new WatcherFixture();
        File.WriteAllText(
            fixture.Workspace.File("a.cs"),
            "class A { string One() { return \"alpha 1\"; } }\n"
        );
        File.WriteAllText(
            fixture.Workspace.File("b.cs"),
            "class B { string Two() { return \"beta 2\"; } }\n"
        );
        var client = new RecordingClient(Vocabulary);
        SemanticIndex index = fixture.Create(client);
        await index.WarmAsync(client, onUsage: null, fixture.Token);
        client.ChunkRequests.Clear();

        int reconciles = index.WatcherReconciles;
        for (var step = 0; step < 4; step++)
        {
            File.WriteAllText(
                fixture.Workspace.File("a.cs"),
                string.Create(
                    CultureInfo.InvariantCulture,
                    $"class A {{ string One() {{ return \"alpha 10{step}\"; }} }}\n"
                )
            );
            await Task.Delay(10, fixture.Token);
        }

        await WaitUntilAsync(
            () =>
                index.WatcherReconciles > reconciles
                && SemanticIndexCache
                    .LoadChunks(fixture.CacheFile, "fake/embed", 8_192)
                    .Any(chunk => chunk.Text.Contains("alpha 103", StringComparison.Ordinal)),
            fixture.Token
        );

        Assert.DoesNotContain(client.ChunkRequests, request =>
            request.Any(text => text.Contains("beta 2", StringComparison.Ordinal))
        );
        SemanticSearchResult result = await SearchAsync(index, client, "alpha");
        Assert.Contains(result.Hits, hit =>
            hit.Path == "a.cs" && hit.Snippet.Contains("alpha 103", StringComparison.Ordinal)
        );
    }

    private static async Task<SemanticSearchResult> SearchAsync(
        SemanticIndex index,
        IEmbeddingsClient client,
        string query
    ) =>
        await index.SearchAsync(
            client,
            query,
            maxResults: 10,
            onUsage: null,
            CancellationToken.None
        );

    private static async Task WaitUntilAsync(Func<bool> condition, CancellationToken ct)
    {
        using var timeout = CancellationTokenSource.CreateLinkedTokenSource(ct);
        timeout.CancelAfter(WaitBudgets.InProcess);
        while (!condition())
        {
            await Task.Delay(20, timeout.Token);
        }
    }

    private sealed class WatcherFixture : IDisposable
    {
        private readonly CancellationTokenSource _cancellation = new();
        private SemanticIndex? _index;

        internal TempDirectory Workspace { get; } = new();

        internal TempDirectory Cache { get; } = new();

        internal string CacheFile => Path.Combine(Cache.Root, "index.sqlite");

        internal CancellationToken Token => _cancellation.Token;

        internal SemanticIndex Create(IEmbeddingsClient client)
        {
            _index = new SemanticIndex(Workspace.Root, CacheFile, client.ModelId);
            return _index;
        }

        public void Dispose()
        {
            _cancellation.Cancel();
            _index?.Dispose();
            _cancellation.Dispose();
            Cache.Dispose();
            Workspace.Dispose();
        }
    }

    private sealed class RecordingClient(string[] vocabulary) : IEmbeddingsClient
    {
        public string ModelId => "fake/embed";

        internal List<IReadOnlyList<string>> ChunkRequests { get; } = [];

        public Task<EmbeddingsResponse> EmbedAsync(
            IReadOnlyList<string> inputs,
            CancellationToken cancellationToken
        )
        {
            if (!(inputs.Count == 1 && inputs[0] is "alpha" or "beta" or "gamma"))
            {
                ChunkRequests.Add(inputs);
            }

            return Task.FromResult(
                new EmbeddingsResponse(
                    [
                        .. inputs.Select(text =>
                            vocabulary
                                .Select(word =>
                                    (float)
                                        text.Split(
                                                [' ', '\n'],
                                                StringSplitOptions.RemoveEmptyEntries
                                            )
                                            .Count(token =>
                                                token.Contains(
                                                    word,
                                                    StringComparison.OrdinalIgnoreCase
                                                )
                                            )
                                )
                                .ToArray()
                        ),
                    ],
                    Usage: null
                )
            );
        }
    }
}

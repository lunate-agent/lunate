using System.Globalization;
using System.Text;

namespace Lunate.Coding.Tests;

/// <summary>
/// The SQLite cache store: a real SQLite database with meta and chunks tables, atomic replacement
/// of corrupt caches, and the existing model/input-limit/key rules.
/// </summary>
public sealed class SemanticIndexCacheTests
{
    [Fact]
    public void Save_writes_a_sqlite_database_with_meta_and_chunks()
    {
        using var temp = new TempDirectory();
        string cache = temp.File("index.sqlite");
        List<CachedChunk> chunks =
        [
            new("a.cs", 1, 5, SemanticIndex.Digest("alpha"), "alpha", [0.5f, 0.25f]),
            new("b.md", 2, 9, SemanticIndex.Digest("beta"), "beta", [1f, 0f]),
        ];

        SemanticIndexCache.Save(cache, "fake/embed", 4_096, chunks);

        byte[] header = [.. File.ReadAllBytes(cache).Take(16)];
        Assert.Equal("SQLite format 3\0", Encoding.ASCII.GetString(header));
        List<CachedChunk> loaded = SemanticIndexCache.LoadChunks(cache, "fake/embed", 4_096);
        Assert.Equal(2, loaded.Count);
        Assert.Equal(
            ("a.cs", 1, 5, SemanticIndex.Digest("alpha"), "alpha"),
            (
                loaded[0].Path,
                loaded[0].StartLine,
                loaded[0].EndLine,
                loaded[0].Digest,
                loaded[0].Text
            )
        );
        Assert.Equal([0.5f, 0.25f], loaded[0].Vector);
        Assert.Equal([1f, 0f], loaded[1].Vector);

        SemanticIndexCacheInfo info = SemanticIndexCache.Describe(cache);
        Assert.Equal("fake/embed", info.Model);
        Assert.Equal(4_096, info.InputTokenLimit);
        Assert.Equal(2, info.Chunks);
        Assert.Equal(new FileInfo(cache).Length, info.Bytes);
    }

    [Fact]
    public void A_cache_with_a_different_limit_or_model_is_treated_as_empty()
    {
        using var temp = new TempDirectory();
        string cache = temp.File("index.sqlite");
        SemanticIndexCache.Save(
            cache,
            "fake/embed",
            4_096,
            new CachedChunk[]
            {
                new("a.txt", 1, 1, SemanticIndex.Digest("alpha"), "alpha", [1f, 0f]),
            }
        );

        Assert.Empty(SemanticIndexCache.LoadChunks(cache, "fake/embed", 8_192));
        Assert.Empty(SemanticIndexCache.LoadChunks(cache, "other/embed", 4_096));
        Assert.Single(SemanticIndexCache.LoadChunks(cache, "fake/embed", 4_096));
    }

    [Fact]
    public void A_corrupt_cache_is_empty_and_is_replaced_by_the_next_save()
    {
        using var temp = new TempDirectory();
        string cache = temp.File("index.sqlite");
        File.WriteAllText(cache, "{not json");

        Assert.Empty(SemanticIndexCache.LoadChunks(cache, "fake/embed", 8_192));
        Assert.Null(SemanticIndexCache.Describe(cache).Model);

        SemanticIndexCache.Save(
            cache,
            "fake/embed",
            8_192,
            new CachedChunk[]
            {
                new("a.txt", 1, 1, SemanticIndex.Digest("alpha"), "alpha", [1f, 0f]),
            }
        );

        Assert.Single(SemanticIndexCache.LoadChunks(cache, "fake/embed", 8_192));
        Assert.Equal("fake/embed", SemanticIndexCache.Describe(cache).Model);
    }

    [Fact]
    public void Save_round_trips_the_same_entry_as_a_tuple_for_existing_callers()
    {
        using var temp = new TempDirectory();
        string cache = temp.File("index.sqlite");
        SemanticIndexCache.Save(
            cache,
            "fake/embed",
            8_192,
            new (string Path, string Digest, float[] Vector)[]
            {
                ("a.txt", SemanticIndex.Digest("alpha"), new[] { 0.75f, 0.5f }),
                ("b.txt", SemanticIndex.Digest("beta"), new[] { 0.25f, 0.5f }),
            }
        );

        Dictionary<(string Path, string Digest), float[]> vectors = SemanticIndexCache.Load(
            cache,
            "fake/embed",
            8_192
        );

        Assert.Equal(2, vectors.Count);
        Assert.Equal([0.75f, 0.5f], vectors[("a.txt", SemanticIndex.Digest("alpha"))]);
        Assert.Equal(2, SemanticIndexCache.Describe(cache).Chunks);
    }

    [Fact]
    public void Cache_files_are_sqlite_files_under_the_state_root()
    {
        using var temp = new TempDirectory();

        string cache = SemanticIndex.CacheFile(temp.Root, "fake/embed");

        Assert.EndsWith(".sqlite", cache, StringComparison.Ordinal);
        Assert.Contains(Path.Combine("cache", "semantic-index"), cache, StringComparison.Ordinal);
        Assert.False(Workspace.IsInside(temp.Root, cache));
    }

    [Fact]
    public void Cache_info_reports_unreadable_and_empty_caches()
    {
        using var temp = new TempDirectory();
        string cache = temp.File("missing.sqlite");
        Assert.Equal(0, SemanticIndexCache.Describe(cache).Chunks);

        File.WriteAllText(cache, "{not sqlite");
        SemanticIndexCacheInfo corrupt = SemanticIndexCache.Describe(cache);
        Assert.Null(corrupt.Model);
        Assert.Equal(0, corrupt.Chunks);
        Assert.Equal(
            new FileInfo(cache).Length.ToString(CultureInfo.InvariantCulture),
            corrupt.Bytes.ToString(CultureInfo.InvariantCulture)
        );
    }
}

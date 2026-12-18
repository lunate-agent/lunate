using System.Globalization;
using System.Net;
using System.Text;
using Microsoft.Extensions.AI;

namespace Lunate.Coding.Tests;

/// <summary>
/// The index behind <c>semantic_search</c>: a cache keyed by path and text digest, rebuilt on the
/// first search, reused while files are unchanged, and safe to delete or corrupt.
/// </summary>
public sealed class SemanticIndexTests
{
    private static readonly string[] Vocabulary = ["alpha", "beta"];

    [Fact]
    public async Task The_first_search_embeds_every_chunk_and_the_second_reuses_them()
    {
        using var fixture = new Fixture();
        File.WriteAllText(fixture.Workspace.File("a.txt"), "alpha one\n");
        File.WriteAllText(fixture.Workspace.File("b.txt"), "alpha two\n");
        var client = new RecordingEmbeddingsClient(Vocabulary);
        SemanticIndex index = fixture.Index(client);

        SemanticSearchResult first = await SearchAsync(index, client, "alpha");
        Assert.Single(client.ChunkRequests);
        SemanticSearchResult second = await SearchAsync(index, client, "alpha");

        // The second search embedded the query only: the chunks came from the cache.
        Assert.Single(client.ChunkRequests);
        Assert.Equal(
            [.. first.Hits.Select(hit => hit.Path)],
            [.. second.Hits.Select(hit => hit.Path)]
        );
    }

    [Fact]
    public async Task A_changed_file_is_re_embedded_and_the_rest_reused()
    {
        using var fixture = new Fixture();
        File.WriteAllText(fixture.Workspace.File("a.txt"), "alpha one\n");
        File.WriteAllText(fixture.Workspace.File("b.txt"), "alpha two\n");
        var client = new RecordingEmbeddingsClient(Vocabulary);
        SemanticIndex index = fixture.Index(client);

        await SearchAsync(index, client, "alpha");
        client.ChunkRequests.Clear();
        File.WriteAllText(fixture.Workspace.File("b.txt"), "beta changed\n");
        await SearchAsync(index, client, "alpha");

        Assert.Single(client.ChunkRequests);
        Assert.Equal(["beta changed"], client.ChunkRequests[0]);
    }

    [Fact]
    public async Task A_deleted_cache_is_rebuilt()
    {
        using var fixture = new Fixture();
        File.WriteAllText(fixture.Workspace.File("a.txt"), "alpha content\n");
        var client = new RecordingEmbeddingsClient(Vocabulary);
        SemanticIndex index = fixture.Index(client);

        await SearchAsync(index, client, "alpha");
        File.Delete(fixture.CacheFile);
        client.ChunkRequests.Clear();
        SemanticSearchResult result = await SearchAsync(index, client, "alpha");

        Assert.Single(client.ChunkRequests);
        Assert.Equal("a.txt", Assert.Single(result.Hits).Path);
    }

    [Fact]
    public async Task A_corrupt_cache_is_rebuilt_instead_of_failing()
    {
        using var fixture = new Fixture();
        File.WriteAllText(fixture.Workspace.File("a.txt"), "alpha content\n");
        Directory.CreateDirectory(Path.GetDirectoryName(fixture.CacheFile)!);
        File.WriteAllText(fixture.CacheFile, "{not sqlite");
        var client = new RecordingEmbeddingsClient(Vocabulary);
        SemanticIndex index = fixture.Index(client);

        SemanticSearchResult result = await SearchAsync(index, client, "alpha");

        Assert.Single(client.ChunkRequests);
        Assert.Equal("a.txt", Assert.Single(result.Hits).Path);
    }

    [Fact]
    public async Task A_chunk_over_the_input_limit_is_split_and_searchable()
    {
        using var fixture = new Fixture();
        const int limit = 40;
        List<string> lines =
        [
            .. Enumerable
                .Range(0, 40)
                .Select(index =>
                    $"line {index.ToString(CultureInfo.InvariantCulture)} {new string('x', 80)}"
                ),
        ];
        lines[30] = "alpha beyond the first chunk";
        File.WriteAllText(fixture.Workspace.File("big.txt"), string.Join('\n', lines));
        var client = new BudgetEmbeddingsClient(Vocabulary, limit);
        SemanticIndex index = fixture.Index(client, limit);

        SemanticSearchResult result = await SearchAsync(index, client, "alpha");

        Assert.Empty(result.Skipped);
        Assert.Contains(result.Hits, hit => hit.Path == "big.txt" && hit.StartLine > 1);
        Assert.NotEmpty(client.ChunkRequests);
        Assert.All(client.ChunkRequests, inputs =>
            Assert.All(inputs, text =>
                Assert.True(
                    SemanticIndex.EstimatedTokens(text) <= limit,
                    string.Create(
                        CultureInfo.InvariantCulture,
                        $"chunk was {SemanticIndex.EstimatedTokens(text)} estimated tokens"
                    )
                )
            )
        );
    }

    [Fact]
    public void A_single_line_over_the_input_limit_is_split()
    {
        using var fixture = new Fixture();
        const int limit = 20;
        string line = new string('a', 200) + "alpha" + new string('b', 200);
        File.WriteAllText(fixture.Workspace.File("long.txt"), line);

        (List<SemanticIndex.ChunkSource> sources, _) = fixture
            .Index(new RecordingEmbeddingsClient(Vocabulary), limit)
            .CollectSources(CancellationToken.None);

        Assert.True(sources.Count > 1);
        Assert.All(sources, source =>
        {
            Assert.Equal(1, source.StartLine);
            Assert.Equal(1, source.EndLine);
            Assert.True(
                SemanticIndex.EstimatedTokens(source.Text) <= limit,
                string.Create(
                    CultureInfo.InvariantCulture,
                    $"chunk was {SemanticIndex.EstimatedTokens(source.Text)} estimated tokens"
                )
            );
        });
        Assert.Equal(line, string.Concat(sources.Select(source => source.Text)));
    }

    [Fact]
    public async Task A_cache_built_with_one_limit_is_rebuilt_when_the_limit_changes()
    {
        using var fixture = new Fixture();
        File.WriteAllText(fixture.Workspace.File("a.txt"), "alpha content\n");
        var client = new RecordingEmbeddingsClient(Vocabulary);

        await SearchAsync(fixture.Index(client, 4_096), client, "alpha");
        client.ChunkRequests.Clear();
        await SearchAsync(fixture.Index(client, 4_096), client, "alpha");
        Assert.Empty(client.ChunkRequests);

        await SearchAsync(fixture.Index(client, 8_192), client, "alpha");
        Assert.Single(client.ChunkRequests);
    }

    [Fact]
    public async Task A_chunk_that_still_fails_is_skipped_with_its_path_and_the_rest_searchable()
    {
        using var fixture = new Fixture();
        File.WriteAllText(fixture.Workspace.File("poison.txt"), "alpha poison\n");
        File.WriteAllText(fixture.Workspace.File("good.txt"), "alpha good\n");
        var client = new PoisonEmbeddingsClient(Vocabulary);
        SemanticIndex index = fixture.Index(client, 4_096);

        SemanticSearchResult result = await SearchAsync(index, client, "alpha");

        Assert.Contains(result.Hits, hit => hit.Path == "good.txt");
        SemanticSkip skip = Assert.Single(result.Skipped);
        Assert.Equal("poison.txt", skip.Path);
        Assert.Contains("maximum input length", skip.Reason, StringComparison.Ordinal);
    }

    [Fact]
    public async Task Ignored_binary_and_oversized_files_are_not_indexed()
    {
        using var fixture = new Fixture();
        File.WriteAllText(fixture.Workspace.File(".gitignore"), "bin/\n");
        Directory.CreateDirectory(fixture.Workspace.File("bin"));
        File.WriteAllText(fixture.Workspace.File("bin/skip.txt"), "alpha\n");
        File.WriteAllBytes(fixture.Workspace.File("blob.bin"), [.. "alpha"u8, 0, .. "tail"u8]);
        File.WriteAllText(fixture.Workspace.File("keep.txt"), "alpha\n");
        var client = new RecordingEmbeddingsClient(Vocabulary);
        SemanticIndex index = fixture.Index(client);

        SemanticSearchResult result = await SearchAsync(index, client, "alpha");

        Assert.Equal("keep.txt", Assert.Single(result.Hits).Path);
    }

    [Fact]
    public void A_markdown_section_is_one_chunk_and_keeps_its_scenarios()
    {
        using var fixture = new Fixture();
        var lines = new List<string>
        {
            "# Index notes",
            "",
            "Intro paragraph.",
            "",
            "## Requirements",
            "",
            "### Requirement: Alpha",
            "",
        };
        for (var index = 0; index < 50; index++)
        {
            lines.Add($"Alpha body line {index.ToString(CultureInfo.InvariantCulture)}.");
        }

        lines.AddRange([
            "",
            "#### Scenario: First",
            "",
            "- **GIVEN** alpha one",
            "",
            "#### Scenario: Second",
            "",
            "- **GIVEN** alpha two",
            "",
            "## Other",
            "",
            "Tail.",
        ]);
        File.WriteAllLines(fixture.Workspace.File("notes.md"), lines);

        (List<SemanticIndex.ChunkSource> sources, SemanticIndexCap? cap) = fixture
            .Index(new RecordingEmbeddingsClient(Vocabulary))
            .CollectSources(CancellationToken.None);

        Assert.Null(cap);
        SemanticIndex.ChunkSource requirement = Assert.Single(sources, source =>
            source.Text.StartsWith("### Requirement: Alpha", StringComparison.Ordinal)
        );

        // The requirement's 50 body lines and both level-4 scenarios are one chunk, never split.
        Assert.Contains("GIVEN** alpha one", requirement.Text, StringComparison.Ordinal);
        Assert.Contains("GIVEN** alpha two", requirement.Text, StringComparison.Ordinal);
        Assert.DoesNotContain(sources, source =>
            source.Text.StartsWith("#### Scenario", StringComparison.Ordinal)
        );
        Assert.True(requirement.EndLine - requirement.StartLine > SemanticIndex.ChunkLines);

        // The sections cover the document whole: every non-blank line is inside a chunk.
        foreach (string line in lines.Where(line => !string.IsNullOrWhiteSpace(line)))
        {
            Assert.Contains(sources, source =>
                source.Text.Contains(line, StringComparison.Ordinal)
            );
        }
    }

    [Fact]
    public void A_heading_indented_by_up_to_three_spaces_starts_its_own_section()
    {
        using var fixture = new Fixture();
        File.WriteAllLines(
            fixture.Workspace.File("notes.md"),
            [
                "## Shell",
                "",
                "Body.",
                "",
                " # One space",
                "",
                "Body.",
                "",
                "  ## Two spaces",
                "",
                "Body.",
                "",
                "   ### Three spaces",
                "",
                "Body.",
                "",
                "    # indented code, not a heading",
                "",
                "    still code.",
                "",
            ]
        );

        (List<SemanticIndex.ChunkSource> sources, _) = fixture
            .Index(new RecordingEmbeddingsClient(Vocabulary))
            .CollectSources(CancellationToken.None);

        // Each of the three indents Markdown allows starts a section of its own.
        Assert.Collection(
            sources,
            source => Assert.StartsWith("## Shell", source.Text, StringComparison.Ordinal),
            source => Assert.StartsWith(" # One space", source.Text, StringComparison.Ordinal),
            source => Assert.StartsWith("  ## Two spaces", source.Text, StringComparison.Ordinal),
            source =>
            {
                Assert.StartsWith("   ### Three spaces", source.Text, StringComparison.Ordinal);

                // Four spaces is an indented code block, whose `#` line stays content.
                Assert.Contains(
                    "    # indented code, not a heading",
                    source.Text,
                    StringComparison.Ordinal
                );
                Assert.Contains("    still code.", source.Text, StringComparison.Ordinal);
            }
        );
    }

    [Fact]
    public void A_heading_inside_a_fenced_block_starts_no_section()
    {
        using var fixture = new Fixture();
        File.WriteAllLines(
            fixture.Workspace.File("notes.md"),
            [
                "## Shell",
                "",
                "```bash",
                "# not a heading, a comment",
                "```",
                "",
                "## Next",
                "",
                "Body.",
            ]
        );

        (List<SemanticIndex.ChunkSource> sources, _) = fixture
            .Index(new RecordingEmbeddingsClient(Vocabulary))
            .CollectSources(CancellationToken.None);

        SemanticIndex.ChunkSource shell = Assert.Single(sources, source =>
            source.Text.StartsWith("## Shell", StringComparison.Ordinal)
        );

        Assert.Contains("# not a heading, a comment", shell.Text, StringComparison.Ordinal);
        Assert.Contains("```", shell.Text, StringComparison.Ordinal);
        Assert.Equal(2, sources.Count);
    }

    [Fact]
    public void An_indented_fence_like_line_opens_no_fence_and_the_heading_after_it_starts_a_section()
    {
        using var fixture = new Fixture();
        File.WriteAllLines(
            fixture.Workspace.File("notes.md"),
            [
                "## Shell",
                "",
                "Body.",
                "",
                "   ```bash",
                "   # still a comment, not a heading",
                "   ```",
                "",
                "Indented code, which shows a fence-like line:",
                "",
                "    ```",
                "    # indented code, not a heading either",
                "",
                "## Next",
                "",
                "Body.",
            ]
        );

        (List<SemanticIndex.ChunkSource> sources, _) = fixture
            .Index(new RecordingEmbeddingsClient(Vocabulary))
            .CollectSources(CancellationToken.None);

        SemanticIndex.ChunkSource shell = Assert.Single(sources, source =>
            source.Text.StartsWith("## Shell", StringComparison.Ordinal)
        );

        // Three spaces is a fence: its `#` line is a comment and stays in the section's text.
        Assert.Contains("# still a comment, not a heading", shell.Text, StringComparison.Ordinal);

        // Four spaces is indented code: the fence-like line opens nothing, so the unpaired opener
        // cannot leave a fence open and the next real heading still starts a section of its own.
        Assert.DoesNotContain(sources, source =>
            source.Text.StartsWith("# still a comment", StringComparison.Ordinal)
        );
        SemanticIndex.ChunkSource next = Assert.Single(sources, source =>
            source.Text.StartsWith("## Next", StringComparison.Ordinal)
        );
        Assert.Equal(2, sources.Count);
        Assert.Contains("Body.", next.Text, StringComparison.Ordinal);
    }

    [Fact]
    public void A_fence_indented_past_its_list_items_margin_is_code_and_swallows_no_heading()
    {
        using var fixture = new Fixture();
        File.WriteAllLines(
            fixture.Workspace.File("notes.md"),
            [
                "## Install",
                "",
                "1. Run the installer:",
                "",
                "       ```",
                "       # indented code past the item's margin, not a heading",
                "",
                "## Next",
                "",
                "Body.",
            ]
        );

        (List<SemanticIndex.ChunkSource> sources, _) = fixture
            .Index(new RecordingEmbeddingsClient(Vocabulary))
            .CollectSources(CancellationToken.None);

        Assert.Equal(2, sources.Count);
        Assert.StartsWith("## Next", sources[1].Text, StringComparison.Ordinal);
    }

    [Fact]
    public void A_fence_like_content_line_closes_nothing_and_the_heading_after_it_stays_content()
    {
        using var fixture = new Fixture();
        File.WriteAllLines(
            fixture.Workspace.File("notes.md"),
            [
                "## Shell",
                "",
                "```bash",
                "echo one",
                "```not-a-closer",
                "# still a comment, not a heading",
                "~~~",
                "```x```",
                "echo two",
                "```",
                "",
                "## Next",
                "",
                "Body.",
            ]
        );

        (List<SemanticIndex.ChunkSource> sources, _) = fixture
            .Index(new RecordingEmbeddingsClient(Vocabulary))
            .CollectSources(CancellationToken.None);

        SemanticIndex.ChunkSource shell = Assert.Single(sources, source =>
            source.Text.StartsWith("## Shell", StringComparison.Ordinal)
        );

        Assert.Contains("```not-a-closer", shell.Text, StringComparison.Ordinal);
        Assert.Contains("# still a comment, not a heading", shell.Text, StringComparison.Ordinal);
        Assert.Contains("~~~", shell.Text, StringComparison.Ordinal);
        Assert.Contains("```x```", shell.Text, StringComparison.Ordinal);
        Assert.DoesNotContain(sources, source =>
            source.Text.StartsWith("# still a comment", StringComparison.Ordinal)
        );
        Assert.Equal(2, sources.Count);
    }

    [Fact]
    public void A_closing_fence_is_at_least_as_long_as_the_one_that_opened_it()
    {
        using var fixture = new Fixture();
        File.WriteAllLines(
            fixture.Workspace.File("notes.md"),
            [
                "## Nested",
                "",
                "````markdown",
                "```bash",
                "# still a comment, not a heading",
                "```",
                "````",
                "",
                "## Next",
                "",
                "Body.",
            ]
        );

        (List<SemanticIndex.ChunkSource> sources, _) = fixture
            .Index(new RecordingEmbeddingsClient(Vocabulary))
            .CollectSources(CancellationToken.None);

        SemanticIndex.ChunkSource nested = Assert.Single(sources, source =>
            source.Text.StartsWith("## Nested", StringComparison.Ordinal)
        );

        Assert.Contains("# still a comment, not a heading", nested.Text, StringComparison.Ordinal);
        Assert.DoesNotContain(sources, source =>
            source.Text.StartsWith("# still a comment", StringComparison.Ordinal)
        );
        Assert.Equal(2, sources.Count);
    }

    [Fact]
    public void A_fence_in_a_list_item_closes_on_its_own_marker_at_its_own_indent()
    {
        using var fixture = new Fixture();
        File.WriteAllLines(
            fixture.Workspace.File("notes.md"),
            [
                "## Install",
                "",
                "1. Run the installer:",
                "",
                "   ```bash",
                "# still a comment, not a heading",
                "   ```",
                "",
                "2. Done.",
                "",
                "## Next",
                "",
                "Body.",
            ]
        );

        (List<SemanticIndex.ChunkSource> sources, _) = fixture
            .Index(new RecordingEmbeddingsClient(Vocabulary))
            .CollectSources(CancellationToken.None);

        SemanticIndex.ChunkSource install = Assert.Single(sources, source =>
            source.Text.StartsWith("## Install", StringComparison.Ordinal)
        );

        Assert.Contains("# still a comment, not a heading", install.Text, StringComparison.Ordinal);
        Assert.DoesNotContain(sources, source =>
            source.Text.StartsWith("# still a comment", StringComparison.Ordinal)
        );
        Assert.Equal(2, sources.Count);
    }

    [Fact]
    public void Markdown_has_its_own_chunk_budget_beside_the_two_thousand_for_other_files()
    {
        using var fixture = new Fixture();
        var markdown = new StringBuilder();
        for (var index = 0; index <= SemanticIndex.MaxChunks; index++)
        {
            markdown
                .Append("## Section ")
                .Append(index.ToString(CultureInfo.InvariantCulture))
                .Append('\n')
                .Append('\n')
                .Append("Alpha body.\n")
                .Append('\n');
        }

        File.WriteAllText(fixture.Workspace.File("a.md"), markdown.ToString());
        var code = new StringBuilder();
        for (
            var line = 0;
            line < ((SemanticIndex.MaxChunks + 1) * SemanticIndex.ChunkLines);
            line++
        )
        {
            code.Append('a').Append('\n');
        }

        File.WriteAllText(fixture.Workspace.File("z.txt"), code.ToString());

        (List<SemanticIndex.ChunkSource> sources, SemanticIndexCap? cap) = fixture
            .Index(new RecordingEmbeddingsClient(Vocabulary))
            .CollectSources(CancellationToken.None);

        Assert.NotNull(cap);
        Assert.Equal(SemanticIndex.MaxChunks + 1, sources.Count(source => source.Path == "a.md"));
        Assert.Equal(SemanticIndex.MaxChunks, sources.Count(source => source.Path == "z.txt"));
    }

    [Fact]
    public void The_repositorys_markdown_fits_its_own_budget_and_is_indexed_whole()
    {
        string root = TestPaths.RepositoryRoot;
        SemanticIndex index = new(
            root,
            Path.Combine(Path.GetTempPath(), "lunate-doc-search-index.json"),
            "fake/embed"
        );

        (List<SemanticIndex.ChunkSource> sources, _) = index.CollectSources(CancellationToken.None);

        HashSet<string> markdown = new(
            FileIndex
                .VisibleEntries(new SystemWorkspaceFiles(root))
                .Where(entry =>
                    !entry.IsDirectory
                    && entry.Path.EndsWith(".md", StringComparison.OrdinalIgnoreCase)
                )
                .Select(entry => entry.Path),
            StringComparer.Ordinal
        );
        HashSet<string> indexed = new(
            sources
                .Where(source => source.Path.EndsWith(".md", StringComparison.OrdinalIgnoreCase))
                .Select(source => source.Path),
            StringComparer.Ordinal
        );

        Assert.Equal(markdown, indexed);
        Assert.True(
            sources.Count(source => source.Path.EndsWith(".md", StringComparison.OrdinalIgnoreCase))
                > SemanticIndex.MaxChunks
        );
    }

    [Fact]
    public async Task The_warm_up_builds_the_index_before_any_search()
    {
        using var fixture = new Fixture();
        File.WriteAllText(fixture.Workspace.File("a.txt"), "alpha one\n");
        File.WriteAllText(fixture.Workspace.File("b.txt"), "alpha two\n");
        var client = new RecordingEmbeddingsClient(Vocabulary);
        SemanticIndex index = fixture.Index(client);

        await index.WarmAsync(client, onUsage: null, CancellationToken.None);

        // The warm-up embedded every chunk and wrote the cache; no search had to ask for it.
        Assert.Single(client.ChunkRequests);
        Assert.True(File.Exists(fixture.CacheFile));

        SemanticSearchResult result = await SearchAsync(index, client, "alpha");

        // The search embedded only the query: the chunks came from the warm-up's cache.
        Assert.Single(client.ChunkRequests);
        Assert.Equal(2, result.Hits.Count);
        Assert.Null(result.Progress);
    }

    [Fact]
    public async Task A_search_while_warming_answers_from_the_ready_chunks_and_reports_progress()
    {
        using var fixture = new Fixture();
        for (var file = 0; file <= SemanticIndex.BatchSize; file++)
        {
            File.WriteAllText(
                fixture.Workspace.File(
                    string.Create(CultureInfo.InvariantCulture, $"f{file:D3}.txt")
                ),
                string.Create(CultureInfo.InvariantCulture, $"alpha {file}\n")
            );
        }

        var client = new GatedEmbeddingsClient(Vocabulary);
        SemanticIndex index = fixture.Index(client);

        Task warm = index.WarmAsync(client, onUsage: null, CancellationToken.None);
        // The second batch is blocked, which means the first one is embedded and published.
        await client.SecondBatchStarted.Task.WaitAsync(
            WaitBudgets.InProcess,
            TestContext.Current.CancellationToken
        );

        SemanticSearchResult result = await index.SearchAsync(
            client,
            "alpha",
            maxResults: 100,
            onUsage: null,
            CancellationToken.None
        );

        // The search did not wait: it ranked the first batch and said how far the index had got.
        Assert.NotNull(result.Progress);
        Assert.Equal(SemanticIndex.BatchSize, result.Progress!.Embedded);
        Assert.Equal(SemanticIndex.BatchSize + 1, result.Progress.Total);
        Assert.Equal(SemanticIndex.BatchSize, result.Hits.Count);

        client.Release();
        await warm;

        SemanticSearchResult complete = await index.SearchAsync(
            client,
            "alpha",
            maxResults: 100,
            onUsage: null,
            CancellationToken.None
        );
        Assert.Null(complete.Progress);
        Assert.Equal(SemanticIndex.BatchSize + 1, complete.Hits.Count);
    }

    [Fact]
    public async Task A_failed_warm_up_is_silent_and_the_next_search_rebuilds()
    {
        using var fixture = new Fixture();
        File.WriteAllText(fixture.Workspace.File("a.txt"), "alpha content\n");
        var client = new TransientFailureEmbeddingsClient(Vocabulary);
        SemanticIndex index = fixture.Index(client);

        await index
            .WarmAsync(client, onUsage: null, CancellationToken.None)
            .WaitAsync(WaitBudgets.InProcess, TestContext.Current.CancellationToken);

        // A failed warm-up wrote no cache and threw nothing at the session.
        Assert.False(File.Exists(fixture.CacheFile));
        Assert.Equal(1, client.Failures);

        SemanticSearchResult result = await SearchAsync(index, client, "alpha");

        // The next search rebuilt synchronously: the failed batch, then the retried one.
        Assert.Equal("a.txt", Assert.Single(result.Hits).Path);
        Assert.Single(client.ChunkRequests);
        Assert.True(File.Exists(fixture.CacheFile));
    }

    [Fact]
    public void The_code_chunk_cap_is_the_configured_setting_and_markdown_keeps_its_budget()
    {
        using var fixture = new Fixture();
        File.WriteAllText(fixture.Workspace.File("a.md"), "## One\n\nalpha\n\n## Two\n\nbeta\n");
        File.WriteAllLines(
            fixture.Workspace.File("code.txt"),
            [.. Enumerable.Range(0, SemanticIndex.ChunkLines * 3).Select(_ => "alpha filler line")]
        );
        File.WriteAllText(fixture.Workspace.File("z.txt"), "alpha beyond the cap\n");

        (List<SemanticIndex.ChunkSource> sources, SemanticIndexCap? cap) = new SemanticIndex(
            fixture.Workspace.Root,
            fixture.CacheFile,
            "fake/embed",
            maxChunks: 1
        ).CollectSources(CancellationToken.None);

        // The setting bounds the code file, the later file is skipped, and Markdown keeps its own
        // budget rather than the code setting.
        Assert.Equal(2, sources.Count(source => source.Path == "a.md"));
        Assert.Equal(1, sources.Count(source => source.Path == "code.txt"));
        Assert.DoesNotContain(sources, source => source.Path == "z.txt");
        Assert.NotNull(cap);
        Assert.Equal(1, cap.CodeChunks);
        Assert.Equal(0, cap.MarkdownChunks);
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

    private sealed class Fixture : IDisposable
    {
        private readonly List<SemanticIndex> _indices = [];

        internal TempDirectory Workspace { get; } = new();

        internal TempDirectory Cache { get; } = new();

        internal string CacheFile => Path.Combine(Cache.Root, "index.sqlite");

        internal SemanticIndex Index(
            IEmbeddingsClient client,
            int inputTokenLimit = SemanticIndex.DefaultInputTokenLimit,
            int maxChunks = SemanticSearchSettings.DefaultMaxChunks
        )
        {
            var index = new SemanticIndex(
                Workspace.Root,
                CacheFile,
                client.ModelId,
                inputTokenLimit,
                maxChunks
            );
            _indices.Add(index);
            return index;
        }

        public void Dispose()
        {
            foreach (SemanticIndex index in _indices)
            {
                index.Dispose();
            }

            Cache.Dispose();
            Workspace.Dispose();
        }
    }

    /// <summary>
    /// A deterministic fake: one keyword-count vector per input. It records the inputs of every
    /// non-query request, so a test can tell a re-embed from a cache hit.
    /// </summary>
    private class RecordingEmbeddingsClient : IEmbeddingsClient
    {
        private readonly string[] _vocabulary;

        public RecordingEmbeddingsClient(string[] vocabulary) => _vocabulary = vocabulary;

        public virtual string ModelId => "fake/embed";

        public List<IReadOnlyList<string>> ChunkRequests { get; } = [];

        public virtual Task<EmbeddingsResponse> EmbedAsync(
            IReadOnlyList<string> inputs,
            CancellationToken cancellationToken
        )
        {
            if (!(inputs.Count == 1 && inputs[0] is "alpha" or "beta"))
            {
                ChunkRequests.Add(inputs);
            }

            return Task.FromResult(Vectors(inputs));
        }

        protected EmbeddingsResponse Vectors(IReadOnlyList<string> inputs) =>
            new(
                [
                    .. inputs.Select(text =>
                        _vocabulary
                            .Select(word =>
                                (float)
                                    text.Split([' ', '\n'], StringSplitOptions.RemoveEmptyEntries)
                                        .Count(token =>
                                            token.Contains(word, StringComparison.OrdinalIgnoreCase)
                                        )
                            )
                            .ToArray()
                    ),
                ],
                Usage: null
            );
    }

    /// <summary>
    /// A fake whose second chunk batch blocks until the test releases it, so a search can run while
    /// the warm-up is still embedding. Query embeddings never block.
    /// </summary>
    private sealed class GatedEmbeddingsClient(string[] vocabulary)
        : RecordingEmbeddingsClient(vocabulary)
    {
        private readonly SemaphoreSlim _release = new(0);
        private int _batches;

        public TaskCompletionSource SecondBatchStarted { get; } =
            new(TaskCreationOptions.RunContinuationsAsynchronously);

        public void Release() => _release.Release();

        public override async Task<EmbeddingsResponse> EmbedAsync(
            IReadOnlyList<string> inputs,
            CancellationToken cancellationToken
        )
        {
            if (!(inputs.Count == 1 && inputs[0] is "alpha" or "beta"))
            {
                if (Interlocked.Increment(ref _batches) >= 2)
                {
                    SecondBatchStarted.TrySetResult();
                    await _release.WaitAsync(cancellationToken);
                }
            }

            return await base.EmbedAsync(inputs, cancellationToken);
        }
    }

    /// <summary>A fake whose first chunk batch fails the way a provider outage does.</summary>
    private sealed class TransientFailureEmbeddingsClient(string[] vocabulary)
        : RecordingEmbeddingsClient(vocabulary)
    {
        private int _chunkBatches;

        public int Failures { get; private set; }

        public override Task<EmbeddingsResponse> EmbedAsync(
            IReadOnlyList<string> inputs,
            CancellationToken cancellationToken
        )
        {
            if (!(inputs.Count == 1 && inputs[0] is "alpha" or "beta"))
            {
                if (Interlocked.Increment(ref _chunkBatches) == 1)
                {
                    Failures++;
                    throw new HttpRequestException(
                        "the embeddings endpoint is unavailable",
                        null,
                        HttpStatusCode.ServiceUnavailable
                    );
                }
            }

            return base.EmbedAsync(inputs, cancellationToken);
        }
    }

    /// <summary>A fake that rejects any input over its own token budget.</summary>
    private sealed class BudgetEmbeddingsClient(string[] vocabulary, int limit)
        : RecordingEmbeddingsClient(vocabulary)
    {
        public override Task<EmbeddingsResponse> EmbedAsync(
            IReadOnlyList<string> inputs,
            CancellationToken cancellationToken
        )
        {
            Assert.All(inputs, text =>
                Assert.True(
                    SemanticIndex.EstimatedTokens(text) <= limit,
                    string.Create(
                        CultureInfo.InvariantCulture,
                        $"sent {SemanticIndex.EstimatedTokens(text)} estimated tokens over a {limit.ToString(CultureInfo.InvariantCulture)}-token limit"
                    )
                )
            );
            return base.EmbedAsync(inputs, cancellationToken);
        }
    }

    /// <summary>A fake that answers 400 input-length for every input naming a poison chunk.</summary>
    private sealed class PoisonEmbeddingsClient(string[] vocabulary)
        : RecordingEmbeddingsClient(vocabulary)
    {
        public override Task<EmbeddingsResponse> EmbedAsync(
            IReadOnlyList<string> inputs,
            CancellationToken cancellationToken
        )
        {
            if (inputs.Any(text => text.Contains("poison", StringComparison.Ordinal)))
            {
                throw new HttpRequestException(
                    "Invalid 'input[0]': maximum input length is 8192 tokens.",
                    null,
                    HttpStatusCode.BadRequest
                );
            }

            return base.EmbedAsync(inputs, cancellationToken);
        }
    }
}

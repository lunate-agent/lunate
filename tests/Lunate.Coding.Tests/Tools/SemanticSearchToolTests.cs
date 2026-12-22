using System.Globalization;
using System.Net;
using System.Text;
using System.Text.Json;
using Lunate.Agent;
using Microsoft.Extensions.AI;

namespace Lunate.Coding.Tests;

/// <summary>
/// The optional <c>semantic_search</c> tool over a fake embeddings client: ranking, caps, argument
/// validation, the empty workspace and the provider failure. The fake's vectors count keyword
/// occurrences, so similarity is deterministic and no network is involved.
/// </summary>
public sealed class SemanticSearchToolTests
{
    private static readonly string[] Vocabulary = ["alpha", "beta"];

    [Fact]
    public void Tool_shape_is_pinned()
    {
        using var fixture = new Fixture();
        SemanticSearchTool tool = fixture.Tool(new KeywordEmbeddingsClient(Vocabulary));

        Assert.Equal("semantic_search", tool.Name);
        Assert.Equal(ToolRisk.ReadOnly, tool.Risk);
        JsonElement schema = tool.ParametersSchema;
        Assert.Contains(schema.GetProperty("required").EnumerateArray(), element =>
            element.GetString() == "query"
        );
        Assert.True(schema.GetProperty("properties").TryGetProperty("max_results", out _));
    }

    [Fact]
    public async Task Hits_are_ranked_by_similarity_with_paths_lines_and_snippets()
    {
        using var fixture = new Fixture();
        File.WriteAllText(fixture.Workspace.File("a.txt"), Lines(40, 3, "alpha alpha"));
        File.WriteAllText(fixture.Workspace.File("b.txt"), Lines(40, 11, "alpha"));
        SemanticSearchTool tool = fixture.Tool(new KeywordEmbeddingsClient(Vocabulary));

        ToolResult result = await RunAsync(tool, """{"query":"alpha"}""");

        Assert.False(result.IsError);
        string[] lines = result.Output.Split('\n');
        Assert.Equal("query: alpha", lines[0]);
        Assert.StartsWith("1. a.txt:1-40", lines[1], StringComparison.Ordinal);
        Assert.Contains("alpha alpha", lines[1], StringComparison.Ordinal);
        Assert.StartsWith("2. b.txt:1-40", lines[2], StringComparison.Ordinal);
    }

    [Fact]
    public async Task The_result_count_is_capped_with_a_marker()
    {
        using var fixture = new Fixture();
        for (var index = 0; index < 3; index++)
        {
            File.WriteAllText(fixture.Workspace.File($"f{index}.txt"), "alpha\n");
        }

        SemanticSearchTool tool = fixture.Tool(new KeywordEmbeddingsClient(Vocabulary));
        ToolResult result = await RunAsync(tool, """{"query":"alpha","max_results":2}""");

        Assert.False(result.IsError);
        string[] lines = result.Output.Split('\n');
        Assert.StartsWith("1. ", lines[1], StringComparison.Ordinal);
        Assert.StartsWith("2. ", lines[2], StringComparison.Ordinal);
        Assert.Contains("more matching regions", lines[3], StringComparison.Ordinal);
        Assert.Equal(4, lines.Length);
    }

    [Fact]
    public async Task A_query_longer_than_the_byte_cap_is_cut_with_a_marker()
    {
        using var fixture = new Fixture();
        File.WriteAllText(fixture.Workspace.File("a.txt"), "alpha\n");
        SemanticSearchTool tool = fixture.Tool(new KeywordEmbeddingsClient(Vocabulary));
        string arguments = JsonSerializer.Serialize(new { query = new string('a', 20_000) });

        ToolResult result = await RunAsync(tool, arguments);

        Assert.False(result.IsError);
        Assert.True(
            Encoding.UTF8.GetByteCount(result.Output) <= SemanticSearchTool.MaxOutputBytes,
            string.Create(
                CultureInfo.InvariantCulture,
                $"output was {Encoding.UTF8.GetByteCount(result.Output)} bytes"
            )
        );
        Assert.Contains("capped at", result.Output, StringComparison.Ordinal);
    }

    [Fact]
    public async Task The_no_hit_result_is_bounded_with_a_marker()
    {
        using var fixture = new Fixture();
        SemanticSearchTool tool = fixture.Tool(new KeywordEmbeddingsClient(Vocabulary));
        string arguments = JsonSerializer.Serialize(new { query = new string('a', 20_000) });

        ToolResult result = await RunAsync(tool, arguments);

        Assert.False(result.IsError);
        Assert.True(
            Encoding.UTF8.GetByteCount(result.Output) <= SemanticSearchTool.MaxOutputBytes,
            string.Create(
                CultureInfo.InvariantCulture,
                $"output was {Encoding.UTF8.GetByteCount(result.Output)} bytes"
            )
        );
        Assert.Contains("capped at", result.Output, StringComparison.Ordinal);
    }

    [Fact]
    public void Hits_that_each_fit_are_still_bounded_by_the_total_byte_cap()
    {
        SemanticSearchResult result = new(
            [
                .. Enumerable
                    .Range(0, 50)
                    .Select(index => new SemanticHit(
                        new string('p', 180) + $"-{index}.txt",
                        1,
                        40,
                        new string('a', 160),
                        1.0
                    )),
            ],
            Truncated: false,
            IndexCap: null,
            Skipped: []
        );

        string output = SemanticSearchTool.Render("alpha", result);

        Assert.True(
            Encoding.UTF8.GetByteCount(output) <= SemanticSearchTool.MaxOutputBytes,
            string.Create(
                CultureInfo.InvariantCulture,
                $"output was {Encoding.UTF8.GetByteCount(output)} bytes"
            )
        );
        Assert.Contains("capped at", output, StringComparison.Ordinal);
    }

    [Fact]
    public void The_index_cap_marker_names_the_setting_and_says_the_index_is_incomplete()
    {
        SemanticSearchResult result = new(
            [new SemanticHit("a.txt", 1, 40, "alpha", 1.0)],
            Truncated: false,
            IndexCap: new SemanticIndexCap(CodeChunks: 7, MarkdownChunks: 0),
            Skipped: []
        );

        string output = SemanticSearchTool.Render("alpha", result);

        Assert.Contains("capped at 7 code chunks", output, StringComparison.Ordinal);
        Assert.Contains("tools.semanticSearch.maxChunks", output, StringComparison.Ordinal);
        Assert.Contains("part of the workspace is not indexed", output, StringComparison.Ordinal);
    }

    [Fact]
    public void The_markdown_cap_marker_names_the_markdown_budget()
    {
        SemanticSearchResult result = new(
            [new SemanticHit("a.md", 1, 40, "alpha", 1.0)],
            Truncated: false,
            IndexCap: new SemanticIndexCap(CodeChunks: 0, MarkdownChunks: 20_000),
            Skipped: []
        );

        string output = SemanticSearchTool.Render("alpha", result);

        Assert.Contains("capped at 20000 Markdown chunks", output, StringComparison.Ordinal);
        Assert.Contains("part of the workspace is not indexed", output, StringComparison.Ordinal);
    }

    [Fact]
    public void A_warming_result_reports_progress_instead_of_the_no_files_result()
    {
        SemanticSearchResult result = new(
            [new SemanticHit("a.txt", 1, 40, "alpha", 1.0)],
            Truncated: false,
            IndexCap: null,
            Skipped: [],
            Progress: new SemanticIndexProgress(Embedded: 3, Total: 10)
        );

        string output = SemanticSearchTool.Render("alpha", result);

        Assert.Contains(
            "index still warming: 3 of 10 chunks embedded",
            output,
            StringComparison.Ordinal
        );
        Assert.Contains("a.txt:1-40", output, StringComparison.Ordinal);
    }

    [Fact]
    public void A_warming_result_with_no_hit_yet_says_so_and_keeps_the_progress()
    {
        SemanticSearchResult result = new(
            [],
            Truncated: false,
            IndexCap: null,
            Skipped: [],
            Progress: new SemanticIndexProgress(Embedded: 4, Total: null)
        );

        string output = SemanticSearchTool.Render("alpha", result);

        Assert.Contains("4 chunks embedded so far", output, StringComparison.Ordinal);
        Assert.Contains("no region is close enough yet", output, StringComparison.Ordinal);
        Assert.DoesNotContain("No indexed files match", output, StringComparison.Ordinal);
    }

    [Theory]
    [InlineData("""{"query":""}""", "non-empty string")]
    [InlineData("""{"q":"alpha"}""", "accepted: query, max_results")]
    [InlineData("""{"query":"alpha","max_results":0}""", ">= 1")]
    public async Task Bad_arguments_are_refused_with_guidance(string arguments, string expected)
    {
        using var fixture = new Fixture();
        var client = new KeywordEmbeddingsClient(Vocabulary);
        SemanticSearchTool tool = fixture.Tool(client);

        ToolResult result = await RunAsync(tool, arguments);

        Assert.True(result.IsError);
        Assert.Contains(expected, result.Output, StringComparison.Ordinal);
        Assert.Empty(client.Requests);
    }

    [Fact]
    public async Task An_empty_workspace_is_a_result_not_an_error()
    {
        using var fixture = new Fixture();
        var client = new KeywordEmbeddingsClient(Vocabulary);
        SemanticSearchTool tool = fixture.Tool(client);

        ToolResult result = await RunAsync(tool, """{"query":"alpha"}""");

        Assert.False(result.IsError);
        Assert.Contains("No indexed files match", result.Output, StringComparison.Ordinal);
        Assert.Empty(client.Requests);
    }

    [Fact]
    public async Task A_provider_failure_names_the_profile_and_the_model()
    {
        using var fixture = new Fixture();
        File.WriteAllText(fixture.Workspace.File("a.txt"), "alpha\n");
        SemanticSearchTool tool = fixture.Tool(new ThrowingEmbeddingsClient());

        ToolResult result = await RunAsync(tool, """{"query":"alpha"}""");

        Assert.True(result.IsError);
        Assert.Contains("embedding-profile", result.Output, StringComparison.Ordinal);
        Assert.Contains("fake/embed", result.Output, StringComparison.Ordinal);
        Assert.Contains("grep", result.Output, StringComparison.Ordinal);
    }

    [Fact]
    public async Task A_chunk_that_still_fails_is_reported_as_a_skip_with_its_path()
    {
        using var fixture = new Fixture();
        File.WriteAllText(fixture.Workspace.File("poison.txt"), "alpha poison\n");
        File.WriteAllText(fixture.Workspace.File("good.txt"), "alpha good\n");
        SemanticSearchTool tool = fixture.Tool(new PoisonEmbeddingsClient(Vocabulary));

        ToolResult result = await RunAsync(tool, """{"query":"alpha"}""");

        Assert.False(result.IsError);
        Assert.Contains("good.txt", result.Output, StringComparison.Ordinal);
        Assert.Contains("skipped:", result.Output, StringComparison.Ordinal);
        Assert.Contains("poison.txt", result.Output, StringComparison.Ordinal);
        Assert.Contains("maximum input length", result.Output, StringComparison.Ordinal);
    }

    [Fact]
    public async Task The_provider_message_is_surfaced_instead_of_the_status_only_text()
    {
        using var fixture = new Fixture();
        File.WriteAllText(fixture.Workspace.File("a.txt"), "alpha\n");
        SemanticSearchTool tool = fixture.Tool(new ProviderFailureEmbeddingsClient());

        ToolResult result = await RunAsync(tool, """{"query":"alpha"}""");

        Assert.True(result.IsError);
        Assert.Contains("maximum input length", result.Output, StringComparison.Ordinal);
        Assert.DoesNotContain("HTTP 400 (: )", result.Output, StringComparison.Ordinal);
    }

    [Fact]
    public async Task The_search_charges_its_usage_to_the_run_as_embeddings()
    {
        using var fixture = new Fixture();
        File.WriteAllText(fixture.Workspace.File("a.txt"), "alpha\n");
        SemanticSearchTool tool = fixture.Tool(new KeywordEmbeddingsClient(Vocabulary));
        List<(UsageDetails Usage, string ModelId, ModelUsageAttribution Attribution)> recorded = [];

        ToolResult result = await RunAsync(
            tool,
            """{"query":"alpha"}""",
            new AgentToolContextState(null, null, null)
            {
                RecordUsage = (usage, modelId, attribution) =>
                    recorded.Add((usage, modelId, attribution)),
            }
        );

        Assert.False(result.IsError);
        Assert.Equal(2, recorded.Count);
        Assert.All(recorded, entry => Assert.Equal("embeddings", entry.Attribution.Usage));
        Assert.All(recorded, entry => Assert.Equal("fake/embed", entry.ModelId));
        Assert.All(recorded, entry =>
            Assert.Equal("embedding-profile", entry.Attribution.ProfileName)
        );
    }

    [Fact]
    public async Task The_workspace_gains_no_index_file()
    {
        using var fixture = new Fixture();
        File.WriteAllText(fixture.Workspace.File("a.txt"), "alpha\n");
        SemanticSearchTool tool = fixture.Tool(new KeywordEmbeddingsClient(Vocabulary));

        await RunAsync(tool, """{"query":"alpha"}""");

        Assert.Equal(
            ["a.txt"],
            Directory
                .GetFiles(fixture.Workspace.Root, "*", SearchOption.AllDirectories)
                .Select(Path.GetFileName)
                .Order()
        );
    }

    [Fact]
    public void The_default_cache_lives_under_the_state_root_not_the_workspace()
    {
        using var fixture = new Fixture();

        string cache = SemanticIndex.CacheFile(fixture.Workspace.Root, "fake/embed");

        Assert.Contains(Path.Combine("cache", "semantic-index"), cache, StringComparison.Ordinal);
        Assert.False(Workspace.IsInside(fixture.Workspace.Root, cache));
    }

    private static async Task<ToolResult> RunAsync(
        SemanticSearchTool tool,
        string arguments,
        object? agentState = null
    )
    {
        using JsonDocument document = JsonDocument.Parse(arguments);
        var context = new ToolContext("unused", new NullAgentEvents());
        if (agentState is not null)
        {
            context = context with { AgentState = agentState };
        }

        return await tool.ExecuteAsync(document.RootElement, context, CancellationToken.None);
    }

    private static string Lines(int count, int marked, string text) =>
        string.Join(
            '\n',
            Enumerable
                .Range(1, count)
                .Select(line => line == marked ? text : $"line {line} of filler text")
        );

    private sealed class Fixture : IDisposable
    {
        private readonly List<SemanticIndex> _indices = [];

        internal TempDirectory Workspace { get; } = new();

        internal TempDirectory Cache { get; } = new();

        internal SemanticSearchTool Tool(
            IEmbeddingsClient client,
            int inputTokenLimit = SemanticIndex.DefaultInputTokenLimit
        )
        {
            var index = new SemanticIndex(
                Workspace.Root,
                Path.Combine(Cache.Root, "index.sqlite"),
                client.ModelId,
                inputTokenLimit
            );
            _indices.Add(index);
            return new(
                new Workspace(Workspace.Root),
                new EmbeddingsBinding(
                    client,
                    "embedding-profile",
                    "fake-provider",
                    "openai",
                    client.ModelId,
                    inputTokenLimit
                ),
                index
            );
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

    private sealed class KeywordEmbeddingsClient : IEmbeddingsClient
    {
        private readonly string[] _vocabulary;

        public KeywordEmbeddingsClient(string[] vocabulary) => _vocabulary = vocabulary;

        public string ModelId => "fake/embed";

        public List<IReadOnlyList<string>> Requests { get; } = [];

        public Task<EmbeddingsResponse> EmbedAsync(
            IReadOnlyList<string> inputs,
            CancellationToken cancellationToken
        )
        {
            Requests.Add(inputs);
            var usage = new UsageDetails { InputTokenCount = inputs.Count };
            return Task.FromResult(
                new EmbeddingsResponse(
                    [
                        .. inputs.Select(text =>
                            _vocabulary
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
                    usage
                )
            );
        }
    }

    private sealed class ThrowingEmbeddingsClient : IEmbeddingsClient
    {
        public string ModelId => "fake/embed";

        public Task<EmbeddingsResponse> EmbedAsync(
            IReadOnlyList<string> inputs,
            CancellationToken cancellationToken
        ) => throw new HttpRequestException("connection refused");
    }

    /// <summary>A fake that answers 400 input-length for every input naming a poison chunk.</summary>
    private sealed class PoisonEmbeddingsClient(string[] vocabulary) : IEmbeddingsClient
    {
        public string ModelId => "fake/embed";

        public Task<EmbeddingsResponse> EmbedAsync(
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

    /// <summary>A fake that fails every embeddings call with the provider's input-length message.</summary>
    private sealed class ProviderFailureEmbeddingsClient : IEmbeddingsClient
    {
        public string ModelId => "fake/embed";

        public Task<EmbeddingsResponse> EmbedAsync(
            IReadOnlyList<string> inputs,
            CancellationToken cancellationToken
        ) =>
            throw new HttpRequestException(
                "Invalid 'input[55]': maximum input length is 8192 tokens.",
                null,
                HttpStatusCode.BadRequest
            );
    }
}

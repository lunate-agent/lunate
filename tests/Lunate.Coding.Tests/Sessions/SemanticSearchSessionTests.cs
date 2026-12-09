using System.Text;
using System.Text.Json;
using System.Text.Json.Nodes;
using Lunate.Agent;
using Lunate.Ai;
using Microsoft.Extensions.Logging.Abstractions;

namespace Lunate.Coding.Tests;

/// <summary>
/// The embeddings usage end to end through an interactive session: an enabled
/// <c>semantic_search</c> tool embeds through the provider's wire, the call is charged to the run
/// as usage <c>embeddings</c>, and the session records it without a schema change so <c>/cost</c>
/// groups it under its own usage.
/// </summary>
public sealed class SemanticSearchSessionTests
{
    [Fact]
    public async Task A_search_records_an_embeddings_usage_the_cost_report_shows()
    {
        using var temp = new TempDirectory();
        // A slow embeddings wire: the search can only charge a query embedding by waiting for the
        // warm-up, never by outrunning it on a fast machine.
        using InteractiveSessionHost host = CreateHost(
            temp,
            out _,
            embeddingsDelay: TimeSpan.FromMilliseconds(150)
        );
        try
        {
            await DriveSessionAsync(host);
        }
        finally
        {
            DeleteCache(host);
        }
    }

    [Fact]
    public async Task A_composed_session_starts_the_index_warm_up_before_any_prompt()
    {
        using var temp = new TempDirectory();
        using InteractiveSessionHost host = CreateHost(temp, out EmbeddingsTransport transport);
        try
        {
            host.Client.Enqueue(Scripts.Text("unused"), Scripts.Stop());
            Task run = host.RunAsync();
            await host.WaitUntilAsync(() => host.Session.IsComposed);

            // The warm-up is a background request: it arrives after composition and before the
            // prompt the user never sent, and no chat request was made for it.
            await host.WaitUntilAsync(() => transport.Requests > 0);
            Assert.Empty(host.Client.RequestOptions);

            // The session hands out its own warm-up: a caller waits for that task, not for a cache
            // path it re-derived (the shape that reddened three legs in run 48004469306).
            Task warmUp = Assert.IsAssignableFrom<Task>(host.Session.SemanticWarmUp);
            await host.WaitUntilAsync(() => warmUp.IsCompleted);
            Assert.True(warmUp.IsCompletedSuccessfully);
            Assert.True(File.Exists(WarmCacheFile(host)));
            host.Console.Complete();
            await run;
        }
        finally
        {
            DeleteCache(host);
        }
    }

    /// <summary>
    /// The session host with the fixture's models, settings and provider, and the embeddings wire as
    /// the provider transport. The caller writes the workspace files before running the session: the
    /// workspace is the host's own temp root, and the session composes on its first run. A
    /// <paramref name="embeddingsDelay"/> answers every embeddings request slowly, so a test cannot
    /// pass this file by winning the warm-up race — it has to wait for the warm-up (the deterministic
    /// form of the Windows reds #1118/#1124).
    /// </summary>
    private static InteractiveSessionHost CreateHost(
        TempDirectory temp,
        out EmbeddingsTransport transport,
        TimeSpan embeddingsDelay = default
    )
    {
        string modelsPath = temp.File("models.json");
        File.WriteAllText(
            modelsPath,
            """
            {
              "schemaVersion": 2,
              "models": [
                { "id": "chat-model", "provider": "openai", "contextWindow": 64000,
                  "supportsTools": true },
                { "id": "embedding-model", "provider": "openai", "contextWindow": 8192,
                  "supportsTools": false, "pricing": { "input": 0.02, "output": 0 } }
              ]
            }
            """
        );

        GatedChatClient chat = null!;
        var embeddings = new EmbeddingsTransport { Delay = embeddingsDelay };
        transport = embeddings;
        var factory = new ChatClientFactory(
            NullLoggerFactory.Instance,
            enableOpenTelemetry: false,
            providerClientFactory: (_, _) => chat,
            namedKeySource: _ => "sk-test"
        )
        {
            BaseTransportFactory = () => embeddings,
        };
        var host = new InteractiveSessionHost(
            factory: factory,
            modelsPath: modelsPath,
            settingsJson: """
            {
              "schemaVersion": 2,
              "profiles": {
                "chat-profile": { "provider": "chat-provider", "model": "chat-model" },
                "embedding-profile": {
                  "provider": "chat-provider",
                  "model": "embedding-model"
                }
              },
              "usages": { "chat": "chat-profile", "embeddings": "embedding-profile" },
              "tools": { "extra": ["semantic_search"] }
            }
            """
        );
        ProviderStore.Save(
            AuthStore.ProviderStoreFilePath(host.Temp.File("auth.json")),
            [Provider("chat-provider")]
        );
        File.WriteAllText(host.Temp.File("workspace-note.txt"), "alpha goes here\n");
        chat = host.Client;
        return host;
    }

    /// <summary>
    /// The default index cache is keyed by the workspace's canonical root, which is the root a
    /// session resolves; the key function owns that spelling, so a test asks it instead of
    /// canonicalizing by hand (the hand-rolled spelling is what broke #1117).
    /// </summary>
    private static string WarmCacheFile(InteractiveSessionHost host) =>
        SemanticIndex.CacheFile(host.Temp.Root, "embedding-model");

    private static void DeleteCache(InteractiveSessionHost host)
    {
        string cache = WarmCacheFile(host);
        if (File.Exists(cache))
        {
            File.Delete(cache);
        }
    }

    private static async Task DriveSessionAsync(InteractiveSessionHost host)
    {
        host.Client.Enqueue(
            Scripts.Call("call-1", "semantic_search", Scripts.Args(("query", "alpha"))),
            Scripts.ToolCalls()
        );
        host.Client.Enqueue(Scripts.Text("done"), Scripts.Stop());
        Task run = host.RunAsync();
        host.Scrollback.Profile.Width = 400;
        await host.WaitUntilAsync(() => host.Session.IsComposed);

        // Wait for the warm-up the session started, through the task it hands out. A search that
        // arrives before a chunk is published answers with the progress line and spends no query
        // embedding, so `/cost` would have no embeddings usage to show — the race that reddened
        // `verify (windows-latest, 2/4)` and the PowerShell leg in run 48004469306 (#1116, #1118,
        // #1124). The transport answers slowly, so the race is lost by construction without this
        // wait and won by construction with it.
        Task warmUp = Assert.IsAssignableFrom<Task>(host.Session.SemanticWarmUp);
        await host.WaitUntilAsync(() => warmUp.IsCompleted);
        Assert.True(warmUp.IsCompletedSuccessfully);

        host.Console.SendText("please search");
        host.Console.SendEnter();
        await host.Client.WaitForCallAsync(2);

        // The command goes in once the turn is over: a prompt typed while the second stream is still
        // running is held as input, and its Enter is not a submit. The slow transport makes the
        // difference visible, so the wait is what keeps the command from being dropped.
        await host.WaitUntilAsync(() => !host.Session.IsRunning);
        host.Console.SendText("/cost");
        host.Console.SendEnter();
        string report = await InteractiveSessionCommandTests.WaitForScrollbackAsync(
            host,
            "cost by usage:"
        );

        Assert.Contains(host.Client.RequestOptions[0]!.Tools!, tool =>
            tool.Name == "semantic_search"
        );
        Assert.Contains("embeddings", report, StringComparison.Ordinal);
        Session session = Session.Load(
            Assert.Single(Directory.GetFiles(host.Temp.File("sessions"), "*.jsonl"))
        );
        SessionModelUsageEntry[] usages =
        [
            .. session
                .Entries.OfType<SessionModelUsageEntry>()
                .Where(entry => entry.Attribution?.Usage == "embeddings"),
        ];
        Assert.NotEmpty(usages);
        Assert.All(usages, usage =>
        {
            Assert.Equal("embedding-profile", usage.Attribution!.ProfileName);
            Assert.Equal("embedding-model", usage.Model);
        });
        Assert.Equal(4, session.Header.Schema);

        host.Console.Complete();
        await run;
    }

    private static ProviderEntry Provider(string name)
    {
        bool valid = ProviderEntry.TryCreate(
            name,
            "openai",
            new Uri("https://provider.example.test/v1"),
            $"auth:{name}",
            headers: null,
            region: null,
            out ProviderEntry? provider,
            out string? error
        );

        Assert.True(valid, error);
        return Assert.IsType<ProviderEntry>(provider);
    }

    /// <summary>
    /// The provider's embeddings wire: one vector per input, with usage, and a request count so a
    /// test can tell that the warm-up reached the provider. <see cref="Delay"/> holds every answer
    /// back, which is how a test makes the warm-up race deterministic instead of leaving it to the
    /// runner's speed.
    /// </summary>
    private sealed class EmbeddingsTransport : HttpMessageHandler
    {
        private int _requests;

        public TimeSpan Delay { get; init; }

        public int Requests => Volatile.Read(ref _requests);

        protected override async Task<HttpResponseMessage> SendAsync(
            HttpRequestMessage request,
            CancellationToken cancellationToken
        )
        {
            await Task.Delay(Delay, cancellationToken);
            Interlocked.Increment(ref _requests);
            string body = request.Content is null
                ? "{}"
                : await request.Content.ReadAsStringAsync(cancellationToken);
            using JsonDocument document = JsonDocument.Parse(body);
            JsonElement input = document.RootElement.GetProperty("input");
            JsonElement[] items =
                input.ValueKind == JsonValueKind.Array ? [.. input.EnumerateArray()] : [input];
            var data = new JsonArray();
            for (var index = 0; index < items.Length; index++)
            {
                data.Add(
                    new JsonObject
                    {
                        ["object"] = "embedding",
                        ["index"] = index,
                        ["embedding"] = new JsonArray(0.1f, 0.2f),
                    }
                );
            }

            var payload = new JsonObject
            {
                ["object"] = "list",
                ["data"] = data,
                ["model"] = "embedding-model",
                ["usage"] = new JsonObject
                {
                    ["prompt_tokens"] = items.Length,
                    ["total_tokens"] = items.Length,
                },
            };
            return new HttpResponseMessage(System.Net.HttpStatusCode.OK)
            {
                Content = new StringContent(
                    payload.ToJsonString(),
                    Encoding.UTF8,
                    "application/json"
                ),
            };
        }
    }
}

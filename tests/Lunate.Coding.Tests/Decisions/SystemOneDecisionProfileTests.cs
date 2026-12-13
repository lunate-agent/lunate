using System.Text.Json;
using Lunate.Agent;
using Lunate.Ai;
using Lunate.Ai.Decisions;
using Microsoft.Extensions.AI;
using Microsoft.Extensions.Logging;

namespace Lunate.Coding.Tests;

public sealed class SystemOneDecisionProfileTests
{
    [Fact]
    public async Task Configured_systemone_profile_resolves_to_a_native_decision_exchange()
    {
        using var temp = new TempDirectory();
        File.WriteAllText(
            temp.File("models.json"),
            """
            {
              "schemaVersion": 2,
              "models": [
                { "id": "openrouter/typesafe/jev-1.14", "provider": "openrouter",
                  "wireId": "typesafe/jev-1.14", "contextWindow": 65536,
                  "supportsTools": false, "supportsVision": true,
                  "apiType": "native", "apiFamily": "systemone" }
              ]
            }
            """
        );
        File.WriteAllText(
            temp.File("settings.json"),
            """
            {
              "schemaVersion": 2,
              "profiles": {
                "decision": {
                  "provider": "openrouter",
                  "model": "openrouter/typesafe/jev-1.14",
                  "apiFamily": "systemone"
                }
              },
              "decisions": { "profile": "decision" }
            }
            """
        );
        Assert.True(
            ProviderEntry.TryCreate(
                "openrouter",
                "openrouter",
                new Uri("https://openrouter.ai/api/v1"),
                "auth:openrouter",
                headers: null,
                region: null,
                baseUrls: new Dictionary<ProviderApiFamily, Uri>
                {
                    [ProviderApiFamily.OpenAiChat] = new("https://openrouter.ai/api/v1"),
                    [ProviderApiFamily.SystemOne] = new("https://openrouter.ai/api/v1/systemone"),
                },
                modelsUrl: null,
                out ProviderEntry? provider,
                out string? error
            ),
            error
        );
        using var handler = new FixtureHandler(
            File.ReadAllText(Fixture("openrouter-noul-choice-score.json"))
        );
        using ILoggerFactory loggerFactory = LoggerFactory.Create(_ => { });
        var factory = new ChatClientFactory(loggerFactory) { BaseTransportFactory = () => handler };
        AgentSettings settings = SettingsStore.Resolve(temp.File("settings.json"), _ => null);
        ModelCatalog catalog = ModelCatalog.Load(temp.File("models.json"));
        UsageModelClient decisionModel = Assert.IsType<UsageModelClient>(
            DecisionUsageModels.ResolveDecisionModel(
                settings,
                () => (AuthStore.Load(temp.File("auth.json"), _ => null), [provider!]),
                catalog,
                name => name == "OPENROUTER_API_KEY" ? "fixture-key" : null,
                factory,
                _ => { },
                []
            )
        );
        using JsonDocument state = JsonDocument.Parse("{}");
        DecisionRequest request = new(
            state.RootElement.Clone(),
            [new DecisionQuestion("is_bug", "Is this a bug?", DecisionQuestionKind.YesNo)]
        );
        UsageDetails? recordedUsage = null;
        string? recordedMethod = null;
        double? recordedCost = null;

        DecisionResult response = await DecisionEngine.EvaluateAsync(
            request,
            decisionModel.Client,
            decisionModel.Model.Id,
            "native",
            cancellationToken: TestContext.Current.CancellationToken,
            recordUsage: (usage, _, method, _, cost) =>
            {
                recordedUsage = usage;
                recordedMethod = method;
                recordedCost = cost;
            },
            supportsImages: DecisionClientResolver.SupportsImageInput(decisionModel.Model)
        );

        DecisionAnswer answer = response.Results["is_bug"];
        Assert.Equal("yes", answer.Answer);
        Assert.Equal("native", answer.Method);
        Assert.Equal("typesafe/jev-1.14-20261014", answer.ModelId);
        Assert.Equal(394, recordedUsage!.InputTokenCount);
        Assert.Equal(63, recordedUsage.OutputTokenCount);
        Assert.Equal("native", recordedMethod);
        Assert.Equal(0.000016548, recordedCost);
        Assert.Equal(
            "https://openrouter.ai/api/v1/systemone",
            handler.Request.RequestUri!.AbsoluteUri
        );
        using JsonDocument requestBody = JsonDocument.Parse(handler.RequestBody);
        Assert.Equal("typesafe/jev-1.14", requestBody.RootElement.GetProperty("model").GetString());
        Assert.Equal("Bearer fixture-key", handler.Authorization);
    }

    /// <summary>
    /// A custom-named instance serves only the families it declares: the catalogue entry's
    /// <c>systemone</c> family is not the kind's official URL to borrow, because the instance's
    /// own credential would travel there. The refusal names the URL the entry has to declare.
    /// </summary>
    [Fact]
    public void A_custom_instance_profile_is_refused_for_an_undeclared_systemone_family()
    {
        using var temp = new TempDirectory();
        File.WriteAllText(
            temp.File("settings.json"),
            """
            {
              "schemaVersion": 2,
              "profiles": {
                "decision": { "provider": "go-proxy", "model": "opencode-go/jev-1.13" }
              },
              "decisions": { "profile": "decision" }
            }
            """
        );
        AgentSettings settings = SettingsStore.Resolve(temp.File("settings.json"), _ => null);

        InvalidDataException exception = Assert.Throws<InvalidDataException>(() =>
            ModelProfileResolver.Resolve(
                settings.Profiles["decision"],
                [CustomGoInstance()],
                ShippedCatalog()
            )
        );

        Assert.Contains("'go-proxy'", exception.Message, StringComparison.Ordinal);
        Assert.Contains("serves openai-chat", exception.Message, StringComparison.Ordinal);
        Assert.Contains("baseUrls.systemone", exception.Message, StringComparison.Ordinal);
        Assert.DoesNotContain("opencode.ai", exception.Message, StringComparison.Ordinal);
    }

    /// <summary>
    /// The refused profile produces no client at all, so neither the official System One URL nor
    /// the instance's credential can reach the wire: the decision layer degrades to off with the
    /// refusal on screen.
    /// </summary>
    [Fact]
    public void A_refused_custom_instance_decision_profile_creates_no_provider_client()
    {
        using var temp = new TempDirectory();
        File.WriteAllText(
            temp.File("settings.json"),
            """
            {
              "schemaVersion": 2,
              "profiles": {
                "decision": { "provider": "go-proxy", "model": "opencode-go/jev-1.13" }
              },
              "decisions": { "profile": "decision" }
            }
            """
        );
        AgentSettings settings = SettingsStore.Resolve(temp.File("settings.json"), _ => null);
        var factory = new RecordingFactory();
        UserNotice? warning = null;

        UsageModelClient? decisionModel = DecisionUsageModels.ResolveDecisionModel(
            settings,
            () => (AuthStore.Load(temp.File("auth.json"), _ => null), [CustomGoInstance()]),
            ShippedCatalog(),
            _ => "fixture-key",
            factory,
            notice => warning = notice,
            []
        );

        Assert.Null(decisionModel);
        Assert.Empty(factory.Created);
        Assert.Contains("baseUrls.systemone", warning!.Message, StringComparison.Ordinal);
    }

    /// <summary>
    /// The card's instance: an <c>opencode-go</c> entry under a name of its own, declaring only
    /// its default <c>baseUrl</c> — so it offers the chat family and nothing else.
    /// </summary>
    private static ProviderEntry CustomGoInstance()
    {
        Assert.True(
            ProviderEntry.TryCreate(
                "go-proxy",
                "opencode-go",
                new Uri("https://proxy.example/v1"),
                "auth:go-proxy",
                headers: null,
                region: null,
                out ProviderEntry? provider,
                out string? error
            ),
            error
        );
        return Assert.IsType<ProviderEntry>(provider);
    }

    private static ModelCatalog ShippedCatalog() =>
        ModelCatalog.LoadLayered(managedFilePath: null, userFilePath: null);

    /// <summary>Records what a client creation would have been handed; a refused profile never
    /// reaches it, so the lists stay empty.</summary>
    private sealed class RecordingFactory : IChatClientFactory
    {
        public List<(ModelInfo Model, string? ApiKey)> Created { get; } = [];

        public IChatClient Create(ModelInfo model) => Create(model, apiKey: null);

        public IChatClient Create(ModelInfo model, string? apiKey)
        {
            Created.Add((model, apiKey));
            throw new InvalidOperationException("a refused profile must not create a client");
        }
    }

    private static string Fixture(string fileName) =>
        Path.Combine(TestPaths.RepositoryRoot, "tests", "fixtures", "systemone", fileName);

    private sealed class FixtureHandler(string response) : HttpMessageHandler
    {
        public HttpRequestMessage Request { get; private set; } = null!;
        public string RequestBody { get; private set; } = string.Empty;
        public string? Authorization { get; private set; }

        protected override async Task<HttpResponseMessage> SendAsync(
            HttpRequestMessage request,
            CancellationToken cancellationToken
        )
        {
            Request = request;
            RequestBody = await request.Content!.ReadAsStringAsync(cancellationToken);
            Authorization = request.Headers.Authorization?.ToString();
            return new HttpResponseMessage(System.Net.HttpStatusCode.OK)
            {
                Content = new StringContent(
                    response,
                    System.Text.Encoding.UTF8,
                    "application/json"
                ),
            };
        }
    }
}

using Lunate.Ai;
using Lunate.TestSupport;

namespace Lunate.Coding.Tests;

/// <summary>
/// The <c>embeddings</c> usage's declared requirement: a known API set without the embeddings API
/// is refused, an unknown set stays accepted, only the openai-chat wire is served, and an unset
/// usage leaves the optional tool off with a notice naming the settings key.
/// </summary>
public sealed class EmbeddingsUsageTests
{
    [Fact]
    public void A_known_api_set_without_embeddings_is_refused()
    {
        ResolvedModelProfile profile = Profile(
            new ModelCapabilityDescriptor(
                apis: new HashSet<string>(["chat"], StringComparer.Ordinal)
            )
        );

        InvalidDataException exception = Assert.Throws<InvalidDataException>(() =>
            EmbeddingsUsage.RequireEmbeddingsCapability(profile)
        );

        Assert.Contains("text-embedding-3-small", exception.Message, StringComparison.Ordinal);
        Assert.Contains("'embeddings' API", exception.Message, StringComparison.Ordinal);
        Assert.Contains("usages.embeddings", exception.Message, StringComparison.Ordinal);
    }

    [Fact]
    public void A_known_api_set_with_embeddings_is_accepted()
    {
        ResolvedModelProfile profile = Profile(
            new ModelCapabilityDescriptor(
                apis: new HashSet<string>(["embeddings"], StringComparer.Ordinal)
            )
        );

        EmbeddingsUsage.RequireEmbeddingsCapability(profile);
    }

    [Fact]
    public void An_unknown_api_set_is_accepted()
    {
        ResolvedModelProfile profile = Profile(capabilities: null);

        EmbeddingsUsage.RequireEmbeddingsCapability(profile);
    }

    [Fact]
    public void A_family_without_an_embeddings_wire_is_refused_by_name()
    {
        ResolvedModelProfile profile = Profile(
            capabilities: null,
            apiFamily: ProviderApiFamilies.AnthropicMessages
        );

        InvalidDataException exception = Assert.Throws<InvalidDataException>(() =>
            EmbeddingsUsage.RequireEmbeddingsCapability(profile)
        );

        Assert.Contains(
            ProviderApiFamilies.AnthropicMessages,
            exception.Message,
            StringComparison.Ordinal
        );
        Assert.Contains(
            ProviderApiFamilies.OpenAiChat,
            exception.Message,
            StringComparison.Ordinal
        );
    }

    [Fact]
    public void An_unset_usage_refuses_the_startup_and_names_the_settings_key()
    {
        using var temp = new TempDirectory();
        AgentSettings settings = SettingsStore.Resolve(temp.File("missing.json"), _ => null);

        OptionalToolUnavailableException exception =
            Assert.Throws<OptionalToolUnavailableException>(() =>
                EmbeddingsUsage.Resolve(
                    settings,
                    [],
                    ModelCatalog.Load(temp.File("missing-models.json")),
                    AuthStore.Load(temp.File("missing-auth.json"), _ => null),
                    _ => null,
                    new ChatClientFactory(
                        Microsoft.Extensions.Logging.Abstractions.NullLoggerFactory.Instance
                    ),
                    context: null
                )
            );

        Assert.Contains("usages.embeddings", exception.Message, StringComparison.Ordinal);
        Assert.Contains("semantic_search", exception.Message, StringComparison.Ordinal);
        Assert.Contains("tools.extra", exception.Message, StringComparison.Ordinal);
    }

    [Fact]
    public void The_generated_benchmark_on_home_binds_the_embeddings_profile()
    {
        using var temp = new TempDirectory();
        string fixture = Path.Combine(
            RepositoryRoot.Find(),
            "tests",
            "fixtures",
            "eval",
            "semantic-search-on"
        );
        foreach (string name in new[] { "settings.json", "providers.json", "models.json" })
        {
            File.Copy(Path.Combine(fixture, name), temp.File(name));
        }

        Func<string, string?> environment = name =>
            name == "OPENROUTER_API_KEY" ? "sk-or-fixture" : null;
        AgentSettings settings = SettingsStore.Resolve(temp.File("settings.json"), environment);
        AuthStore auth = AuthStore.Load(temp.File("auth.json"), environment);
        ProviderStore providers = ProviderStore.Load(temp.File("providers.json"), auth, []);
        ModelCatalog catalog = ModelCatalog.Load(temp.File("models.json"));
        List<string> warnings = [];

        EmbeddingsBinding? binding = EmbeddingsUsage.TryResolve(
            settings,
            providers.Entries,
            catalog,
            auth,
            environment,
            new ChatClientFactory(
                Microsoft.Extensions.Logging.Abstractions.NullLoggerFactory.Instance
            ),
            context: null,
            warnings.Add
        );

        Assert.Empty(warnings);
        EmbeddingsBinding resolved = Assert.IsType<EmbeddingsBinding>(binding);
        Assert.Equal("embeddings", resolved.ProfileName);
        Assert.Equal("openrouter", resolved.ProviderKind);
        Assert.Equal("openrouter/openai/text-embedding-3-small", resolved.ModelId);
    }

    private static ResolvedModelProfile Profile(
        ModelCapabilityDescriptor? capabilities,
        string apiFamily = ProviderApiFamilies.OpenAiChat
    )
    {
        var entry = new ProviderEntry(
            "fake-provider",
            "openai",
            new Uri("https://api.openai.com/v1"),
            "env:OPENAI_API_KEY"
        );
        ModelInfo model = new(
            "openai/text-embedding-3-small",
            "openai",
            new Uri("https://api.openai.com/v1"),
            ContextWindow: 8191,
            SupportsTools: false
        )
        {
            ApiFamily = apiFamily,
            Capabilities = capabilities,
        };
        return new ResolvedModelProfile(
            new ModelProfile("embedding-profile", "fake-provider", model.Id),
            entry,
            model,
            ContextWindow: 8191,
            Capabilities: capabilities ?? new ModelCapabilityDescriptor()
        );
    }
}

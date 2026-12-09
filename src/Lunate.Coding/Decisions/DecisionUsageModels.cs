using Lunate.Agent;
using Lunate.Ai;
using Lunate.Ai.Decisions;
using Lunate.Ai.SystemOne;
using Microsoft.Extensions.AI;

namespace Lunate.Coding;

/// <summary>
/// The decision-model resolution every coding frontend shares: the configured
/// <c>decisions.profile</c> resolves into the <c>UsageModels["decision"]</c> client the approval
/// gate, the <c>decide</c> tool and the routing consumer read. Print mode and ACP weave it like
/// the interactive session, because the fail-closed approval rule covers every mode. A profile
/// that cannot resolve there — a missing provider, an unavailable credential — degrades to no
/// gate with a visible warning, not a crash.
/// </summary>
internal static class DecisionUsageModels
{
    /// <summary>
    /// A chat usage refuses a <c>systemone</c> profile: the System One family is decision-only,
    /// no chat client is ever built for it, and the refusal names the family and the fix. The
    /// decision usage itself accepts the family — that is its native path.
    /// </summary>
    internal static void RequireChatFamily(ResolvedModelProfile profile, string usage) =>
        UsageProfileValidation.RequireChatFamily(profile, usage);

    /// <summary>
    /// Resolves the configured <c>decisions.profile</c> into the decision usage client, or null
    /// when the layer is unconfigured or the profile cannot resolve. Each resolution failure
    /// warns once through <paramref name="warn"/> (deduplicated by <paramref name="warned"/>);
    /// the sources function loads the credential store and the provider entries, lazily, so a
    /// frontend that never configures the decision layer touches neither.
    /// </summary>
    internal static UsageModelClient? ResolveDecisionModel(
        AgentSettings settings,
        Func<(AuthStore Auth, IReadOnlyList<ProviderEntry> Providers)> sources,
        ModelCatalog catalog,
        Func<string, string?> environment,
        IChatClientFactory factory,
        Action<UserNotice> warn,
        HashSet<string> warned,
        RequestContext? context = null
    )
    {
        if (settings.Decisions.Profile is not { } profile)
        {
            return null;
        }

        try
        {
            (AuthStore auth, IReadOnlyList<ProviderEntry> providers) = sources();
            ResolvedModelProfile resolved = ModelSelectionResolver.ResolveChatModel(
                profile,
                settings,
                providers,
                catalog
            );
            RequireDecisionCapability(resolved);
            return BuildClient(resolved, auth, environment, factory, context);
        }
        catch (Exception exception)
            when (exception
                    is UnknownModelException
                        or InvalidDataException
                        or UnauthorizedAccessException
                        or InvalidOperationException
                        or ArgumentException
            )
        {
            if (warned.Add(profile))
            {
                warn(
                    new UserNotice(
                        NoticeLevel.Warning,
                        $"decision profile '{profile}' is unavailable; the decision layer is off: {exception.Message}"
                    )
                );
            }

            return null;
        }
    }

    /// <summary>
    /// Refuses a decision profile whose known capabilities rule out structured output. The adapter
    /// decision path needs JSON mode; a System One profile uses the native transport and needs no
    /// such feature. Unknown features stay accepted: an unknown capability is not a known failure,
    /// and the harness records a <c>DecisionFailed</c> if the model later refuses the request.
    /// </summary>
    internal static void RequireDecisionCapability(ResolvedModelProfile profile)
    {
        if (
            string.Equals(
                profile.Model.ApiFamily,
                ProviderApiFamilies.SystemOne,
                StringComparison.Ordinal
            )
        )
        {
            return;
        }

        if (
            profile.Capabilities.Features is { } features
            && !features.Contains("structured-output")
        )
        {
            throw new InvalidDataException(
                $"Profile '{profile.Profile.Name}' resolves model '{profile.Model.Id}', whose "
                    + "known capabilities do not include 'structured-output'; the decision layer "
                    + "needs structured output on an adapter model. Choose a model that supports "
                    + "structured output for 'decisions.profile'."
            );
        }
    }

    /// <summary>
    /// Resolves the routing profiles the routing consumer selects between; empty or unresolved
    /// names are a settings-validation error before this point, so a failure here surfaces as a
    /// composition error rather than a degraded gate.
    /// </summary>
    internal static IReadOnlyDictionary<string, UsageModelClient>? ResolveRoutingProfiles(
        AgentSettings settings,
        IReadOnlyList<ProviderEntry> providers,
        AuthStore auth,
        ModelCatalog catalog,
        Func<string, string?> environment,
        IChatClientFactory factory,
        RequestContext? context = null
    )
    {
        if (settings.Decisions.Routing == DecisionMode.Off)
        {
            return null;
        }

        var profiles = new Dictionary<string, UsageModelClient>(StringComparer.Ordinal);
        foreach (string profileName in settings.Decisions.RoutingProfiles)
        {
            ResolvedModelProfile profile = ModelSelectionResolver.ResolveChatModel(
                profileName,
                settings,
                providers,
                catalog
            );
            RequireChatFamily(profile, usage: $"routingProfiles/{profileName}");
            profiles.Add(profileName, BuildClient(profile, auth, environment, factory, context));
        }

        return profiles;
    }

    private static UsageModelClient BuildClient(
        ResolvedModelProfile profile,
        AuthStore auth,
        Func<string, string?> environment,
        IChatClientFactory factory,
        RequestContext? context = null
    ) =>
        new(
            new DeferredChatClient(() =>
                CreateUsageClient(profile, auth, environment, factory, context)
            ),
            profile.Profile.Name,
            profile.Provider.Name,
            profile.Model
        )
        {
            Description = profile.Profile.Description,
        };

    /// <summary>
    /// Materializes a profile's client from its credential reference: an environment or stored key
    /// when it resolves, otherwise a deferred factory call that fails at first use with the
    /// provider's message. A <c>systemone</c> profile materializes the native decision transport
    /// instead — the decision-only chat facade over the System One HTTP client, which the shared
    /// header and credential handlers serve like the chat wires do. Shared by the interactive
    /// session's own usage resolution, print mode and ACP. <paramref name="credentialOverride"/>
    /// is a key the caller already holds — the setup check's typed key, which is not in the auth
    /// store before the walk commits — and it wins over the reference.
    /// </summary>
    internal static IChatClient CreateUsageClient(
        ResolvedModelProfile profile,
        AuthStore auth,
        Func<string, string?> environment,
        IChatClientFactory factory,
        RequestContext? context = null,
        string? credentialOverride = null
    )
    {
        if (
            string.Equals(
                profile.Model.ApiFamily,
                ProviderApiFamilies.SystemOne,
                StringComparison.Ordinal
            )
        )
        {
            return CreateSystemOneClient(
                profile,
                environment,
                auth,
                factory,
                context,
                credentialOverride
            );
        }

        if (credentialOverride is { Length: > 0 } held)
        {
            return factory.Create(profile.Model, held, context);
        }

        (string? key, ModelInfo wireModel) = ResolveCredentialReference(profile, auth, environment);
        // No resolved key stays on the deferred path, which keeps replay allowed; the explicit
        // credential overload would bypass LUNATE_REPLAY for a run that has no credential yet.
        return key is { Length: > 0 }
            ? factory.Create(wireModel, key, context)
            : factory.Create(wireModel, context);
    }

    /// <summary>
    /// The credential a non-System-One profile resolves to and the model whose <c>AuthRef</c> the
    /// client factory may still resolve at first use: the preset's environment variable or the
    /// auth store for a reference, the variable's value for an <c>env:</c> reference, and the same
    /// refusals for a missing variable or an unsupported helper. Shared by the chat usage clients
    /// and the embeddings client so one rule serves both.
    /// </summary>
    internal static (string? Key, ModelInfo WireModel) ResolveCredentialReference(
        ResolvedModelProfile profile,
        AuthStore auth,
        Func<string, string?> environment
    )
    {
        string reference = profile.Provider.CredentialReference;
        if (reference.StartsWith("auth:", StringComparison.Ordinal))
        {
            string keyName = reference["auth:".Length..];
            ProviderPreset? preset = ProviderPresets.Find(profile.Provider.Kind);
            string? environmentKey = preset is null
                ? null
                : environment(preset.KeyVariable)
                    ?? (preset.KeyVariableAlias is { } alias ? environment(alias) : null);
            if (!string.IsNullOrWhiteSpace(environmentKey))
            {
                return (environmentKey, profile.Model);
            }

            string? storedKey = auth.TryGet(keyName);
            return !string.IsNullOrWhiteSpace(storedKey)
                ? (storedKey, profile.Model)
                : (null, profile.Model with { AuthRef = keyName });
        }

        if (reference.StartsWith("env:", StringComparison.Ordinal))
        {
            string variable = reference["env:".Length..];
            string? environmentKey = environment(variable);
            if (!string.IsNullOrWhiteSpace(environmentKey))
            {
                return (environmentKey, profile.Model);
            }

            throw new InvalidOperationException(MissingEnvironmentCredential(profile, variable));
        }

        throw new InvalidOperationException(UnsupportedCredentialHelper(profile, reference));
    }

    /// <summary>
    /// Why an eagerly built usage client — the embeddings and image bindings — cannot resolve its
    /// credential, or null when it can. An <c>auth:</c> reference that resolves to no key is a
    /// failure here because the eager client asks the factory for it immediately; the deferred chat
    /// usage stays registrable without it. The check resolves the same reference the run does but
    /// never returns or prints the credential value.
    /// </summary>
    internal static string? CredentialUnavailableReason(
        ResolvedModelProfile profile,
        AuthStore auth,
        Func<string, string?> environment
    )
    {
        try
        {
            (string? key, _) = ResolveCredentialReference(profile, auth, environment);
            if (key is { Length: > 0 })
            {
                return null;
            }

            string keyName = profile.Provider.CredentialReference["auth:".Length..];
            return $"The auth reference '{keyName}' for model '{profile.Model.Id}' cannot be resolved. Add a key named '{keyName}' to auth.json or set the matching environment variable.";
        }
        catch (InvalidOperationException exception)
        {
            return exception.Message;
        }
    }

    private static string MissingEnvironmentCredential(
        ResolvedModelProfile profile,
        string variable
    ) =>
        $"The environment credential '{variable}' for provider '{profile.Provider.Name}' is not set. Set {variable} before using this profile.";

    private static string UnsupportedCredentialHelper(
        ResolvedModelProfile profile,
        string reference
    ) =>
        $"The credential helper '{reference["helper:".Length..]}' for provider '{profile.Provider.Name}' cannot be resolved by this host. Use an auth or env credential reference.";

    /// <summary>
    /// The System One client: the provider's HTTP transport (shared headers, credential placement)
    /// under the decision-only facade, so the resolution seam keeps its <c>IChatClient</c> shape
    /// while every chat call on the model still refuses. The preset carries the family's URL, its
    /// image-only headers and the wire model id (the catalog id is never put on the System One
    /// wire).
    /// </summary>
    private static IChatClient CreateSystemOneClient(
        ResolvedModelProfile profile,
        Func<string, string?> environment,
        AuthStore auth,
        IChatClientFactory factory,
        RequestContext? context,
        string? credentialOverride
    )
    {
        ProviderPreset? preset = ProviderPresets.Find(profile.Provider.Kind);
        if (preset is null)
        {
            throw new InvalidOperationException(
                $"Provider kind '{profile.Provider.Kind}' of profile '{profile.Profile.Name}' names no preset; a System One profile needs the preset's family URL."
            );
        }

        if (profile.Model.Endpoint is not { } endpoint)
        {
            throw new InvalidOperationException(
                $"Profile '{profile.Profile.Name}' resolves no System One endpoint."
            );
        }

        if (factory is not ChatClientFactory concrete)
        {
            throw new InvalidOperationException(
                $"The System One transport for model '{profile.Model.Id}' needs the provider client factory; the configured factory cannot build the provider's HTTP client."
            );
        }

        (string? resolvedKey, ModelInfo wireModel) = ResolveSystemOneCredential(
            profile,
            environment,
            auth
        );
        if (credentialOverride is { Length: > 0 } held)
        {
            resolvedKey = held;
        }

        HttpClient httpClient = concrete.CreateProviderHttpClient(
            wireModel,
            resolvedKey,
            context,
            ProviderApiFamily.SystemOne
        );
        var systemOnePreset = new SystemOnePreset(
            endpoint,
            profile.Provider.HeadersFor(ProviderApiFamily.SystemOne),
            wireModel.WireId ?? wireModel.Id
        );
        return new SystemOneChatFacade(
            profile.Model.Id,
            new SystemOneDecisionClient(httpClient, systemOnePreset)
        );
    }

    /// <summary>
    /// The credential a System One transport sends: the environment key of the provider's
    /// credential reference first, then the auth store under it, then the reference itself as an
    /// auth name the client factory resolves at first use.
    /// </summary>
    private static (string? ResolvedKey, ModelInfo WireModel) ResolveSystemOneCredential(
        ResolvedModelProfile profile,
        Func<string, string?> environment,
        AuthStore auth
    )
    {
        string reference = profile.Provider.CredentialReference;
        ModelInfo wireModel = profile.Model;
        if (reference.StartsWith("auth:", StringComparison.Ordinal))
        {
            string keyName = reference["auth:".Length..];
            ProviderPreset? preset = ProviderPresets.Find(profile.Provider.Kind);
            string? environmentKey = preset is null
                ? null
                : environment(preset.KeyVariable)
                    ?? (preset.KeyVariableAlias is { } alias ? environment(alias) : null);
            if (!string.IsNullOrWhiteSpace(environmentKey))
            {
                return (environmentKey, wireModel);
            }

            string? storedKey = auth.TryGet(keyName);
            if (!string.IsNullOrWhiteSpace(storedKey))
            {
                return (storedKey, wireModel);
            }

            return (null, wireModel with { AuthRef = keyName });
        }

        if (reference.StartsWith("env:", StringComparison.Ordinal))
        {
            string variable = reference["env:".Length..];
            string? environmentKey = environment(variable);
            if (string.IsNullOrWhiteSpace(environmentKey))
            {
                throw new InvalidOperationException(
                    $"The environment credential '{variable}' for provider '{profile.Provider.Name}' is not set. Set {variable} before using this profile."
                );
            }

            return (environmentKey, wireModel);
        }

        throw new InvalidOperationException(
            $"The credential helper '{reference["helper:".Length..]}' for provider '{profile.Provider.Name}' cannot be resolved by this host. Use an auth or env credential reference."
        );
    }
}

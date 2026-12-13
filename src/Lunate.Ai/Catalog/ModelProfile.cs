namespace Lunate.Ai;

/// <summary>A named model choice and the optional settings validated against its catalog model.
/// <see cref="ApiFamily"/> is the optional wire-name override (<c>openai-chat</c>,
/// <c>openai-responses</c>, <c>anthropic-messages</c>, <c>google</c>, <c>systemone</c>) that pins
/// which API family the model resolves to; it wins over discovery and the catalog. A
/// <c>systemone</c> profile names the native decision transport and is refused as a chat usage.
/// <see cref="PromptClass"/> is the profile's prompt class (<c>frontier</c>, <c>standard</c> or
/// <c>small</c>): the layer composer's class axis, and the axis a meter overlay row matches. A
/// profile without one resolves as <c>standard</c>, ADR-0048's unknown-model default.</summary>
internal sealed record ModelProfile(
    string Name,
    string Provider,
    string Model,
    string? ReasoningLevel = null,
    int? ReasoningBudget = null,
    int? MaxOutput = null,
    decimal? Temperature = null,
    int? ContextWindow = null,
    ModelCapabilityDescriptor? CapabilitiesOverride = null,
    string? ApiFamily = null,
    string? Description = null,
    string? PromptClass = null
);

/// <summary>A profile resolved to one user provider entry and one catalog model.</summary>
internal sealed record ResolvedModelProfile(
    ModelProfile Profile,
    ProviderEntry Provider,
    ModelInfo Model,
    int ContextWindow,
    ModelCapabilityDescriptor Capabilities
);

/// <summary>Resolves and validates a profile before any model client can be constructed.</summary>
internal static class ModelProfileResolver
{
    public static ResolvedModelProfile Resolve(
        ModelProfile profile,
        IReadOnlyList<ProviderEntry> providers,
        ModelCatalog catalog,
        ModelCapabilityDescriptor? discoveredCapabilities = null
    )
    {
        ArgumentNullException.ThrowIfNull(profile);
        ArgumentNullException.ThrowIfNull(providers);
        ArgumentNullException.ThrowIfNull(catalog);

        ProviderEntry? provider = providers.SingleOrDefault(entry =>
            string.Equals(entry.Name, profile.Provider, StringComparison.Ordinal)
        );
        if (provider is null)
        {
            throw Invalid(profile, "provider", "does not name a configured provider");
        }

        // The profile names its provider, so the model id is read in that scope first: the entry's
        // own catalogue id, then the exact id, then the single entry whose wire id it is. A bare id
        // the provider owns therefore resolves instead of failing as ambiguous (#675).
        bool customEntry = CustomModelProfile.IsCustom(provider);
        ModelInfo? known;
        IReadOnlyList<ModelInfo> candidates;
        try
        {
            ScopedModelLookup scoped = catalog.FindFor(provider.Name, profile.Model);
            known = scoped.Match;
            candidates = scoped.Candidates;
            if (known is null && !customEntry)
            {
                // A preset entry keeps the unscoped lookup: a bare id several entries hold is an
                // ambiguity the person resolves, never a guess.
                known = catalog.Find(profile.Model);
            }
        }
        catch (InvalidOperationException exception)
        {
            throw Invalid(profile, "model", exception.Message);
        }

        // The model the profile names, from the entry's scope. A catalogue entry that belongs to the
        // entry's own kind keeps its identity — that is what a preset entry serves, and what the
        // settings section's custom provider already contributes under `<provider id>/<model>`. A
        // custom entry naming a model the catalogue holds under another provider resolves through
        // the entry, checked by the family it serves (#708).
        ModelInfo model =
            !customEntry
            || (
                known is not null
                && string.Equals(known.Provider, provider.Kind, StringComparison.Ordinal)
            )
                ? EntryKindModel(profile, provider, known)
                : CustomModel(profile, provider, known, candidates);

        ProviderApiFamily family;
        Uri? endpoint;
        try
        {
            // Precedence: profile override, then the already-merged discovery/catalog family,
            // then the provider's single family. The endpoint follows the entry's own declared
            // URL for the family — the user's explicit routing intent — and otherwise keeps a
            // discovered per-model endpoint. Only the preset template (a preset-named entry at
            // the preset's own endpoint) borrows the preset's family URL; any other instance
            // routes what it declares and is refused otherwise, so its credential never reaches
            // a vendor URL it never named (#1162).
            family = ProviderFamilyResolver.Resolve(
                profile.ApiFamily ?? model.ApiFamily,
                provider.ChatFamilies,
                provider.Name,
                model.Id
            );
            endpoint = provider.UrlFor(family)
                ?? model.Endpoint
                ?? TemplateUrlFor(provider, family);
        }
        catch (InvalidOperationException exception)
        {
            throw Invalid(profile, "apiFamily", exception.Message);
        }

        if (endpoint is null)
        {
            throw Invalid(
                profile,
                "apiFamily",
                $"provider '{provider.Name}' serves {ProviderApiFamilies.NamesFor(provider.Families)} and declares no URL for family '{ProviderApiFamilies.Name(family)}'; add \"baseUrls.{ProviderApiFamilies.Name(family)}\" to the provider entry"
            );
        }

        if (family == ProviderApiFamily.SystemOne)
        {
            RefuseSystemOneAlias(profile, model, catalog);
        }

        ValidateReasoning(profile, model);
        ValidateOutput(profile, model);
        ValidateTemperature(profile, model);
        int contextWindow = ValidateContextWindow(profile, model);
        ModelCapabilityDescriptor capabilities = (
            model.Capabilities ?? new ModelCapabilityDescriptor()
        )
            .Overlay(discoveredCapabilities)
            .Overlay(profile.CapabilitiesOverride);
        return new ResolvedModelProfile(
            profile,
            provider,
            model with
            {
                Endpoint = endpoint,
                ApiFamily = ProviderApiFamilies.Name(family),
                Capabilities = capabilities,
                // The entry's declared headers ride on the model: the credential pipeline merges
                // them with the kind preset's and renders the templates at send time. Values are
                // references and templates, never resolved secrets.
                ProviderHeaders = provider.Headers,
                CredentialPlacement = provider.PlacementFor(family).ToCompact(),
            },
            contextWindow,
            capabilities
        );
    }

    /// <summary>
    /// The template's URL for a family, for a preset entry only: an entry named after its kind's
    /// preset whose base URL is that preset's own endpoint is the template's configuration — the
    /// shape the setup wizard writes and the shape the default-provider path synthesises — so a
    /// family it does not spell out (System One among them) stays routable. Anything else is a user
    /// instance: the entry's credential must only ever travel to a URL the entry itself declared.
    /// </summary>
    private static Uri? TemplateUrlFor(ProviderEntry provider, ProviderApiFamily family)
    {
        ProviderPreset? preset = ProviderPresets.Find(provider.Kind);
        return
            preset is not null
            && !CustomModelProfile.IsCustom(provider)
            && ProviderEndpoint.IsOwn(provider.BaseUrl, preset)
            ? preset.UrlFor(family)
            : null;
    }

    /// <summary>
    /// The model a custom entry's profile names: built on the entry, checked by the family the
    /// entry serves, with the facts of a matching catalogue entry and never its pricing (#708).
    /// </summary>
    private static ModelInfo CustomModel(
        ModelProfile profile,
        ProviderEntry provider,
        ModelInfo? known,
        IReadOnlyList<ModelInfo> candidates
    )
    {
        try
        {
            return CustomModelProfile.Resolve(profile, provider, known, candidates);
        }
        catch (InvalidOperationException exception)
        {
            throw Invalid(profile, "provider", exception.Message);
        }
    }

    /// <summary>
    /// The catalogue entry the entry's own kind serves, with the check that no other vendor's
    /// model is sent through it.
    /// </summary>
    private static ModelInfo EntryKindModel(
        ModelProfile profile,
        ProviderEntry provider,
        ModelInfo? model
    )
    {
        if (model is null)
        {
            throw Invalid(profile, "model", $"'{profile.Model}' is not in the model catalog");
        }

        if (!string.Equals(model.Provider, provider.Kind, StringComparison.Ordinal))
        {
            throw Invalid(
                profile,
                "provider",
                $"'{provider.Name}' has kind '{provider.Kind}', but model '{model.Id}' belongs to '{model.Provider}'"
            );
        }

        return model;
    }

    private static void ValidateReasoning(ModelProfile profile, ModelInfo model)
    {
        if (profile.ReasoningLevel is { } level)
        {
            if (level is not ("low" or "medium" or "high"))
            {
                throw Invalid(profile, "reasoningLevel", "must be low, medium, or high");
            }

            if (model.Reasoning is not ("effort" or "budget"))
            {
                throw Invalid(
                    profile,
                    "reasoningLevel",
                    $"model '{model.Id}' has no level control"
                );
            }
        }

        if (profile.ReasoningBudget is int budget)
        {
            if (
                budget <= 0
                || model.Reasoning != "budget"
                || model.MaxOutput is not int maximum
                || budget > maximum
            )
            {
                throw Invalid(
                    profile,
                    "reasoningBudget",
                    $"model '{model.Id}' does not support a positive token budget up to its maximum output"
                );
            }

            if (profile.ReasoningLevel is not null)
            {
                throw Invalid(profile, "reasoningBudget", "cannot be combined with reasoningLevel");
            }
        }
    }

    private static void ValidateOutput(ModelProfile profile, ModelInfo model)
    {
        if (profile.MaxOutput is int maximum)
        {
            if (maximum <= 0 || model.MaxOutput is not int supported || maximum > supported)
            {
                throw Invalid(
                    profile,
                    "maxOutput",
                    $"model '{model.Id}' does not support a positive limit up to {model.MaxOutput?.ToString(System.Globalization.CultureInfo.InvariantCulture) ?? "unknown"}"
                );
            }
        }
    }

    private static void ValidateTemperature(ModelProfile profile, ModelInfo model)
    {
        if (profile.Temperature is decimal temperature)
        {
            if (!model.SupportsTemperature || temperature is < 0m or > 2m)
            {
                throw Invalid(
                    profile,
                    "temperature",
                    $"model '{model.Id}' does not support this value"
                );
            }
        }
    }

    private static int ValidateContextWindow(ModelProfile profile, ModelInfo model)
    {
        if (profile.ContextWindow is not int window)
        {
            return model.ContextWindow;
        }

        if (window <= 0 || model.ContextWindow <= 0 || window > model.ContextWindow)
        {
            throw Invalid(
                profile,
                "contextWindow",
                $"must be positive and no greater than model '{model.Id}' window {model.ContextWindow.ToString(System.Globalization.CultureInfo.InvariantCulture)}"
            );
        }

        return window;
    }

    /// <summary>
    /// A System One profile names an exact version: an alias — a tilde-prefixed id or an id
    /// ending in <c>latest</c> — resolves to whatever the provider serves today, and a provider
    /// upgrade can change probabilities behind it. The refusal names the alias and the exact
    /// version the catalog records for it, so the fix is a one-word edit.
    /// </summary>
    private static void RefuseSystemOneAlias(
        ModelProfile profile,
        ModelInfo model,
        ModelCatalog catalog
    )
    {
        foreach (string alias in new[] { model.Id, model.WireId }.OfType<string>())
        {
            if (!IsAlias(alias))
            {
                continue;
            }

            string? resolved = ResolvedAliasVersion(catalog, model.Provider, alias);
            if (resolved is null)
            {
                throw Invalid(
                    profile,
                    "model",
                    $"'{alias}' is an alias; System One decision profiles must pin an exact version, "
                        + "and the catalog does not record which one it resolves to. Name the exact "
                        + "version the provider serves."
                );
            }

            throw Invalid(
                profile,
                "model",
                $"'{alias}' is an alias and currently resolves to '{resolved}'; pin that exact "
                    + "version, because a provider upgrade can change probabilities behind the alias."
            );
        }
    }

    /// <summary>
    /// The exact version behind an alias, from the catalog: the same provider's entry whose id or
    /// wire id extends the alias's non-<c>latest</c> prefix. Unknown when more than one entry
    /// competes or none exists — the refusal then says so instead of guessing.
    /// </summary>
    private static bool IsAlias(string id) =>
        id.StartsWith('~') || id.EndsWith("latest", StringComparison.Ordinal);

    private static string? ResolvedAliasVersion(
        ModelCatalog catalog,
        string providerKind,
        string alias
    )
    {
        if (!alias.EndsWith("latest", StringComparison.Ordinal))
        {
            string exact = alias.TrimStart('~');
            return catalog.Models.Any(candidate =>
                string.Equals(candidate.Provider, providerKind, StringComparison.Ordinal)
                && string.Equals(candidate.WireId ?? candidate.Id, exact, StringComparison.Ordinal)
            )
                ? exact
                : null;
        }

        string prefix = alias[..^"latest".Length].TrimStart('~').TrimEnd('-');
        if (prefix.Length == 0)
        {
            return null;
        }

        string[] versions =
        [
            .. catalog
                .Models.Where(candidate =>
                    string.Equals(candidate.Provider, providerKind, StringComparison.Ordinal)
                    && !candidate.Id.EndsWith("latest", StringComparison.Ordinal)
                )
                .Select(candidate => candidate.WireId ?? candidate.Id)
                .Distinct(StringComparer.Ordinal)
                .Where(version =>
                    version.StartsWith(prefix, StringComparison.Ordinal)
                    && version.Length > prefix.Length
                    && version[prefix.Length] is '.' or '-' or >= '0' and <= '9'
                ),
        ];
        return versions is [string version] ? version : null;
    }

    private static InvalidDataException Invalid(
        ModelProfile profile,
        string field,
        string reason
    ) => new($"Profile '{profile.Name}' has invalid '{field}': {reason}.");
}

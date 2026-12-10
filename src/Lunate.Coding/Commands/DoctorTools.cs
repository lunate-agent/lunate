using Lunate.Ai;

namespace Lunate.Coding;

/// <summary>
/// The tools a print run is offered from the built-in composition. <see cref="HarnessFactory.CreateTools"/>
/// registers the core set plus the optional and usage-backed names the settings select, but a
/// usage-backed name is registered only when its usage resolves here — <c>semantic_search</c> needs an
/// embeddings binding, <c>generate_image</c> an image binding and <c>decide</c> a decision profile — so
/// a configured name whose usage does not resolve is reported as not offered with the reason, never
/// as offered. The embedding and image bindings also resolve their credential while they build, so
/// their offered check includes it; the decision client defers that resolution and registers without
/// it. The print mode overlay withholds <c>ask_user</c>, <c>todo</c>, <c>web_search</c> and
/// <c>web_fetch</c>, so this list is the print path's and carries none of them. Extension- and
/// MCP-provided tools exist only after their host or server starts, which an offline report must not
/// start, so they are not part of this list.
/// </summary>
internal static class DoctorTools
{
    internal const string GenerateImage = "generate_image";
    internal const string Decide = "decide";

    /// <summary>
    /// The names <see cref="HarnessFactory.CreateTools"/> registers for a bare print-mode workspace,
    /// in its registration order — the core names minus what the print overlay withholds; a test pins
    /// the factory and this table together.
    /// </summary>
    internal static IReadOnlyList<string> Core =>
        [.. OptionalTools.CoreNames.Where(name => !PrintOverlay.Withholds(name))];

    /// <summary>
    /// The offered names in composition order — core, the usage-backed image tool, the configured
    /// optional tools and the decision tool — plus every configured name this environment cannot
    /// register.
    /// </summary>
    internal static DoctorToolPlan Plan(AgentSettings? settings, DoctorModelSources sources)
    {
        ArgumentNullException.ThrowIfNull(sources);
        var offered = new List<string>(Core);
        var notOffered = new List<DoctorToolRefusal>();
        if (settings is not null)
        {
            if (
                settings.Usages.TryGetValue(ImageGenerationUsage.Usage, out string? imageProfile)
                && !string.IsNullOrWhiteSpace(imageProfile)
            )
            {
                Add(
                    GenerateImage,
                    ProfileReason(
                        settings,
                        sources,
                        imageProfile,
                        ImageGenerationUsage.RequireImageOutput,
                        ImageGenerationUsage.Usage,
                        requireCredential: true
                    ),
                    offered,
                    notOffered
                );
            }

            foreach (string name in settings.Tools.Extra)
            {
                if (!OptionalTools.IsName(name) || offered.Contains(name, StringComparer.Ordinal))
                {
                    continue;
                }

                if (name != OptionalTools.SemanticSearch)
                {
                    offered.Add(name);
                    continue;
                }

                Add(name, SemanticSearchReason(settings, sources), offered, notOffered);
            }
        }

        if (settings?.Decisions.Tool == true)
        {
            Add(Decide, DecisionReason(settings, sources), offered, notOffered);
        }

        return new DoctorToolPlan(offered, notOffered);
    }

    private static void Add(
        string name,
        string? reason,
        List<string> offered,
        List<DoctorToolRefusal> notOffered
    )
    {
        if (reason is null)
        {
            offered.Add(name);
        }
        else if (!notOffered.Exists(refusal => refusal.Name == name))
        {
            notOffered.Add(new DoctorToolRefusal(name, reason));
        }
    }

    /// <summary>
    /// Why <c>semantic_search</c> would not be registered: without an <c>usages.embeddings</c> profile
    /// the startup refuses the run, and an unresolvable or incapable profile or an unavailable
    /// embedding credential refuses it too, so the name never reaches a model.
    /// </summary>
    private static string? SemanticSearchReason(
        AgentSettings settings,
        DoctorModelSources sources
    ) =>
        settings.Usages.TryGetValue(EmbeddingsUsage.Usage, out string? profile)
        && !string.IsNullOrWhiteSpace(profile)
            ? ProfileReason(
                settings,
                sources,
                profile,
                EmbeddingsUsage.RequireEmbeddingsCapability,
                EmbeddingsUsage.Usage,
                requireCredential: true
            )
            : "no 'usages.embeddings' profile is set, so a run with semantic_search refuses to "
                + "start; bind 'usages.embeddings' or remove 'semantic_search' from 'tools.extra'";

    /// <summary>Why <c>decide</c> would not be registered: the harness adds it only when the
    /// decision profile resolved and the setting asked for it.</summary>
    private static string? DecisionReason(AgentSettings settings, DoctorModelSources sources) =>
        settings.Decisions.Profile is { Length: > 0 } profile && !string.IsNullOrWhiteSpace(profile)
            ? ProfileReason(
                settings,
                sources,
                profile,
                DecisionUsageModels.RequireDecisionCapability,
                "decision"
            )
            : "no 'decisions.profile' is set, so the decision layer stays off";

    /// <summary>
    /// Resolves a usage profile the way the run does — the settings profile first, then the catalog
    /// and provider entries — and checks the usage's declared requirement, then, for a usage whose
    /// client is built eagerly, whether its credential resolves. It builds no client and makes no
    /// request; null means the run would register the tool.
    /// </summary>
    private static string? ProfileReason(
        AgentSettings settings,
        DoctorModelSources sources,
        string profileName,
        Action<ResolvedModelProfile> require,
        string usage,
        bool requireCredential = false
    )
    {
        if (sources.Catalog is not { } catalog)
        {
            return sources.Error is { } error
                ? FormattableString.Invariant($"the model sources could not be read: {error}")
                : "the model sources could not be read";
        }

        try
        {
            ResolvedModelProfile profile = ModelSelectionResolver.ResolveChatModel(
                profileName,
                settings,
                sources.Providers,
                catalog
            );
            require(profile);
            if (
                requireCredential
                && sources.UsageCredentialReason?.Invoke(profile) is { } credentialReason
            )
            {
                return FormattableString.Invariant(
                    $"the {usage} profile '{profileName}' is unavailable: {credentialReason}"
                );
            }

            return null;
        }
        catch (Exception exception)
            when (exception
                    is UnknownModelException
                        or InvalidDataException
                        or UnauthorizedAccessException
                        or InvalidOperationException
                        or ArgumentException
                        or NotSupportedException
            )
        {
            return FormattableString.Invariant(
                $"the {usage} profile '{profileName}' is unavailable: {exception.Message}"
            );
        }
    }
}

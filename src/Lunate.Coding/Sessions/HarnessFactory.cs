using Lunate.Agent;
using Lunate.Ai;
using Lunate.Extensibility;
using Lunate.Extensibility.Abstractions;
using Microsoft.Extensions.Logging.Abstractions;
using AgentToolExposure = Lunate.Agent.ToolExposure;

namespace Lunate.Coding;

/// <summary>
/// Composition shared by the coding frontends: the workspace tool set, the session file, the model
/// resolution and the client factory. Both print mode and the interactive session build the same
/// harness around these. Extension tools are composed by the extension host and supplied alongside
/// the core tool set.
/// </summary>
internal static class HarnessFactory
{
    internal static ToolRegistry CreateTools(
        Workspace workspace,
        ITextFileAccess? files = null,
        SkillReadAllowance? skillReadAllowance = null,
        IExtensionLog? log = null,
        IReadOnlyList<string>? extraTools = null,
        CredentialRedactor? redaction = null,
        WriteVerifierRegistry? writeVerifiers = null,
        WriteVerificationMode verificationMode = WriteVerificationMode.Block,
        WriteVerificationRefusalTracker? refusalTracker = null,
        TimeSpan? bashChangeScanTimeout = null,
        bool bashGuardEnabled = true,
        BashGuard? bashGuard = null,
        IExecutionEnvironment? environment = null,
        BashJobRegistry? bashJobs = null,
        Func<EmbeddingsBinding?>? embeddings = null,
        Func<ImageGenerationBinding?>? imageGeneration = null,
        WebSearchConfiguration? webSearch = null,
        int semanticSearchMaxChunks = SemanticSearchSettings.DefaultMaxChunks,
        Func<string, bool>? withheld = null
    )
    {
        refusalTracker ??= new WriteVerificationRefusalTracker();
        bashJobs ??= new BashJobRegistry();
        webSearch ??= new WebSearchConfiguration();
        // The one composition seam: a configured search credential's `env:` name joins the strip
        // list every tool child's inherited environment is filtered by, like a provider's does.
        webSearch.RegisterCredential();
        var tools = new ToolRegistry();
        tools.Add(new ReadTool(workspace, files, skillReadAllowance));
        tools.Add(
            new WriteTool(
                workspace,
                null,
                files,
                redaction,
                writeVerifiers is null ? null : writeVerifiers.Find,
                verificationMode,
                refusalTracker
            )
        );
        tools.Add(
            new EditTool(
                workspace,
                null,
                files,
                redaction,
                writeVerifiers is null ? null : writeVerifiers.Find,
                verificationMode,
                refusalTracker
            )
        );
        tools.Add(
            new BashTool(
                workspace,
                null,
                null,
                log,
                bashGuard ?? new BashGuard(),
                bashChangeScanTimeout,
                bashGuardEnabled,
                environment,
                bashJobs
            )
        );
        tools.Add(new BashOutputTool(bashJobs));
        tools.Add(new BashKillTool(bashJobs));
        tools.Add(new TodoTool());
        tools.Add(new RememberTool(workspace, files: files));
        tools.Add(new WebSearchTool(webSearch));
        tools.Add(new WebFetchTool());
        // The image tool is offered only when its usage resolves; an unset `usages.image` adds
        // nothing and warns nothing, and an unusable profile warns once from the resolver.
        if (imageGeneration?.Invoke() is { } imageBinding)
        {
            tools.Add(new GenerateImageTool(workspace, imageBinding));
        }

        AddOptionalTools(tools, workspace, extraTools, embeddings, semanticSearchMaxChunks);
        Withhold(tools, withheld);
        return tools;
    }

    /// <summary>
    /// Removes the tools a mode withholds from a composed registry (ADR-0048: a layer narrows the
    /// mode's tool set). A print run's own table is <see cref="PrintOverlay.Withholds"/>; the removal
    /// runs inside composition, before the registry is declared to a model, so a withheld tool is
    /// never declared, never callable and never in the run's tool stubs.
    /// </summary>
    private static void Withhold(ToolRegistry tools, Func<string, bool>? withheld)
    {
        if (withheld is null)
        {
            return;
        }

        foreach (ITool tool in tools.Tools.ToList())
        {
            if (withheld(tool.Name))
            {
                tools.Remove(tool.Name);
            }
        }
    }

    /// <summary>
    /// Adds the configured optional search tools. Registration is additive and skips any name the
    /// registry already provides, so a core tool can never be shadowed; the settings validator
    /// rejects core names before this point, and this guard keeps the factory safe on its own.
    /// </summary>
    private static void AddOptionalTools(
        ToolRegistry tools,
        Workspace workspace,
        IReadOnlyList<string>? names,
        Func<EmbeddingsBinding?>? embeddings,
        int semanticSearchMaxChunks
    )
    {
        if (names is not { Count: > 0 })
        {
            return;
        }

        foreach (string name in names)
        {
            if (!OptionalTools.IsName(name) || tools.Find(name) is not null)
            {
                continue;
            }

            switch (name)
            {
                case "grep":
                    tools.Add(new GrepTool(workspace));
                    break;
                case "find":
                    tools.Add(new FindTool(workspace));
                    break;
                case "ls":
                    tools.Add(new LsTool(workspace));
                    break;
                case OptionalTools.SemanticSearch:
                    // The tool is offered only when it can run: an enabled name without a
                    // resolved embeddings profile registers nothing (the resolver warns once).
                    if (embeddings?.Invoke() is { } binding)
                    {
                        tools.Add(
                            new SemanticSearchTool(
                                workspace,
                                binding,
                                maxChunks: semanticSearchMaxChunks
                            )
                        );
                    }

                    break;
            }
        }
    }

    /// <summary>
    /// Starts the semantic index's warm-up for a composed session. The frontends call this once,
    /// right after they build the main tool registry; a registry without the tool (not enabled, or
    /// not offered) does nothing, and a child workspace factory never calls it. The background task
    /// is returned so the caller can hand it out instead of a cache path: composition never waits for
    /// it (ADR-0047), but a caller that needs the index ready can await it.
    /// </summary>
    internal static Task? WarmSemanticIndex(ToolRegistry tools, CancellationToken cancellationToken)
    {
        ArgumentNullException.ThrowIfNull(tools);
        return tools.Find(SemanticSearchTool.ToolName) is SemanticSearchTool semantic
            ? semantic.Warm(cancellationToken)
            : null;
    }

    /// <summary>
    /// The workspace-tool factory of a run: the child's own base tool set and active extension
    /// tools, plus the inherited tools that are safe in any root (the MCP tools whose server is marked
    /// workspace-independent). Project MCP tools and their servers stay in the parent's directory
    /// and are not offered. The child session inherits the run's redactor, so the parent passes it
    /// here and the child's write/edit tools refuse a placeholder over the value it stands for.
    /// </summary>
    internal static Func<string, ToolRegistry> CreateWorkspaceTools(
        Func<string, IReadOnlyList<ITool>>? extensionTools,
        IReadOnlyList<ITool> inheritedTools,
        Func<string, IReadOnlyList<string>>? skillReadRoots = null,
        IExtensionLog? log = null,
        IReadOnlyList<string>? extraTools = null,
        CredentialRedactor? redaction = null,
        WriteVerifierRegistry? writeVerifiers = null,
        WriteVerificationMode verificationMode = WriteVerificationMode.Block,
        WriteVerificationRefusalTracker? refusalTracker = null,
        bool bashGuardEnabled = true,
        IExecutionEnvironment? environment = null,
        BashJobRegistry? bashJobs = null,
        Func<EmbeddingsBinding?>? embeddings = null,
        Func<ImageGenerationBinding?>? imageGeneration = null,
        WebSearchConfiguration? webSearch = null,
        int semanticSearchMaxChunks = SemanticSearchSettings.DefaultMaxChunks,
        Func<string, bool>? withheld = null
    )
    {
        ArgumentNullException.ThrowIfNull(inheritedTools);
        refusalTracker ??= new WriteVerificationRefusalTracker();
        return root =>
        {
            ToolRegistry tools = CreateTools(
                new Workspace(root),
                skillReadAllowance: skillReadRoots is null
                    ? null
                    : new SkillReadAllowance(skillReadRoots(root)),
                log: log,
                extraTools: extraTools,
                redaction: redaction,
                writeVerifiers: writeVerifiers,
                verificationMode: verificationMode,
                refusalTracker: refusalTracker,
                bashGuardEnabled: bashGuardEnabled,
                environment: environment,
                bashJobs: bashJobs,
                embeddings: embeddings,
                imageGeneration: imageGeneration,
                webSearch: webSearch,
                semanticSearchMaxChunks: semanticSearchMaxChunks,
                withheld: withheld
            );
            if (extensionTools is not null)
            {
                foreach (ITool tool in extensionTools(root))
                {
                    if (withheld?.Invoke(tool.Name) != true && tools.Find(tool.Name) is null)
                    {
                        tools.Add(tool);
                    }
                }
            }

            foreach (ITool tool in inheritedTools)
            {
                if (withheld?.Invoke(tool.Name) != true && tools.Find(tool.Name) is null)
                {
                    tools.Add(tool);
                }
            }

            return tools;
        };
    }

    /// <summary>
    /// Narrows the composed registry to the exact model-facing names the launch selected. A null
    /// list keeps the registry as composed; <c>--no-tools</c> is the empty list. An unknown name is
    /// reported with the available names in registration order and leaves the registry untouched.
    /// </summary>
    internal static bool TryFilterTools(
        ToolRegistry tools,
        IList<ITool>? inherited,
        LaunchOptions launch,
        out string? error
    )
    {
        ArgumentNullException.ThrowIfNull(tools);
        ArgumentNullException.ThrowIfNull(launch);

        error = null;
        IReadOnlyList<string>? requested = launch.NoTools ? [] : launch.Tools;
        if (requested is not null && launch.ExtraTools is { Count: > 0 } extra)
        {
            // The optional names in --tools were extracted from the filter list; they are part
            // of the selection, so a mixed list such as "read,grep" keeps both.
            requested = [.. requested, .. extra];
        }

        if (requested is null)
        {
            return true;
        }

        List<string> available = [];
        foreach (ITool tool in tools.Tools)
        {
            if (tool.Exposure is AgentToolExposure.Direct or AgentToolExposure.ModelOnly)
            {
                available.Add(tool.Name);
            }
        }

        List<string> unknown = [];
        foreach (string name in requested)
        {
            if (!available.Contains(name, StringComparer.Ordinal))
            {
                unknown.Add(name);
            }
        }

        if (unknown.Count > 0)
        {
            string names = string.Join(", ", unknown.Select(name => $"'{name}'"));
            error =
                $"--tools names unknown tools: {names}; available: {string.Join(", ", available)}";
            return false;
        }

        HashSet<string> requestedNames = new(requested, StringComparer.Ordinal);
        foreach (ITool tool in tools.Tools.ToList())
        {
            if (!requestedNames.Contains(tool.Name))
            {
                tools.Remove(tool.Name);
            }
        }

        if (inherited is not null)
        {
            for (int index = inherited.Count - 1; index >= 0; index--)
            {
                if (!requestedNames.Contains(inherited[index].Name))
                {
                    inherited.RemoveAt(index);
                }
            }
        }

        return true;
    }

    internal static string DefaultSessionDirectory(Workspace workspace) =>
        workspace.GitCommonDir is { } identity
            ? SessionPaths.ForRepository(identity, workspace.WorktreeRoot)
            : SessionPaths.ForProject(workspace.WorktreeRoot);

    /// <summary>
    /// The values the session's persistence boundary needs: the auth store, the provider
    /// environment, the search backend's credential, the extension secret files and the MCP config
    /// files. Collected exactly once and then handed to both the tools (the write/edit guards) and
    /// the session (persistence), so both see the same values.
    /// </summary>
    internal static CredentialRedactor CollectRedaction(
        string? authPath,
        Func<string, string?>? environment,
        string? storePath,
        string worktreeRoot,
        string? mcpConfigPath = null,
        string? mcpAgentsConfigPath = null,
        string? providerStorePath = null,
        string? webSearchCredential = null
    )
    {
        ArgumentException.ThrowIfNullOrWhiteSpace(worktreeRoot);
        List<string> configPaths =
        [
            mcpAgentsConfigPath ?? McpComposition.DefaultAgentsConfigPath,
            mcpConfigPath ?? McpComposition.DefaultConfigPath,
            .. McpComposition.ProjectConfigPaths(worktreeRoot),
        ];
        return CredentialRedactorSource.Collect(
            AuthStore.Load(authPath, environment),
            environment ?? Environment.GetEnvironmentVariable,
            storePath ?? ExtensionHostOptions.Default.StorePath,
            configPaths,
            providerStorePath ?? AuthStore.ProviderStoreFilePath(authPath),
            webSearchCredential
        );
    }

    /// <summary>
    /// Gives a session the redactor its persistence boundary uses: every line the session file and
    /// spill files receive has the credentials this host knows replaced. The same redactor backs
    /// the write/edit guards, so the placeholder the context holds is the one the guards refuse.
    /// </summary>
    internal static void AttachRedaction(Session session, CredentialRedactor redactor)
    {
        ArgumentNullException.ThrowIfNull(session);
        session.Redactor = redactor;
    }

    /// <summary>
    /// Creates the session file under the directory with its id as the file name (the store names
    /// sessions <c>&lt;sessionId&gt;.jsonl</c>): create, rename to the assigned or caller-chosen id,
    /// reload.
    /// </summary>
    internal static Session CreateSession(
        string directory,
        Workspace workspace,
        string? sessionId = null,
        TimeProvider? timeProvider = null
    )
    {
        TimeProvider clock = timeProvider ?? TimeProvider.System;
        return SessionProvisioning.Create(
            directory,
            provisional =>
                sessionId is null
                    ? Session.Create(
                        provisional,
                        workspace.WorktreeRoot,
                        workspace.GitCommonDir,
                        workspace.WorktreeRoot,
                        clock
                    )
                    : Session.Create(
                        provisional,
                        workspace.WorktreeRoot,
                        workspace.GitCommonDir,
                        workspace.WorktreeRoot,
                        sessionId,
                        clock
                    ),
            clock
        );
    }

    /// <summary>
    /// Loads the model catalog with the stored custom providers layered over the files, so
    /// <c>/model</c> and model resolution see them through the same lookup as a preset entry.
    /// </summary>
    internal static ModelCatalog LoadCatalog(AgentSettings settings, string? modelsPath)
    {
        ArgumentNullException.ThrowIfNull(settings);
        ModelCatalog catalog = ModelCatalog.Load(modelsPath);
        return settings.Providers.Count == 0
            ? catalog
            : catalog.WithAdditionalModels([
                .. settings.Providers.Select(provider => provider.ToModelInfo()),
            ]);
    }

    internal static ModelInfo ResolveModel(string? modelId, ModelCatalog catalog)
    {
        if (string.IsNullOrWhiteSpace(modelId))
        {
            // The machine has no chat answer: name the command that configures one (spec: The
            // wizard trigger), never the settings key the command writes.
            throw new SetupRequiredException();
        }

        try
        {
            ModelInfo model = catalog.Find(modelId)
                ?? throw new UnknownModelException(
                    $"Model '{modelId}' is not in the catalog. Run lunate --discover <name-or-url> "
                        + $"to draft a models.json entry or add '{modelId}' to ~/.lunate/models.json."
                );
            RefuseSystemOneChatModel(model);
            return model;
        }
        catch (InvalidOperationException exception)
        {
            // An ambiguous bare id already names every candidate and the qualified-id fix; the
            // configuration-error path owns the message and the exit code.
            throw new UnknownModelException(exception.Message);
        }
    }

    /// <summary>
    /// The chat path of a run refuses a <c>systemone</c> model before any client is built: the
    /// family is decision-only, and the refusal names it and the fix.
    /// </summary>
    private static void RefuseSystemOneChatModel(ModelInfo model)
    {
        if (string.Equals(model.ApiFamily, ProviderApiFamilies.SystemOne, StringComparison.Ordinal))
        {
            throw new InvalidOperationException(
                $"Model '{model.Id}' is of the 'systemone' API family; System One is decision-only "
                    + "and cannot serve chat. Use it as 'decisions.profile', or pick a chat model."
            );
        }
    }

    internal static IChatClientFactory CreateFactory(
        string? authPath,
        Func<string, string?>? environment
    ) => CreateFactory(AuthStore.Load(authPath, environment));

    /// <summary>
    /// The factory over an already loaded auth store: the interactive session resolves the store
    /// once, for the client and for the welcome header's first-run check.
    /// </summary>
    internal static IChatClientFactory CreateFactory(AuthStore auth)
    {
        ArgumentNullException.ThrowIfNull(auth);
        return new ChatClientFactory(NullLoggerFactory.Instance, namedKeySource: auth.TryGet);
    }

    /// <summary>
    /// The web search configuration of a run: the resolved <c>tools.webSearch</c> section plus the
    /// credential sources provider credentials resolve from, so a backend's reference is resolved
    /// the same way a provider's is.
    /// </summary>
    internal static WebSearchConfiguration CreateWebSearch(
        AgentSettings settings,
        AuthStore auth,
        Func<string, string?> environment
    )
    {
        ArgumentNullException.ThrowIfNull(settings);
        ArgumentNullException.ThrowIfNull(auth);
        ArgumentNullException.ThrowIfNull(environment);
        return new WebSearchConfiguration(settings.Tools.WebSearch, auth.TryGet, environment);
    }
}

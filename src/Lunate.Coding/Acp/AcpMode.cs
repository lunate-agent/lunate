using Lunate.Agent;
using Lunate.Ai;
using Lunate.Extensibility.Abstractions;
using Lunate.Protocols;

namespace Lunate.Coding;

/// <summary>
/// ACP mode: <c>lunate --acp</c> serves the Agent Client Protocol over stdio so editors drive
/// Lunate as their agent. Nothing but protocol frames may reach stdout; every diagnostic goes to
/// stderr. Approvals compose the configured policy with the client's permission request, and the
/// read/write/edit tools use the editor's file system when the client offered it at initialize;
/// there is no yolo in ACP mode.
/// </summary>
internal static class AcpMode
{
    internal static int Run(
        TextWriter errors,
        Stream input,
        Stream output,
        CancellationToken ct,
        ExtensionSeams? extensions = null,
        string? mcpConfigPath = null,
        string? mcpAgentsConfigPath = null,
        LaunchOptions? launch = null,
        string? hardlinkScanRoot = null,
        IHardlinkScanFileSystem? hardlinkScanFileSystem = null
    )
    {
        var interaction = new AcpUserInteraction(line => errors.WriteLine($"lunate: {line}"));
        Action<string> serverLog = line =>
            interaction.Notify(new UserNotice(NoticeLevel.Info, line));

        // The host composes once at serve start (the session's first use) and every session/new
        // reuses the same hook seam and the MCP tools listed once here.
        ExtensionSession? host = null;
        McpToolSet? mcp = null;
        List<ITool> mcpTools = [];
        List<ITool> inheritedTools = [];
        List<BashJobRegistry> bashJobRegistries = [];
        try
        {
            var workspace = new Workspace(Environment.CurrentDirectory);
            LunateHome.StoreOutsideWorkspace(workspace.WorktreeRoot, workspace.RepoRoot);
            IExtensionLog log = extensions?.Log ?? new StderrExtensionLog(errors);
            AgentSettings settings = SettingsStore.ApplyLaunch(
                SettingsStore.Resolve(null, null),
                launch ?? new LaunchOptions()
            );
            // ACP keeps tool commands on the host in this change, so a container selection is
            // refused here exactly like --env: serving a session whose commands would run
            // host-side is the silent fallback the setting forbids. The per-session harness asks
            // again, because settings resolve for every session/new.
            if (AcpExecutionEnvironmentRefusal.Applies(settings))
            {
                errors.WriteLine($"lunate: {AcpExecutionEnvironmentRefusal.Text}");
                return AcpExecutionEnvironmentRefusal.ExitCode;
            }

            // A machine with no chat answer never serves a frame: an editor session would fail
            // every session/new, so the serve start refuses with the one configure-it message and
            // the spec's exit code (spec: The wizard trigger — "machine modes never open the
            // wizard"). Launch flags count, exactly as the per-session harness reads them.
            if (SetupRefusal.Applies(settings))
            {
                errors.WriteLine($"lunate: {SetupRefusal.Text}");
                return SetupRefusal.ExitCode;
            }

            if (settings.BashGuard)
            {
                StateRootHardlinkScan.Report(hardlinkScanRoot, hardlinkScanFileSystem, warning =>
                    errors.WriteLine("lunate: " + warning)
                );
            }

            // The host composes in every mode: with --no-extensions it composes nothing at all —
            // built-ins included — so no store scan, trust question or third-party load runs
            // (design §1).
            host = ComposeExtensions(
                (extensions ?? new ExtensionSeams()) with
                {
                    WorkspaceServiceCapLimit = settings.Roslyn.MaxLoadedWorkspaces,
                },
                workspace,
                errors,
                ct
            );

            mcp = McpComposition
                .ComposeAsync(
                    workspace,
                    mcpConfigPath,
                    mcpAgentsConfigPath,
                    extensions,
                    new NonInteractiveMcpConfigTrustPrompt(),
                    new NonInteractiveMcpServerApprovalPrompt(),
                    log,
                    notice => interaction.Notify(notice),
                    ct
                )
                .GetAwaiter()
                .GetResult();

            if (host is not null)
            {
                // Extension tools first, in registration order, then the MCP tools (design D7);
                // the activation filter runs once per composition, so an inactive tool never
                // enters the served lists, the model declarations or the inherited snapshot, and
                // the withheld ones are recorded for the /extensions view.
                IReadOnlyList<ITool> extensionTools = host.ComposeTools(workspace);
                mcpTools.AddRange(extensionTools);
                inheritedTools.AddRange(
                    extensionTools.Where(tool => !host.IsWorkspaceBoundTool(tool))
                );
                // The configured names are the collision baseline: a same-named registration is
                // skipped before listing (the configured server wins); nothing starts before.
                ExtensionMcpServers servers = host.ComposeMcpServers(
                    McpNameCollisions.ConfiguredServers(mcp)
                );
                ToolComposition.AddSkippingTaken(
                    mcpTools,
                    servers.ListToolsAsync(ct).GetAwaiter().GetResult(),
                    "an extension-registered MCP server",
                    notice => interaction.Notify(new UserNotice(NoticeLevel.Warning, notice))
                );
            }

            if (mcp is not null)
            {
                ToolComposition.AddSkippingTaken(
                    mcpTools,
                    mcp.ListToolsAsync(ct).GetAwaiter().GetResult(),
                    "mcp.json",
                    notice => interaction.Notify(new UserNotice(NoticeLevel.Warning, notice))
                );
                // A child run in another worktree may be offered the tools of servers explicitly
                // marked workspace-independent (and only those); skipped collisions stay skipped.
                foreach (ITool tool in mcp.ListedToolsFrom(options => options.WorkspaceIndependent))
                {
                    if (mcpTools.Contains(tool))
                    {
                        inheritedTools.Add(tool);
                    }
                }

                McpComposition.NotifyFailures(mcp, notice => interaction.Notify(notice));
            }
        }
        catch (OperationCanceledException) when (ct.IsCancellationRequested)
        {
            DisposeComposition(host, mcp, errors);
            return 130;
        }
        catch (Exception exception)
        {
            // A composition failure is not a session: serving frames against a half-built host
            // (no extension seam, no MCP tools, a workspace the state root guard refused) would
            // answer every editor request with an agent that is missing what the user configured.
            errors.WriteLine($"lunate: the session composition failed: {exception.Message}");
            DisposeComposition(host, mcp, errors);
            return 1;
        }

        try
        {
            CreateServer(serverLog, host)
                .RunAsync(
                    input,
                    output,
                    // The decision profile degrades to no gate on resolve failure; the degrade goes
                    // to the host log, never stdout (only protocol frames own it).
                    context =>
                    {
                        AgentHarness harness = CreateHarness(
                            context,
                            host,
                            mcpTools,
                            inheritedTools,
                            launch,
                            bashJobs: TrackBashJobs(),
                            warn: notice => interaction.Notify(notice)
                        );
                        // The index warms per session/new: the editor's first search should not pay
                        // the walk. The warm-up never blocks the session and never throws; ACP has no
                        // caller that needs the task, so the completion ends here.
                        _ = HarnessFactory.WarmSemanticIndex(harness.Tools, ct);
                        return harness;
                    },
                    ct
                )
                .GetAwaiter()
                .GetResult();
            return 0;
        }
        catch (OperationCanceledException) when (ct.IsCancellationRequested)
        {
            return 130;
        }
        catch (Exception exception)
        {
            errors.WriteLine($"lunate: {exception.Message}");
            return 1;
        }
        finally
        {
            BashJobRegistry[] registries;
            lock (bashJobRegistries)
            {
                registries = [.. bashJobRegistries];
            }

            foreach (BashJobRegistry registry in registries)
            {
                registry.KillAllAsync().GetAwaiter().GetResult();
            }

            DisposeComposition(host, mcp, errors);
        }

        BashJobRegistry TrackBashJobs()
        {
            var registry = new BashJobRegistry();
            lock (bashJobRegistries)
            {
                bashJobRegistries.Add(registry);
            }

            return registry;
        }
    }

    /// <summary>
    /// The ACP server for one serve: the protocol log plus the composed extension host's event
    /// stream, so an in-process observer sees every event the prompt loop receives — before ACP's
    /// own filtering, child runs included (ADR-0040). Without a host there is no stream.
    /// </summary>
    internal static IAcpServer CreateServer(Action<string>? log, ExtensionSession? host) =>
        new LibAcpServer(log, host is null ? null : new Action<AgentEvent>(host.Publish));

    /// <summary>
    /// Composes the ACP host before the first frame is served: the process working directory is the
    /// serve-time workspace (session cwds follow the editor's per-session roots); the trust prompt
    /// defaults to the non-interactive refusal.
    /// </summary>
    private static ExtensionSession ComposeExtensions(
        ExtensionSeams? extensions,
        Workspace workspace,
        TextWriter errors,
        CancellationToken ct
    )
    {
        ExtensionSeams resolved = (extensions ?? new ExtensionSeams()) with
        {
            Log = extensions?.Log ?? new StderrExtensionLog(errors),
        };
        return ExtensionSession
            .StartAsync(workspace.Identity, resolved, ct)
            .GetAwaiter()
            .GetResult();
    }

    private static void DisposeComposition(
        ExtensionSession? host,
        McpToolSet? mcp,
        TextWriter errors
    )
    {
        if (mcp is not null)
        {
            try
            {
                mcp.DisposeAsync().AsTask().GetAwaiter().GetResult();
            }
            catch (Exception exception)
            {
                errors.WriteLine(
                    $"lunate: the MCP servers failed to stop cleanly: {exception.Message}"
                );
            }
        }

        if (host is null)
        {
            return;
        }

        try
        {
            host.DisposeAsync().AsTask().GetAwaiter().GetResult();
        }
        catch (Exception exception)
        {
            errors.WriteLine(
                $"lunate: the extension host failed to stop cleanly: {exception.Message}"
            );
        }
    }

    /// <summary>
    /// The ACP session/new harness: a fresh session per editor session, with the launch prompt
    /// directives recorded on it. Tests inject the client factory and the session directory.
    /// </summary>
    internal static AgentHarness CreateHarness(
        AcpSessionContext context,
        ExtensionSession? host,
        IReadOnlyList<ITool> mcpTools,
        List<ITool> inheritedTools,
        LaunchOptions? launch,
        IChatClientFactory? factory = null,
        string? sessionDirectory = null,
        AgentSettings? settings = null,
        ModelCatalog? catalog = null,
        string? authPath = null,
        BashJobRegistry? bashJobs = null,
        Action<UserNotice>? warn = null
    )
    {
        AgentSettings effective = SettingsStore.ApplyLaunch(
            settings ?? SettingsStore.Resolve(null, null),
            launch ?? new LaunchOptions()
        );
        bashJobs ??= new BashJobRegistry();
        // Every editor session resolves its settings again, so the refusal the serve start gave a
        // stored selection is re-asked here: a session that reached this point with one would run
        // its tool commands on the host, the silent fallback the selection forbids.
        if (AcpExecutionEnvironmentRefusal.Applies(effective))
        {
            throw new AcpEnvironmentRefusedException();
        }

        ModelCatalog models = catalog ?? HarnessFactory.LoadCatalog(effective, null);
        IChatClientFactory clientFactory = factory ?? HarnessFactory.CreateFactory(null, null);

        var workspace = new Workspace(context.Cwd);
        // Every editor session may name its own root, so the refusal is re-asked here rather than
        // trusted from serve start. The provider entries load only after it, because resolution
        // reads the stores the guard protects.
        LunateHome.StoreOutsideWorkspace(workspace.WorktreeRoot, workspace.RepoRoot);
        AuthStore auth = AuthStore.Load(authPath, static name =>
            Environment.GetEnvironmentVariable(name)
        );
        IReadOnlyList<ProviderEntry> providers = ProviderStore
            .Load(AuthStore.ProviderStoreFilePath(authPath), auth, effective.Providers)
            .Entries;
        ToolEnvironmentPassthrough.Admission admission = ToolEnvironmentPassthrough.Configure(
            effective.ToolEnvironment.Passthrough
        );
        if (admission.Names.Count > 0)
        {
            warn?.Invoke(
                new UserNotice(
                    NoticeLevel.Info,
                    ToolEnvironmentPassthrough.AdmissionNotice(admission.Names)
                )
            );
        }

        if (admission.Collisions.Count > 0)
        {
            warn?.Invoke(
                new UserNotice(
                    NoticeLevel.Warning,
                    ToolEnvironmentPassthrough.CollisionWarning(admission.Collisions)
                )
            );
        }

        // The chat selection is the one every frontend resolves: usages.chat through the provider
        // store, else the legacy top-level model.
        ChatModelSelection chat = ChatModelResolver.Resolve(effective, providers, models);
        ModelInfo model = chat.Model;
        CredentialRedactor redaction = HarnessFactory.CollectRedaction(
            authPath: null,
            environment: null,
            storePath: null,
            workspace.WorktreeRoot,
            providerStorePath: AuthStore.ProviderStoreFilePath(null),
            webSearchCredential: effective.Tools.WebSearch.Credential
        );
        var refusalTracker = new WriteVerificationRefusalTracker();
        // The session exists before the tools: the optional semantic search tool resolves its
        // embeddings client with the session's request identity (header templates read it).
        Session session = HarnessFactory.CreateSession(
            sessionDirectory ?? HarnessFactory.DefaultSessionDirectory(workspace),
            workspace
        );
        HarnessFactory.AttachRedaction(session, redaction);
        WebSearchConfiguration webSearch = HarnessFactory.CreateWebSearch(
            effective,
            auth,
            static name => Environment.GetEnvironmentVariable(name)
        );
        ToolRegistry tools = HarnessFactory.CreateTools(
            workspace,
            files: context.FileAccess,
            log: host?.Log,
            extraTools: effective.Tools.Extra,
            redaction: redaction,
            writeVerifiers: host?.WriteVerifiers,
            verificationMode: effective.Verify,
            refusalTracker: refusalTracker,
            bashGuardEnabled: effective.BashGuard,
            bashJobs: bashJobs,
            embeddings: () => ResolveEmbeddingsBinding(session),
            imageGeneration: () => ResolveImageGenerationBinding(session),
            webSearch: webSearch,
            semanticSearchMaxChunks: effective.Tools.SemanticSearch.MaxChunks
        );
        tools.Add(new AskUserTool());
        foreach (ITool tool in mcpTools)
        {
            tools.Add(tool);
        }

        if (
            !HarnessFactory.TryFilterTools(
                tools,
                inheritedTools,
                launch ?? new LaunchOptions(),
                out string? toolError
            )
        )
        {
            throw new ToolFilterException(toolError!);
        }

        LaunchOptions directives = launch ?? new LaunchOptions();
        SystemPrompt.Record(session, directives);
        // The decision model resolves once, before the harness options: the decision usage
        // client, the decide-tool declaration and the gate's settings all come from one
        // resolution. The decision gate is wired in ACP like in the interactive session: with a
        // client approver an enforce-mode deny above the threshold asks the editor (the escalation
        // flag is honored), without one the call is denied fail-closed. A profile that cannot
        // resolve degrades to no gate with a visible warning, not a composition error.
        UsageModelClient? decisionModel = DecisionUsageModels.ResolveDecisionModel(
            effective,
            () => (auth, providers),
            models,
            name => Environment.GetEnvironmentVariable(name),
            clientFactory,
            warn ?? (_ => { }),
            [],
            new RequestContext(session.SessionId)
        );
        ResolvedModelProfile? visionProfile = VisionFallback.TryResolveProfile(
            effective,
            providers,
            models
        );
        var usageModels = new Dictionary<string, UsageModelClient>(StringComparer.Ordinal);
        if (decisionModel is not null)
        {
            usageModels["decision"] = decisionModel;
        }

        if (visionProfile is not null)
        {
            usageModels[VisionFallback.Usage] = VisionFallback.CreateClient(
                visionProfile,
                auth,
                static name => Environment.GetEnvironmentVariable(name),
                clientFactory,
                new RequestContext(session.SessionId)
            );
        }

        IReadOnlyDictionary<string, UsageModelClient>? resolvedUsageModels =
            usageModels.Count == 0 ? null : usageModels;
        // The routing consumer is wired like the interactive session: an editor session is
        // selected between the configured profiles it configured. Unresolved routing profiles
        // are a settings-validation error before this point, so a resolution failure is a
        // composition error, not a degraded gate.
        IReadOnlyDictionary<string, UsageModelClient>? routingProfiles = ResolveRoutingProfiles();

        // The class the selected chat profile carries is composed before the harness is built.
        // With routing on, the profile is only known per model call, so the harness callback
        // recomposes and records it there; otherwise this build owns the record (ADR-0048).
        LaunchOptions composed = SystemPrompt.Directives(directives, session);
        PromptClasses.Selection promptClass = PromptClasses.Select(
            effective,
            chat.Profile?.Profile.Name
        );
        bool routed = effective.Decisions.Routing != DecisionMode.Off;
        if (!routed)
        {
            SystemPrompt.RecordLayer(session, composed, promptClass);
        }

        // The meter's layers are resolved once for the run: the model-context layer is off unless
        // settings or an overlay select it, and the class this build composes the prompt with is
        // what a class row matches. The session records the layers it ran with.
        MeterResolution meter = MeterSettings.Resolve(
            effective,
            MeterSettings.InteractiveMode,
            promptClass.Class
        );
        MeterSettings.Record(session, meter);
        var options = new AgentHarnessOptions
        {
            SystemPrompt = SystemPrompt.Compose(
                workspace,
                ToolNames(),
                composed,
                promptClass: promptClass.Class
            ),
            SystemPromptForProfile = routed ? ComposeForProfile : null,
            WorkingDirectory = workspace.WorktreeRoot,
            ToolOutputLimit = effective.ToolOutputLimit,
            SpillThresholdTokens = effective.SpillThresholdTokens,
            ReadWindowLines = effective.ReadWindowLines,
            ProjectionBatchTurns = effective.ProjectionBatchTurns,
            ProjectionMaskTurns = effective.ProjectionMaskTurns,
            ProjectionMaskErrorTurns = effective.ProjectionMaskErrorTurns,
            // The same redactor masks the model-facing text for ACP runs, which always have a session.
            ToolOutputMask = redaction.Redact,
            SubagentLimits = effective.Subagents,
            MaxSteps = effective.MaxSteps,
            MaxCostUsd = effective.MaxCostUsd,
            MaxTime = effective.MaxTime,
            Meter = MeterSettings.Options(meter, observe: null),
            AllowUnpricedCost = directives.AllowUnpriced,
            ThinkingLevel = effective.Thinking,
            DecisionMode = effective.Decisions.Approvals,
            RoutingMode = effective.Decisions.Routing,
            RoutingProfiles = routingProfiles,
            RoutingMinConfidence = effective.Decisions.RoutingMinConfidence,
            ApprovalsThreshold = effective.Decisions.ApprovalsThreshold,
            DecideTool = effective.Decisions.Tool,
            UsageModels = resolvedUsageModels,
            Approver = context.ClientApprover is { } clientApprover
                ? new AcpApprover(effective.Approval, clientApprover)
                : new NonInteractiveApprover(effective.Approval, yolo: false),
            Hooks = host?.Hooks,
            Session = session,
            FileChanges = (IFileChangeSink?)host?.FileChanges ?? NullFileChangeSink.Instance,
            Model = model,
            NativeWebSearch = effective.Tools.NativeSearch,
            ModelCatalog = catalog,
            ModelRegistry = host?.ModelRegistry,
            ModelId = model.Id,
            WorkspaceTools = HarnessFactory.CreateWorkspaceTools(
                root => host?.ComposeTools(new Workspace(root)) ?? [],
                [.. inheritedTools.Where(tool => host?.IsWorkspaceBoundTool(tool) != true)],
                log: host?.Log,
                extraTools: effective.Tools.Extra,
                redaction: redaction,
                writeVerifiers: host?.WriteVerifiers,
                verificationMode: effective.Verify,
                refusalTracker: refusalTracker,
                bashGuardEnabled: effective.BashGuard,
                bashJobs: bashJobs,
                embeddings: () => ResolveEmbeddingsBinding(session),
                imageGeneration: () => ResolveImageGenerationBinding(session),
                webSearch: webSearch,
                semanticSearchMaxChunks: effective.Tools.SemanticSearch.MaxChunks
            ),
        };

        return new AgentHarness(
            chat.CreateClient(
                auth,
                static name => Environment.GetEnvironmentVariable(name),
                clientFactory,
                new RequestContext(session.SessionId)
            ),
            tools,
            options
        );

        // The embeddings binding the optional semantic search tool carries; the tool factory asks
        // for it only when the tool name is enabled. The name was an explicit request, so a
        // resolution failure fails session/new with the reason instead of serving a session whose
        // tool set is silently reduced.
        EmbeddingsBinding? ResolveEmbeddingsBinding(Session session) =>
            EmbeddingsUsage.Resolve(
                effective,
                providers,
                models,
                auth,
                static name => Environment.GetEnvironmentVariable(name),
                clientFactory,
                new RequestContext(session.SessionId)
            );

        // The image binding the generate_image tool carries; an unset usage offers no tool.
        ImageGenerationBinding? ResolveImageGenerationBinding(Session session) =>
            ImageGenerationUsage.TryResolve(
                effective,
                providers,
                models,
                auth,
                static name => Environment.GetEnvironmentVariable(name),
                clientFactory,
                new RequestContext(session.SessionId),
                message => (warn ?? (_ => { }))(new UserNotice(NoticeLevel.Warning, message))
            );

        // The profile clients load the stores only when routing is on, like the interactive
        // session's per-build resolution.
        IReadOnlyDictionary<string, UsageModelClient>? ResolveRoutingProfiles()
        {
            if (effective.Decisions.Routing == DecisionMode.Off)
            {
                return null;
            }

            return DecisionUsageModels.ResolveRoutingProfiles(
                effective,
                providers,
                auth,
                models,
                static name => Environment.GetEnvironmentVariable(name),
                clientFactory
            );
        }

        // The decide tool is declared to the model only when it will be registered: the harness
        // constructor adds it when the decision profile resolved and the setting asked for it.
        IReadOnlyList<string> ToolNames()
        {
            List<string> names = [.. tools.Tools.Select(tool => tool.Name)];
            if (decisionModel is not null && effective.Decisions.Tool && !names.Contains("decide"))
            {
                names.Add("decide");
            }

            return names;
        }

        // Routing selects the profile after the request is built; this composes the class layer
        // for the profile the call actually uses (the configured chat profile when it keeps it)
        // and records that layer on the session.
        string ComposeForProfile(string? routedProfile)
        {
            PromptClasses.Selection selection = PromptClasses.Select(
                effective,
                routedProfile ?? chat.Profile?.Profile.Name
            );
            SystemPrompt.RecordLayer(session, composed, selection);
            return SystemPrompt.Compose(
                workspace,
                ToolNames(),
                composed,
                promptClass: selection.Class
            );
        }
    }
}

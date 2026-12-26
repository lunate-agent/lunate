using System.Collections.Concurrent;
using System.Diagnostics;
using System.Diagnostics.CodeAnalysis;
using System.Globalization;
using System.Runtime.CompilerServices;
using System.Text.Json.Nodes;
using Lunate.Ai;
using Microsoft.Extensions.AI;

namespace Lunate.Agent;

/// <summary>
/// The agent loop: a turn on an <see cref="IChatClient"/> that streams model output as events,
/// runs tools itself (ADR-0003) and keeps the history valid. Runs on one harness are sequential:
/// a second concurrent run is rejected; abandoning the stream stops the run.
/// </summary>
/// <remarks>
/// The client is expected to be the factory pipeline, which includes the stream accumulator, so
/// function calls arrive complete. A call that still carries raw argument fragments or a failed
/// assembly is never executed: it becomes an instructing error result instead.
/// </remarks>
public sealed partial class AgentHarness
{
    private const string CacheCreationInputTokensKey = "CacheCreationInputTokens";

    /// <summary>
    /// The local tool's name and the model feature that declares provider-native search: both are
    /// <c>web_search</c>, which is why the hosted tool replaces the local declaration rather than
    /// joining it.
    /// </summary>
    private const string WebSearchName = "web_search";

    private const string VisionDescriptionPrompt =
        "Describe this image for another model that cannot see it. Cover the visible content, any text, and details relevant to a coding task. Return only the description.";

    private readonly IChatClient _client;
    private readonly ToolRegistry _tools;
    private readonly AgentHarnessOptions _options;
    private readonly RunSizes.Resolved _runSizes;
    private readonly SessionImages _images;
    private readonly ReadLedger _reads = new();
    private readonly List<ChatMessage> _history = [];
    private readonly Dictionary<string, string> _visionTexts = new(StringComparer.Ordinal);
    private readonly List<FunctionCallContent> _danglingCalls = [];
    private readonly ConcurrentDictionary<string, int> _spillSequenceByCallId = new(
        StringComparer.Ordinal
    );
    private int _runActive;
    private bool _routingDescriptionWarningEmitted;
    private int _nestedCallCounter;
    private int _spillSequence;
    private SubagentTreeState? _treeState;
    private SubagentRunner? _subagentRunner;
    private readonly UsageModelClient? _compactionModel;
    private long _tokenBudgetUsed;
    private string? _lastModelId;
    private readonly TimeProvider _timeProvider;
    private decimal _runCostUsd;
    private bool _unpricedUsage;
    private long _runStartedTimestamp;
    private int _timeLimitFired;
    private int _malformedRetriesPending;
    private int _malformedRetryBudget;

    public AgentHarness(IChatClient client, ToolRegistry tools, AgentHarnessOptions? options = null)
    {
        ArgumentNullException.ThrowIfNull(client);
        ArgumentNullException.ThrowIfNull(tools);
        _client = client;
        _tools = tools;
        _options = options ?? new AgentHarnessOptions();
        ValidateOptions(_options);
        _runSizes = RunSizes.Resolve(_options);
        _timeProvider = _options.TimeProvider ?? TimeProvider.System;
        UsageModelClient? decisionModel = ResolveUsageModel("decision");
        if (_options.DecideTool && decisionModel is not null && _tools.Find("decide") is null)
        {
            _tools.Add(
                new DecideTool(DecisionClientResolver.SupportsImageInput(decisionModel.Model))
            );
        }

        _images = _options.Session?.Images ?? SessionImages.InMemory();
        _compactionModel = ResolveUsageModel("compaction");
        _compactor = new CompactionReducer(
            _compactionModel?.Client ?? _client,
            _options.CompactionKeepTurns
        );
        if (_options.Session is { } session)
        {
            foreach (SessionHistoryItem item in session.HistoryItems())
            {
                _history.Add(item.Message);
                _historyEntryIds.Add(item.EntryId);
                _historyModels.Add(item.Model);
            }

            SeedReadLedger(_history);
            SeedMaskingMetadata(_history);
            _images.ValidateReferences(ImageReferences(_history));

            if (session.ActiveCompaction is { } compaction)
            {
                _summaryMessage = _history[0];
                _replacedEntryIds = [.. compaction.Replaces];
            }

            _historyUtf8 = CompactionReducer.Utf8Length(_history);
            _lastModelId = ResumeResolvedModelId(session, _options, _historyModels);
            SeedSpend(session);
        }

        EnsureCostLimitIsPriced();
    }

    /// <summary>The parent run id when this harness runs a child (subagent) run; null otherwise.</summary>
    internal string? ParentRunId { get; init; }

    /// <summary>The run's spawn depth: 0 for a top-level run, 1 for a subagent run.</summary>
    internal int SpawnDepth { get; init; }

    /// <summary>The run tree's shared state when this harness is a child; null for a top-level harness.</summary>
    internal SubagentTreeState? InheritedTreeState { get; init; }

    /// <summary>The client the loop streams from; the subagent runner composes children with it.</summary>
    internal IChatClient ChatClient => _client;

    /// <summary>The run's tool registry; the subagent runner derives the child's registry from it.</summary>
    internal ToolRegistry Tools => _tools;

    /// <summary>The run's options; the subagent runner composes the child's options from them.</summary>
    internal AgentHarnessOptions Options => _options;

    internal UsageModelClient? CompactionModel => _compactionModel;

    /// <summary>
    /// The subagent accounting of the current or most recent top-level run tree: tokens consumed
    /// by its child runs and live children. Zero before any run.
    /// </summary>
    public SubagentUsage SubagentUsage => _treeState?.Snapshot ?? default;

    /// <summary>Runs the loop for one text turn and streams its events; the stream completes when the run ends.</summary>
    [SuppressMessage(
        "ApiDesign",
        "RS0026:Do not add multiple overloads with optional parameters",
        Justification = "The first parameter type distinguishes the overloads; the token keeps its default like the text overload."
    )]
    public IAsyncEnumerable<AgentEvent> RunAsync(
        string userInput,
        CancellationToken ct = default
    ) => RunAsync(new UserInput(userInput), skill: null, RunIds.Next(), ct);

    /// <summary>
    /// Runs the loop for one user turn, including its images, and streams its events; the stream
    /// completes when the run ends.
    /// </summary>
    [SuppressMessage(
        "ApiDesign",
        "RS0026:Do not add multiple overloads with optional parameters",
        Justification = "The first parameter type distinguishes the overloads; the token keeps its default like the text overload."
    )]
    public IAsyncEnumerable<AgentEvent> RunAsync(
        UserInput userInput,
        CancellationToken ct = default
    ) => RunAsync(userInput, skill: null, RunIds.Next(), ct);

    /// <summary>
    /// Runs the loop for one skill invocation: the user turn carries the skill metadata into the
    /// session entry (the <c>/skill:&lt;name&gt;</c> path). Skill turns stay text-only.
    /// </summary>
    public IAsyncEnumerable<AgentEvent> RunSkillAsync(
        string userInput,
        SessionSkillMetadata skill,
        CancellationToken ct
    ) => RunAsync(new UserInput(userInput), skill, RunIds.Next(), ct);

    /// <summary>Runs the loop under a caller-provided run id (the subagent runner links sessions by it).</summary>
    internal IAsyncEnumerable<AgentEvent> RunAsync(
        string userInput,
        string runId,
        CancellationToken ct = default
    ) => RunAsync(new UserInput(userInput), skill: null, runId, ct);

    /// <summary>
    /// Runs the loop for one user turn, including its images, and streams its events; the stream
    /// completes when the run ends. Activates the run's request identity for the loop's scope:
    /// the session's and run's ids are what the provider wire headers resolve over.
    /// </summary>
    internal async IAsyncEnumerable<AgentEvent> RunAsync(
        UserInput userInput,
        SessionSkillMetadata? skill,
        string runId,
        [EnumeratorCancellation] CancellationToken ct = default
    )
    {
        ArgumentNullException.ThrowIfNull(userInput);
        ArgumentNullException.ThrowIfNull(userInput.Text);
        if (Interlocked.CompareExchange(ref _runActive, 1, 0) != 0)
        {
            throw new InvalidOperationException(
                "A run is already in progress on this harness; runs are sequential."
            );
        }

        try
        {
            _treeState = InheritedTreeState ?? new SubagentTreeState(_options.SubagentLimits);
            _tokenBudgetUsed = 0;
            _runStartedTimestamp = _timeProvider.GetTimestamp();
            Interlocked.Exchange(ref _timeLimitFired, 0);
            _danglingCalls.Clear();
            _malformedRetriesPending = 0;
            _malformedRetryBudget = 0;
            _compactionInputTokens = 0;
            _compactionOutputTokens = 0;
            Interlocked.Exchange(ref _nestedCallCounter, 0);
            _spillSequenceByCallId.Clear();
            Interlocked.Exchange(ref _spillSequence, 0);
            if (_options.Model is not null || _options.ModelId is not null)
            {
                RunSizes.Record(_options.Session, _runSizes);
            }

            var channel = new AgentEventChannel(_options.Session?.SessionId, _timeProvider);
            _subagentRunner = new SubagentRunner(this, channel, runId, _treeState!, SpawnDepth);
            using var linked = CancellationTokenSource.CreateLinkedTokenSource(ct);
            using ITimer? timeLimitTimer = _options.MaxTime is { } maxTime
                ? _timeProvider.CreateTimer(
                    _ =>
                    {
                        Interlocked.Exchange(ref _timeLimitFired, 1);
                        linked.Cancel();
                    },
                    null,
                    maxTime,
                    Timeout.InfiniteTimeSpan
                )
                : null;
            Task loop = RunLoopAsync(runId, userInput, skill, channel, linked.Token);
            try
            {
                await foreach (
                    AgentEvent agentEvent in channel.ReadAllAsync(CancellationToken.None)
                )
                {
                    yield return agentEvent;
                }
            }
            finally
            {
                linked.Cancel();
                await loop;
            }
        }
        finally
        {
            Interlocked.Exchange(ref _runActive, 0);
        }
    }

    private static void ValidateOptions(AgentHarnessOptions options)
    {
        if (
            options.RoutingMode != DecisionMode.Off
            && options.RoutingProfiles is not { Count: >= 2 }
        )
        {
            throw new ArgumentException(
                "Model routing needs at least two configured routing profiles.",
                nameof(AgentHarnessOptions.RoutingProfiles)
            );
        }

        if (
            !double.IsFinite(options.ApprovalsThreshold) || options.ApprovalsThreshold is < 0 or > 1
        )
        {
            throw new ArgumentOutOfRangeException(
                nameof(AgentHarnessOptions.ApprovalsThreshold),
                options.ApprovalsThreshold,
                "The approval decision threshold must be a finite confidence from 0 through 1."
            );
        }

        if (
            !double.IsFinite(options.RoutingMinConfidence)
            || options.RoutingMinConfidence is < 0 or > 1
        )
        {
            throw new ArgumentOutOfRangeException(
                nameof(AgentHarnessOptions.RoutingMinConfidence),
                options.RoutingMinConfidence,
                "The routing confidence threshold must be a finite probability from 0 through 1."
            );
        }

        if (options.RoutingProfiles is { Count: > 255 })
        {
            throw new ArgumentException(
                "Model routing cannot offer more than 255 profiles.",
                nameof(AgentHarnessOptions.RoutingProfiles)
            );
        }

        if (options.MaxSteps < 1)
        {
            throw new ArgumentOutOfRangeException(
                nameof(AgentHarnessOptions.MaxSteps),
                options.MaxSteps,
                "MaxSteps must be at least 1."
            );
        }

        if (options.MaxRetries < 0)
        {
            throw new ArgumentOutOfRangeException(
                nameof(AgentHarnessOptions.MaxRetries),
                options.MaxRetries,
                "MaxRetries must be zero or greater."
            );
        }

        if (options.RetryBaseDelay < TimeSpan.Zero)
        {
            throw new ArgumentOutOfRangeException(
                nameof(AgentHarnessOptions.RetryBaseDelay),
                options.RetryBaseDelay,
                "RetryBaseDelay must be zero or greater."
            );
        }

        if (options.MaxNestedToolDepth < 1)
        {
            throw new ArgumentOutOfRangeException(
                nameof(AgentHarnessOptions.MaxNestedToolDepth),
                options.MaxNestedToolDepth,
                "MaxNestedToolDepth must be at least 1."
            );
        }

        if (options.CompactionKeepTurns < 1)
        {
            throw new ArgumentOutOfRangeException(
                nameof(AgentHarnessOptions.CompactionKeepTurns),
                options.CompactionKeepTurns,
                "CompactionKeepTurns must be at least 1."
            );
        }

        if (options.ProjectionBatchTurns < 1)
        {
            throw new ArgumentOutOfRangeException(
                nameof(AgentHarnessOptions.ProjectionBatchTurns),
                options.ProjectionBatchTurns,
                "ProjectionBatchTurns must be at least 1."
            );
        }

        if (options.ProjectionMaskTurns < 1)
        {
            throw new ArgumentOutOfRangeException(
                nameof(AgentHarnessOptions.ProjectionMaskTurns),
                options.ProjectionMaskTurns,
                "ProjectionMaskTurns must be at least 1."
            );
        }

        if (options.ProjectionMaskErrorTurns < options.ProjectionMaskTurns)
        {
            throw new ArgumentOutOfRangeException(
                nameof(AgentHarnessOptions.ProjectionMaskErrorTurns),
                options.ProjectionMaskErrorTurns,
                "ProjectionMaskErrorTurns must be at least ProjectionMaskTurns so error results are kept longer."
            );
        }

        if (options.SubagentLimits.Concurrency is { } concurrency && concurrency < 1)
        {
            throw new ArgumentOutOfRangeException(
                nameof(AgentHarnessOptions.SubagentLimits),
                concurrency,
                "The subagent concurrency limit must be at least 1 or null (unlimited)."
            );
        }

        if (options.SubagentLimits.TokenBudget is { } tokenBudget && tokenBudget < 1)
        {
            throw new ArgumentOutOfRangeException(
                nameof(AgentHarnessOptions.SubagentLimits),
                tokenBudget,
                "The subagent token budget must be at least 1 or null (unlimited)."
            );
        }

        if (options.SubagentLimits.TreeTokenBudget is { } treeBudget && treeBudget < 1)
        {
            throw new ArgumentOutOfRangeException(
                nameof(AgentHarnessOptions.SubagentLimits),
                treeBudget,
                "The subagent tree token budget must be at least 1 or null (unlimited)."
            );
        }

        if (options.MaxCostUsd is { } maxCost && maxCost <= 0m)
        {
            throw new ArgumentOutOfRangeException(
                nameof(AgentHarnessOptions.MaxCostUsd),
                maxCost,
                "MaxCostUsd must be a positive amount of US dollars."
            );
        }

        if (options.MaxTime is { } maxTime && maxTime <= TimeSpan.Zero)
        {
            throw new ArgumentOutOfRangeException(
                nameof(AgentHarnessOptions.MaxTime),
                maxTime,
                "MaxTime must be greater than zero."
            );
        }
    }

    /// <summary>
    /// Seeds the session-cumulative spend from the loaded session's recorded usages: a
    /// provider-reported amount wins, otherwise the catalog prices the record. A record that cannot
    /// be priced contributes nothing and is remembered as unpriced.
    /// </summary>
    private void SeedSpend(Session session)
    {
        if (_options.MaxCostUsd is null)
        {
            return;
        }

        foreach (SessionEntry entry in session.Entries)
        {
            SessionUsage? usage = entry switch
            {
                SessionMessageEntry message => message.Usage,
                SessionModelUsageEntry modelUsage => modelUsage.Usage,
                _ => null,
            };
            if (usage is null)
            {
                continue;
            }

            string? modelId = entry switch
            {
                SessionMessageEntry message => message.Model,
                SessionModelUsageEntry modelUsage => modelUsage.Model,
                _ => null,
            };
            _ = AddSpend(
                usage.Cost,
                modelId,
                usage.Input,
                usage.Output,
                usage.CacheRead ?? 0,
                usage.CacheWrite ?? 0
            );
        }
    }

    /// <summary>
    /// Refuses a cost limit whose selected model has no known price unless the host explicitly
    /// allowed unpriced accounting. A run that cannot price its main model cannot enforce the
    /// limit honestly, and an unknown price is never treated as zero.
    /// </summary>
    private void EnsureCostLimitIsPriced()
    {
        if (_options.MaxCostUsd is null || _options.AllowUnpricedCost)
        {
            return;
        }

        if (_unpricedUsage)
        {
            throw new ArgumentException(
                "A cost limit is set, but the session has usage that cannot be priced. "
                    + "Set AllowUnpricedCost (--allow-unpriced in print mode) to run anyway.",
                nameof(AgentHarnessOptions.MaxCostUsd)
            );
        }

        ModelInfo? model = SelectedModel();
        if (model?.Pricing is null)
        {
            string id = model?.Id ?? _options.ModelId ?? "unknown";
            throw new ArgumentException(
                $"A cost limit is set, but model '{id}' has no catalog price. "
                    + "Set AllowUnpricedCost (--allow-unpriced in print mode) to run anyway.",
                nameof(AgentHarnessOptions.MaxCostUsd)
            );
        }
    }

    private ModelInfo? SelectedModel() =>
        ResolveUsageModel(_options.Usage)?.Model
        ?? _options.Model
        ?? (_options.ModelId is { } id ? FindModel(id) : null);

    /// <summary>
    /// The provider the run selected, which is what tells two presets serving the same bare wire id
    /// apart. A provider echoes its wire id on a usage record, so the spend lookup resolves the
    /// record's id in this scope; it never recurses through <see cref="SelectedModel"/>.
    /// </summary>
    private string? UsageProvider() =>
        ResolveUsageModel(_options.Usage)?.Model.Provider ?? _options.Model?.Provider;

    /// <summary>
    /// The entry that prices a recorded model id: the selected provider's entry first (a provider's
    /// echoed wire id resolves to the preset the run called), then the catalogue-wide rules. Null
    /// for an unknown or still-ambiguous id, because an unpriced record is never zero.
    /// </summary>
    private ModelInfo? FindModel(string? modelId) =>
        _options.ModelCatalog?.FindUsageModel(modelId, UsageProvider());

    private decimal? AddSpend(
        decimal? reportedCost,
        string? modelId,
        long input,
        long output,
        long cacheRead,
        long cacheWrite
    )
    {
        decimal? cost = reportedCost
            ?? (
                input >= 0 && output >= 0 && cacheRead >= 0 && cacheWrite >= 0
                    ? CostCalculator.Compute(
                        FindModel(modelId ?? _options.ModelId),
                        input,
                        output,
                        cacheRead,
                        cacheWrite
                    )
                    : null
            );
        if (cost is { } priced)
        {
            _runCostUsd += priced;
            return priced;
        }

        _unpricedUsage = true;
        return null;
    }

    private async Task RunLoopAsync(
        string runId,
        UserInput userInput,
        SessionSkillMetadata? skill,
        AgentEventChannel channel,
        CancellationToken ct
    )
    {
        // The run's request identity: the wire headers this run's calls make resolve
        // {session.id}/{run.id} over it. A child run activates its own pair on its own flow, so
        // a child session's provider headers name the child.
        using RequestContext.Scope runContext = RequestContext.Activate(
            _options.Session?.SessionId,
            runId
        );
        try
        {
            await ExecuteRunAsync(runId, userInput, skill, channel, ct);
        }
        catch (OperationCanceledException) when (ct.IsCancellationRequested)
        {
            // ExecuteRunAsync turns user cancellation into RunFinished(cancelled); this guard
            // keeps the loop task from faulting should an OCE still escape.
        }
        finally
        {
            if (_options.Hooks is { } hooks)
            {
                await hooks.RunSettledAsync(
                    new AgentRunSettledContext(runId) { ParentRunId = ParentRunId },
                    CancellationToken.None
                );
            }

            channel.Complete();
        }
    }

    private async Task ExecuteRunAsync(
        string runId,
        UserInput userInput,
        SessionSkillMetadata? skill,
        AgentEventChannel channel,
        CancellationToken ct
    )
    {
        using Activity? runActivity = AgentTelemetry.Source.StartActivity(
            $"{AgentTelemetry.InvokeAgentOperation} {AgentTelemetry.AgentName}",
            ActivityKind.Internal
        );
        runActivity?.SetTag(
            AgentTelemetry.OperationNameAttribute,
            AgentTelemetry.InvokeAgentOperation
        );
        runActivity?.SetTag(AgentTelemetry.AgentNameAttribute, AgentTelemetry.AgentName);

        bool runStarted = false;
        bool terminalEmitted = false;
        try
        {
            AppendHistoryMessage(BuildUserMessage(userInput), skill: skill);
            channel.Emit(new RunStarted(runId));
            runStarted = true;

            List<AgentPromptSection> sections = InitialSections();
            IReadOnlyList<string>? activeTools = null;
            if (_options.Hooks is { } hookPoints)
            {
                AgentRunStartingResult started = await hookPoints.RunStartingAsync(
                    new AgentRunStartingContext(runId, [.. sections], ToolNames())
                    {
                        ParentRunId = ParentRunId,
                    },
                    ct
                );
                if (started is AgentRunStartingResult.Apply apply)
                {
                    sections = ApplySectionEdits(sections, apply.SectionEdits);
                    activeTools = apply.ActiveTools;
                }
            }

            int modelCalls = 0;
            while (true)
            {
                if (TryEndForRunLimit(runId, channel))
                {
                    terminalEmitted = true;
                    return;
                }

                if (modelCalls == _options.MaxSteps)
                {
                    channel.Emit(new StepLimitReached(runId, _options.MaxSteps));
                    channel.Emit(new RunFinished(runId, StopReasons.StepLimit));
                    terminalEmitted = true;
                    return;
                }

                if (_options.TokenBudget is { } tokenBudget && _tokenBudgetUsed >= tokenBudget)
                {
                    channel.Emit(new RunFinished(runId, StopReasons.TokenLimit));
                    terminalEmitted = true;
                    return;
                }

                // A child run also stops when the whole tree's budget is exhausted — checked live,
                // so concurrent children cannot freeze the tree's remaining budget at spawn time.
                if (
                    InheritedTreeState is { RemainingTokens: { } treeRemaining }
                    && treeRemaining <= 0
                )
                {
                    channel.Emit(new RunFinished(runId, StopReasons.TokenLimit));
                    terminalEmitted = true;
                    return;
                }

                modelCalls++;
                AdvanceProjectionTurn();
                DrainSteering(runId, channel);
                await CompactBeforeRequestAsync(runId, channel, sections, ct);
                // The summarization this request just paid for may have reached a limit exactly;
                // the chat request it was meant to precede must not run.
                if (TryEndForRunLimit(runId, channel))
                {
                    terminalEmitted = true;
                    return;
                }

                // Steps used counts the calls that completed; remaining includes the call about to
                // run, so a model at the ceiling's last step reads "1 left" before it spends it.
                TurnMeter? meter = _options.Meter is null
                    ? null
                    : new TurnMeter(modelCalls - 1, _options.MaxSteps, _treeState?.Spend, Elapsed);
                ModelStreamResult stream = await StreamModelWithRetriesAsync(
                    runId,
                    channel,
                    sections,
                    activeTools,
                    meter,
                    ct
                );
                _lastModelId = stream.ModelId;
                List<FunctionCallContent> calls = DistinctCalls(stream.Updates);
                List<ToolArgumentRead> callArguments = [.. calls.Select(ToolArguments.Read)];
                Dictionary<string, ToolArgumentRead> repairedCalls = [];
                for (int index = 0; index < calls.Count; index++)
                {
                    if (
                        callArguments[index].Repaired
                        && calls[index].CallId is { Length: > 0 } repairedCallId
                    )
                    {
                        repairedCalls[repairedCallId] = callArguments[index];
                    }
                }

                foreach (ChatMessage message in stream.Updates.ToChatResponse().Messages)
                {
                    ChatMessage persisted = message;
                    if (
                        _options.Hooks is { } completedHook
                        && message.Role == ChatRole.Assistant
                        && message.Contents.OfType<TextContent>().Any()
                    )
                    {
                        AgentMessageCompletedResult completed =
                            await completedHook.MessageCompletedAsync(
                                new AgentMessageCompletedContext(
                                    runId,
                                    message.Role.Value,
                                    MessageText(message)
                                )
                                {
                                    ParentRunId = ParentRunId,
                                },
                                ct
                            );
                        if (completed is AgentMessageCompletedResult.Replace replace)
                        {
                            persisted = ReplaceMessageText(message, replace.Text);
                        }
                    }

                    AppendHistoryMessage(
                        WithRepairedArguments(persisted, repairedCalls),
                        stream.ModelId,
                        stream.Usage
                    );
                }

                // The calls are registered before the limit check so the early exit repairs them:
                // a result the run appended must not leave its function calls unanswered.
                // Retry invitations issued for the previous model response are consumable only by
                // this response: each malformed call gets its own one-retry bound, never a global
                // loop-wide budget.
                _malformedRetryBudget = _malformedRetriesPending;
                _malformedRetriesPending = 0;
                _danglingCalls.Clear();
                _danglingCalls.AddRange(calls);

                // The usage this turn just accounted may have reached a limit exactly; stop before
                // the tool batch and before another request. No tool starts, so each returned call
                // gets a history-only synthetic result and a resumed request stays valid.
                if (TryEndForRunLimit(runId, channel, out string endedByLimit))
                {
                    ShieldUnstartedCallRepair(runId, endedByLimit);
                    terminalEmitted = true;
                    return;
                }

                if (calls.Count == 0)
                {
                    if (_options.Hooks is { } turnHook)
                    {
                        AgentTurnEndedResult turn = await turnHook.TurnEndedAsync(
                            new AgentTurnEndedContext(runId) { ParentRunId = ParentRunId },
                            ct
                        );
                        foreach (AgentExtensionEntry entry in turn.Entries)
                        {
                            _options.Session?.AppendExtension(
                                $"ext/{entry.ExtensionId}/{entry.Type}",
                                entry.Payload.GetRawText()
                            );
                        }

                        if (turn.RequestContinuation)
                        {
                            continue;
                        }
                    }

                    channel.Emit(new RunFinished(runId, MappedStopReason(stream.FinishReason)));
                    terminalEmitted = true;
                    return;
                }

                if (CanRunReadOnlyBatch(calls))
                {
                    await ExecuteReadOnlyBatchAsync(runId, calls, callArguments, channel, ct);
                }
                else
                {
                    for (int index = 0; index < calls.Count; index++)
                    {
                        await ExecuteCallAsync(
                            runId,
                            calls[index],
                            callArguments[index],
                            channel,
                            ct
                        );
                    }
                }
            }
        }
        catch (OperationCanceledException) when (Volatile.Read(ref _timeLimitFired) == 1)
        {
            ShieldDanglingCallRepair(runId, cancelled: true);
            if (runStarted && !terminalEmitted)
            {
                EmitTimeLimit(runId, channel, _options.MaxTime!.Value, Elapsed);
            }
        }
        catch (OperationCanceledException) when (ct.IsCancellationRequested)
        {
            ShieldDanglingCallRepair(runId, cancelled: true);
            if (runStarted && !terminalEmitted)
            {
                channel.Emit(new RunFinished(runId, StopReasons.Cancelled));
            }
        }
        catch (Exception exception)
        {
            runActivity?.SetStatus(ActivityStatusCode.Error, exception.Message);
            // The terminal event goes out before the repair: a fault in the repair itself (the
            // session write, most likely) must never cost the run its failure notice — the run
            // still owes its stream a RunError, whatever else threw on the way out (#338).
            ShieldDanglingCallRepair(runId, cancelled: false);
            channel.Emit(new RunError(runId, $"Run failed: {exception.Message}"));
        }
    }

    /// <summary>
    /// Repairs dangling calls without ever killing the run's exit path: the repair mirrors into
    /// the session, so a session-file fault there must not swallow the terminal event the run is
    /// about to emit (the in-memory half of the repair always succeeds). Anything else the mirror
    /// throws is recorded as a warning trace.
    /// </summary>
    private void ShieldDanglingCallRepair(string runId, bool cancelled) =>
        ShieldCallRepair(runId, () => RepairDanglingCalls(runId, cancelled));

    /// <summary>The same shield for the calls a cost limit left unstarted (no tool event went out).</summary>
    private void ShieldUnstartedCallRepair(string runId, string limit) =>
        ShieldCallRepair(runId, () => RepairUnstartedCallsAtLimit(runId, limit));

    private static void ShieldCallRepair(string runId, Action repair)
    {
        try
        {
            repair();
        }
        catch (Exception exception)
        {
            Trace.WriteLine(
                $"lunate: run '{runId}' could not mirror its dangling-call repair to the session: {exception.Message}"
            );
        }
    }

    /// <summary>The elapsed run time from the run's monotonic start timestamp.</summary>
    private TimeSpan Elapsed => _timeProvider.GetElapsedTime(_runStartedTimestamp);

    /// <summary>
    /// Ends the run when the cumulative spend or the run's elapsed time has reached its configured
    /// limit. The check is <c>reached &gt;= limit</c>, so the exact boundary triggers.
    /// </summary>
    private bool TryEndForRunLimit(string runId, AgentEventChannel channel) =>
        TryEndForRunLimit(runId, channel, out _);

    /// <summary>
    /// As above, and names the limit that ended the run (<c>cost</c> or <c>time</c>) so a repair can
    /// say which one stopped it.
    /// </summary>
    private bool TryEndForRunLimit(string runId, AgentEventChannel channel, out string limit)
    {
        if (_options.MaxCostUsd is { } maxCost && _runCostUsd >= maxCost)
        {
            EmitCostLimit(runId, channel, maxCost, _runCostUsd);
            limit = "cost";
            return true;
        }

        if (_options.MaxTime is { } maxTime && Elapsed >= maxTime)
        {
            EmitTimeLimit(runId, channel, maxTime, Elapsed);
            limit = "time";
            return true;
        }

        limit = string.Empty;
        return false;
    }

    private void EmitCostLimit(
        string runId,
        AgentEventChannel channel,
        decimal maxCost,
        decimal spend
    )
    {
        channel.Emit(new CostLimitReached(runId, maxCost, spend));
        RecordRunLimit(
            new JsonObject
            {
                ["limit"] = "cost",
                ["maxCostUsd"] = maxCost,
                ["spendUsd"] = spend,
            }
        );
        channel.Emit(new RunFinished(runId, StopReasons.CostLimit));
    }

    private void EmitTimeLimit(
        string runId,
        AgentEventChannel channel,
        TimeSpan maxTime,
        TimeSpan elapsed
    )
    {
        channel.Emit(new TimeLimitReached(runId, maxTime, elapsed));
        RecordRunLimit(
            new JsonObject
            {
                ["limit"] = "time",
                ["maxTimeSeconds"] = maxTime.TotalSeconds,
                ["elapsedSeconds"] = elapsed.TotalSeconds,
            }
        );
        channel.Emit(new RunFinished(runId, StopReasons.TimeLimit));
    }

    /// <summary>
    /// Records a limit end in the session as an extension entry. The record is best-effort: a
    /// session write must never stop the terminal event the run owes its consumer.
    /// </summary>
    private void RecordRunLimit(JsonObject payload)
    {
        if (_options.Session is not { } session)
        {
            return;
        }

        try
        {
            session.AppendExtension("ext/lunate/run-limit", payload.ToJsonString());
        }
        catch (Exception exception)
        {
            Trace.WriteLine(
                $"lunate: the run-limit record could not be written to the session: {exception.Message}"
            );
        }
    }

    private async Task<ModelStreamResult> StreamModelAsync(
        string runId,
        AgentEventChannel channel,
        List<AgentPromptSection> sections,
        IReadOnlyList<string>? activeTools,
        TurnMeter? meter,
        CancellationToken ct,
        ModelStreamAttempt attempt
    )
    {
        List<ChatResponseUpdate> updates = [];
        string? messageId = null;
        bool textOpen = false;
        string? reasoningMessageId = null;
        bool reasoningOpen = false;
        ChatFinishReason? finishReason = null;
        string? modelId = null;
        string? routedModelId = null;
        SessionUsage? usage = null;
        UsageDetails? usageDetails = null;
        string? usageModelId = null;
        bool usageReported = false;
        long requestUtf8 = 0;

        void CloseText()
        {
            if (textOpen)
            {
                textOpen = false;
                channel.Emit(new TextMessageEnd(runId, messageId!));
            }
        }

        void CloseReasoning()
        {
            if (reasoningOpen)
            {
                reasoningOpen = false;
                channel.Emit(new ReasoningEnd(runId, reasoningMessageId!));
            }
        }

        void EmitText(string text)
        {
            CloseReasoning();
            if (!textOpen)
            {
                textOpen = true;
                messageId = RunIds.NextMessage();
                channel.Emit(new TextMessageStart(runId, messageId));
            }

            channel.Emit(new TextMessageContent(runId, messageId!, text));
        }

        void EmitReasoning(string text)
        {
            CloseText();
            if (!reasoningOpen)
            {
                reasoningOpen = true;
                reasoningMessageId = RunIds.NextMessage();
                channel.Emit(new ReasoningStart(runId, reasoningMessageId));
            }

            channel.Emit(new ReasoningMessageContent(runId, reasoningMessageId!, text));
        }

        void EmitSegment(InlineThinkingSplitter.Segment segment)
        {
            if (segment.IsReasoning)
            {
                EmitReasoning(segment.Text);
            }
            else
            {
                EmitText(segment.Text);
            }
        }

        // Routing resolves after the request is built; its selected model also owns stream options.
        InlineThinkingSplitter? inlineSplitter = null;
        UsageModelClient? usageModel = ResolveUsageModel(_options.Usage);
        List<ChatMessage> request = [];

        void RecordUsage(UsageDetails details, string? resolvedModelId)
        {
            ModelUsageAttribution? attribution = UsageAttribution(_options.Usage, usageModel);
            AccumulateUsage(
                runId,
                channel,
                details,
                resolvedModelId ?? usageModel?.Model.Id ?? _options.ModelId,
                attribution
            );
            usage = RecordedUsage(details, attribution);
            _lastInputTokens = usage.Input;
            _lastRequestUtf8 = requestUtf8;
            usageReported = true;
        }

        try
        {
            request = await BuildRequestAsync(runId, channel, sections, ct);
            requestUtf8 = _historyUtf8 + SystemPromptUtf8(sections);
            if (_options.Hooks is { } hookPoints)
            {
                AgentContextBuildingResult built = await hookPoints.ContextBuildingAsync(
                    new AgentContextBuildingContext(runId, [.. request.Select(ToContextMessage)])
                    {
                        ParentRunId = ParentRunId,
                    },
                    ct
                );
                request = InsertAddedContext(request, built.AddedMessages);
            }

            usageModel = await EvaluateRoutingDecisionAsync(
                runId,
                request,
                usageModel,
                channel,
                ct
            );
            // Routing resolves the profile per model call, so a prompt layer the routed profile
            // selects composes now rather than from the profile configured before the run. The
            // host callback owns both the composition and its session record.
            if (
                _options.SystemPromptForProfile is { } systemPromptForProfile
                && sections.Any(section =>
                    string.Equals(section.Name, "system", StringComparison.Ordinal)
                )
            )
            {
                string routedPrompt = systemPromptForProfile(usageModel?.ProfileName);
                ReplaceSystemPrompt(sections, request, routedPrompt);
                requestUtf8 = _historyUtf8 + SystemPromptUtf8(sections);
            }

            // The meter is appended after the request is otherwise final, so the routed system
            // prompt is what the model reads above it and the transient message stays last.
            AppendMeter(request, meter);
            // Style `inline` models embed their reasoning in the text stream (design D4); every
            // other model's text flows straight through.
            inlineSplitter =
                (usageModel?.Model ?? DeclaredModel())?.Reasoning == "inline"
                    ? new InlineThinkingSplitter()
                    : null;

            using (
                ModelRouteObserver.Scope(
                    (requested, resolved) =>
                    {
                        routedModelId = resolved;
                        channel.Emit(new ModelRouted(runId, requested, resolved));
                    }
                )
            )
            {
                await foreach (
                    ChatResponseUpdate update in (
                        usageModel?.Client ?? _client
                    ).GetStreamingResponseAsync(
                        request,
                        BuildOptions(activeTools, usageModel?.Model),
                        ct
                    )
                )
                {
                    if (_options.Hooks is { } streamHook)
                    {
                        await streamHook.ProviderStreamEventAsync(runId, ParentRunId, update, ct);
                    }

                    updates.Add(update);
                    if (update.ModelId is { Length: > 0 } updateModelId)
                    {
                        modelId = updateModelId;
                    }

                    if (update.FinishReason is { } reason)
                    {
                        finishReason = reason;
                    }

                    bool updateHasText = update.Contents.Any(content =>
                        content is TextContent or TextReasoningContent
                    );
                    foreach (AIContent content in update.Contents)
                    {
                        if (content is TextReasoningContent { Text: { Length: > 0 } reasoning })
                        {
                            attempt.Emitted = true;
                            EmitReasoning(reasoning);
                        }
                        else if (content is TextContent { Text: { Length: > 0 } text })
                        {
                            attempt.Emitted = true;
                            if (inlineSplitter is null)
                            {
                                EmitText(text);
                            }
                            else
                            {
                                foreach (
                                    InlineThinkingSplitter.Segment segment in inlineSplitter.Feed(
                                        text
                                    )
                                )
                                {
                                    EmitSegment(segment);
                                }
                            }
                        }
                        else if (content is UsageContent usageContent && !usageReported)
                        {
                            attempt.Emitted = true;
                            usageDetails = usageContent.Details;
                            usageModelId = routedModelId ?? update.ModelId ?? usageModel?.Model.Id;
                            if (!updateHasText)
                            {
                                RecordUsage(usageDetails, usageModelId);
                            }
                        }
                    }
                }
            }

            if (!usageReported && usageDetails is { } reportedUsage)
            {
                RecordUsage(reportedUsage, usageModelId ?? routedModelId ?? modelId);
            }
        }
        catch (Exception exception)
            when (HasImageContent(request)
                && HasUnknownImageSupport(usageModel?.Model ?? DeclaredModel())
                && IsImageInputRejection(exception)
            )
        {
            ModelInfo model = usageModel?.Model ?? DeclaredModel()!;
            throw new InvalidDataException(
                $"model {model.Id} doesn't accept images; switch profile or remove the image.",
                exception
            );
        }
        finally
        {
            if (inlineSplitter is { } splitter)
            {
                foreach (InlineThinkingSplitter.Segment segment in splitter.Flush())
                {
                    EmitSegment(segment);
                }
            }

            CloseReasoning();
            CloseText();
        }

        return new ModelStreamResult(
            updates,
            finishReason,
            attempt.Emitted,
            routedModelId ?? modelId ?? usageModel?.Model.Id,
            usage
        );
    }

    /// <summary>
    /// The one usage-accounting path, shared by the run's own model calls and nested calls through
    /// <see cref="ToolContext.Models"/>: emit <c>UsageUpdated</c> with the resolved model id,
    /// count into the run's token budget, and feed the inherited tree accounting when the run is a
    /// child. A child run feeds the tree synchronously here (not via the runner's event consumer),
    /// so the pre-call budget check can never race its own consumption.
    /// </summary>
    internal void AccumulateUsage(
        string runId,
        AgentEventChannel channel,
        UsageDetails details,
        string? modelId,
        ModelUsageAttribution? attribution = null,
        double? providerCost = null
    )
    {
        channel.Emit(
            new UsageUpdated(runId, details)
            {
                ModelId = modelId,
                Attribution = attribution,
                ProviderCost = providerCost,
            }
        );
        long used = (details.InputTokenCount ?? 0) + (details.OutputTokenCount ?? 0);
        _tokenBudgetUsed += used;
        InheritedTreeState?.AddTokens(used);

        long cacheWrite = 0;
        if (
            details.AdditionalCounts is { } counts
            && counts.TryGetValue(CacheCreationInputTokensKey, out long reportedWrite)
        )
        {
            cacheWrite = reportedWrite;
        }

        decimal? priced = AddSpend(
            providerCost is { } reported && double.IsFinite(reported) ? (decimal)reported : null,
            modelId,
            details.InputTokenCount ?? 0,
            details.OutputTokenCount ?? 0,
            details.CachedInputTokenCount ?? 0,
            cacheWrite
        );
        // The tree's spend is the meter's: the root run and every child run feed it through the
        // same path, so the model reads the turn's spend the footer shows.
        _treeState?.AddSpend(priced);
    }

    private UsageModelClient? ResolveUsageModel(string usage)
    {
        IReadOnlyDictionary<string, UsageModelClient>? models = _options.UsageModels;
        if (models is null)
        {
            return null;
        }

        if (models.TryGetValue(usage, out UsageModelClient? resolved))
        {
            return resolved;
        }

        return usage is "subagents" or "compaction" && models.TryGetValue("chat", out resolved)
            ? resolved
            : null;
    }

    private static ModelUsageAttribution? UsageAttribution(
        string usage,
        UsageModelClient? model,
        string? decisionMethod = null,
        double? probability = null
    ) =>
        model is null
            ? null
            : new ModelUsageAttribution(
                usage,
                model.ProfileName,
                model.ProviderName,
                model.ProviderKind,
                decisionMethod,
                probability
            );

    /// <summary>
    /// Maps one provider usage record onto the session's token lanes. The input/output totals stay
    /// the provider's counts; a cache lane is recorded only when the provider reports a positive
    /// count, so an unreported lane stays unknown rather than zero.
    /// </summary>
    private static SessionUsage RecordedUsage(
        UsageDetails details,
        ModelUsageAttribution? attribution = null
    )
    {
        int? cacheRead = details.CachedInputTokenCount is > 0 and long reportedRead
            ? (int)reportedRead
            : null;
        int? cacheWrite = null;
        if (
            details.AdditionalCounts is { } counts
            && counts.TryGetValue(CacheCreationInputTokensKey, out long reportedWrite)
            && reportedWrite > 0
        )
        {
            cacheWrite = (int)reportedWrite;
        }

        return new SessionUsage(
            (int)(details.InputTokenCount ?? 0),
            (int)(details.OutputTokenCount ?? 0),
            cacheRead,
            cacheWrite
        )
        {
            Attribution = attribution,
        };
    }

    /// <summary>
    /// Injects every queued steering message into the history, mirroring it into the session and
    /// announcing it. Called only by the top-level run, before each model request and after the
    /// whole previous batch of tool results; nested calls never drain the queue.
    /// </summary>
    private void DrainSteering(string runId, AgentEventChannel channel)
    {
        if (_options.Steering is not { } steering)
        {
            return;
        }

        while (steering.TryDequeueMessage(out SteeringMessage? message))
        {
            if (message is null)
            {
                continue;
            }

            string? entryId = AppendHistoryMessage(
                new ChatMessage(ChatRole.User, message.Text),
                skill: message.Skill
            );
            channel.Emit(new SteeringInjected(runId, entryId, message.Text));
        }
    }

    /// <summary>
    /// The user turn as the history records it: text only without images, else the text plus one
    /// image reference per attachment, stored before the message is appended.
    /// </summary>
    private ChatMessage BuildUserMessage(UserInput userInput)
    {
        if (userInput.Images is not { Count: > 0 } images)
        {
            return new ChatMessage(ChatRole.User, userInput.Text);
        }

        List<AIContent> contents = [new TextContent(userInput.Text)];
        foreach (ImageAttachment image in images)
        {
            contents.Add(_images.Store(image.Data, image.MimeType, image.Width, image.Height));
        }

        return new ChatMessage(ChatRole.User, contents);
    }

    /// <summary>
    /// The admission mask, the first step of a tool result's joining the conversation: the
    /// host-supplied <see cref="AgentHarnessOptions.ToolOutputMask"/> replaces the values it
    /// holds before the result is truncated, emitted, appended or spilled. The host owns the
    /// wiring — it stands in for the same redactor for session and no-session runs; the
    /// session's redactor keeps its persistence role at rest, and a null mask is the identity.
    /// </summary>
    private string RedactForContext(string output) =>
        _options.ToolOutputMask?.Invoke(output) ?? output;

    /// <summary>Every image reference a message carries.</summary>
    private static IEnumerable<ImageContentReference> ImageReferences(
        IEnumerable<ChatMessage> messages
    ) => messages.SelectMany(message => message.Contents).OfType<ImageContentReference>();

    /// <summary>
    /// Appends a conversation message outside a run: a typed bash-mode exchange becomes context
    /// for the next request exactly like a message the loop appended.
    /// </summary>
    /// <param name="message">The message to append.</param>
    /// <param name="model">The model that produced it, when one did.</param>
    public void AppendConversationMessage(ChatMessage message, string? model = null) =>
        AppendHistoryMessage(message, model);

    /// <summary>Appends a history message and mirrors it into the session when one is attached.</summary>
    private string? AppendHistoryMessage(
        ChatMessage message,
        string? model = null,
        SessionUsage? usage = null,
        SessionSkillMetadata? skill = null
    )
    {
        _history.Add(message);
        _historyUtf8 += CompactionReducer.Utf8Length(message);
        try
        {
            string? entryId = null;
            if (_options.Session is { } session)
            {
                if (skill is null)
                {
                    session.AppendMessage(message, model, usage);
                }
                else
                {
                    session.AppendSkillMessage(message, skill, model, usage);
                }

                entryId = session.Entries[^1].Id;
            }

            _historyEntryIds.Add(entryId);
            _historyModels.Add(model);
            return entryId;
        }
        catch
        {
            // The four list halves stay one per message: a session append that throws unwinds
            // its in-memory twin, so a later request indexes _historyModels against exactly
            // what _history holds. The run fails with the persistence error itself; nothing
            // drains from history the session never received (#441).
            _history.RemoveAt(_history.Count - 1);
            _historyUtf8 -= CompactionReducer.Utf8Length(message);
            throw;
        }
    }

    private static string MappedStopReason(ChatFinishReason? finishReason) =>
        finishReason == ChatFinishReason.Length ? StopReasons.Length : StopReasons.Stop;

    /// <summary>
    /// Replaces the composed system section and the request's system message with the prompt that
    /// follows the routed profile. The request is built from the sections first, and hooks may have
    /// added messages after it, so both copies move together; the section list is the one the next
    /// request and compaction read.
    /// </summary>
    private static void ReplaceSystemPrompt(
        List<AgentPromptSection> sections,
        List<ChatMessage> request,
        string prompt
    )
    {
        int section = sections.FindIndex(item =>
            string.Equals(item.Name, "system", StringComparison.Ordinal)
        );
        if (section >= 0)
        {
            sections[section] = new AgentPromptSection("system", prompt);
        }

        int message = request.FindIndex(item => item.Role == ChatRole.System);
        if (message >= 0)
        {
            request[message] = new ChatMessage(ChatRole.System, prompt);
        }
    }

    private List<AgentPromptSection> InitialSections()
    {
        List<AgentPromptSection> sections = [];
        if (_options.SystemPrompt is { } prompt)
        {
            sections.Add(new AgentPromptSection("system", prompt));
        }

        if (_options.PromptSections is { } appended)
        {
            sections.AddRange(appended);
        }

        return sections;
    }

    private IReadOnlyList<string> ToolNames() => [.. _tools.Tools.Select(tool => tool.Name)];

    private static List<AgentPromptSection> ApplySectionEdits(
        List<AgentPromptSection> sections,
        IReadOnlyList<AgentPromptSectionEdit> edits
    )
    {
        foreach (AgentPromptSectionEdit edit in edits)
        {
            int index = sections.FindIndex(section =>
                string.Equals(section.Name, edit.Name, StringComparison.Ordinal)
            );
            if (edit.Text is null)
            {
                if (index >= 0)
                {
                    sections.RemoveAt(index);
                }

                continue;
            }

            if (index >= 0)
            {
                sections[index] = new AgentPromptSection(edit.Name, edit.Text);
            }
            else
            {
                sections.Add(new AgentPromptSection(edit.Name, edit.Text));
            }
        }

        return sections;
    }

    private static string MessageText(ChatMessage message) =>
        string.Concat(message.Contents.OfType<TextContent>().Select(content => content.Text));

    private static ChatMessage WithRepairedArguments(
        ChatMessage message,
        IReadOnlyDictionary<string, ToolArgumentRead> repaired
    )
    {
        if (repaired.Count == 0)
        {
            return message;
        }

        List<AIContent> contents = [];
        bool changed = false;
        foreach (AIContent content in message.Contents)
        {
            if (
                content is FunctionCallContent call
                && call.CallId is { Length: > 0 } callId
                && repaired.TryGetValue(callId, out ToolArgumentRead read)
            )
            {
                contents.Add(
                    new FunctionCallContent(
                        callId,
                        call.Name,
                        ToolArguments.ParseArguments(read.Json)
                    )
                    {
                        InformationalOnly = call.InformationalOnly,
                        AdditionalProperties = call.AdditionalProperties,
                        RawRepresentation = call.RawRepresentation,
                    }
                );
                changed = true;
            }
            else
            {
                contents.Add(content);
            }
        }

        if (!changed)
        {
            return message;
        }

        message.Contents = contents;
        return message;
    }

    private static ChatMessage ReplaceMessageText(ChatMessage message, string text) =>
        new(
            message.Role,
            [
                new TextContent(text),
                .. message.Contents.Where(content => content is not TextContent),
            ]
        );

    private static AgentContextMessage ToContextMessage(ChatMessage message) =>
        new(message.Role.Value, MessageText(message));

    private static List<ChatMessage> InsertAddedContext(
        List<ChatMessage> request,
        IReadOnlyList<AgentContextMessage> added
    )
    {
        if (added.Count == 0)
        {
            return request;
        }

        int systemCount = 0;
        while (systemCount < request.Count && request[systemCount].Role == ChatRole.System)
        {
            systemCount++;
        }

        List<ChatMessage> merged = [.. request.Take(systemCount)];
        merged.AddRange(
            added.Select(message => new ChatMessage(new ChatRole(message.Role), message.Text))
        );
        merged.AddRange(request.Skip(systemCount));
        return merged;
    }

    /// <summary>
    /// Refuses a request whose history carries image references when the active model cannot take
    /// images. The gate runs before hydration, so a text-only model never reads image bytes (and a
    /// resumed session fails the same way a live turn does, instead of sending references it cannot
    /// encode). A resumed image also fails before the provider is called at all.
    /// </summary>
    private void EnsureImagesSupported()
    {
        int count = ImageReferences(_history).Count();
        if (count == 0)
        {
            return;
        }

        ModelInfo? model = DeclaredModel();
        if (model is null)
        {
            return;
        }

        if (model.Capabilities?.InputModalities is { } modalities)
        {
            if (modalities.Contains("image"))
            {
                return;
            }
        }
        else if (model.SupportsVision)
        {
            return;
        }
        else
        {
            return;
        }

        string id = KnownModelId(model?.Id) ?? KnownModelId(_options.ModelId) ?? "unknown";
        throw new InvalidDataException(
            $"model {id} doesn't accept images; switch profile or remove the image."
        );
    }

    private async Task<List<ChatMessage>> BuildRequestAsync(
        string runId,
        AgentEventChannel channel,
        IReadOnlyList<AgentPromptSection> sections,
        CancellationToken ct
    )
    {
        ApplyProjectionBatchIfDue();
        EnsureUsageCapabilities();
        bool described = await DescribeImagesIfNeededAsync(runId, channel, ct);
        if (!described)
        {
            EnsureImagesSupported();
        }

        List<ChatMessage> request = [];
        if (sections.Count > 0)
        {
            request.Add(
                new ChatMessage(
                    ChatRole.System,
                    string.Join("\n\n", sections.Select(section => section.Text))
                )
            );
        }

        string? currentModelId = CurrentModelId();
        for (int index = 0; index < _history.Count; index++)
        {
            ChatMessage message = _history[index];
            if (ReasoningCrossesModels(_historyModels[index], currentModelId))
            {
                message = WithoutReasoning(message);
            }

            request.Add(HydrateImages(message, described));
        }

        return request;
    }

    /// <summary>
    /// Appends the turn meter to the request as one transient user-role context message when the
    /// model-context layer is on. It is deliberately not appended to the history or the session and
    /// never rewrites the system message, so consecutive requests of a run keep a byte-identical
    /// prefix and the session format does not change. The message is marked as transient context,
    /// so the recording digest stays over the conversation and the meter's text or on/off never
    /// invalidates a fixture. The host's observer receives the exact text the model got, whether or
    /// not the request carries it: a footer-only meter appends nothing and the request stays
    /// byte-for-byte the unmetered one.
    /// </summary>
    private void AppendMeter(List<ChatMessage> request, TurnMeter? meter)
    {
        if (_options.Meter is not { } options || meter is not { } state)
        {
            return;
        }

        string text = state.Format(options.Text);
        if (options.AppendToRequest)
        {
            request.Add(
                new ChatMessage(ChatRole.User, text)
                {
                    AdditionalProperties = new AdditionalPropertiesDictionary
                    {
                        [FixtureFormat.TransientContextMarker] = true,
                    },
                }
            );
        }

        options.Observe?.Invoke(text);
    }

    /// <summary>
    /// The request copy of a message with every image reference replaced by its bytes, or — on a
    /// text-only chat model with a configured vision profile — by the description and the
    /// placeholder. The stored message (and the session entry) keeps the reference.
    /// </summary>
    private ChatMessage HydrateImages(ChatMessage message, bool described)
    {
        if (!message.Contents.OfType<ImageContentReference>().Any())
        {
            return message;
        }

        ChatMessage copy = message.Clone();
        copy.Contents =
        [
            .. copy.Contents.Select(content =>
                content is not ImageContentReference reference ? content
                : described ? new TextContent(VisionText(reference))
                : ReadImage(reference)
            ),
        ];
        return copy;
    }

    /// <summary>
    /// Replaces each request image with a description when the chat model is known not to accept
    /// images and the configured vision profile can see them. Returns false so the ordinary
    /// capability check can reject the request when no such profile is configured.
    /// </summary>
    private async Task<bool> DescribeImagesIfNeededAsync(
        string runId,
        AgentEventChannel channel,
        CancellationToken ct
    )
    {
        ModelInfo? model = DeclaredModel();
        if (
            model is null
            || !IsKnownNoImage(model)
            || ImageReferences(_history).FirstOrDefault() is null
        )
        {
            return false;
        }

        UsageModelClient? vision = ResolveUsageModel("vision");
        if (vision is null || !SupportsImageInput(vision.Model))
        {
            return false;
        }

        foreach (
            ImageContentReference reference in ImageReferences(_history)
                .DistinctBy(reference => reference.Digest, StringComparer.Ordinal)
                .Where(reference => !_visionTexts.ContainsKey(reference.Digest))
        )
        {
            string description = await DescribeImageAsync(
                runId,
                channel,
                vision,
                model,
                reference,
                ct
            );
            string placeholder = string.Create(
                CultureInfo.InvariantCulture,
                $"[image {reference.Width}x{reference.Height}]"
            );
            _visionTexts[reference.Digest] = string.Create(
                CultureInfo.InvariantCulture,
                $"{placeholder} described by profile '{vision.ProfileName}' ({vision.Model.Id}): {description}"
            );
            channel.Emit(
                new ImageDescribed(
                    runId,
                    placeholder,
                    description,
                    vision.ProfileName,
                    vision.Model.Id
                )
            );
        }

        return true;
    }

    private async Task<string> DescribeImageAsync(
        string runId,
        AgentEventChannel channel,
        UsageModelClient vision,
        ModelInfo chatModel,
        ImageContentReference reference,
        CancellationToken ct
    )
    {
        try
        {
            DataContent image = ReadImage(reference);
            ChatResponse response = await vision.Client.GetResponseAsync(
                [new ChatMessage(ChatRole.User, [new TextContent(VisionDescriptionPrompt), image])],
                options: null,
                ct
            );
            string description = string.Concat(
                response
                    .Messages.SelectMany(message => message.Contents)
                    .OfType<TextContent>()
                    .Select(content => content.Text)
            );
            if (string.IsNullOrWhiteSpace(description))
            {
                throw new InvalidOperationException("the vision profile returned no description.");
            }

            if (response.Usage is { } usage)
            {
                AccumulateUsage(
                    runId,
                    channel,
                    usage,
                    response.ModelId ?? vision.Model.Id,
                    UsageAttribution("vision", vision)
                );
            }

            return description.Trim();
        }
        catch (OperationCanceledException) when (ct.IsCancellationRequested)
        {
            throw;
        }
        catch (Exception exception)
        {
            string id = KnownModelId(chatModel.Id) ?? "unknown";
            throw new InvalidDataException(
                string.Create(
                    CultureInfo.InvariantCulture,
                    $"model {id} doesn't accept images; switch profile or remove the image. The vision profile '{vision.ProfileName}' could not describe [image {reference.Width}x{reference.Height}]: {exception.Message}"
                ),
                exception
            );
        }
    }

    private string VisionText(ImageContentReference reference) =>
        _visionTexts.TryGetValue(reference.Digest, out string? text)
            ? text
            : throw new InvalidDataException(
                string.Create(
                    CultureInfo.InvariantCulture,
                    $"image {reference.Width}x{reference.Height} was not described by the vision profile; the request cannot drop it."
                )
            );

    /// <summary>
    /// One reference's bytes as provider content. A reference without bytes fails the request
    /// rather than silently dropping the image.
    /// </summary>
    private DataContent ReadImage(ImageContentReference reference)
    {
        if (_images.TryRead(reference, out ReadOnlyMemory<byte> data))
        {
            return new DataContent(data, reference.MimeType);
        }

        string location = _images.IsInMemory
            ? "the run's in-memory image store"
            : $"the session blob at '{_images.BlobPath(reference)}'";
        throw new InvalidDataException(
            $"Session image '{reference.Digest}' is missing from {location}. Re-attach the image or start a new session."
        );
    }

    /// <summary>
    /// The model id of the next request: the id the last model call reported (the resolved model
    /// after routing) — seeded from the session at resume — else the configured model. A blank id
    /// counts as unknown.
    /// </summary>
    private string? CurrentModelId() =>
        KnownModelId(_lastModelId) ?? KnownModelId(_options.ModelId);

    /// <summary>
    /// The resolved model id a resumed session's history is compared against (design D6): the
    /// most recent recorded id, or null when the configured id is the resolved id itself. A
    /// configured id the catalog declares is what every call records, so nothing needs seeding;
    /// any other configured id is a request id (a virtual or extension model) whose resolution
    /// only the session records, so the last recorded id seeds the filter until the first call
    /// reports the real resolution. A session with model changes is mixed — the recorded ids'
    /// provenance is ambiguous — and contributes no seed.
    /// </summary>
    private static string? ResumeResolvedModelId(
        Session session,
        AgentHarnessOptions options,
        IReadOnlyList<string?> recordedModelIds
    )
    {
        if (
            KnownModelId(options.ModelId) is not { } configured
            || options.ModelCatalog is not { } catalog
            || catalog.Find(configured) is not null
            || session.Entries.OfType<SessionModelChangeEntry>().Any()
        )
        {
            return null;
        }

        for (int index = recordedModelIds.Count - 1; index >= 0; index--)
        {
            if (KnownModelId(recordedModelIds[index]) is { } resolved)
            {
                return resolved;
            }
        }

        return null;
    }

    /// <summary>
    /// Whether the recorded model id makes reasoning content foreign to the current request: the
    /// safety rule of design D6. Unknown ids on either side keep the content.
    /// </summary>
    private static bool ReasoningCrossesModels(string? recordedModelId, string? currentModelId) =>
        KnownModelId(recordedModelId) is { } recorded
        && KnownModelId(currentModelId) is { } current
        && !string.Equals(recorded, current, StringComparison.Ordinal);

    private static string? KnownModelId(string? modelId) =>
        string.IsNullOrWhiteSpace(modelId) ? null : modelId;

    /// <summary>
    /// The request copy of a history message with its reasoning content removed; the stored message
    /// is left untouched. Messages without reasoning are returned as they are.
    /// </summary>
    private static ChatMessage WithoutReasoning(ChatMessage message)
    {
        if (!message.Contents.OfType<TextReasoningContent>().Any())
        {
            return message;
        }

        ChatMessage copy = message.Clone();
        copy.Contents = [.. copy.Contents.Where(content => content is not TextReasoningContent)];
        return copy;
    }

    private ChatOptions BuildOptions(
        IReadOnlyList<string>? activeTools,
        ModelInfo? modelOverride = null
    )
    {
        ModelInfo? model = modelOverride ?? DeclaredModel();
        List<AIFunction> declarations;
        if (activeTools is null)
        {
            declarations = [.. _tools.Declarations];
        }
        else
        {
            HashSet<string> selected = new(activeTools, StringComparer.Ordinal);
            declarations =
            [
                .. _tools.Declarations.Where(declaration => selected.Contains(declaration.Name)),
            ];
        }

        List<AITool> tools = [.. declarations];
        if (NativeWebSearchActive(model, activeTools))
        {
            // The provider's built-in search is also named web_search; declaring both would leave
            // the model with two tools of one name.
            tools.RemoveAll(tool =>
                string.Equals(tool.Name, WebSearchName, StringComparison.Ordinal)
            );
            tools.Add(new HostedWebSearchTool());
        }

        var options = new ChatOptions { Tools = tools };
        if (model is not null)
        {
            ReasoningParameters.Apply(options, model, _options.ThinkingLevel);
        }

        return options;
    }

    /// <summary>
    /// Whether this request declares the provider's built-in search instead of the local
    /// <c>web_search</c>: the user's opt-in, the request model's declared <c>web_search</c>
    /// feature, the local tool being registered in this run, and a tool selection that still offers
    /// it all have to agree. The registration check is what keeps a mode that withholds the local
    /// tool — the print overlay does — from declaring the provider's search in its place.
    /// </summary>
    private bool NativeWebSearchActive(ModelInfo? model, IReadOnlyList<string>? activeTools) =>
        _options.NativeWebSearch
        && model?.Capabilities?.Features?.Contains(WebSearchName, StringComparer.Ordinal) == true
        && _tools.Find(WebSearchName) is not null
        && (activeTools is null || activeTools.Contains(WebSearchName, StringComparer.Ordinal));

    /// <summary>The catalog entry of the harness's model; null when no catalog declares it.</summary>
    private ModelInfo? DeclaredModel() =>
        ResolveUsageModel(_options.Usage)?.Model
        ?? _options.Model
        ?? (_options.ModelId is { } id ? _options.ModelCatalog?.Find(id) : null);
}

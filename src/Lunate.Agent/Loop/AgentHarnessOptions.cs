using Lunate.Ai;
using Lunate.Ai.Decisions;
using Lunate.Contracts;
using Microsoft.Extensions.AI;

namespace Lunate.Agent;

/// <summary>Configuration for an <see cref="AgentHarness"/>.</summary>
public sealed record AgentHarnessOptions
{
    /// <summary>The usage identity of this harness's primary model calls; defaults to <c>chat</c>.</summary>
    public string Usage { get; init; } = "chat";

    /// <summary>The resolved client/profile/provider for each configured model usage.</summary>
    public IReadOnlyDictionary<string, UsageModelClient>? UsageModels { get; init; }

    /// <summary>Whether the configured decision profile participates in approval asks as a consumer.</summary>
    public DecisionMode DecisionMode { get; init; } = DecisionMode.Off;

    /// <summary>
    /// The confidence a risk signal's chosen answer must reach for the approval-gate consumer to
    /// escalate; a signal below it leaves the ordinary approval flow unchanged. Confidence is the
    /// spec's one scale, so the shipped probability gate of 0.5 is the default 0 here
    /// (<c>2t − 1</c>).
    /// </summary>
    public double ApprovalsThreshold { get; init; }

    /// <summary>Whether the configured decision profile can choose a model profile for this exchange.</summary>
    public DecisionMode RoutingMode { get; init; } = DecisionMode.Off;

    /// <summary>The named model profiles available to the routing decision.</summary>
    public IReadOnlyDictionary<string, UsageModelClient>? RoutingProfiles { get; init; }

    /// <summary>The minimum decision confidence required to change the configured chat profile.</summary>
    public double RoutingMinConfidence { get; init; } = 0.5;

    /// <summary>
    /// Rebuilds the system prompt after routing has selected the profile for this model call. The
    /// argument is the routed profile's name, or null when the call keeps the configured model; the
    /// returned text replaces the existing <c>system</c> prompt section before the request is sent,
    /// so a layer the profile selects follows the profile the run actually used. Null keeps the
    /// configured prompt. The host owns the composition and its session record, because the prompt
    /// layers live above this assembly.
    /// </summary>
    internal Func<string?, string>? SystemPromptForProfile { get; init; }

    /// <summary>
    /// Whether the information-only <c>decide</c> tool is offered to the chat model; it is added
    /// only when this is on and a decision usage resolves.
    /// </summary>
    public bool DecideTool { get; init; }

    /// <summary>
    /// Whether provider-native web search may replace the local <c>web_search</c> declaration for
    /// a request whose model declares the <c>web_search</c> capability feature. Off by default: a
    /// native search runs inside the chat call, so it cannot be approved per call and needs the
    /// user's explicit opt-in.
    /// </summary>
    public bool NativeWebSearch { get; init; }

    /// <summary>The maximum number of model calls per run.</summary>
    public int MaxSteps { get; init; } = 50;

    /// <summary>
    /// The cumulative cost ceiling of the session in US dollars, or null for no cost limit. The
    /// harness seeds its spend from the attached session's recorded usages and adds every accounted
    /// usage, so a resumed session keeps the spend it had before the restart.
    /// </summary>
    public decimal? MaxCostUsd { get; init; }

    /// <summary>The wall-clock ceiling of one run, or null for no time limit.</summary>
    public TimeSpan? MaxTime { get; init; }

    /// <summary>
    /// Whether a cost limit may run with unpriced accounting. When false (the default), a cost
    /// limit over an unpriced model refuses to start; unpriced records are never counted as zero.
    /// </summary>
    public bool AllowUnpricedCost { get; init; }

    /// <summary>
    /// The monotonic clock the wall-clock limit and its timer use; null uses the system clock.
    /// Tests inject a controllable one to pin the boundary.
    /// </summary>
    public TimeProvider? TimeProvider { get; init; }

    /// <summary>The maximum number of retries per model call after a transient failure.</summary>
    public int MaxRetries { get; init; } = 3;

    /// <summary>The delay before the first retry; doubles per further retry.</summary>
    public TimeSpan RetryBaseDelay { get; init; } = TimeSpan.FromMilliseconds(500);

    /// <summary>The system prompt sent before the history; null sends no system message.</summary>
    public string? SystemPrompt { get; init; }

    /// <summary>
    /// Extra prompt sections appended after <see cref="SystemPrompt"/>, in order (for example the
    /// session-start skills index). Appending keeps the system prefix cache-stable; the sections
    /// count toward compaction like the base prompt.
    /// </summary>
    public IReadOnlyList<AgentPromptSection>? PromptSections { get; init; }

    /// <summary>
    /// The turn meter: steps used/remaining, the run's spend and its elapsed time, appended to every
    /// model request as a transient trailing context message and handed to the host for display.
    /// Null (the default) disables the meter; nothing about the history, the session or the system
    /// message changes either way.
    /// </summary>
    public TurnMeterOptions? Meter { get; init; }

    /// <summary>The directory tools run in.</summary>
    public string WorkingDirectory { get; init; } = Environment.CurrentDirectory;

    /// <summary>
    /// Builds the tool set of a child run that names another workspace root. Without it such a
    /// spawn is refused with a teaching error (<c>workspace_tools_unavailable</c>): the child must
    /// never run with the parent's tools in the wrong directory. Null keeps the inherit path
    /// unchanged.
    /// </summary>
    public Func<string, ToolRegistry>? WorkspaceTools { get; init; }

    /// <summary>The approval seam; null allows every tool call.</summary>
    public IToolApprover? Approver { get; init; }

    /// <summary>The extension seam; null runs without hooks and behaves as before.</summary>
    public IAgentHookPoints? Hooks { get; init; }

    /// <summary>The session to resume from and mirror into; null keeps the history in memory only.</summary>
    public Session? Session { get; init; }

    /// <summary>The run's interactive question handler; null when no user-input mechanism is present.</summary>
    internal Func<
        IReadOnlyList<UserQuestion>,
        CancellationToken,
        Task<UserQuestionResult>
    >? AskUserAsync { get; init; }

    /// <summary>Whether the interactive question picker may show decision-profile suggestions.</summary>
    internal bool QuestionSuggestionsEnabled { get; init; }

    /// <summary>The host's <c>IDecisionService</c> bridge; null when no configured profile is available.</summary>
    internal Func<
        DecisionRequest,
        CancellationToken,
        Task<DecisionResult>
    >? QuestionDecisionAsync { get; init; }

    /// <summary>The steering queue the loop drains before each model request; null disables steering.</summary>
    public SteeringQueue? Steering { get; init; }

    /// <summary>The maximum nested tool call depth; deeper calls become error results.</summary>
    public int MaxNestedToolDepth { get; init; } = 5;

    /// <summary>The character budget for one tool result before truncation; the resolved setting threads here.</summary>
    public int ToolOutputLimit { get; init; } = ToolOutput.DefaultLimit;

    /// <summary>
    /// The estimated-token threshold above which a tool result is spilled; null derives it from
    /// the model's context window with the documented floor and cap.
    /// </summary>
    public int? SpillThresholdTokens { get; init; }

    /// <summary>
    /// The default and maximum line window of the file-read tool; null derives it from the
    /// model's context window with the documented floor and cap.
    /// </summary>
    public int? ReadWindowLines { get; init; }

    /// <summary>
    /// The exact-value mask applied to a tool result's model-facing output at admission, before
    /// truncation, so a value that crosses a cut cannot send a fragment. The masked text is what
    /// enters the emitted <c>ToolCallResult</c>, the history, the session entry and the spill
    /// file; null is the identity. The host supplies it for session and no-session runs alike,
    /// standing in for the redactor it built, and it must be idempotent with the redaction at rest.
    /// </summary>
    public Func<string, string>? ToolOutputMask { get; init; }

    /// <summary>The file mutation queue shared with tools through <see cref="ToolContext"/>.</summary>
    public IFileMutationQueue FileMutations { get; init; } = FileMutationQueue.Shared;

    /// <summary>The file change sink the host injects into file-mutating tools; no-op by default.</summary>
    public IFileChangeSink FileChanges { get; init; } = NullFileChangeSink.Instance;

    /// <summary>
    /// The active model of the run, stamped into <see cref="ToolContext.Model"/> for tools; null
    /// when unknown. Tools must treat an unknown model as having no capabilities (the conservative
    /// default), never as having every capability.
    /// </summary>
    public ModelInfo? Model { get; init; }

    /// <summary>The model catalog the compaction context-window lookup uses; null skips the lookup.</summary>
    public ModelCatalog? ModelCatalog { get; init; }

    /// <summary>
    /// The run's model registry: it backs <see cref="ToolContext.Models"/> and attributes routed
    /// calls; null leaves tools without model access.
    /// </summary>
    public IModelRegistry? ModelRegistry { get; init; }

    /// <summary>The model id the compaction context-window lookup uses; null skips the lookup.</summary>
    public string? ModelId { get; init; }

    /// <summary>
    /// The session thinking level: how much reasoning the model should do. <see cref="ThinkingLevel.Off"/>
    /// (the default) sends nothing; an on level is translated per the model's declared reasoning style
    /// where the request options are composed.
    /// </summary>
    public ThinkingLevel ThinkingLevel { get; init; } = ThinkingLevel.Off;

    /// <summary>The number of most recent turns compaction keeps verbatim.</summary>
    public int CompactionKeepTurns { get; init; } = CompactionReducer.DefaultKeepTurns;

    /// <summary>The number of model turns between request-time projection rewrites.</summary>
    public int ProjectionBatchTurns { get; init; } = 4;

    /// <summary>
    /// The mask window for successful tool results, in model turns: at a batch point a success
    /// result whose turn age exceeds it becomes a one-line stub carrying its spill pointer where
    /// one exists (ADR-0012 addendum, sign-off condition (c)).
    /// </summary>
    public int ProjectionMaskTurns { get; init; } = 8;

    /// <summary>
    /// The mask window for error tool results, in model turns; must be at least
    /// <see cref="ProjectionMaskTurns"/>. A failure the model learned from is context, not noise,
    /// so errors are kept longer.
    /// </summary>
    public int ProjectionMaskErrorTurns { get; init; } = 32;

    /// <summary>
    /// The cumulative input+output token budget of this run, checked before each model call; null
    /// means unlimited. The subagent runner sets the child run's budget to the tighter of the
    /// per-child and the tree's remaining budget.
    /// </summary>
    public long? TokenBudget { get; init; }

    /// <summary>The resolved subagent limits of the run tree; the runner threads the tree state down.</summary>
    public SubagentLimits SubagentLimits { get; init; } = new();
}

/// <summary>The host-resolved chat client and attribution identity for one model usage.</summary>
public sealed record UsageModelClient(
    IChatClient Client,
    string ProfileName,
    string ProviderName,
    ModelInfo Model
)
{
    /// <summary>The provider template kind of <see cref="Model"/>.</summary>
    public string ProviderKind => Model.Provider;

    /// <summary>The user-written description used as this profile's routing criteria.</summary>
    public string? Description { get; init; }
}

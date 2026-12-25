using System.Globalization;
using Lunate.Ai;

namespace Lunate.Agent;

/// <summary>
/// The one context-window lookup and the two context-hygiene sizes derived from it: the
/// tool-output spill threshold (estimated tokens) and the file-read window (lines). Both keep
/// today's 2,000 floor at or below a 32,768-token window, gain one unit per 16 tokens above that
/// baseline, and cap at 16,000; an unknown or unmapped window stays at the floor. Explicit
/// settings override either size in both directions. The resolved values ride the existing
/// prompt-section entry as a <c>run-sizes</c> record so the session format does not change.
/// </summary>
internal static class RunSizes
{
    internal const int BaselineContextWindowTokens = 32_768;
    internal const int TokensPerStep = 16;
    internal const int FloorSpillThresholdTokens = 2_000;
    internal const int FloorReadWindowLines = 2_000;
    internal const int CapSpillThresholdTokens = 16_000;
    internal const int CapReadWindowLines = 16_000;
    internal const string Section = "run-sizes";

    /// <summary>One run's resolved window and derived or overridden sizes.</summary>
    internal sealed record Resolved(
        int? ContextWindow,
        int SpillThresholdTokens,
        int ReadWindowLines
    )
    {
        internal string Report =>
            ContextWindow is { } window
                ? string.Create(
                    CultureInfo.InvariantCulture,
                    $"run sizes: context window {window}; spill threshold {SpillThresholdTokens} tokens; read window {ReadWindowLines} lines"
                )
                : string.Create(
                    CultureInfo.InvariantCulture,
                    $"run sizes: context window unknown; spill threshold {SpillThresholdTokens} tokens; read window {ReadWindowLines} lines"
                );
    }

    internal static Resolved Resolve(AgentHarnessOptions options)
    {
        ArgumentNullException.ThrowIfNull(options);
        int? window = ResolveContextWindow(options.Model, options.ModelId, options.ModelCatalog);
        return new Resolved(
            window,
            SpillThresholdTokens(window, options.SpillThresholdTokens),
            ReadWindowLines(window, options.ReadWindowLines)
        );
    }

    /// <summary>
    /// Resolves the model's context window: the active model's declared positive window wins,
    /// otherwise the configured catalog entry for the model id; null means unknown.
    /// </summary>
    internal static int? ResolveContextWindow(
        ModelInfo? model,
        string? modelId,
        ModelCatalog? catalog
    )
    {
        if (model is { ContextWindow: > 0 })
        {
            return model.ContextWindow;
        }

        if (
            modelId is { Length: > 0 }
            && catalog is not null
            && catalog.Find(modelId) is { ContextWindow: > 0 } catalogModel
        )
        {
            return catalogModel.ContextWindow;
        }

        return null;
    }

    internal static int SpillThresholdTokens(int? contextWindow, int? overridden) =>
        overridden ?? Derive(contextWindow, FloorSpillThresholdTokens, CapSpillThresholdTokens);

    internal static int ReadWindowLines(int? contextWindow, int? overridden) =>
        overridden ?? Derive(contextWindow, FloorReadWindowLines, CapReadWindowLines);

    internal static int Derive(int? contextWindow, int floor, int cap)
    {
        if (contextWindow is not > 0)
        {
            return floor;
        }

        long extra = Math.Max(0L, (long)contextWindow.Value - BaselineContextWindowTokens);
        long derived = floor + extra / TokensPerStep;
        return (int)Math.Clamp(derived, floor, cap);
    }

    /// <summary>Records the latest resolved sizes on the session when they changed.</summary>
    internal static void Record(Session? session, Resolved sizes)
    {
        if (session is null)
        {
            return;
        }

        string report = sizes.Report;
        SessionPromptSectionEntry? last = session
            .Entries.OfType<SessionPromptSectionEntry>()
            .LastOrDefault(entry =>
                string.Equals(entry.Section, Section, StringComparison.Ordinal)
            );
        if (last is null || !string.Equals(last.Text, report, StringComparison.Ordinal))
        {
            session.AppendPromptSection(Section, report);
        }
    }
}

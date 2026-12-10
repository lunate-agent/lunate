using Lunate.Agent;

namespace Lunate.Coding;

/// <summary>
/// One meter overlay row, in ADR-0048's shape: a layer names the class or the mode it applies to
/// and only the fields it changes (<see cref="Enabled"/>, <see cref="Text"/>); a row that names
/// neither applies to every run. The shipped rows live in the binary and change with a release; the
/// person's settings compose after them, so a correction wins.
/// </summary>
/// <param name="Name">The layer's record name, as the layer report will print it.</param>
/// <param name="Class">The prompt class the row applies to; null applies to every class.</param>
/// <param name="Mode">The mode the row applies to; null applies to every mode.</param>
/// <param name="Enabled">The meter's on/off the row sets; null leaves the earlier value.</param>
/// <param name="Text">The meter's text the row sets; null leaves the earlier value.</param>
internal sealed record MeterOverlay(
    string Name,
    string? Class = null,
    string? Mode = null,
    bool? Enabled = null,
    string? Text = null
);

/// <summary>The effective meter: whether it runs and the text it renders.</summary>
internal readonly record struct MeterResolution(bool Enabled, string Text);

/// <summary>
/// Resolves the meter's on/off and text in ADR-0048's composition order: the shipped default, then
/// a class overlay, then a mode overlay, then the person's settings. The shipped rows carry the
/// interactive and print rows with the same values for now — a mode text that differed from the
/// default is a prompt change owing its own measured comparison (ADR-0048 decision 6) — and the
/// prompt-composition card adds its rows to <see cref="Shipped"/>. A class row applies only when the
/// run's class is known, which arrives with <c>promptClass</c>; until then the resolver is called
/// without one.
/// </summary>
internal static class MeterSettings
{
    /// <summary>The mode literal of an interactive session.</summary>
    internal const string InteractiveMode = "interactive";

    /// <summary>The mode literal of a print-mode run.</summary>
    internal const string PrintMode = "print";

    /// <summary>The overlays the binary ships, in application order: class rows, then mode rows.</summary>
    internal static IReadOnlyList<MeterOverlay> Shipped { get; } =
    [
        new MeterOverlay("mode/interactive", Mode: InteractiveMode),
        new MeterOverlay("mode/print", Mode: PrintMode),
    ];

    /// <summary>
    /// The harness option for one mode: null when the resolved meter is off, otherwise the resolved
    /// text and the host's display callback. Every mode resolves through this one call, so they all
    /// agree on the meter's on/off and text.
    /// </summary>
    internal static TurnMeterOptions? Options(
        AgentSettings settings,
        string mode,
        Action<string>? observe = null
    )
    {
        MeterResolution resolved = Resolve(settings, mode);
        return resolved.Enabled
            ? new TurnMeterOptions { Text = resolved.Text, Observe = observe }
            : null;
    }

    /// <summary>
    /// Resolves the meter for one run. <paramref name="promptClass"/> is the run's class when the
    /// layer composer knows it; <paramref name="overlays"/> overrides the shipped table for a test.
    /// </summary>
    internal static MeterResolution Resolve(
        AgentSettings settings,
        string mode,
        string? promptClass = null,
        IReadOnlyList<MeterOverlay>? overlays = null
    )
    {
        ArgumentNullException.ThrowIfNull(settings);

        var enabled = true;
        string text = TurnMeter.DefaultText;
        foreach (MeterOverlay overlay in overlays ?? Shipped)
        {
            if (overlay.Class is { } overlayClass && overlayClass != promptClass)
            {
                continue;
            }

            if (overlay.Mode is { } overlayMode && overlayMode != mode)
            {
                continue;
            }

            if (overlay.Enabled is { } overlayEnabled)
            {
                enabled = overlayEnabled;
            }

            if (overlay.Text is { } overlayText)
            {
                text = overlayText;
            }
        }

        // The person's settings compose last: a named field wins over every shipped layer.
        return new MeterResolution(settings.MeterEnabled ?? enabled, settings.MeterText ?? text);
    }
}

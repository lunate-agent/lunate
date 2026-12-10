using Lunate.Agent;

namespace Lunate.Coding;

/// <summary>
/// One meter overlay row, in ADR-0048's shape: a layer names the class or the mode it applies to
/// and only the fields it changes (<see cref="Enabled"/>, <see cref="Text"/>). The shipped rows
/// live in the binary and change with a release; the person's rows come from the settings file and
/// compose after them, so a correction wins.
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
/// a class overlay, then a mode overlay, then the settings file's layers. The shipped rows carry
/// the interactive and print rows with the same values for now — a mode text that differed from the
/// default is a prompt change owing its own measured comparison (ADR-0048 decision 6) — and the
/// prompt-composition card adds its rows to <see cref="Shipped"/>. The rows a settings file carries
/// (<see cref="AgentSettings.MeterOverlays"/>) are production configuration too: a mode row applies
/// to every run of its mode today, and a class row applies as soon as the run's class is known,
/// which arrives with <c>promptClass</c> from the layer composer. A project file may carry them too,
/// and its rows compose after the user's.
/// </summary>
internal static class MeterSettings
{
    /// <summary>The mode literal of an interactive session.</summary>
    internal const string InteractiveMode = "interactive";

    /// <summary>The mode literal of a print-mode run.</summary>
    internal const string PrintMode = "print";

    /// <summary>The modes a run launches in; a settings row naming any other mode is refused.</summary>
    internal static readonly IReadOnlyList<string> Modes = [InteractiveMode, PrintMode];

    /// <summary>The prompt classes ADR-0048 names; a settings row naming any other is refused.</summary>
    internal static readonly IReadOnlyList<string> Classes = ["frontier", "standard", "small"];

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
        Action<string>? observe = null,
        string? promptClass = null
    )
    {
        MeterResolution resolved = Resolve(settings, mode, promptClass);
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
            Apply(overlay, mode, promptClass, ref enabled, ref text);
        }

        // The configured layers: the plain keys say the value for every run, the rows narrow it, so
        // a correction of a plain default composes last and wins for the class or mode it names. The
        // project's fields and rows were merged after the user's, so a project correction wins.
        enabled = settings.MeterEnabled ?? enabled;
        text = settings.MeterText ?? text;
        foreach (MeterOverlay overlay in settings.MeterOverlays)
        {
            Apply(overlay, mode, promptClass, ref enabled, ref text);
        }

        return new MeterResolution(enabled, text);
    }

    /// <summary>
    /// Applies one row when each axis it names matches the run; a named field replaces the earlier
    /// value of that field and an unnamed one leaves it alone.
    /// </summary>
    private static void Apply(
        MeterOverlay overlay,
        string mode,
        string? promptClass,
        ref bool enabled,
        ref string text
    )
    {
        if (overlay.Class is { } overlayClass && overlayClass != promptClass)
        {
            return;
        }

        if (overlay.Mode is { } overlayMode && overlayMode != mode)
        {
            return;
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
}

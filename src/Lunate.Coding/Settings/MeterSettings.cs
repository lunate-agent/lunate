using System.Text;
using Lunate.Agent;
using Lunate.Ai;

namespace Lunate.Coding;

/// <summary>
/// One meter overlay row, in ADR-0048's shape: a layer names the class or the mode it applies to
/// and only the fields it changes (<see cref="Enabled"/>, <see cref="Text"/>). The shipped rows
/// live in the binary and change with a release; the person's rows come from the settings file and
/// compose after them, so a correction wins.
/// </summary>
/// <param name="Name">The layer's record name, as the layer report prints it.</param>
/// <param name="Class">The prompt class the row applies to; null applies to every class.</param>
/// <param name="Mode">The mode the row applies to; null applies to every mode.</param>
/// <param name="Enabled">
/// The model-context layer's on/off the row sets; null leaves the earlier value. The TUI's own
/// switch is <c>meter.footer</c>, not an overlay field: a row changes the meter's prompt layer.
/// </param>
/// <param name="Text">The meter's text the row sets; null leaves the earlier value.</param>
internal sealed record MeterOverlay(
    string Name,
    string? Class = null,
    MeterMode? Mode = null,
    bool? Enabled = null,
    string? Text = null
);

/// <summary>The two modes a run launches in; an overlay names exactly one or none.</summary>
internal enum MeterMode
{
    Interactive,
    Print,
}

/// <summary>One layer that contributed to the resolved meter, in composition order.</summary>
/// <param name="Name">The layer's record name, as the settings file or the shipped table names it.</param>
/// <param name="Chosen">True when a person, the project or an overlay chose it; false when shipped.</param>
internal sealed record MeterLayer(string Name, bool Chosen);

/// <summary>
/// The effective meter: the model-context layer, the independent TUI layer, the text both render
/// from, and the layers that composed it. The model layer is off by default so an unconfigured
/// request keeps its bytes; the TUI layer is on by default so the person still sees the numbers.
/// </summary>
internal readonly record struct MeterResolution(
    bool ModelEnabled,
    bool FooterEnabled,
    string Text,
    IReadOnlyList<MeterLayer> Layers
)
{
    /// <summary>
    /// The layer record the session keeps: each contributing layer by name and in composition
    /// order, whether it was shipped (defaulted) or chosen, and both layers' final states — the
    /// model-context layer and the TUI layer. It never contains the meter text, so a session
    /// records what composed the run, not the turn's numbers.
    /// </summary>
    internal string LayerReport
    {
        get
        {
            var report = new StringBuilder("meter layers: ");
            report.Append(Layers.Count == 0 ? "none" : string.Join(", ", Described()));
            report.Append(ModelEnabled ? "; model on" : "; model off");
            report.Append(FooterEnabled ? "; footer on" : "; footer off");
            return report.ToString();
        }
    }

    private IEnumerable<string> Described() =>
        Layers.Select(layer => $"{layer.Name} ({(layer.Chosen ? "chosen" : "defaulted")})");
}

/// <summary>
/// Resolves the meter in ADR-0048's composition order: the shipped default, then a class overlay,
/// then a mode overlay, then the settings file's layers. The shipped table carries the interactive
/// and print rows with no field of their own for now — a mode text that differed from the default is
/// a prompt change owing its own measured comparison (ADR-0048 decision 6) — and the
/// prompt-composition card adds its rows to <see cref="Shipped"/>. The rows a settings file carries
/// (<see cref="AgentSettings.MeterOverlays"/>) are production configuration too: a mode row applies
/// to every run of its mode, and a class row applies to the class the run resolves, which comes from
/// the chat profile the run actually selected and defaults to <c>standard</c> (ADR-0048 decision 3). A
/// project file may carry them too, and its rows compose after the user's.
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
    internal static IReadOnlyList<string> Classes => PromptClasses.All;

    /// <summary>ADR-0048 decision 3's class for a model whose family is unknown.</summary>
    internal const string DefaultClass = PromptClasses.Standard;

    /// <summary>The prompt-section name the layer record rides; no replay reads it.</summary>
    internal const string LayerSection = "meter-layers";

    /// <summary>The overlays the binary ships, in application order: class rows, then mode rows.</summary>
    internal static IReadOnlyList<MeterOverlay> Shipped { get; } =
    [
        new MeterOverlay("mode/interactive", Mode: MeterMode.Interactive),
        new MeterOverlay("mode/print", Mode: MeterMode.Print),
    ];

    /// <summary>
    /// The run's prompt class: the profile the frontend actually selected for this run — by
    /// <c>usages.chat</c>, <c>--model</c> or a routing selection — when that profile names a
    /// <c>promptClass</c>, otherwise ADR-0048's unknown-model default. The selected profile's own
    /// name is the input, never a usage read beside it, so a run that selected another profile does
    /// not take its class from the configured chat usage. Every frontend resolves this one call and
    /// hands it to the meter, so a class overlay row reaches a real run instead of only a test.
    /// </summary>
    internal static string ResolvePromptClass(AgentSettings settings, string? selectedProfile) =>
        PromptClasses.ForProfile(settings, selectedProfile);

    /// <summary>
    /// The harness option for one resolved meter: null when neither layer runs, otherwise the text
    /// and the layers that are on. The model layer appends the message, the footer layer feeds the
    /// observer — a footer-only meter appends nothing and leaves the request byte-for-byte the
    /// unmetered one. Every mode resolves through this one call, so they all agree on the text.
    /// </summary>
    internal static TurnMeterOptions? Options(MeterResolution resolved, Action<string>? observe)
    {
        bool footer = resolved.FooterEnabled && observe is not null;
        if (!resolved.ModelEnabled && !footer)
        {
            return null;
        }

        return new TurnMeterOptions
        {
            Text = resolved.Text,
            AppendToRequest = resolved.ModelEnabled,
            Observe = footer ? observe : null,
        };
    }

    /// <summary>
    /// The harness option for a run that has not resolved its meter yet;
    /// <paramref name="selectedProfile"/> is the chat profile the frontend selected for the run.
    /// </summary>
    internal static TurnMeterOptions? Options(
        AgentSettings settings,
        string mode,
        Action<string>? observe = null,
        string? selectedProfile = null
    ) => Options(Resolve(settings, mode, ResolvePromptClass(settings, selectedProfile)), observe);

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
        MeterMode runMode = ParseMode(mode);

        // The shipped default: the model-context layer off (an unconfigured request keeps its
        // bytes), the TUI layer on (the person still sees the numbers).
        var modelEnabled = false;
        var footerEnabled = true;
        string text = TurnMeter.DefaultText;
        List<MeterLayer> layers = [];
        foreach (MeterOverlay overlay in overlays ?? Shipped)
        {
            Apply(overlay, runMode, promptClass, chosen: false, ref modelEnabled, ref text, layers);
        }

        // The shipped TUI layer is on, and an interactive run really does show it, so it is a layer
        // that contributed and the record names it — defaulted, not silent (ADR-0048 decision 5).
        // Print mode has no footer to show, so its default contributes nothing and records nothing.
        if (runMode == MeterMode.Interactive && settings.MeterFooter is null)
        {
            layers.Add(new MeterLayer("meter.footer", Chosen: false));
        }

        // The configured layers: the plain keys say the value for every run, the rows narrow it, so
        // a correction of a plain default composes last and wins for the class or mode it names. The
        // project's fields and rows were merged after the user's, so a project correction wins.
        if (settings.MeterEnabled is not null || settings.MeterText is not null)
        {
            if (settings.MeterEnabled is { } enabled)
            {
                modelEnabled = enabled;
            }

            if (settings.MeterText is { } configuredText)
            {
                text = configuredText;
            }

            layers.Add(new MeterLayer("meter", Chosen: true));
        }

        // The TUI layer is a plain key too: an explicitly selected footer state is one of the
        // layers that composed the run, so it is recorded even when the model layer stays off.
        if (settings.MeterFooter is { } footer)
        {
            footerEnabled = footer;
            layers.Add(new MeterLayer("meter.footer", Chosen: true));
        }

        foreach (MeterOverlay overlay in settings.MeterOverlays)
        {
            Apply(overlay, runMode, promptClass, chosen: true, ref modelEnabled, ref text, layers);
        }

        return new MeterResolution(modelEnabled, footerEnabled, text, layers);
    }

    /// <summary>
    /// Records the resolved layers on the session, riding the existing prompt-section entry so the
    /// session format does not change. It records the shipped defaults too when they contribute —
    /// an interactive run's default-on footer is a layer that ran, so a run that configured nothing
    /// still records it and both layers' final on/off. Only a run in which no layer contributed at
    /// all records nothing, and that is print mode with no meter setting: it has no footer to show
    /// and its model layer stays off, so its bytes are the unmetered ones. A recomposition that
    /// resolves the same report appends nothing, exactly like the prompt-class record: a rewind
    /// rebuilds the harness without resolving anything new, and an appended duplicate would become
    /// the session's active leaf and move it off the entry the person picked.
    /// </summary>
    internal static void Record(Session? session, MeterResolution resolved)
    {
        if (session is null || resolved.Layers.Count == 0)
        {
            return;
        }

        string report = resolved.LayerReport;
        SessionPromptSectionEntry? last = session
            .Entries.OfType<SessionPromptSectionEntry>()
            .LastOrDefault(entry =>
                string.Equals(entry.Section, LayerSection, StringComparison.Ordinal)
            );
        if (last is null || !string.Equals(last.Text, report, StringComparison.Ordinal))
        {
            session.AppendPromptSection(LayerSection, report);
        }
    }

    /// <summary>Maps the run's mode literal to its closed value.</summary>
    internal static MeterMode ParseMode(string mode) =>
        mode switch
        {
            InteractiveMode => MeterMode.Interactive,
            PrintMode => MeterMode.Print,
            _ => throw new ArgumentOutOfRangeException(nameof(mode), mode, null),
        };

    /// <summary>The manifest and settings spelling of one mode value.</summary>
    internal static string ModeLiteral(MeterMode mode) =>
        mode switch
        {
            MeterMode.Interactive => InteractiveMode,
            MeterMode.Print => PrintMode,
            _ => throw new ArgumentOutOfRangeException(nameof(mode), mode, null),
        };

    /// <summary>
    /// Applies one row when each axis it names matches the run; a named field replaces the earlier
    /// value of that field and an unnamed one leaves it alone. A matching row that names a field is
    /// recorded as one of the layers that composed the meter.
    /// </summary>
    private static void Apply(
        MeterOverlay overlay,
        MeterMode mode,
        string? promptClass,
        bool chosen,
        ref bool modelEnabled,
        ref string text,
        List<MeterLayer> layers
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

        if (overlay.Enabled is not null || overlay.Text is not null)
        {
            layers.Add(new MeterLayer(overlay.Name, chosen));
        }

        if (overlay.Enabled is { } overlayEnabled)
        {
            modelEnabled = overlayEnabled;
        }

        if (overlay.Text is { } overlayText)
        {
            text = overlayText;
        }
    }
}

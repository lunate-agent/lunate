using Lunate.Agent;
using Lunate.Ai;
using Microsoft.Extensions.AI;

namespace Lunate.Coding.Tests;

/// <summary>
/// The meter's two layers and its overlay resolution (ADR-0048 decision 1's order): the shipped
/// default, then a class overlay, then a mode overlay, then the person's settings. The model-context
/// layer is off by default so an unconfigured request keeps its bytes; the TUI layer is on by
/// default and independently selectable. A class or mode overlay really does switch the model meter
/// and change its text, the settings compose last, and the run's class is the chat profile's.
/// </summary>
public sealed class MeterSettingsTests
{
    private static readonly IReadOnlyList<MeterOverlay> Overlays =
    [
        new MeterOverlay("class/small-on", Class: "small", Enabled: true),
        new MeterOverlay("class/small-text", Class: "small", Text: "small text"),
        new MeterOverlay("mode/print", Mode: MeterMode.Print, Text: "print text"),
    ];

    [Fact]
    public void The_shipped_default_is_the_model_meter_off_and_the_footer_on()
    {
        MeterResolution meter = MeterSettings.Resolve(
            new AgentSettings(),
            MeterSettings.InteractiveMode
        );

        Assert.False(meter.ModelEnabled);
        Assert.True(meter.FooterEnabled);
        Assert.Equal(TurnMeter.DefaultText, meter.Text);
    }

    [Fact]
    public void The_shipped_table_carries_both_modes_and_resolves_each()
    {
        Assert.Contains(MeterSettings.Shipped, row => row.Mode == MeterMode.Interactive);
        Assert.Contains(MeterSettings.Shipped, row => row.Mode == MeterMode.Print);

        MeterResolution print = MeterSettings.Resolve(new AgentSettings(), MeterSettings.PrintMode);
        Assert.False(print.ModelEnabled);
        Assert.True(print.FooterEnabled);
    }

    [Fact]
    public void A_class_overlay_switches_the_model_meter_on_for_its_class_only()
    {
        Assert.True(
            MeterSettings
                .Resolve(
                    new AgentSettings(),
                    MeterSettings.InteractiveMode,
                    promptClass: "small",
                    Overlays
                )
                .ModelEnabled
        );
        Assert.False(
            MeterSettings
                .Resolve(
                    new AgentSettings(),
                    MeterSettings.InteractiveMode,
                    promptClass: "frontier",
                    Overlays
                )
                .ModelEnabled
        );
    }

    [Fact]
    public void A_mode_overlay_changes_the_text_for_its_mode_only()
    {
        Assert.Equal(
            "print text",
            MeterSettings
                .Resolve(
                    new AgentSettings(),
                    MeterSettings.PrintMode,
                    promptClass: "frontier",
                    Overlays
                )
                .Text
        );
        Assert.Equal(
            TurnMeter.DefaultText,
            MeterSettings
                .Resolve(
                    new AgentSettings(),
                    MeterSettings.InteractiveMode,
                    promptClass: "frontier",
                    Overlays
                )
                .Text
        );
    }

    [Fact]
    public void Mode_overlay_matches_only_interactive_or_print()
    {
        foreach (MeterMode mode in Enum.GetValues<MeterMode>())
        {
            string literal = mode switch
            {
                MeterMode.Interactive => MeterSettings.InteractiveMode,
                MeterMode.Print => MeterSettings.PrintMode,
                _ => throw new ArgumentOutOfRangeException(nameof(mode), mode, null),
            };
            string other =
                mode == MeterMode.Interactive
                    ? MeterSettings.PrintMode
                    : MeterSettings.InteractiveMode;
            IReadOnlyList<MeterOverlay> overlays =
            [
                new MeterOverlay("mode/row", Mode: mode, Text: "matched {steps}"),
            ];

            Assert.Equal(mode, MeterSettings.ParseMode(literal));
            Assert.Equal(literal, MeterSettings.ModeLiteral(mode));
            Assert.Equal(
                "matched {steps}",
                MeterSettings.Resolve(new AgentSettings(), literal, overlays: overlays).Text
            );
            Assert.Equal(
                TurnMeter.DefaultText,
                MeterSettings.Resolve(new AgentSettings(), other, overlays: overlays).Text
            );
        }

        Assert.Throws<ArgumentOutOfRangeException>(() => MeterSettings.ParseMode("chat"));
    }

    [Fact]
    public void The_settings_value_wins_over_every_shipped_layer()
    {
        var settings = new AgentSettings { MeterEnabled = true, MeterText = "mine" };

        MeterResolution meter = MeterSettings.Resolve(
            settings,
            MeterSettings.PrintMode,
            promptClass: "small",
            Overlays
        );

        Assert.True(meter.ModelEnabled);
        Assert.Equal("mine", meter.Text);
    }

    [Fact]
    public void The_switch_and_the_text_are_independent()
    {
        var settings = new AgentSettings { MeterText = "mine" };

        MeterResolution meter = MeterSettings.Resolve(settings, MeterSettings.InteractiveMode);

        Assert.False(meter.ModelEnabled);
        Assert.Equal("mine", meter.Text);
    }

    [Fact]
    public void The_footer_layer_is_independent_of_the_model_layer()
    {
        var modelOn = new AgentSettings { MeterEnabled = true };
        var footerOff = new AgentSettings { MeterFooter = false };

        Assert.True(MeterSettings.Resolve(modelOn, MeterSettings.InteractiveMode).ModelEnabled);
        Assert.True(MeterSettings.Resolve(modelOn, MeterSettings.InteractiveMode).FooterEnabled);
        Assert.False(MeterSettings.Resolve(footerOff, MeterSettings.InteractiveMode).FooterEnabled);
        Assert.False(MeterSettings.Resolve(footerOff, MeterSettings.InteractiveMode).ModelEnabled);
    }

    [Fact]
    public void The_harness_option_is_null_when_both_layers_are_off()
    {
        var settings = new AgentSettings { MeterFooter = false };

        Assert.Null(MeterSettings.Options(settings, MeterSettings.InteractiveMode));
        Assert.Null(MeterSettings.Options(settings, MeterSettings.InteractiveMode, _ => { }));
    }

    [Fact]
    public void A_footer_only_meter_observes_without_appending_to_the_request()
    {
        var observed = new List<string>();
        TurnMeterOptions options = Assert.IsType<TurnMeterOptions>(
            MeterSettings.Options(new AgentSettings(), MeterSettings.InteractiveMode, observed.Add)
        );

        Assert.False(options.AppendToRequest);
        Assert.NotNull(options.Observe);
        options.Observe("line");
        Assert.Equal(["line"], observed);
    }

    [Fact]
    public void A_model_only_meter_appends_without_an_observer()
    {
        var settings = new AgentSettings { MeterEnabled = true };
        TurnMeterOptions options = Assert.IsType<TurnMeterOptions>(
            MeterSettings.Options(settings, MeterSettings.PrintMode)
        );

        Assert.True(options.AppendToRequest);
        Assert.Null(options.Observe);
    }

    [Fact]
    public void The_class_comes_from_the_selected_profile_and_defaults_to_standard()
    {
        var settings = new AgentSettings
        {
            Usages = new Dictionary<string, string>(StringComparer.Ordinal)
            {
                ["chat"] = "everyday",
            },
            Profiles = new Dictionary<string, ModelProfile>(StringComparer.Ordinal)
            {
                ["everyday"] = new("everyday", "openai", "gpt-6-luna", PromptClass: "frontier"),
                ["work"] = new("work", "openai", "gpt-6-luna", PromptClass: "small"),
            },
        };

        // The frontend hands the profile it selected: a run selected by --model or by /model takes
        // that profile's class, never the configured chat usage's. The meter is resolved once per
        // run, so a routing decision does not re-resolve it.
        Assert.Equal("small", MeterSettings.ResolvePromptClass(settings, "work"));
        Assert.Equal("frontier", MeterSettings.ResolvePromptClass(settings, "everyday"));
        Assert.Equal("standard", MeterSettings.ResolvePromptClass(settings, "unknown"));
        Assert.Equal("standard", MeterSettings.ResolvePromptClass(settings, null));
        Assert.Equal(
            "standard",
            MeterSettings.ResolvePromptClass(
                settings with
                {
                    Profiles = new Dictionary<string, ModelProfile>(StringComparer.Ordinal)
                    {
                        ["work"] = new("work", "openai", "gpt-6-luna"),
                    },
                },
                "work"
            )
        );
    }

    [Fact]
    public void The_layer_report_names_each_contributing_layer_in_order()
    {
        var settings = new AgentSettings
        {
            MeterEnabled = true,
            MeterOverlays =
            [
                new MeterOverlay("mode/interactive", Mode: MeterMode.Interactive, Text: "x"),
            ],
        };

        MeterResolution meter = MeterSettings.Resolve(
            settings,
            MeterSettings.InteractiveMode,
            promptClass: "small"
        );

        Assert.Equal(
            "meter layers: meter.footer (defaulted), meter (chosen), mode/interactive (chosen); model on; footer on",
            meter.LayerReport
        );
    }

    [Fact]
    public void Recording_the_layers_rides_the_prompt_section_entry()
    {
        using var temp = new TempDirectory();
        Session session = Session.Create(temp.File("s.jsonl"), temp.Root);
        var settings = new AgentSettings { MeterEnabled = true };

        MeterResolution meter = MeterSettings.Resolve(settings, MeterSettings.InteractiveMode);
        MeterSettings.Record(session, meter);

        SessionPromptSectionEntry entry = Assert.Single(
            session.Entries.OfType<SessionPromptSectionEntry>()
        );
        Assert.Equal(MeterSettings.LayerSection, entry.Section);
        Assert.Equal(meter.LayerReport, entry.Text);
        Assert.Contains("; model on; footer on", entry.Text, StringComparison.Ordinal);
        Assert.False(
            File.ReadAllText(temp.File("s.jsonl")).Contains("[meter]", StringComparison.Ordinal)
        );
    }

    [Fact]
    public void An_explicitly_selected_footer_is_recorded_with_both_layer_states()
    {
        using var temp = new TempDirectory();
        Session session = Session.Create(temp.File("s.jsonl"), temp.Root);
        var settings = new AgentSettings { MeterFooter = false };

        MeterResolution meter = MeterSettings.Resolve(settings, MeterSettings.InteractiveMode);
        MeterSettings.Record(session, meter);

        Assert.Equal(
            "meter layers: meter.footer (chosen); model off; footer off",
            meter.LayerReport
        );
        SessionPromptSectionEntry entry = Assert.Single(
            session.Entries.OfType<SessionPromptSectionEntry>()
        );
        Assert.Equal(MeterSettings.LayerSection, entry.Section);
        Assert.Equal(meter.LayerReport, entry.Text);
    }

    [Fact]
    public void An_unconfigured_interactive_run_records_the_defaulted_footer()
    {
        using var temp = new TempDirectory();
        Session session = Session.Create(temp.File("s.jsonl"), temp.Root);

        MeterResolution meter = MeterSettings.Resolve(
            new AgentSettings(),
            MeterSettings.InteractiveMode
        );
        MeterSettings.Record(session, meter);

        // The footer is on because the binary ships it on: it is a layer that ran, so the session
        // names it as defaulted (ADR-0048 decision 5) rather than dropping the record.
        Assert.Equal(
            "meter layers: meter.footer (defaulted); model off; footer on",
            meter.LayerReport
        );
        SessionPromptSectionEntry entry = Assert.Single(
            session.Entries.OfType<SessionPromptSectionEntry>()
        );
        Assert.Equal(MeterSettings.LayerSection, entry.Section);
        Assert.Equal(meter.LayerReport, entry.Text);
    }

    [Fact]
    public void An_unconfigured_print_run_records_nothing()
    {
        using var temp = new TempDirectory();
        Session session = Session.Create(temp.File("s.jsonl"), temp.Root);

        // Print mode has no footer to show, so with no meter setting no layer ran: recording a
        // footer that never ran would misstate the layers, and the session keeps its bytes.
        MeterSettings.Record(
            session,
            MeterSettings.Resolve(new AgentSettings(), MeterSettings.PrintMode)
        );

        Assert.DoesNotContain(session.Entries.OfType<SessionPromptSectionEntry>(), entry =>
            entry.Section == MeterSettings.LayerSection
        );
    }

    [Fact]
    public void A_recomposition_with_the_same_layers_adds_no_duplicate()
    {
        using var temp = new TempDirectory();
        Session session = Session.Create(temp.File("s.jsonl"), temp.Root);
        session.AppendMessage(new ChatMessage(ChatRole.User, "hi"));
        MeterResolution meter = MeterSettings.Resolve(
            new AgentSettings(),
            MeterSettings.InteractiveMode
        );

        // A rewind rebuilds the harness without resolving anything new: appending the same record
        // again would add a duplicate and make it the active leaf, moving it off the entry the
        // person picked.
        MeterSettings.Record(session, meter);
        MeterSettings.Record(session, meter);

        // The record hangs off the message once, and the recomposition moves neither the entries
        // nor the leaf the person picked.
        Assert.Equal(2, session.Entries.Count);
        Assert.Single(session.Entries.OfType<SessionPromptSectionEntry>());
        Assert.Equal("e_02", session.ActiveLeafId);
    }

    [Fact]
    public void A_recomposition_that_resolves_a_different_record_appends_it()
    {
        using var temp = new TempDirectory();
        Session session = Session.Create(temp.File("s.jsonl"), temp.Root);

        MeterSettings.Record(
            session,
            MeterSettings.Resolve(new AgentSettings(), MeterSettings.InteractiveMode)
        );
        MeterResolution changed = MeterSettings.Resolve(
            new AgentSettings { MeterFooter = false },
            MeterSettings.InteractiveMode
        );
        MeterSettings.Record(session, changed);

        SessionPromptSectionEntry[] records =
        [
            .. session.Entries.OfType<SessionPromptSectionEntry>(),
        ];
        Assert.Equal(2, records.Length);
        Assert.Equal(changed.LayerReport, records[^1].Text);
    }
}

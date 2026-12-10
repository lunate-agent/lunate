using Lunate.Agent;

namespace Lunate.Coding.Tests;

/// <summary>
/// The meter's overlay resolution (ADR-0048 decision 1's order): the shipped default, then a class
/// overlay, then a mode overlay, then the person's settings. A class or mode overlay really does
/// switch the meter off and change its text, and the settings compose last.
/// </summary>
public sealed class MeterSettingsTests
{
    private static readonly IReadOnlyList<MeterOverlay> Overlays =
    [
        new MeterOverlay("class/small", Class: "small", Text: "small text"),
        new MeterOverlay("class/small-off", Class: "small", Enabled: false),
        new MeterOverlay("mode/print", Mode: MeterSettings.PrintMode, Text: "print text"),
    ];

    [Fact]
    public void The_shipped_default_is_the_meter_on_its_default_text()
    {
        MeterResolution meter = MeterSettings.Resolve(
            new AgentSettings(),
            MeterSettings.InteractiveMode
        );

        Assert.True(meter.Enabled);
        Assert.Equal(TurnMeter.DefaultText, meter.Text);
    }

    [Fact]
    public void The_shipped_table_carries_both_modes_and_resolves_each()
    {
        Assert.Contains(MeterSettings.Shipped, row => row.Mode == MeterSettings.InteractiveMode);
        Assert.Contains(MeterSettings.Shipped, row => row.Mode == MeterSettings.PrintMode);

        Assert.True(MeterSettings.Resolve(new AgentSettings(), MeterSettings.PrintMode).Enabled);
    }

    [Fact]
    public void A_class_overlay_switches_the_meter_off_for_its_class_only()
    {
        Assert.False(
            MeterSettings
                .Resolve(
                    new AgentSettings(),
                    MeterSettings.InteractiveMode,
                    promptClass: "small",
                    Overlays
                )
                .Enabled
        );
        Assert.True(
            MeterSettings
                .Resolve(
                    new AgentSettings(),
                    MeterSettings.InteractiveMode,
                    promptClass: "frontier",
                    Overlays
                )
                .Enabled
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
    public void The_settings_value_wins_over_every_shipped_layer()
    {
        var settings = new AgentSettings { MeterEnabled = true, MeterText = "mine" };

        MeterResolution meter = MeterSettings.Resolve(
            settings,
            MeterSettings.PrintMode,
            promptClass: "small",
            Overlays
        );

        Assert.True(meter.Enabled);
        Assert.Equal("mine", meter.Text);
    }

    [Fact]
    public void The_switch_and_the_text_are_independent()
    {
        var settings = new AgentSettings { MeterEnabled = false, MeterText = "mine" };

        MeterResolution meter = MeterSettings.Resolve(settings, MeterSettings.InteractiveMode);

        Assert.False(meter.Enabled);
        Assert.Equal("mine", meter.Text);
    }

    [Fact]
    public void The_harness_option_is_null_when_the_meter_is_off()
    {
        var settings = new AgentSettings { MeterEnabled = false };

        Assert.Null(MeterSettings.Options(settings, MeterSettings.InteractiveMode));
    }

    [Fact]
    public void The_harness_option_carries_the_text_and_the_observer()
    {
        var observed = new List<string>();
        TurnMeterOptions options = Assert.IsType<TurnMeterOptions>(
            MeterSettings.Options(new AgentSettings(), MeterSettings.PrintMode, observed.Add)
        );

        Assert.Equal(TurnMeter.DefaultText, options.Text);
        options.Observe!("line");
        Assert.Equal(["line"], observed);
    }
}

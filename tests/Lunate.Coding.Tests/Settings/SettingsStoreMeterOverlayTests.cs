using Lunate.Agent;

namespace Lunate.Coding.Tests;

/// <summary>
/// The person's own meter overlay rows, <c>meter.overlays</c>: a map from a layer name to the class
/// or mode it applies to and the fields it changes. This is production configuration — the rows are
/// read from the settings file the session loads, not injected by a test — so a mode row changes the
/// meter the harness receives today and a class row does so for a run whose class is known. The rows
/// compose after the shipped table and after the plain <c>meter.enabled</c>/<c>meter.text</c> keys.
/// </summary>
public sealed class SettingsStoreMeterOverlayTests
{
    [Fact]
    public void A_settings_mode_row_changes_the_text_for_its_mode()
    {
        using var temp = new TempDirectory();
        File.WriteAllText(
            temp.File("settings.json"),
            """
            {
              "schemaVersion": 2,
              "meter": {
                "enabled": true,
                "overlays": {
                  "mode/print": { "mode": "print", "text": "print {steps}/{max}" }
                }
              }
            }
            """
        );

        AgentSettings settings = SettingsStore.Resolve(temp.File("settings.json"), _ => null);

        Assert.Equal(
            "print {steps}/{max}",
            Assert
                .IsType<TurnMeterOptions>(MeterSettings.Options(settings, MeterSettings.PrintMode))
                .Text
        );
        Assert.Equal(
            TurnMeter.DefaultText,
            Assert
                .IsType<TurnMeterOptions>(
                    MeterSettings.Options(settings, MeterSettings.InteractiveMode)
                )
                .Text
        );
    }

    [Fact]
    public void A_settings_class_row_switches_the_meter_off_for_its_class()
    {
        using var temp = new TempDirectory();
        File.WriteAllText(
            temp.File("settings.json"),
            """
            {
              "schemaVersion": 2,
              "meter": {
                "enabled": true,
                "overlays": { "class/small": { "class": "small", "enabled": false } }
              }
            }
            """
        );

        AgentSettings settings = SettingsStore.Resolve(temp.File("settings.json"), _ => null);

        Assert.False(
            MeterSettings
                .Resolve(settings, MeterSettings.InteractiveMode, promptClass: "small")
                .ModelEnabled
        );
        Assert.True(
            MeterSettings
                .Resolve(settings, MeterSettings.InteractiveMode, promptClass: "frontier")
                .ModelEnabled
        );
    }

    [Fact]
    public void A_settings_row_composes_after_the_plain_meter_keys()
    {
        using var temp = new TempDirectory();
        File.WriteAllText(
            temp.File("settings.json"),
            """
            {
              "schemaVersion": 2,
              "meter": {
                "enabled": false,
                "text": "plain {steps}",
                "overlays": {
                  "mode/interactive": {
                    "mode": "interactive",
                    "enabled": true,
                    "text": "row {steps}"
                  }
                }
              }
            }
            """
        );

        AgentSettings settings = SettingsStore.Resolve(temp.File("settings.json"), _ => null);

        // The person's narrower row is a correction of their own default, so it wins for its mode
        // and the plain keys keep applying to the mode the row does not name.
        MeterResolution interactive = MeterSettings.Resolve(
            settings,
            MeterSettings.InteractiveMode
        );
        Assert.True(interactive.ModelEnabled);
        Assert.Equal("row {steps}", interactive.Text);

        MeterResolution print = MeterSettings.Resolve(settings, MeterSettings.PrintMode);
        Assert.False(print.ModelEnabled);
        Assert.Equal("plain {steps}", print.Text);
    }

    [Fact]
    public void A_settings_row_keeps_the_layer_name_it_is_recorded_by()
    {
        using var temp = new TempDirectory();
        File.WriteAllText(
            temp.File("settings.json"),
            """
            {
              "schemaVersion": 2,
              "meter": {
                "overlays": { "class/small": { "class": "small", "text": "small {steps}" } }
              }
            }
            """
        );

        AgentSettings settings = SettingsStore.Resolve(temp.File("settings.json"), _ => null);

        MeterOverlay row = Assert.Single(settings.MeterOverlays);
        Assert.Equal("class/small", row.Name);
        Assert.Equal("small", row.Class);
        Assert.Null(row.Mode);
        Assert.Null(row.Enabled);
        Assert.Equal("small {steps}", row.Text);
    }

    [Fact]
    public void Rows_apply_in_file_order()
    {
        using var temp = new TempDirectory();
        File.WriteAllText(
            temp.File("settings.json"),
            """
            {
              "schemaVersion": 2,
              "meter": {
                "overlays": {
                  "mode/first": { "mode": "print", "text": "first {steps}" },
                  "mode/second": { "mode": "print", "text": "second {steps}" }
                }
              }
            }
            """
        );

        AgentSettings settings = SettingsStore.Resolve(temp.File("settings.json"), _ => null);

        Assert.Equal(
            "second {steps}",
            MeterSettings.Resolve(settings, MeterSettings.PrintMode).Text
        );
    }

    [Fact]
    public void A_lone_brace_in_a_row_is_literal_text()
    {
        using var temp = new TempDirectory();
        File.WriteAllText(
            temp.File("settings.json"),
            """
            {
              "schemaVersion": 2,
              "meter": { "overlays": { "row": { "mode": "print", "text": "a { b" } } }
            }
            """
        );

        AgentSettings settings = SettingsStore.Resolve(temp.File("settings.json"), _ => null);

        Assert.Equal("a { b", Assert.Single(settings.MeterOverlays).Text);
    }

    [Theory]
    [InlineData("""{ "overlays": true }""", "'meter.overlays' must be an object")]
    [InlineData("""{ "overlays": { "row": true } }""", "'meter.overlays.row' must be an object")]
    [InlineData(
        """{ "overlays": { "row": { "text": "x" } } }""",
        "'meter.overlays.row' names neither a class nor a mode"
    )]
    [InlineData(
        """{ "overlays": { "row": { "mode": "chat", "text": "x" } } }""",
        "'meter.overlays.row.mode' names 'chat'"
    )]
    [InlineData(
        """{ "overlays": { "row": { "class": "tiny", "text": "x" } } }""",
        "'meter.overlays.row.class' names 'tiny'"
    )]
    [InlineData(
        """{ "overlays": { "row": { "class": "small" } } }""",
        "'meter.overlays.row' changes nothing"
    )]
    [InlineData(
        """{ "overlays": { "row": { "class": "small", "switch": true } } }""",
        "unknown key 'meter.overlays.row.switch'"
    )]
    [InlineData(
        """{ "overlays": { "row": { "class": "small", "enabled": "yes" } } }""",
        "'meter.overlays.row.enabled' must be true or false"
    )]
    [InlineData(
        """{ "overlays": { "row": { "class": "small", "text": "steps {used}" } } }""",
        "'meter.overlays.row.text' names an unknown placeholder '{used}'"
    )]
    [InlineData(
        """{ "overlays": { "row": { "class": "small", "text": "  " } } }""",
        "'meter.overlays.row.text' must be a non-empty string"
    )]
    public void A_malformed_overlay_row_is_refused(string body, string expected)
    {
        using var temp = new TempDirectory();
        File.WriteAllText(
            temp.File("settings.json"),
            $$"""{ "schemaVersion": 2, "meter": {{body}} }"""
        );

        InvalidDataException exception = Assert.Throws<InvalidDataException>(() =>
            SettingsStore.Resolve(temp.File("settings.json"), _ => null)
        );

        Assert.Contains(expected, exception.Message, StringComparison.Ordinal);
    }
}

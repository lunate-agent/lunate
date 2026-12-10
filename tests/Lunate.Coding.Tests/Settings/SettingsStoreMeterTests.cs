using Lunate.Agent;

namespace Lunate.Coding.Tests;

/// <summary>
/// The settings file's <c>meter</c> section: the on/off switch, the text template, the validation
/// that refuses an unknown placeholder or an empty text with the file's other problems, and the
/// user-scope rule that keeps it out of a project settings file.
/// </summary>
public sealed class SettingsStoreMeterTests
{
    [Fact]
    public void A_missing_meter_section_leaves_the_shipped_meter()
    {
        using var temp = new TempDirectory();
        File.WriteAllText(temp.File("settings.json"), """{ "schemaVersion": 2 }""");

        AgentSettings settings = SettingsStore.Resolve(temp.File("settings.json"), _ => null);

        Assert.Null(settings.MeterEnabled);
        Assert.Null(settings.MeterText);
        MeterResolution meter = MeterSettings.Resolve(settings, MeterSettings.InteractiveMode);
        Assert.True(meter.Enabled);
        Assert.Equal(TurnMeter.DefaultText, meter.Text);
    }

    [Fact]
    public void The_meter_section_resolves_both_keys()
    {
        using var temp = new TempDirectory();
        File.WriteAllText(
            temp.File("settings.json"),
            """
            {
              "schemaVersion": 2,
              "meter": { "enabled": false, "text": "{steps}/{max} left {remaining}" }
            }
            """
        );

        AgentSettings settings = SettingsStore.Resolve(temp.File("settings.json"), _ => null);

        Assert.False(settings.MeterEnabled);
        Assert.Equal("{steps}/{max} left {remaining}", settings.MeterText);
    }

    [Theory]
    [InlineData("""{ "text": "steps {used}/{max}" }""", "{used}")]
    [InlineData("""{ "text": "steps {Steps}" }""", "{Steps}")]
    public void An_unknown_placeholder_is_refused_with_the_accepted_set(
        string body,
        string placeholder
    )
    {
        using var temp = new TempDirectory();
        File.WriteAllText(
            temp.File("settings.json"),
            $$"""{ "schemaVersion": 2, "meter": {{body}} }"""
        );

        InvalidDataException exception = Assert.Throws<InvalidDataException>(() =>
            SettingsStore.Resolve(temp.File("settings.json"), _ => null)
        );

        Assert.Contains(placeholder, exception.Message, StringComparison.Ordinal);
        Assert.Contains("{steps}", exception.Message, StringComparison.Ordinal);
        Assert.Contains("{elapsed}", exception.Message, StringComparison.Ordinal);
    }

    [Theory]
    [InlineData("""{ "text": "" }""")]
    [InlineData("""{ "text": "   " }""")]
    public void An_empty_text_is_refused(string body)
    {
        using var temp = new TempDirectory();
        File.WriteAllText(
            temp.File("settings.json"),
            $$"""{ "schemaVersion": 2, "meter": {{body}} }"""
        );

        InvalidDataException exception = Assert.Throws<InvalidDataException>(() =>
            SettingsStore.Resolve(temp.File("settings.json"), _ => null)
        );

        Assert.Contains("'meter.text' must be a non-empty string", exception.Message);
    }

    [Theory]
    [InlineData("""{ "enabled": "yes" }""", "'meter.enabled' must be true or false")]
    [InlineData("""{ "text": 4 }""", "'meter.text' must be a string")]
    [InlineData("""{ "switch": true }""", "unknown key 'meter.switch'")]
    [InlineData("""true""", "'meter' must be an object")]
    public void A_malformed_meter_section_is_refused(string body, string expected)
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

    [Fact]
    public void A_lone_brace_is_literal_text()
    {
        using var temp = new TempDirectory();
        File.WriteAllText(
            temp.File("settings.json"),
            """{ "schemaVersion": 2, "meter": { "text": "a { b" } }"""
        );

        AgentSettings settings = SettingsStore.Resolve(temp.File("settings.json"), _ => null);

        Assert.Equal("a { b", settings.MeterText);
    }

    [Fact]
    public void A_project_file_cannot_carry_the_meter()
    {
        using var temp = new TempDirectory();
        File.WriteAllText(temp.File("user-settings.json"), """{ "schemaVersion": 2 }""");
        File.WriteAllText(
            temp.File("project-settings.json"),
            """{ "schemaVersion": 2, "meter": { "enabled": false } }"""
        );

        InvalidDataException exception = Assert.Throws<InvalidDataException>(() =>
            SettingsStore.ResolveWithProject(
                temp.File("user-settings.json"),
                temp.File("project-settings.json"),
                [],
                _ => null
            )
        );

        Assert.Contains("project settings key 'meter' is not allowed", exception.Message);
    }
}

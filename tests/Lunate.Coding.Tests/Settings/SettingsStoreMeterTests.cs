using Lunate.Agent;

namespace Lunate.Coding.Tests;

/// <summary>
/// The settings file's <c>meter</c> section: the on/off switch, the text template, the validation
/// that refuses an unknown placeholder or an empty text with the file's other problems, and the
/// project scope, which may set the meter because the layer effects ADR-0048 decision 2 names
/// include whether it runs. A project's fields replace the user's and its rows apply last.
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
        Assert.Null(settings.MeterFooter);
        Assert.Null(settings.MeterText);
        MeterResolution meter = MeterSettings.Resolve(settings, MeterSettings.InteractiveMode);
        Assert.False(meter.ModelEnabled);
        Assert.True(meter.FooterEnabled);
        Assert.Equal(TurnMeter.DefaultText, meter.Text);
    }

    [Fact]
    public void The_meter_section_resolves_its_keys()
    {
        using var temp = new TempDirectory();
        File.WriteAllText(
            temp.File("settings.json"),
            """
            {
              "schemaVersion": 2,
              "meter": {
                "enabled": true,
                "footer": false,
                "text": "{steps}/{max} left {remaining}"
              }
            }
            """
        );

        AgentSettings settings = SettingsStore.Resolve(temp.File("settings.json"), _ => null);

        Assert.True(settings.MeterEnabled);
        Assert.False(settings.MeterFooter);
        Assert.Equal("{steps}/{max} left {remaining}", settings.MeterText);
        MeterResolution meter = MeterSettings.Resolve(settings, MeterSettings.InteractiveMode);
        Assert.True(meter.ModelEnabled);
        Assert.False(meter.FooterEnabled);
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
    [InlineData("""{ "footer": "yes" }""", "'meter.footer' must be true or false")]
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
    public void A_project_meter_key_replaces_the_users()
    {
        using var temp = new TempDirectory();
        File.WriteAllText(
            temp.File("user-settings.json"),
            """
            {
              "schemaVersion": 2,
              "meter": { "enabled": true, "footer": true, "text": "user {steps}/{max}" }
            }
            """
        );
        File.WriteAllText(
            temp.File("project-settings.json"),
            """
            {
              "schemaVersion": 2,
              "meter": { "enabled": false, "footer": false, "text": "project {steps}/{max}" }
            }
            """
        );

        AgentSettings settings = SettingsStore.ResolveWithProject(
            temp.File("user-settings.json"),
            temp.File("project-settings.json"),
            [],
            _ => null
        );

        Assert.False(settings.MeterEnabled);
        Assert.False(settings.MeterFooter);
        Assert.Equal("project {steps}/{max}", settings.MeterText);
        MeterResolution meter = MeterSettings.Resolve(settings, MeterSettings.InteractiveMode);
        Assert.False(meter.ModelEnabled);
        Assert.False(meter.FooterEnabled);
    }

    [Fact]
    public void A_project_meter_row_applies_after_the_users_rows()
    {
        using var temp = new TempDirectory();
        File.WriteAllText(
            temp.File("user-settings.json"),
            """
            {
              "schemaVersion": 2,
              "meter": {
                "text": "plain {steps}/{max}",
                "overlays": { "mode/interactive": { "mode": "interactive", "text": "user row" } }
              }
            }
            """
        );
        File.WriteAllText(
            temp.File("project-settings.json"),
            """
            {
              "schemaVersion": 2,
              "meter": {
                "overlays": { "mode/interactive": { "mode": "interactive", "text": "project row" } }
              }
            }
            """
        );

        AgentSettings settings = SettingsStore.ResolveWithProject(
            temp.File("user-settings.json"),
            temp.File("project-settings.json"),
            [],
            _ => null
        );

        Assert.Equal(
            "project row",
            MeterSettings.Resolve(settings, MeterSettings.InteractiveMode).Text
        );
        Assert.Equal(
            "plain {steps}/{max}",
            MeterSettings.Resolve(settings, MeterSettings.PrintMode).Text
        );
    }

    [Fact]
    public void A_user_row_composes_after_the_projects_plain_keys()
    {
        using var temp = new TempDirectory();
        File.WriteAllText(
            temp.File("user-settings.json"),
            """
            {
              "schemaVersion": 2,
              "meter": {
                "overlays": { "mode/interactive": { "mode": "interactive", "text": "user row" } }
              }
            }
            """
        );
        File.WriteAllText(
            temp.File("project-settings.json"),
            """
            {
              "schemaVersion": 2,
              "meter": { "text": "project plain {steps}/{max}" }
            }
            """
        );

        AgentSettings settings = SettingsStore.ResolveWithProject(
            temp.File("user-settings.json"),
            temp.File("project-settings.json"),
            [],
            _ => null
        );

        // The plain keys are the default for every run and the rows narrow them, so the user's row
        // still wins for the mode it names; the project's plain text is what the other mode gets.
        Assert.Equal(
            "user row",
            MeterSettings.Resolve(settings, MeterSettings.InteractiveMode).Text
        );
        Assert.Equal(
            "project plain {steps}/{max}",
            MeterSettings.Resolve(settings, MeterSettings.PrintMode).Text
        );
    }

    [Fact]
    public void An_unknown_prompt_class_is_refused_by_its_key()
    {
        using var temp = new TempDirectory();
        File.WriteAllText(
            temp.File("settings.json"),
            """
            {
              "schemaVersion": 2,
              "profiles": {
                "main": { "provider": "openai", "model": "gpt-4o", "promptClass": "huge" }
              }
            }
            """
        );

        InvalidDataException exception = Assert.Throws<InvalidDataException>(() =>
            SettingsStore.Resolve(temp.File("settings.json"), _ => null)
        );

        Assert.Contains("'profiles.main.promptClass' names 'huge'", exception.Message);
        Assert.Contains("frontier", exception.Message, StringComparison.Ordinal);
        Assert.Contains("standard", exception.Message, StringComparison.Ordinal);
        Assert.Contains("small", exception.Message, StringComparison.Ordinal);
    }

    [Fact]
    public void A_project_profile_overrides_the_prompt_class()
    {
        using var temp = new TempDirectory();
        File.WriteAllText(
            temp.File("user-settings.json"),
            """
            {
              "schemaVersion": 2,
              "profiles": {
                "main": { "provider": "gateway", "model": "gpt-5", "promptClass": "frontier" }
              },
              "usages": { "chat": "main" }
            }
            """
        );
        File.WriteAllText(
            temp.File("project-settings.json"),
            """
            {
              "schemaVersion": 2,
              "profiles": {
                "main": { "provider": "gateway", "model": "gpt-5", "promptClass": "small" }
              }
            }
            """
        );

        AgentSettings settings = SettingsStore.ResolveWithProject(
            temp.File("user-settings.json"),
            temp.File("project-settings.json"),
            [ChatUsageProfileTestSupport.GatewayProvider()],
            _ => null
        );

        Assert.Equal("small", MeterSettings.ResolvePromptClass(settings, "main"));
    }

    [Fact]
    public void A_project_meter_text_is_validated_like_the_users()
    {
        using var temp = new TempDirectory();
        File.WriteAllText(temp.File("user-settings.json"), """{ "schemaVersion": 2 }""");
        File.WriteAllText(
            temp.File("project-settings.json"),
            """{ "schemaVersion": 2, "meter": { "text": "steps {used}/{max}" } }"""
        );

        InvalidDataException exception = Assert.Throws<InvalidDataException>(() =>
            SettingsStore.ResolveWithProject(
                temp.File("user-settings.json"),
                temp.File("project-settings.json"),
                [],
                _ => null
            )
        );

        Assert.Contains("'meter.text' names an unknown placeholder '{used}'", exception.Message);
    }
}

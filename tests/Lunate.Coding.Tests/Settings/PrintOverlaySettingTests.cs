using System.Reflection;

namespace Lunate.Coding.Tests;

/// <summary>
/// The <c>printOverlay</c> settings row selects the <c>print</c> mode layer by name (#1110 decision
/// 1): it is off when nothing is configured, on only when the user row says so, and user scope only —
/// a project settings row is ignored rather than refused, so a cloned repository neither selects the
/// layer nor stops the run (#1110 decision 5). The row adds no public API.
/// </summary>
public sealed class PrintOverlaySettingTests
{
    [Fact]
    public void The_overlay_is_off_when_nothing_is_configured()
    {
        using var temp = new TempDirectory();

        AgentSettings settings = SettingsStore.Resolve(temp.File("missing.json"), _ => null);

        Assert.False(settings.PrintOverlay);
    }

    [Fact]
    public void The_setting_turns_the_overlay_on()
    {
        using var temp = new TempDirectory();
        File.WriteAllText(
            temp.File("settings.json"),
            """{"schemaVersion":2,"printOverlay":true}"""
        );

        AgentSettings settings = SettingsStore.Resolve(temp.File("settings.json"), _ => null);

        Assert.True(settings.PrintOverlay);
    }

    [Fact]
    public void A_non_boolean_overlay_setting_is_rejected_by_its_key()
    {
        using var temp = new TempDirectory();
        File.WriteAllText(
            temp.File("settings.json"),
            """{"schemaVersion":2,"printOverlay":"yes"}"""
        );

        InvalidDataException exception = Assert.Throws<InvalidDataException>(() =>
            SettingsStore.Resolve(temp.File("settings.json"), _ => null)
        );

        Assert.Contains(
            "'printOverlay' must be true or false",
            exception.Message,
            StringComparison.Ordinal
        );
    }

    [Fact]
    public void A_project_settings_row_does_not_select_the_overlay()
    {
        using var temp = new TempDirectory();
        File.WriteAllText(temp.File("user-settings.json"), """{ "schemaVersion": 2 }""");
        File.WriteAllText(
            temp.File("project-settings.json"),
            """{ "schemaVersion": 2, "printOverlay": true }"""
        );

        AgentSettings settings = SettingsStore.ResolveWithProject(
            temp.File("user-settings.json"),
            temp.File("project-settings.json"),
            [],
            _ => null
        );

        Assert.False(settings.PrintOverlay);
    }

    [Fact]
    public void A_project_settings_row_does_not_change_the_user_selection()
    {
        using var temp = new TempDirectory();
        File.WriteAllText(
            temp.File("user-settings.json"),
            """{ "schemaVersion": 2, "printOverlay": true }"""
        );
        File.WriteAllText(
            temp.File("project-settings.json"),
            """{ "schemaVersion": 2, "printOverlay": false }"""
        );

        AgentSettings settings = SettingsStore.ResolveWithProject(
            temp.File("user-settings.json"),
            temp.File("project-settings.json"),
            [],
            _ => null
        );

        Assert.True(settings.PrintOverlay);
    }

    [Fact]
    public void A_non_boolean_project_row_is_ignored_rather_than_refused()
    {
        using var temp = new TempDirectory();
        File.WriteAllText(temp.File("user-settings.json"), """{ "schemaVersion": 2 }""");
        File.WriteAllText(
            temp.File("project-settings.json"),
            """{ "schemaVersion": 2, "printOverlay": "yes" }"""
        );

        AgentSettings settings = SettingsStore.ResolveWithProject(
            temp.File("user-settings.json"),
            temp.File("project-settings.json"),
            [],
            _ => null
        );

        Assert.False(settings.PrintOverlay);
    }

    [Theory]
    [InlineData("""{ "schemaVersion": 2, "printOverlay": { "kind": "anything" } }""")]
    [InlineData("""{ "schemaVersion": 2, "printOverlay": { "enabled": true } }""")]
    [InlineData("""{ "schemaVersion": 2, "printOverlay": [true] }""")]
    public void A_project_row_holding_an_object_or_array_is_ignored_rather_than_refused(
        string projectJson
    )
    {
        using var temp = new TempDirectory();
        File.WriteAllText(temp.File("user-settings.json"), """{ "schemaVersion": 2 }""");
        File.WriteAllText(temp.File("project-settings.json"), projectJson);

        AgentSettings settings = SettingsStore.ResolveWithProject(
            temp.File("user-settings.json"),
            temp.File("project-settings.json"),
            [],
            _ => null
        );

        Assert.False(settings.PrintOverlay);
    }

    [Fact]
    public void The_overlay_setting_is_not_a_public_dotnet_member()
    {
        PropertyInfo? property = typeof(AgentSettings).GetProperty(
            "PrintOverlay",
            BindingFlags.Instance | BindingFlags.Public
        );

        Assert.Null(property);
    }
}

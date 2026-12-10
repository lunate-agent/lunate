using System.Reflection;

namespace Lunate.Coding.Tests;

/// <summary>
/// The <c>printOverlay</c> settings row selects the <c>print</c> mode layer by name (#1110 decision
/// 1): it is off when nothing is configured, on only when a row says so, and accepted in both scopes
/// — a user or a project settings file turns the layer on, and a project never turns a user's
/// selection off. The row adds no public API.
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
    public void A_project_settings_file_turns_the_overlay_on()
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

        Assert.True(settings.PrintOverlay);
    }

    [Fact]
    public void A_project_row_never_turns_the_user_selection_off()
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
    public void A_non_boolean_project_row_is_refused_by_its_key()
    {
        using var temp = new TempDirectory();
        File.WriteAllText(temp.File("user-settings.json"), """{ "schemaVersion": 2 }""");
        File.WriteAllText(
            temp.File("project-settings.json"),
            """{ "schemaVersion": 2, "printOverlay": "yes" }"""
        );

        InvalidDataException exception = Assert.Throws<InvalidDataException>(() =>
            SettingsStore.ResolveWithProject(
                temp.File("user-settings.json"),
                temp.File("project-settings.json"),
                [],
                _ => null
            )
        );

        Assert.Contains(
            "'printOverlay' must be true or false",
            exception.Message,
            StringComparison.Ordinal
        );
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

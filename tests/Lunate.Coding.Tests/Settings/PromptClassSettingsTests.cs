using Lunate.Agent;
using Lunate.Ai;

namespace Lunate.Coding.Tests;

/// <summary>
/// The prompt class a profile selects (ADR-0048): one of <c>frontier</c>, <c>standard</c> and
/// <c>small</c>, absent meaning <c>standard</c>, a project file free to override it, and the class
/// the run composes read from the profile the run actually selected.
/// </summary>
public sealed class PromptClassSettingsTests
{
    [Fact]
    public void A_profile_selects_a_class()
    {
        using var temp = new TempDirectory();
        File.WriteAllText(
            temp.File("settings.json"),
            """
            {
              "schemaVersion": 2,
              "profiles": { "main": { "provider": "openai", "model": "gpt-5", "promptClass": "small" } }
            }
            """
        );

        AgentSettings settings = SettingsStore.Resolve(temp.File("settings.json"), _ => null);

        Assert.Equal("small", settings.Profiles["main"].PromptClass);
        Assert.Equal("small", PromptClasses.ForProfile(settings, "main"));
    }

    [Fact]
    public void An_absent_class_resolves_to_standard()
    {
        using var temp = new TempDirectory();
        File.WriteAllText(
            temp.File("settings.json"),
            """
            {
              "schemaVersion": 2,
              "profiles": { "main": { "provider": "openai", "model": "gpt-5" } }
            }
            """
        );

        AgentSettings settings = SettingsStore.Resolve(temp.File("settings.json"), _ => null);

        Assert.Null(settings.Profiles["main"].PromptClass);
        Assert.Equal(PromptClasses.Standard, PromptClasses.ForProfile(settings, "main"));
        Assert.Equal(
            PromptClasses.Standard,
            PromptClasses.ForProfile(settings, "a-profile-that-does-not-exist")
        );
    }

    [Fact]
    public void An_unknown_class_is_refused_naming_the_key_and_the_profile()
    {
        using var temp = new TempDirectory();
        File.WriteAllText(
            temp.File("settings.json"),
            """
            {
              "schemaVersion": 2,
              "profiles": { "main": { "provider": "openai", "model": "gpt-5", "promptClass": "tiny" } }
            }
            """
        );

        InvalidDataException exception = Assert.Throws<InvalidDataException>(() =>
            SettingsStore.Resolve(temp.File("settings.json"), _ => null)
        );

        Assert.Contains("profiles.main.promptClass", exception.Message, StringComparison.Ordinal);
        Assert.Contains("tiny", exception.Message, StringComparison.Ordinal);
    }

    [Fact]
    public void A_project_profile_overrides_the_class()
    {
        using var temp = new TempDirectory();
        File.WriteAllText(
            temp.File("user-settings.json"),
            """
            {
              "schemaVersion": 2,
              "profiles": {
                "main": { "provider": "router", "model": "router/model-x", "promptClass": "frontier" }
              }
            }
            """
        );
        File.WriteAllText(
            temp.File("project-settings.json"),
            """
            {
              "schemaVersion": 2,
              "profiles": {
                "main": { "provider": "router", "model": "router/model-x", "promptClass": "small" }
              }
            }
            """
        );

        AgentSettings settings = SettingsStore.ResolveWithProject(
            temp.File("user-settings.json"),
            temp.File("project-settings.json"),
            [Provider("router")],
            _ => null
        );

        Assert.Equal("small", settings.Profiles["main"].PromptClass);
    }

    [Fact]
    public void The_selected_profiles_class_is_the_composed_one()
    {
        using var temp = new TempDirectory();
        File.WriteAllText(
            temp.File("settings.json"),
            """
            {
              "schemaVersion": 2,
              "profiles": {
                "everyday": { "provider": "gateway", "model": "vendor/model-x", "promptClass": "frontier" },
                "cheap": { "provider": "gateway", "model": "vendor/model-x", "promptClass": "small" }
              },
              "usages": { "chat": "everyday" }
            }
            """
        );
        File.WriteAllText(
            temp.File("models.json"),
            """
            { "schemaVersion": 2, "models": [
              { "id": "vendor/model-x", "provider": "openrouter", "contextWindow": 64000, "supportsTools": true }
            ] }
            """
        );
        AgentSettings settings = SettingsStore.Resolve(temp.File("settings.json"), _ => null);
        ModelCatalog catalog = ModelCatalog.Load(temp.File("models.json"));

        // --model selects a profile by name, exactly as the launch path does; the class then comes
        // from that profile, not from the usage the file happened to configure.
        ResolvedModelProfile selected = ModelSelectionResolver.ResolveChatModel(
            "cheap",
            settings,
            [Provider("gateway")],
            catalog
        );

        Assert.Equal("cheap", selected.Profile.Name);
        Assert.Equal(
            PromptClasses.Small,
            PromptClasses.ForProfile(settings, selected.Profile.Name)
        );
    }

    [Fact]
    public void Only_the_three_shipped_classes_are_known()
    {
        Assert.Equal(["frontier", "standard", "small"], PromptClasses.All);
        Assert.All(PromptClasses.All, name => Assert.True(PromptClasses.IsKnown(name)));
        Assert.False(PromptClasses.IsKnown("tiny"));
    }

    private static ProviderEntry Provider(string name)
    {
        bool valid = ProviderEntry.TryCreate(
            name,
            "openrouter",
            new Uri("https://openrouter.example.test/v1"),
            "auth:openrouter",
            headers: null,
            region: null,
            out ProviderEntry? provider,
            out string? error
        );

        Assert.True(valid, error);
        return Assert.IsType<ProviderEntry>(provider);
    }
}

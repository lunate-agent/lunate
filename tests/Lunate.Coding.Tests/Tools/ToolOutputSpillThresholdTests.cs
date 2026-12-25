using Lunate.Agent;

namespace Lunate.Coding.Tests;

public sealed class ToolOutputSpillThresholdTests
{
    private const string SpillThresholdVariable = "LUNATE_TOOL_SPILL_THRESHOLD";

    [Fact]
    public void Output_sizes_are_derived_unless_set()
    {
        using var temp = new TempDirectory();

        AgentSettings settings = SettingsStore.Resolve(temp.File("missing.json"), _ => null);

        Assert.Null(settings.SpillThresholdTokens);
        Assert.Null(settings.ReadWindowLines);
        Assert.Null(new AgentHarnessOptions().SpillThresholdTokens);
        Assert.Null(new AgentHarnessOptions().ReadWindowLines);
    }

    [Fact]
    public void A_file_can_set_the_read_window()
    {
        using var temp = new TempDirectory();
        File.WriteAllText(
            temp.File("settings.json"),
            """{"schemaVersion": 2, "output": {"readWindowLines": 1234}}"""
        );

        AgentSettings settings = SettingsStore.Resolve(temp.File("settings.json"), _ => null);

        Assert.Equal(1_234, settings.ReadWindowLines);
    }

    [Fact]
    public void The_environment_overrides_the_file_read_window()
    {
        using var temp = new TempDirectory();
        File.WriteAllText(
            temp.File("settings.json"),
            """{"schemaVersion": 2, "output": {"readWindowLines": 1234}}"""
        );

        AgentSettings settings = SettingsStore.Resolve(temp.File("settings.json"), name =>
            name == "LUNATE_TOOL_READ_WINDOW" ? "900" : null
        );

        Assert.Equal(900, settings.ReadWindowLines);
    }

    [Fact]
    public void A_file_can_set_the_spill_threshold()
    {
        using var temp = new TempDirectory();
        File.WriteAllText(
            temp.File("settings.json"),
            """{"schemaVersion": 2, "output": {"spillThresholdTokens": 1250}}"""
        );

        AgentSettings settings = SettingsStore.Resolve(temp.File("settings.json"), _ => null);

        Assert.Equal(1_250, settings.SpillThresholdTokens);
    }

    [Fact]
    public void The_environment_overrides_the_file_spill_threshold()
    {
        using var temp = new TempDirectory();
        File.WriteAllText(
            temp.File("settings.json"),
            """{"schemaVersion": 2, "output": {"spillThresholdTokens": 1250}}"""
        );

        AgentSettings settings = SettingsStore.Resolve(temp.File("settings.json"), name =>
            name == SpillThresholdVariable ? "800" : null
        );

        Assert.Equal(800, settings.SpillThresholdTokens);
    }

    [Theory]
    [InlineData("0")]
    [InlineData("-1")]
    [InlineData("many")]
    public void An_invalid_environment_threshold_names_its_variable(string value)
    {
        using var temp = new TempDirectory();

        InvalidDataException exception = Assert.Throws<InvalidDataException>(() =>
            SettingsStore.Resolve(temp.File("missing.json"), name =>
                name == SpillThresholdVariable ? value : null
            )
        );

        Assert.Contains(SpillThresholdVariable, exception.Message, StringComparison.Ordinal);
    }

    [Fact]
    public void An_invalid_file_threshold_names_its_setting()
    {
        using var temp = new TempDirectory();
        File.WriteAllText(
            temp.File("settings.json"),
            """{"schemaVersion": 2, "output": {"spillThresholdTokens": 0}}"""
        );

        InvalidDataException exception = Assert.Throws<InvalidDataException>(() =>
            SettingsStore.Resolve(temp.File("settings.json"), _ => null)
        );

        Assert.Contains("output.spillThresholdTokens", exception.Message, StringComparison.Ordinal);
    }

    [Fact]
    public void An_unknown_output_key_names_its_setting()
    {
        using var temp = new TempDirectory();
        File.WriteAllText(
            temp.File("settings.json"),
            """{"schemaVersion": 2, "output": {"unknown": 1}}"""
        );

        InvalidDataException exception = Assert.Throws<InvalidDataException>(() =>
            SettingsStore.Resolve(temp.File("settings.json"), _ => null)
        );

        Assert.Contains("output.unknown", exception.Message, StringComparison.Ordinal);
    }

    [Fact]
    public void An_invalid_read_window_names_its_setting_and_variable()
    {
        using var temp = new TempDirectory();
        File.WriteAllText(
            temp.File("settings.json"),
            """{"schemaVersion": 2, "output": {"readWindowLines": 0}}"""
        );

        InvalidDataException fileError = Assert.Throws<InvalidDataException>(() =>
            SettingsStore.Resolve(temp.File("settings.json"), _ => null)
        );
        Assert.Contains("output.readWindowLines", fileError.Message, StringComparison.Ordinal);

        InvalidDataException environmentError = Assert.Throws<InvalidDataException>(() =>
            SettingsStore.Resolve(temp.File("missing.json"), name =>
                name == "LUNATE_TOOL_READ_WINDOW" ? "many" : null
            )
        );
        Assert.Contains(
            "LUNATE_TOOL_READ_WINDOW",
            environmentError.Message,
            StringComparison.Ordinal
        );
    }
}

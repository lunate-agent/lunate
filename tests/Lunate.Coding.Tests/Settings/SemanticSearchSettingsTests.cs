namespace Lunate.Coding.Tests;

/// <summary>
/// The <c>tools.semanticSearch</c> settings section: the code chunk cap defaults to the documented
/// 2,000, a positive value replaces it, and a non-positive value is refused by key rather than
/// silently replaced by the default.
/// </summary>
public sealed class SemanticSearchSettingsTests
{
    [Fact]
    public void A_missing_section_keeps_the_documented_cap()
    {
        using var temp = new TempDirectory();

        AgentSettings settings = SettingsStore.Resolve(temp.File("missing.json"), _ => null);

        Assert.Equal(
            SemanticSearchSettings.DefaultMaxChunks,
            settings.Tools.SemanticSearch.MaxChunks
        );
        Assert.Equal(2_000, settings.Tools.SemanticSearch.MaxChunks);
    }

    [Fact]
    public void A_positive_cap_resolves()
    {
        using var temp = new TempDirectory();
        Write(
            temp,
            """
            {
              "schemaVersion": 2,
              "tools": { "semanticSearch": { "maxChunks": 250 } }
            }
            """
        );

        AgentSettings settings = SettingsStore.Resolve(temp.File("settings.json"), _ => null);

        Assert.Equal(250, settings.Tools.SemanticSearch.MaxChunks);
    }

    [Theory]
    [InlineData("0")]
    [InlineData("-1")]
    [InlineData("\"100\"")]
    [InlineData("null")]
    public void A_non_positive_or_non_integer_cap_is_refused_by_key(string value)
    {
        using var temp = new TempDirectory();
        Write(
            temp,
            $$"""
            {
              "schemaVersion": 2,
              "tools": { "semanticSearch": { "maxChunks": {{value}} } }
            }
            """
        );

        InvalidDataException exception = Assert.Throws<InvalidDataException>(() =>
            SettingsStore.Resolve(temp.File("settings.json"), _ => null)
        );

        Assert.Contains(
            "'tools.semanticSearch.maxChunks' must be a positive integer",
            exception.Message,
            StringComparison.Ordinal
        );
    }

    [Fact]
    public void An_unknown_key_is_refused_by_its_path()
    {
        using var temp = new TempDirectory();
        Write(
            temp,
            """
            {
              "schemaVersion": 2,
              "tools": { "semanticSearch": { "chunks": 5 } }
            }
            """
        );

        InvalidDataException exception = Assert.Throws<InvalidDataException>(() =>
            SettingsStore.Resolve(temp.File("settings.json"), _ => null)
        );

        Assert.Contains(
            "'tools.semanticSearch.chunks'",
            exception.Message,
            StringComparison.Ordinal
        );
    }

    private static void Write(TempDirectory temp, string json) =>
        File.WriteAllText(temp.File("settings.json"), json);
}

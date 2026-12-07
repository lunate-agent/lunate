using System.Text.Json;

namespace Lunate.Coding;

/// <summary>
/// The resolved <c>tools.semanticSearch</c> settings section: the cap on indexed chunks for files
/// other than Markdown. It is a tool setting, not a model usage, and it is user scope like the rest
/// of <c>tools.*</c>: the cap bounds how much of the workspace is uploaded, so a project file may
/// not raise it for the user.
/// </summary>
public sealed record SemanticSearchSettings
{
    /// <summary>The documented default of <see cref="MaxChunks"/>: 2,000 code chunks.</summary>
    public const int DefaultMaxChunks = 2_000;

    /// <summary>
    /// The cap on indexed chunks for files other than Markdown; Markdown has its own separate
    /// budget. A capped index is reported as incomplete in the search result.
    /// </summary>
    public int MaxChunks { get; init; } = DefaultMaxChunks;
}

public static partial class SettingsStore
{
    /// <summary>
    /// Reads the <c>tools.semanticSearch</c> section: the code chunk cap. A missing key keeps the
    /// documented default; a non-positive value is refused by key rather than silently ignored.
    /// </summary>
    private static SemanticSearchSettings ReadSemanticSearch(
        JsonElement value,
        List<string> problems
    )
    {
        var settings = new SemanticSearchSettings();
        if (value.ValueKind != JsonValueKind.Object)
        {
            problems.Add("'tools.semanticSearch' must be an object");
            return settings;
        }

        foreach (JsonProperty property in value.EnumerateObject())
        {
            switch (property.Name)
            {
                case "maxChunks":
                    settings = settings with
                    {
                        MaxChunks = ReadMaxChunks(property.Value, problems),
                    };
                    break;
                default:
                    problems.Add($"unknown key 'tools.semanticSearch.{property.Name}'");
                    break;
            }
        }

        return settings;
    }

    private static int ReadMaxChunks(JsonElement value, List<string> problems)
    {
        if (
            value.ValueKind == JsonValueKind.Number
            && value.TryGetInt32(out int chunks)
            && chunks >= 1
        )
        {
            return chunks;
        }

        problems.Add("'tools.semanticSearch.maxChunks' must be a positive integer");
        return SemanticSearchSettings.DefaultMaxChunks;
    }
}

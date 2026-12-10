using System.Text.Json;

namespace Lunate.Coding;

public static partial class SettingsStore
{
    /// <summary>
    /// Reads <c>printOverlay</c>: a JSON boolean; a missing key keeps the documented default
    /// (off), so a print composition stays the base bytes until a settings row turns the layer on
    /// (#1110 decision 1). The row is <c>user, project</c> scope: either file may select the layer.
    /// </summary>
    private static bool ReadPrintOverlay(JsonElement value, List<string> problems)
    {
        if (value.ValueKind is JsonValueKind.True or JsonValueKind.False)
        {
            return value.GetBoolean();
        }

        problems.Add("'printOverlay' must be true or false");
        return false;
    }

    /// <summary>
    /// The <c>printOverlay</c> selection a print run resolves: the user row, plus the one key the
    /// workspace's project settings file may contribute (#1110's "user or project"). The read is
    /// narrow because a <c>-p</c> run resolves user settings for everything else, and the selection
    /// is additive: a project row turns the layer on and never turns a user's selection off.
    /// </summary>
    internal static bool ResolvePrintOverlay(bool userSelection, string workspaceRoot)
    {
        if (userSelection)
        {
            return true;
        }

        string path = ProjectFilePath(workspaceRoot);
        if (!File.Exists(path))
        {
            return false;
        }

        JsonDocument document;
        try
        {
            document = JsonDocument.Parse(StoreFile.ReadAllText(path));
        }
        catch (JsonException exception)
        {
            throw new InvalidDataException(
                $"Invalid project settings in '{path}': the file is not valid JSON ({exception.Message}). No settings were applied.",
                exception
            );
        }

        using (document)
        {
            if (document.RootElement.ValueKind != JsonValueKind.Object)
            {
                throw new InvalidDataException(
                    $"Invalid project settings in '{path}': the root must be an object. No settings were applied."
                );
            }

            if (!document.RootElement.TryGetProperty("printOverlay", out JsonElement value))
            {
                return false;
            }

            var problems = new List<string>();
            bool projectSelection = ReadPrintOverlay(value, problems);
            if (problems.Count > 0)
            {
                throw new InvalidDataException(
                    $"Invalid project settings in '{path}': {string.Join("; ", problems)}. No settings were applied."
                );
            }

            return projectSelection;
        }
    }
}

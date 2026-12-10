using System.Text.Json;

namespace Lunate.Coding;

public static partial class SettingsStore
{
    /// <summary>
    /// Reads <c>printOverlay</c>: a JSON boolean; a missing key keeps the documented default
    /// (off), so a print composition stays the base bytes until a settings row turns the layer on
    /// (#1110 decision 1). The row is user scope only, so this reader serves the user settings
    /// file; a project file's row is ignored rather than read (<see cref="ResolvePrintOverlay"/>).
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
    /// The <c>printOverlay</c> selection a print run resolves: the user row, unchanged, plus one
    /// warning when the workspace's project settings file carries the key (#1110 decision 5). The
    /// switch is user-settings only — a cloned repository must not change the prompt the run
    /// composes — so a present project row never selects the layer, never withdraws the user's own
    /// selection and never refuses the run: the run reports it and composes what the user chose.
    /// </summary>
    internal static (bool Selection, string? Warning) ResolvePrintOverlay(
        bool userSelection,
        string workspaceRoot
    )
    {
        string path = ProjectFilePath(workspaceRoot);
        if (!File.Exists(path))
        {
            return (userSelection, null);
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

            // The value is not read: a project row is ignored whatever it holds, so a non-boolean
            // one is a warning like any other and never a load refusal.
            if (!document.RootElement.TryGetProperty("printOverlay", out _))
            {
                return (userSelection, null);
            }

            return (
                userSelection,
                $"ignoring 'printOverlay' in '{path}': the print overlay is user-settings only, so a project settings file cannot select it; set it in your user settings file instead"
            );
        }
    }
}

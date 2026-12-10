using System.Text.Json;

namespace Lunate.Coding;

public static partial class SettingsStore
{
    /// <summary>
    /// Reads <c>printOverlay</c>: a JSON boolean; a missing key keeps the documented default
    /// (off), so a print composition stays the base bytes until a settings row turns the layer on
    /// (#1110 decision 1). The row is user scope: a <c>-p</c> run resolves user settings only.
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
}

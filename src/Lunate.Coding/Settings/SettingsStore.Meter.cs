using System.Text.Json;
using Lunate.Agent;

namespace Lunate.Coding;

public static partial class SettingsStore
{
    /// <summary>
    /// Reads the <c>meter</c> section: <c>enabled</c> (a boolean) and <c>text</c> (the template the
    /// meter renders). An absent field stays null so the shipped default — or an overlay's value —
    /// applies; a field the file names is validated and, on refusal, collects with the file's other
    /// problems so no partial settings are applied. The text accepts only the meter's own
    /// placeholders, so a typo is refused at load rather than rendered to the model.
    /// </summary>
    private static (bool? Enabled, string? Text) ReadMeter(JsonElement value, List<string> problems)
    {
        if (value.ValueKind != JsonValueKind.Object)
        {
            problems.Add("'meter' must be an object");
            return (null, null);
        }

        bool? enabled = null;
        string? text = null;
        foreach (JsonProperty property in value.EnumerateObject())
        {
            switch (property.Name)
            {
                case "enabled":
                    if (property.Value.ValueKind is JsonValueKind.True or JsonValueKind.False)
                    {
                        enabled = property.Value.GetBoolean();
                    }
                    else
                    {
                        problems.Add("'meter.enabled' must be true or false");
                    }

                    break;
                case "text":
                    text = ReadMeterText(property.Value, problems);
                    break;
                default:
                    problems.Add($"unknown key 'meter.{property.Name}'");
                    break;
            }
        }

        return (enabled, text);
    }

    private static string? ReadMeterText(JsonElement value, List<string> problems)
    {
        if (value.ValueKind != JsonValueKind.String)
        {
            problems.Add("'meter.text' must be a string");
            return null;
        }

        string text = value.GetString() ?? string.Empty;
        if (string.IsNullOrWhiteSpace(text))
        {
            problems.Add("'meter.text' must be a non-empty string");
            return null;
        }

        string? unknown = UnknownPlaceholder(text);
        if (unknown is not null)
        {
            problems.Add(
                $"'meter.text' names an unknown placeholder '{unknown}'; the accepted placeholders are "
                    + string.Join(", ", TurnMeter.Placeholders)
            );
            return null;
        }

        return text;
    }

    /// <summary>
    /// The first <c>{…}</c> token in <paramref name="text"/> that the meter does not replace; a lone
    /// opening brace with no closing one is literal text, not a placeholder. Null when every token
    /// is accepted.
    /// </summary>
    private static string? UnknownPlaceholder(string text)
    {
        for (var index = 0; index < text.Length; index++)
        {
            if (text[index] != '{')
            {
                continue;
            }

            int end = text.IndexOf('}', index + 1);
            if (end < 0)
            {
                return null;
            }

            string token = text[index..(end + 1)];
            if (!TurnMeter.Placeholders.Contains(token, StringComparer.Ordinal))
            {
                return token;
            }

            index = end;
        }

        return null;
    }
}

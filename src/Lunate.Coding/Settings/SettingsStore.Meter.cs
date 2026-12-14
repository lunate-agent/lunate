using System.Text.Json;
using Lunate.Agent;

namespace Lunate.Coding;

public static partial class SettingsStore
{
    /// <summary>
    /// Reads the <c>meter</c> section: <c>enabled</c> (the model-context layer's boolean),
    /// <c>footer</c> (the TUI layer's boolean), <c>text</c> (the template the meter renders) and
    /// <c>overlays</c> (the person's own layer rows). An absent field stays null so the shipped
    /// default — or an overlay's value — applies; a field the file names is validated and, on
    /// refusal, collects with the file's other problems so no partial settings are applied. The
    /// texts accept only the meter's own placeholders, so a typo is refused at load rather than
    /// rendered to the model.
    /// </summary>
    private static MeterSection ReadMeter(JsonElement value, List<string> problems)
    {
        if (value.ValueKind != JsonValueKind.Object)
        {
            problems.Add("'meter' must be an object");
            return new MeterSection(null, null, null, []);
        }

        bool? enabled = null;
        bool? footer = null;
        string? text = null;
        IReadOnlyList<MeterOverlay> overlays = [];
        foreach (JsonProperty property in value.EnumerateObject())
        {
            switch (property.Name)
            {
                case "enabled":
                    enabled = ReadFlag(property.Value, "meter.enabled", problems);
                    break;
                case "footer":
                    footer = ReadFlag(property.Value, "meter.footer", problems);
                    break;
                case "text":
                    text = ReadMeterText(property.Value, "meter.text", problems);
                    break;
                case "overlays":
                    overlays = ReadMeterOverlays(property.Value, problems);
                    break;
                default:
                    problems.Add($"unknown key 'meter.{property.Name}'");
                    break;
            }
        }

        return new MeterSection(enabled, footer, text, overlays);
    }

    /// <summary>
    /// Reads the <c>meter.overlays</c> map: a layer name to the class or mode it applies to and the
    /// fields it changes, in file order. A row is the person's own overlay layer — the shipped table
    /// lives in the binary — so it names a class, a mode or both, and a row that names neither is
    /// refused: the plain <c>meter.enabled</c> and <c>meter.text</c> keys are the value for every run.
    /// </summary>
    private static IReadOnlyList<MeterOverlay> ReadMeterOverlays(
        JsonElement value,
        List<string> problems
    )
    {
        if (value.ValueKind != JsonValueKind.Object)
        {
            problems.Add("'meter.overlays' must be an object");
            return [];
        }

        List<MeterOverlay> overlays = [];
        foreach (JsonProperty layer in value.EnumerateObject())
        {
            string key = $"meter.overlays.{layer.Name}";
            if (layer.Value.ValueKind != JsonValueKind.Object)
            {
                problems.Add($"'{key}' must be an object");
                continue;
            }

            string? overlayClass = null;
            MeterMode? overlayMode = null;
            bool? enabled = null;
            string? text = null;
            foreach (JsonProperty field in layer.Value.EnumerateObject())
            {
                switch (field.Name)
                {
                    case "class":
                        overlayClass = ReadAxis(
                            field.Value,
                            $"{key}.class",
                            MeterSettings.Classes,
                            problems
                        );
                        break;
                    case "mode":
                        overlayMode = ReadAxis(
                            field.Value,
                            $"{key}.mode",
                            MeterSettings.Modes,
                            problems
                        )
                            is { } mode
                            ? MeterSettings.ParseMode(mode)
                            : null;
                        break;
                    case "enabled":
                        enabled = ReadFlag(field.Value, $"{key}.enabled", problems);
                        break;
                    case "text":
                        text = ReadMeterText(field.Value, $"{key}.text", problems);
                        break;
                    default:
                        problems.Add($"unknown key '{key}.{field.Name}'");
                        break;
                }
            }

            if (overlayClass is null && overlayMode is null)
            {
                problems.Add($"'{key}' names neither a class nor a mode");
                continue;
            }

            if (enabled is null && text is null)
            {
                problems.Add($"'{key}' changes nothing");
                continue;
            }

            overlays.Add(new MeterOverlay(layer.Name, overlayClass, overlayMode, enabled, text));
        }

        return overlays;
    }

    private static bool? ReadFlag(JsonElement value, string key, List<string> problems)
    {
        if (value.ValueKind is JsonValueKind.True or JsonValueKind.False)
        {
            return value.GetBoolean();
        }

        problems.Add($"'{key}' must be true or false");
        return null;
    }

    /// <summary>
    /// Reads one overlay axis: the class or the mode a row applies to. An axis outside the table the
    /// resolver matches is refused rather than kept, because a typo would silently never apply.
    /// </summary>
    private static string? ReadAxis(
        JsonElement value,
        string key,
        IReadOnlyList<string> accepted,
        List<string> problems
    )
    {
        if (value.ValueKind != JsonValueKind.String)
        {
            problems.Add($"'{key}' must be a string");
            return null;
        }

        string axis = value.GetString() ?? string.Empty;
        if (!accepted.Contains(axis, StringComparer.Ordinal))
        {
            problems.Add(
                $"'{key}' names '{axis}'; the accepted values are {string.Join(", ", accepted)}"
            );
            return null;
        }

        return axis;
    }

    private static string? ReadMeterText(JsonElement value, string key, List<string> problems)
    {
        if (value.ValueKind != JsonValueKind.String)
        {
            problems.Add($"'{key}' must be a string");
            return null;
        }

        string text = value.GetString() ?? string.Empty;
        if (string.IsNullOrWhiteSpace(text))
        {
            problems.Add($"'{key}' must be a non-empty string");
            return null;
        }

        string? unknown = UnknownPlaceholder(text);
        if (unknown is not null)
        {
            problems.Add(
                $"'{key}' names an unknown placeholder '{unknown}'; the accepted placeholders are "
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

    /// <summary>The <c>meter</c> section the file named; an absent field stays null.</summary>
    private sealed record MeterSection(
        bool? Enabled,
        bool? Footer,
        string? Text,
        IReadOnlyList<MeterOverlay> Overlays
    );
}

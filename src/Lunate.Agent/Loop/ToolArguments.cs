using System.Globalization;
using System.Text;
using System.Text.Json;
using Lunate.Ai;
using Microsoft.Extensions.AI;

namespace Lunate.Agent;

/// <summary>
/// One tool call's arguments after the strict parse and, when it failed, the lenient repair pass:
/// the JSON the event step record carries, the parsed element to execute with, and on failure the
/// parse error and the offending raw fragment quoted back to the model.
/// </summary>
internal readonly record struct ToolArgumentRead(
    string Json,
    JsonElement Args,
    string? Error,
    string? Fragment,
    bool Repaired
)
{
    internal bool IsMalformed => Error is not null;
}

/// <summary>
/// Reads and repairs malformed tool arguments. The repair pass extracts the first balanced object
/// from the raw fragment and fixes only syntax inside it — single quotes, unescaped control
/// characters and trailing commas — so a value is never re-typed and a valid call is untouched.
/// </summary>
internal static class ToolArguments
{
    private static readonly JsonSerializerOptions ArgumentsJson = new(
        AIJsonUtilities.DefaultOptions
    )
    {
        WriteIndented = false,
    };

    internal static IDictionary<string, object?> ParseArguments(string json) =>
        JsonSerializer.Deserialize<IDictionary<string, object?>>(json, ArgumentsJson)
        ?? new Dictionary<string, object?>();

    internal static ToolArgumentRead Read(FunctionCallContent call)
    {
        if (StreamAccumulator.IsUnassembled(call))
        {
            string? raw = FragmentOf(call.Arguments);
            string assemblyError = call.Exception?.Message
                ?? "the streamed arguments were not assembled into a complete call";
            if (raw is not { Length: > 0 })
            {
                return Malformed(assemblyError, null);
            }

            // A complete valid raw fragment is still unassembled: it is not malformed, so it does
            // not enter the repair path and keeps the existing unassembled-arguments refusal.
            if (call.Exception is null && IsStrictJson(raw))
            {
                return Malformed(assemblyError, raw);
            }

            return TryRepair(raw, out string repaired, out JsonElement args, out string parseError)
                ? new ToolArgumentRead(repaired, args, null, raw, Repaired: true)
                : Malformed(
                    parseError.Length > 0 ? parseError : call.Exception?.Message ?? assemblyError,
                    raw
                );
        }

        try
        {
            string json = Serialize(call.Arguments);
            using JsonDocument document = JsonDocument.Parse(json);
            return new ToolArgumentRead(json, document.RootElement.Clone(), null, null, false);
        }
        catch (Exception exception) when (exception is not OperationCanceledException)
        {
            return Malformed(exception.Message, null);
        }
    }

    private static ToolArgumentRead Malformed(string error, string? raw) =>
        new(raw is { Length: > 0 } ? raw : error, default, error, raw, Repaired: false);

    private static string? FragmentOf(IDictionary<string, object?>? arguments)
    {
        if (
            arguments is not { } values
            || !values.TryGetValue(StreamAccumulator.ArgumentsFragmentKey, out object? value)
        )
        {
            return null;
        }

        return value switch
        {
            string text => text,
            JsonElement { ValueKind: JsonValueKind.String } element => element.GetString(),
            _ => null,
        };
    }

    private static string Serialize(IDictionary<string, object?>? arguments) =>
        arguments is null ? "{}" : JsonSerializer.Serialize(arguments, ArgumentsJson);

    private static bool IsStrictJson(string raw)
    {
        try
        {
            using JsonDocument document = JsonDocument.Parse(raw);
            return document.RootElement.ValueKind == JsonValueKind.Object;
        }
        catch (Exception exception) when (exception is JsonException or ArgumentException)
        {
            return false;
        }
    }

    private static bool TryRepair(
        string raw,
        out string repaired,
        out JsonElement args,
        out string parseError
    )
    {
        repaired = raw;
        args = default;
        parseError = string.Empty;
        int searchStart = 0;
        while (searchStart < raw.Length)
        {
            int start = raw.IndexOf('{', searchStart);
            if (start < 0)
            {
                break;
            }

            if (FindBalancedObjectEnd(raw, start) is not { } end)
            {
                break;
            }

            string candidate = raw[start..(end + 1)];
            if (NormalizeCandidate(candidate, out string normalized))
            {
                try
                {
                    using JsonDocument document = JsonDocument.Parse(normalized);
                    if (document.RootElement.ValueKind == JsonValueKind.Object)
                    {
                        repaired = normalized;
                        args = document.RootElement.Clone();
                        return true;
                    }
                }
                catch (JsonException exception)
                {
                    if (parseError.Length == 0)
                    {
                        parseError = exception.Message;
                    }
                }
            }

            // Only later top-level objects are candidates; braces nested inside this candidate are
            // never promoted to a separate argument object.
            searchStart = end + 1;
        }

        if (parseError.Length == 0)
        {
            parseError = StrictParseError(raw);
        }

        return false;
    }

    private static string StrictParseError(string raw)
    {
        try
        {
            using JsonDocument document = JsonDocument.Parse(raw);
            return document.RootElement.ValueKind == JsonValueKind.Object
                ? "arguments are not valid JSON"
                : "arguments are not a JSON object";
        }
        catch (Exception exception) when (exception is JsonException or ArgumentException)
        {
            return exception.Message;
        }
    }

    private static int? FindBalancedObjectEnd(string text, int start)
    {
        int depth = 0;
        char quote = '\0';
        bool escaped = false;
        for (int index = start; index < text.Length; index++)
        {
            char current = text[index];
            if (quote != '\0')
            {
                if (escaped)
                {
                    escaped = false;
                    continue;
                }

                if (current == '\\')
                {
                    escaped = true;
                    continue;
                }

                if (current == quote)
                {
                    quote = '\0';
                }

                continue;
            }

            if (current is '"' or '\'')
            {
                quote = current;
                continue;
            }

            if (current == '{')
            {
                depth++;
            }
            else if (current == '}')
            {
                depth--;
                if (depth == 0)
                {
                    return index;
                }
            }
        }

        return null;
    }

    private static bool NormalizeCandidate(string candidate, out string normalized)
    {
        StringBuilder builder = new(candidate.Length + 8);
        char quote = '\0';
        for (int index = 0; index < candidate.Length; index++)
        {
            char current = candidate[index];
            if (quote == '\0')
            {
                if (current is '\'' or '"')
                {
                    quote = current;
                    builder.Append('"');
                    continue;
                }

                if (current == ',')
                {
                    int next = index + 1;
                    while (next < candidate.Length && char.IsWhiteSpace(candidate[next]))
                    {
                        next++;
                    }

                    if (next < candidate.Length && candidate[next] is '}' or ']')
                    {
                        continue;
                    }
                }

                builder.Append(current);
                continue;
            }

            if (current == '\\')
            {
                if (index + 1 >= candidate.Length)
                {
                    normalized = string.Empty;
                    return false;
                }

                char escaped = candidate[++index];
                if (escaped == quote)
                {
                    if (quote == '\'')
                    {
                        builder.Append('\'');
                    }
                    else
                    {
                        builder.Append("\\\"");
                    }

                    continue;
                }

                if (quote == '\'' && escaped == '"')
                {
                    builder.Append("\\\"");
                    continue;
                }

                if (quote == '"' && escaped == '\'')
                {
                    builder.Append('\'');
                    continue;
                }

                if (escaped is '\\' or '/' or 'b' or 'f' or 'n' or 'r' or 't')
                {
                    builder.Append('\\').Append(escaped);
                    continue;
                }

                if (
                    escaped == 'u'
                    && index + 4 < candidate.Length
                    && IsHexQuad(candidate, index + 1)
                )
                {
                    builder.Append("\\u").Append(candidate, index + 1, 4);
                    index += 4;
                    continue;
                }

                if (escaped is '\r' or '\n')
                {
                    if (
                        escaped == '\r'
                        && index + 1 < candidate.Length
                        && candidate[index + 1] == '\n'
                    )
                    {
                        index++;
                    }

                    continue;
                }

                // An escape the normalizer does not recognize cannot be repaired without
                // guessing the intended value; leave the fragment for the retry path.
                normalized = string.Empty;
                return false;
            }

            if (current == quote)
            {
                builder.Append('"');
                quote = '\0';
                continue;
            }

            if (quote == '\'' && current == '"')
            {
                builder.Append("\\\"");
                continue;
            }

            AppendEscaped(builder, current);
        }

        if (quote != '\0')
        {
            normalized = string.Empty;
            return false;
        }

        normalized = builder.ToString();
        return true;
    }

    private static bool IsHexQuad(string text, int start)
    {
        if (start + 4 > text.Length)
        {
            return false;
        }

        for (int index = start; index < start + 4; index++)
        {
            if (!Uri.IsHexDigit(text[index]))
            {
                return false;
            }
        }

        return true;
    }

    private static void AppendEscaped(StringBuilder builder, char current)
    {
        switch (current)
        {
            case '\n':
                builder.Append("\\n");
                break;
            case '\r':
                builder.Append("\\r");
                break;
            case '\t':
                builder.Append("\\t");
                break;
            case < ' ':
                builder
                    .Append("\\u")
                    .Append(((int)current).ToString("x4", CultureInfo.InvariantCulture));
                break;
            case '"':
                builder.Append("\\\"");
                break;
            default:
                builder.Append(current);
                break;
        }
    }
}

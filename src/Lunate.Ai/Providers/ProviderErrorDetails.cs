using System.ClientModel;
using System.ClientModel.Primitives;
using System.Net;
using System.Text;
using System.Text.Json;

namespace Lunate.Ai;

/// <summary>
/// The embeddings failure seam: decides whether a provider failure is the input-length 400 a
/// smaller chunk can recover from, and renders the provider's own response-body message instead of
/// the SDK's status-only text.
/// </summary>
internal static class ProviderErrorDetails
{
    private const int MaxMessageLength = 500;

    private static readonly string[] InputLengthMarkers =
    [
        "input length",
        "maximum context",
        "too many tokens",
        "too long",
        "exceeds the maximum",
    ];

    internal static bool IsInputLength(Exception exception)
    {
        ArgumentNullException.ThrowIfNull(exception);
        for (Exception? current = exception; current is not null; current = current.InnerException)
        {
            if (current is ClientResultException client)
            {
                if (client.Status != 400)
                {
                    return false;
                }

                if (NamesInputLength(Describe(client)))
                {
                    return true;
                }

                continue;
            }

            if (current is HttpRequestException transport)
            {
                if (transport.StatusCode is { } status && status != HttpStatusCode.BadRequest)
                {
                    return false;
                }

                if (NamesInputLength(transport.Message))
                {
                    return true;
                }
            }
        }

        return false;
    }

    internal static string Describe(Exception exception)
    {
        ArgumentNullException.ThrowIfNull(exception);
        for (Exception? current = exception; current is not null; current = current.InnerException)
        {
            if (current is ClientResultException client)
            {
                string? message = ProviderMessage(client);
                if (message is not null)
                {
                    return message;
                }
            }
        }

        return exception.Message;
    }

    private static bool NamesInputLength(string message) =>
        InputLengthMarkers.Any(marker =>
            message.Contains(marker, StringComparison.OrdinalIgnoreCase)
        );

    private static string? ProviderMessage(ClientResultException exception)
    {
        string? body = ResponseBody(exception);
        if (string.IsNullOrWhiteSpace(body))
        {
            return null;
        }

        string trimmed = body.Trim();
        try
        {
            using JsonDocument document = JsonDocument.Parse(trimmed);
            JsonElement root = document.RootElement;
            JsonElement error =
                root.ValueKind == JsonValueKind.Object
                && root.TryGetProperty("error", out JsonElement nested)
                    ? nested
                    : root;

            string? message = error.ValueKind switch
            {
                JsonValueKind.Object => StringProperty(error, "message")
                    ?? StringProperty(error, "detail"),
                JsonValueKind.String => error.GetString(),
                _ => null,
            };
            message ??= StringProperty(root, "message") ?? StringProperty(root, "detail");
            if (!string.IsNullOrWhiteSpace(message))
            {
                return Clip(message);
            }
        }
        catch (JsonException)
        {
            // A plain-text provider body is still the most useful diagnostic available.
        }

        return Clip(trimmed);
    }

    private static string? StringProperty(JsonElement element, string name) =>
        element.TryGetProperty(name, out JsonElement value)
        && value.ValueKind == JsonValueKind.String
            ? value.GetString()
            : null;

    private static string? ResponseBody(ClientResultException exception)
    {
        try
        {
            PipelineResponse? response = exception.GetRawResponse();
            if (response is null)
            {
                return null;
            }

            try
            {
                return response.Content.ToString();
            }
            catch (InvalidOperationException)
            {
                // The SDK did not buffer the response: read the stream it kept instead.
                if (response.ContentStream is not { } stream)
                {
                    return null;
                }

                if (stream.CanSeek)
                {
                    stream.Position = 0;
                }

                using var reader = new StreamReader(
                    stream,
                    Encoding.UTF8,
                    detectEncodingFromByteOrderMarks: false,
                    leaveOpen: true
                );
                return reader.ReadToEnd();
            }
        }
        catch (Exception failure)
            when (failure
                    is InvalidOperationException
                        or IOException
                        or ObjectDisposedException
                        or NotSupportedException
            )
        {
            return null;
        }
    }

    private static string Clip(string message) =>
        message.Length <= MaxMessageLength ? message : message[..MaxMessageLength] + "…";
}

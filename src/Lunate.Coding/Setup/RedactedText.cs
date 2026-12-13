namespace Lunate.Coding;

/// <summary>
/// Replaces a credential's exact value and, when it differs, its query-encoded form in one text.
/// A provider that places its credential in a query parameter escapes it into the request URI, so
/// an error that echoes the URI carries the escaped form rather than the raw value; replacing only
/// the raw value would leave the complete key in a failure detail. Neither form is ever logged.
/// </summary>
internal static class RedactedText
{
    /// <summary>The one marker every wizard failure detail uses in place of a credential.</summary>
    internal const string Marker = "[redacted]";

    /// <summary>The text with every occurrence of <paramref name="credential"/> replaced.</summary>
    internal static string Replace(string text, string? credential)
    {
        if (credential is not { Length: > 0 })
        {
            return text;
        }

        string redacted = text.Replace(credential, Marker, StringComparison.Ordinal);
        string encoded = Uri.EscapeDataString(credential);
        return string.Equals(encoded, credential, StringComparison.Ordinal)
            ? redacted
            : redacted.Replace(encoded, Marker, StringComparison.Ordinal);
    }
}

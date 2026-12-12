using Microsoft.Extensions.AI;

namespace Lunate.Coding.Tests;

/// <summary>
/// The request as the conversation sees it. The harness appends its turn meter as one transient
/// trailing user message, so a test that reads the prompt, the history or the whole conversation
/// drops that tail explicitly instead of indexing around it.
/// </summary>
internal static class RequestMessages
{
    /// <summary>The shipped meter's opening; every default-meter request ends with it.</summary>
    private const string MeterPrefix = "[meter]";

    /// <summary>The request without the harness's trailing turn-meter context message.</summary>
    internal static IReadOnlyList<ChatMessage> WithoutMeter(
        this IReadOnlyList<ChatMessage> request
    ) => request.Count > 0 && IsMeter(request[^1]) ? [.. request.Take(request.Count - 1)] : request;

    /// <summary>Whether the message is the harness's turn meter rather than a conversation turn.</summary>
    internal static bool IsMeter(ChatMessage message) =>
        message.Role == ChatRole.User
        && message.Text.StartsWith(MeterPrefix, StringComparison.Ordinal);
}

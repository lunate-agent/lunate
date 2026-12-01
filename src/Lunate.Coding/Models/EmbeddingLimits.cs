namespace Lunate.Coding;

/// <summary>
/// The embedding model's input limit as the semantic index consumes it: the resolved profile's
/// context window when the catalog or the profile supplies one, and the OpenAI embedding family's
/// documented 8192 otherwise, so an unnamed model still has a bound.
/// </summary>
internal static class EmbeddingLimits
{
    internal const int DefaultInputTokenLimit = 8_192;

    internal static int FromContextWindow(int contextWindow) =>
        contextWindow > 0 ? contextWindow : DefaultInputTokenLimit;
}

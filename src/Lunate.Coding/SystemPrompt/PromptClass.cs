namespace Lunate.Coding;

/// <summary>
/// The prompt classes ADR-0048 names — <c>frontier</c>, <c>standard</c> and <c>small</c> — and the
/// class overlay each one ships. A class is a profile setting (<c>profiles.&lt;id&gt;.promptClass</c>)
/// and selects one layer of the composed system prompt; <c>standard</c> is what an unset value
/// resolves to, and it ships no overlay, so a session that never sets a class composes the base
/// prompt exactly as before.
/// </summary>
internal static class PromptClasses
{
    internal const string Frontier = "frontier";
    internal const string Standard = "standard";
    internal const string Small = "small";

    /// <summary>Every class a profile may name, in the order the documentation lists them.</summary>
    internal static readonly IReadOnlyList<string> All = [Frontier, Standard, Small];

    /// <summary>
    /// The classes whose overlay ships in the binary. A class without one composes the base alone,
    /// so this list — not the caller — decides whether a layer adds text.
    /// </summary>
    internal static readonly IReadOnlyList<string> Shipped = [Small];

    /// <summary>The class an absent or blank setting resolves to.</summary>
    internal static string Resolve(string? value) =>
        string.IsNullOrWhiteSpace(value) ? Standard : value;

    internal static bool IsKnown(string value) => All.Contains(value, StringComparer.Ordinal);

    /// <summary>The logical name of a class overlay's embedded resource.</summary>
    internal static string ResourceName(string promptClass) =>
        $"Lunate.Coding.overlays.{promptClass}-overlay.md";

    /// <summary>
    /// The class the run composes with: the selected chat profile's own value, resolved from the
    /// profile name the frontend already selected — so a profile chosen by <c>--model</c> or by a
    /// usage assignment carries its class, and no setting is read beside the selection.
    /// </summary>
    internal static string ForProfile(AgentSettings settings, string? profileName)
    {
        ArgumentNullException.ThrowIfNull(settings);
        return Resolve(
            profileName is not null
            && settings.Profiles.TryGetValue(profileName, out Lunate.Ai.ModelProfile? profile)
                ? profile.PromptClass
                : null
        );
    }
}

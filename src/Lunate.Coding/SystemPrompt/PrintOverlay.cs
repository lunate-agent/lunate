namespace Lunate.Coding;

/// <summary>The mode a run was launched in. The mode gates the overlay's tool narrowing and the
/// <c>print</c> section: the section itself composes only when the <c>printOverlay</c> setting turns
/// it on (#1110 decision 1), while the withheld tool set is the mode's own.</summary>
internal enum PromptMode
{
    /// <summary>A run with a person in it: the interactive session and ACP.</summary>
    Interactive,

    /// <summary>A <c>-p</c>/<c>--print</c> run, with nobody to answer, watch or grant anything.</summary>
    Print,
}

/// <summary>
/// The <c>-p</c> mode overlay (ADR-0048): the prompt section a print run appends to the base when
/// the <c>printOverlay</c> setting enables it, and the model-facing tools the mode always withholds.
/// The section travels in the binary as an embedded resource, so it changes with a release and is
/// never fetched at runtime; the tool list is the one table every composition seam reads, so the
/// prompt, the registry and <c>doctor</c> agree on what a print run offers.
/// </summary>
internal static class PrintOverlay
{
    /// <summary>The layer's name, in the composition order ADR-0048 fixes.</summary>
    internal const string Name = "print";

    /// <summary>The logical name of the embedded section resource.</summary>
    internal const string EmbeddedResourceName = "Lunate.Coding.SystemPrompt.print.md";

    /// <summary>
    /// The core names a print run never offers: a question nobody can answer, a plan nobody can
    /// watch, and open-world calls nobody grants. A name beginning with <c>web_</c> from any source
    /// is withheld by <see cref="Withholds"/>, so an MCP server cannot reinstate one of them.
    /// </summary>
    internal static readonly IReadOnlyList<string> WithheldToolNames =
    [
        "ask_user",
        "todo",
        "web_search",
        "web_fetch",
    ];

    /// <summary>Whether a print run withholds the model-facing tool <paramref name="name"/>.</summary>
    internal static bool Withholds(string name) =>
        name.StartsWith("web_", StringComparison.Ordinal)
        || WithheldToolNames.Contains(name, StringComparer.Ordinal);

    /// <summary>The overlay section, read once per composition from the embedded resource.</summary>
    internal static string Text()
    {
        using Stream? stream = typeof(PrintOverlay).Assembly.GetManifestResourceStream(
            EmbeddedResourceName
        );
        if (stream is null)
        {
            throw new InvalidOperationException(
                $"The embedded resource '{EmbeddedResourceName}' was not found."
            );
        }

        using var reader = new StreamReader(stream);
        return reader.ReadToEnd().TrimEnd();
    }
}

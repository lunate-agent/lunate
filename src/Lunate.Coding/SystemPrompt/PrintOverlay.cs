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
/// the <c>printOverlay</c> setting enables it, and the model-facing tools the mode always offers.
/// The section travels in the binary as an embedded resource, so it changes with a release and is
/// never fetched at runtime; the tool table is the one allowlist every composition seam reads, so
/// the prompt, the registry and <c>doctor</c> agree on what a print run offers.
/// </summary>
internal static class PrintOverlay
{
    /// <summary>The layer's name, in the composition order ADR-0048 fixes.</summary>
    internal const string Name = "print";

    /// <summary>The logical name of the embedded section resource.</summary>
    internal const string EmbeddedResourceName = "Lunate.Coding.SystemPrompt.print.md";

    /// <summary>
    /// The four model-facing tools a print run offers, in registration order: the work tools a run
    /// with nobody in it can use alone. The set is closed rather than a list of names to deny — a
    /// question nobody answers, a plan nobody watches, the open-world calls nobody grants, the bash
    /// job controls, memory, a configured search tool, the image tool, a Roslyn tool and an
    /// extension's or MCP server's tool are all absent — so a new tool, or a source that arrives
    /// later, cannot enter a print run by not being named here. The decision layer's <c>decide</c>
    /// is outside the four too: a configured decision profile still gates approvals and routes, but
    /// a print run never declares the tool.
    /// </summary>
    internal static readonly IReadOnlyList<string> OfferedToolNames =
    [
        "read",
        "write",
        "edit",
        "bash",
    ];

    /// <summary>Whether a print run withholds the model-facing tool <paramref name="name"/>.</summary>
    internal static bool Withholds(string name) =>
        !OfferedToolNames.Contains(name, StringComparer.Ordinal);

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

using System.Globalization;
using System.Runtime.InteropServices;
using Lunate.Agent;

namespace Lunate.Coding;

/// <summary>
/// Composes the system prompt from the embedded <c>system-prompt.md</c> template: the template's
/// named tokens are replaced with the runtime facts (canonical working directory, OS, resolved
/// shell, UTC date, registered tool names) and the <c>AGENTS.md</c> chain followed by the project
/// notes. Plain <see cref="string.Replace(string, string, StringComparison)"/> is used deliberately
/// - braces in prose or in user instruction files must never throw, so no formatting engine is
/// involved. Both the <c>AGENTS.md</c> blocks and the notes enter as one substituted value, so
/// neither user text is rescanned for tokens.
/// </summary>
public static class SystemPrompt
{
    /// <summary>The logical name of the embedded template resource.</summary>
    public const string EmbeddedResourceName = "Lunate.Coding.system-prompt.md";

    /// <summary>Composes the prompt for a workspace; <paramref name="toolNames"/> is in registration order.</summary>
    public static string Compose(
        Workspace workspace,
        IReadOnlyList<string> toolNames,
        ShellResolver? shellResolver = null,
        DateTimeOffset? now = null
    ) => Compose(workspace, toolNames, PromptMode.Interactive, shellResolver, now);

    /// <summary>
    /// Composes the base for a mode: interactive and ACP runs get the base alone — the bytes they
    /// compose today — and a print run appends the <c>print</c> overlay section after the base with
    /// the <c>AGENTS.md</c> chain and the notes already substituted, which is ADR-0048's fixed order.
    /// The section is the <c>printOverlay</c> setting's, off by default, so a print run without the
    /// row composes the base byte for byte (#1110 decision 1).
    /// </summary>
    internal static string Compose(
        Workspace workspace,
        IReadOnlyList<string> toolNames,
        PromptMode mode,
        ShellResolver? shellResolver = null,
        DateTimeOffset? now = null,
        bool printOverlay = false
    )
    {
        ArgumentNullException.ThrowIfNull(workspace);
        ArgumentNullException.ThrowIfNull(toolNames);

        string repositoryRoot = workspace.RepoRoot ?? workspace.WorktreeRoot;
        string instructions = AgentsInstructions.Compose(repositoryRoot, workspace.WorktreeRoot);
        string notes = ProjectNotes.Compose(workspace);
        string project =
            notes.Length == 0 ? instructions
            : instructions.Length == 0 ? notes
            : instructions + "\n\n" + notes;
        string shell = (shellResolver ?? new ShellResolver()).Resolve()?.DisplayName ?? "unknown";
        string tools = toolNames.Count == 0 ? "none" : string.Join(", ", toolNames);
        string date = (now ?? DateFromEnvironment() ?? DateTimeOffset.UtcNow).UtcDateTime.ToString(
            "yyyy-MM-dd",
            CultureInfo.InvariantCulture
        );

        // The AGENTS.md content is substituted last so user text is never rescanned for tokens.
        string composed = ReadTemplate()
            .Replace("{cwd}", workspace.WorktreeRoot, StringComparison.Ordinal)
            .Replace("{os}", RuntimeInformation.OSDescription, StringComparison.Ordinal)
            .Replace("{shell}", shell, StringComparison.Ordinal)
            .Replace("{tools}", tools, StringComparison.Ordinal)
            .Replace("{date}", date, StringComparison.Ordinal)
            .Replace("{agents}", project, StringComparison.Ordinal)
            .TrimEnd();
        return mode == PromptMode.Print && printOverlay
            ? composed + "\n\n" + PrintOverlay.Text()
            : composed;
    }

    /// <summary>
    /// Composes the prompt with the launch directives (design D5): a replacement <c>system</c>
    /// directive is the whole prompt, an <c>append</c> directive is one section after the composed
    /// prompt joined the way the harness joins sections, and neither leaves the bytes unchanged.
    /// </summary>
    internal static string Compose(
        Workspace workspace,
        IReadOnlyList<string> toolNames,
        LaunchOptions directives,
        ShellResolver? shellResolver = null,
        DateTimeOffset? now = null
    ) => Compose(workspace, toolNames, PromptMode.Interactive, directives, shellResolver, now);

    /// <summary>
    /// Composes the prompt for a mode with the launch directives (design D5): a replacement
    /// <c>system</c> directive is the whole prompt — the mode overlay included — an <c>append</c>
    /// directive is one section after that, and neither leaves the bytes unchanged. The
    /// <c>printOverlay</c> row gates the overlay section, as on the plain overload.
    /// </summary>
    internal static string Compose(
        Workspace workspace,
        IReadOnlyList<string> toolNames,
        PromptMode mode,
        LaunchOptions directives,
        ShellResolver? shellResolver = null,
        DateTimeOffset? now = null,
        bool printOverlay = false
    )
    {
        ArgumentNullException.ThrowIfNull(directives);

        // The replacement is the caller's whole contract: no template, no tool conventions and no
        // mode layer. An append still follows it, so both explicit flags are honoured.
        string composed = directives.SystemPrompt is { } replacement
            ? replacement
            : Compose(workspace, toolNames, mode, shellResolver, now, printOverlay);
        return directives.AppendSystemPrompt is { } appended
            ? composed + "\n\n" + appended
            : composed;
    }

    /// <summary>
    /// Records the launch directives on a freshly created session: the replacement as
    /// <c>system</c> and the appendix as <c>system-append</c>, each only when given. Reusing the
    /// existing prompt-section entry keeps the session format and schema unchanged.
    /// </summary>
    internal static void Record(Session session, LaunchOptions directives)
    {
        ArgumentNullException.ThrowIfNull(session);
        ArgumentNullException.ThrowIfNull(directives);

        if (directives.SystemPrompt is { } replacement)
        {
            session.AppendPromptSection("system", replacement);
        }

        if (directives.AppendSystemPrompt is { } appended)
        {
            session.AppendPromptSection("system-append", appended);
        }
    }

    /// <summary>The prompt-section name the composition's layers are recorded under.</summary>
    internal const string LayersSection = "layers";

    /// <summary>The base's name in the layer record: the template every layer composes onto.</summary>
    internal const string BaseLayerName = "base";

    /// <summary>
    /// The layers a composition ran with, in ADR-0048's fixed composition order: the base, then
    /// the mode layer when <paramref name="mode"/> is print and the <c>printOverlay</c> row selects
    /// it. A replacement <c>--system-prompt</c> owns the whole prompt, so no layer composes and the
    /// list is empty; an append directive follows the layers and leaves them alone.
    /// </summary>
    internal static IReadOnlyList<string> Layers(
        LaunchOptions directives,
        PromptMode mode,
        bool printOverlay
    )
    {
        ArgumentNullException.ThrowIfNull(directives);
        if (directives.SystemPrompt is not null)
        {
            return [];
        }

        return mode == PromptMode.Print && printOverlay
            ? [BaseLayerName, PrintOverlay.Name]
            : [BaseLayerName];
    }

    /// <summary>
    /// Records the layers a build composed on the session as one <c>layers</c> prompt-section
    /// entry: names in composition order, one per line (ADR-0048 decision 5). It rides the existing
    /// prompt-section entry, so no session-format change is needed. The record says what composed,
    /// not what to compose — a resume recomposes from the current binary — and, like the skills
    /// index, it appends only when the selection changed, so a resumed run gains no duplicate.
    /// </summary>
    internal static void RecordLayers(
        Session session,
        LaunchOptions directives,
        PromptMode mode,
        bool printOverlay
    )
    {
        ArgumentNullException.ThrowIfNull(session);
        IReadOnlyList<string> layers = Layers(directives, mode, printOverlay);
        if (layers.Count == 0)
        {
            return;
        }

        string text = string.Join("\n", layers);
        SessionPromptSectionEntry? last = session
            .Entries.OfType<SessionPromptSectionEntry>()
            .LastOrDefault(entry =>
                string.Equals(entry.Section, LayersSection, StringComparison.Ordinal)
            );
        if (last is null || !string.Equals(last.Text, text, StringComparison.Ordinal))
        {
            session.AppendPromptSection(LayersSection, text);
        }
    }

    /// <summary>
    /// The effective directives for a run: an explicit CLI directive wins over the latest recorded
    /// section, which wins over the composed prompt (design D5).
    /// </summary>
    internal static LaunchOptions Directives(LaunchOptions launch, Session? session)
    {
        ArgumentNullException.ThrowIfNull(launch);
        return launch with
        {
            SystemPrompt = launch.SystemPrompt ?? RecordedText(session, "system"),
            AppendSystemPrompt = launch.AppendSystemPrompt
                ?? RecordedText(session, "system-append"),
        };
    }

    private static string? RecordedText(Session? session, string section) =>
        session
            ?.Entries.OfType<SessionPromptSectionEntry>()
            .LastOrDefault(entry => string.Equals(entry.Section, section, StringComparison.Ordinal))
            ?.Text;

    internal static string ReadTemplate()
    {
        using Stream? stream = typeof(SystemPrompt).Assembly.GetManifestResourceStream(
            EmbeddedResourceName
        );
        if (stream is null)
        {
            throw new InvalidOperationException(
                $"The embedded resource '{EmbeddedResourceName}' was not found."
            );
        }

        using var reader = new StreamReader(stream);
        return reader.ReadToEnd();
    }

    /// <summary>
    /// The date pin for deterministic sessions: <c>LUNATE_DATE</c> (an ISO <c>yyyy-MM-dd</c> date)
    /// replaces the current UTC date in the composed prompt, so a replay fixture's request digest
    /// stays stable across days. An invalid value fails loudly — a silent fallback would make the
    /// resulting fixture mismatch look like a different bug.
    /// </summary>
    private static DateTimeOffset? DateFromEnvironment()
    {
        string? value = Environment.GetEnvironmentVariable("LUNATE_DATE");
        if (string.IsNullOrWhiteSpace(value))
        {
            return null;
        }

        if (
            !DateTimeOffset.TryParseExact(
                value,
                "yyyy-MM-dd",
                CultureInfo.InvariantCulture,
                DateTimeStyles.AssumeUniversal | DateTimeStyles.AdjustToUniversal,
                out DateTimeOffset parsed
            )
        )
        {
            throw new InvalidOperationException(
                $"The LUNATE_DATE environment variable ('{value}') is not a valid date; use yyyy-MM-dd."
            );
        }

        return parsed;
    }
}

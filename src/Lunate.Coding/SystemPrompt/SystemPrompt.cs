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
/// neither user text is rescanned for tokens. The prompt class's shipped overlay, when there is
/// one, follows the base as its own section, and a print run's mode overlay follows that
/// (ADR-0048's composition order).
/// </summary>
public static class SystemPrompt
{
    /// <summary>The logical name of the embedded template resource.</summary>
    public const string EmbeddedResourceName = "Lunate.Coding.system-prompt.md";

    /// <summary>The prompt-section name that carries the composed class layer.</summary>
    private const string LayerSection = "prompt-class";

    /// <summary>Composes the prompt for a workspace; <paramref name="toolNames"/> is in registration order.</summary>
    public static string Compose(
        Workspace workspace,
        IReadOnlyList<string> toolNames,
        ShellResolver? shellResolver = null,
        DateTimeOffset? now = null,
        string? promptClass = null
    ) => Compose(workspace, toolNames, PromptMode.Interactive, shellResolver, now, promptClass);

    /// <summary>
    /// Composes the prompt for a mode: interactive and ACP runs get the base plus the selected
    /// class's shipped overlay, and a print run appends the <c>print</c> overlay section after that,
    /// with the <c>AGENTS.md</c> chain and the notes already substituted — ADR-0048's fixed order,
    /// base then class then mode. Both layers are opt-in: the class composes only when the selected
    /// profile names one that ships an overlay, and the mode section is the <c>printOverlay</c>
    /// setting's, so a run with neither composes the base byte for byte (#1110 decision 1).
    /// </summary>
    internal static string Compose(
        Workspace workspace,
        IReadOnlyList<string> toolNames,
        PromptMode mode,
        ShellResolver? shellResolver = null,
        DateTimeOffset? now = null,
        string? promptClass = null,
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
        // ADR-0048's composition order: the base, then the class's shipped overlay when the
        // selected profile names one, then the mode overlay a print run with its row selects.
        string classOverlay = ReadClassOverlay(promptClass).Trim();
        if (classOverlay.Length > 0)
        {
            composed += "\n\n" + classOverlay;
        }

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
        DateTimeOffset? now = null,
        string? promptClass = null
    ) =>
        Compose(
            workspace,
            toolNames,
            PromptMode.Interactive,
            directives,
            shellResolver,
            now,
            promptClass
        );

    /// <summary>
    /// Composes the prompt for a mode with the launch directives (design D5): a replacement
    /// <c>system</c> directive is the whole prompt — the class and mode overlays included — an
    /// <c>append</c> directive is one section after that, and neither leaves the bytes unchanged.
    /// The <c>printOverlay</c> row gates the mode section and the profile's class gates the class
    /// section, as on the plain overload.
    /// </summary>
    internal static string Compose(
        Workspace workspace,
        IReadOnlyList<string> toolNames,
        PromptMode mode,
        LaunchOptions directives,
        ShellResolver? shellResolver = null,
        DateTimeOffset? now = null,
        string? promptClass = null,
        bool printOverlay = false
    )
    {
        ArgumentNullException.ThrowIfNull(directives);

        // The replacement is the caller's whole contract: no template, no tool conventions and no
        // layer of either kind. An append still follows it, so both explicit flags are honoured.
        string composed = directives.SystemPrompt is { } replacement
            ? replacement
            : Compose(workspace, toolNames, mode, shellResolver, now, promptClass, printOverlay);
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
    /// Records the prompt layers a composition ran with (ADR-0048 decision 5) as a
    /// <c>prompt-class</c> prompt section: the class layer's resolved name and whether the profile
    /// chose it or a default named it. Only a layer that contributed text is recorded — a class
    /// that ships no overlay adds no section to the prompt, so it adds none to the session either,
    /// and the composition of an unset class stays byte for byte what it was, session included. The
    /// entry rides the existing prompt-section record, so the session format does not move, and it
    /// is never replayed as instruction — a resume recomposes from the current binary and records
    /// the layers it now runs with. A replacement directive composes no layer, so it records none.
    /// The section is appended only when it differs from the last one, so a recomposition with the
    /// same layer adds no duplicate and one that resolves a different record appends the new one.
    /// </summary>
    internal static void RecordLayer(
        Session? session,
        LaunchOptions directives,
        PromptClasses.Selection selection
    )
    {
        ArgumentNullException.ThrowIfNull(directives);
        if (
            session is null
            || directives.SystemPrompt is not null
            || !PromptClasses.ShipsOverlay(selection.Class)
        )
        {
            return;
        }

        SessionPromptSectionEntry? last = session
            .Entries.OfType<SessionPromptSectionEntry>()
            .LastOrDefault(entry =>
                string.Equals(entry.Section, LayerSection, StringComparison.Ordinal)
            );
        if (last is null || !string.Equals(last.Text, selection.Record, StringComparison.Ordinal))
        {
            session.AppendPromptSection(LayerSection, selection.Record);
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
    /// The class overlay a prompt class ships, or empty when that class ships none. Only a shipped
    /// overlay adds text, so an unset, <c>standard</c> or unknown class composes the base alone; a
    /// shipped overlay that is missing from the assembly fails loudly rather than silently
    /// shipping a class without its text.
    /// </summary>
    private static string ReadClassOverlay(string? promptClass)
    {
        string resolved = PromptClasses.Resolve(promptClass);
        if (!PromptClasses.ShipsOverlay(resolved))
        {
            return "";
        }

        string name = PromptClasses.ResourceName(resolved);
        using Stream? stream = typeof(SystemPrompt).Assembly.GetManifestResourceStream(name);
        if (stream is null)
        {
            throw new InvalidOperationException($"The embedded resource '{name}' was not found.");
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

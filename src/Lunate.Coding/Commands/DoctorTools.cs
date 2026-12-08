namespace Lunate.Coding;

/// <summary>
/// The tool names a print run is offered from the built-in composition, read from the settings
/// instead of composing a tool: <see cref="HarnessFactory.CreateTools"/> registers the core set
/// plus the optional and usage-backed names the settings select, both frontends add
/// <c>ask_user</c>, and the harness adds <c>decide</c>. Extension- and MCP-provided tools exist
/// only after their host or server starts, which an offline report must not start, so they are not
/// part of this list.
/// </summary>
internal static class DoctorTools
{
    internal const string AskUser = "ask_user";
    internal const string GenerateImage = "generate_image";
    internal const string Decide = "decide";

    /// <summary>
    /// The names <see cref="HarnessFactory.CreateTools"/> registers for a bare workspace, in its
    /// registration order; a test pins the factory and this table together.
    /// </summary>
    internal static IReadOnlyList<string> Core => OptionalTools.CoreNames;

    /// <summary>The offered names in composition order: core, the usage-backed image tool, the
    /// configured optional tools, <c>ask_user</c> and the decision tool.</summary>
    internal static IReadOnlyList<string> Offered(AgentSettings? settings)
    {
        var names = new List<string>(Core);
        if (settings is not null)
        {
            if (settings.Usages.ContainsKey(ImageGenerationUsage.Usage))
            {
                names.Add(GenerateImage);
            }

            foreach (string name in settings.Tools.Extra)
            {
                if (OptionalTools.IsName(name) && !names.Contains(name, StringComparer.Ordinal))
                {
                    names.Add(name);
                }
            }
        }

        names.Add(AskUser);
        if (settings?.Decisions.Tool == true)
        {
            names.Add(Decide);
        }

        return names;
    }
}

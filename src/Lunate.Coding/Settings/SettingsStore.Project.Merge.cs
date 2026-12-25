using System.Text.Json;
using Lunate.Agent;
using Lunate.Ai;

namespace Lunate.Coding;

public static partial class SettingsStore
{
    private static AgentSettings MergeProject(
        AgentSettings user,
        AgentSettings project,
        IReadOnlySet<string> providerNames,
        string projectPath
    )
    {
        var profiles = user.Profiles.ToDictionary(
            static pair => pair.Key,
            static pair => pair.Value,
            StringComparer.Ordinal
        );
        foreach ((string name, ModelProfile overlay) in project.Profiles)
        {
            if (overlay.CapabilitiesOverride is not null)
            {
                throw ProjectProblem(projectPath, $"profiles.{name}.capabilities is user-only");
            }

            if (!providerNames.Contains(overlay.Provider))
            {
                throw ProjectProblem(
                    projectPath,
                    $"profiles.{name}.provider '{overlay.Provider}' does not name a user provider"
                );
            }

            if (user.Profiles.TryGetValue(name, out ModelProfile? existing))
            {
                EnsureProjectLimitDoesNotRise(
                    projectPath,
                    name,
                    "maxOutput",
                    existing.MaxOutput,
                    overlay.MaxOutput
                );
                EnsureProjectLimitDoesNotRise(
                    projectPath,
                    name,
                    "reasoningBudget",
                    existing.ReasoningBudget,
                    overlay.ReasoningBudget
                );
                EnsureProjectLimitDoesNotRise(
                    projectPath,
                    name,
                    "contextWindow",
                    existing.ContextWindow,
                    overlay.ContextWindow
                );
            }

            profiles[name] = MergeProfile(user.Profiles.GetValueOrDefault(name), overlay);
        }

        var usages = new Dictionary<string, string>(user.Usages, StringComparer.Ordinal);
        foreach ((string usage, string profile) in project.Usages)
        {
            usages[usage] = profile;
        }

        foreach ((string usage, string profile) in usages)
        {
            if (!profiles.ContainsKey(profile))
            {
                throw ProjectProblem(
                    projectPath,
                    $"usages.{usage} references missing profile '{profile}'"
                );
            }
        }

        (int outputLimit, int? spillThreshold, int? readWindow) = MergeOutputLimits(
            user,
            project,
            projectPath
        );
        SubagentLimits subagents = MergeSubagentLimits(
            user.Subagents,
            project.Subagents,
            projectPath
        );
        // ToolEnvironment is deliberately absent: the pass-through list is user-scope only, so a
        // project can never overlay it (ADR-0035). ValidateProjectScope refuses the section by
        // name before this merge is reached.
        // Whether the meter runs is a layer effect (ADR-0048 decision 2), so a project may set it
        // like a user layer does. The project's fields replace the user's for the same field, and
        // its rows compose after the user's rows, so a project correction wins for what it names.
        //
        // printOverlay is absent for the same reason (#1110 decision 5): the switch selects a
        // prompt layer and is user-settings only, so a cloned repository cannot change the prompt
        // the run composes. The project row is ignored, not refused, and a print run warns about
        // it; the user's own selection stands whatever the project file says.
        return user with
        {
            Profiles = profiles,
            Usages = usages,
            ToolOutputLimit = outputLimit,
            SpillThresholdTokens = spillThreshold,
            ReadWindowLines = readWindow,
            Subagents = subagents,
            MeterEnabled = project.MeterEnabled ?? user.MeterEnabled,
            MeterText = project.MeterText ?? user.MeterText,
            MeterFooter = project.MeterFooter ?? user.MeterFooter,
            MeterOverlays = [.. user.MeterOverlays, .. project.MeterOverlays],
        };
    }

    private static ModelProfile MergeProfile(ModelProfile? existing, ModelProfile overlay) =>
        existing is null
            ? overlay
            : overlay with
            {
                ReasoningLevel = overlay.ReasoningLevel ?? existing.ReasoningLevel,
                ReasoningBudget = overlay.ReasoningBudget ?? existing.ReasoningBudget,
                MaxOutput = overlay.MaxOutput ?? existing.MaxOutput,
                Temperature = overlay.Temperature ?? existing.Temperature,
                ContextWindow = overlay.ContextWindow ?? existing.ContextWindow,
                CapabilitiesOverride = overlay.CapabilitiesOverride
                    ?? existing.CapabilitiesOverride,
                // The API family selects one of the user provider's own URLs; a project override
                // would redirect the family this entry resolves to, so it stays user-owned.
                ApiFamily = existing.ApiFamily,
                // The prompt class is prompt text, not a limit or a route: a project may set it,
                // like the profile's own description (ADR-0048 decision 3).
                PromptClass = overlay.PromptClass ?? existing.PromptClass,
            };

    private static void EnsureProjectLimitDoesNotRise(
        string path,
        string profile,
        string field,
        int? user,
        int? project
    )
    {
        if (user is int userLimit && project is int projectLimit && projectLimit > userLimit)
        {
            throw ProjectProblem(
                path,
                $"profiles.{profile}.{field} cannot raise the user limit {userLimit}"
            );
        }
    }

    private static (int Output, int? Spill, int? ReadWindow) MergeOutputLimits(
        AgentSettings user,
        AgentSettings project,
        string path
    )
    {
        if (!TryReadProjectSection(path, "output", out JsonElement output))
        {
            return (user.ToolOutputLimit, user.SpillThresholdTokens, user.ReadWindowLines);
        }

        int outputLimit = user.ToolOutputLimit;
        int? spillThreshold = user.SpillThresholdTokens;
        int? readWindowLines = user.ReadWindowLines;
        foreach (JsonProperty property in output.EnumerateObject())
        {
            int value = property.Value.GetInt32();
            switch (property.Name)
            {
                case "toolResultLimit":
                    if (value > user.ToolOutputLimit)
                    {
                        throw ProjectProblem(
                            path,
                            "output.toolResultLimit cannot raise the user limit"
                        );
                    }

                    outputLimit = project.ToolOutputLimit;
                    break;
                case "spillThresholdTokens":
                    if (value > (user.SpillThresholdTokens ?? RunSizes.FloorSpillThresholdTokens))
                    {
                        throw ProjectProblem(
                            path,
                            "output.spillThresholdTokens cannot raise the user limit"
                        );
                    }

                    spillThreshold = project.SpillThresholdTokens;
                    break;
                case "readWindowLines":
                    if (value > (user.ReadWindowLines ?? RunSizes.FloorReadWindowLines))
                    {
                        throw ProjectProblem(
                            path,
                            "output.readWindowLines cannot raise the user limit"
                        );
                    }

                    readWindowLines = project.ReadWindowLines;
                    break;
            }
        }

        return (outputLimit, spillThreshold, readWindowLines);
    }

    private static SubagentLimits MergeSubagentLimits(
        SubagentLimits user,
        SubagentLimits project,
        string path
    )
    {
        if (!TryReadProjectSection(path, "subagents", out JsonElement section))
        {
            return user;
        }

        foreach (JsonProperty property in section.EnumerateObject())
        {
            switch (property.Name)
            {
                case "concurrency":
                    EnsureNotRaised(
                        path,
                        "subagents.concurrency",
                        user.Concurrency,
                        project.Concurrency
                    );
                    break;
                case "tokenBudget":
                    EnsureNotRaised(
                        path,
                        "subagents.tokenBudget",
                        user.TokenBudget,
                        project.TokenBudget
                    );
                    break;
                case "treeTokenBudget":
                    EnsureNotRaised(
                        path,
                        "subagents.treeTokenBudget",
                        user.TreeTokenBudget,
                        project.TreeTokenBudget
                    );
                    break;
            }
        }

        return new SubagentLimits(
            section.TryGetProperty("concurrency", out _) ? project.Concurrency : user.Concurrency,
            section.TryGetProperty("tokenBudget", out _) ? project.TokenBudget : user.TokenBudget,
            section.TryGetProperty("treeTokenBudget", out _)
                ? project.TreeTokenBudget
                : user.TreeTokenBudget
        );
    }

    private static void EnsureNotRaised<T>(string path, string field, T? user, T? project)
        where T : struct, IComparable<T>
    {
        if (
            user is T userLimit
            && (project is not T projectLimit || projectLimit.CompareTo(userLimit) > 0)
        )
        {
            throw ProjectProblem(path, $"{field} cannot raise the user limit");
        }
    }

    private static bool TryReadProjectSection(string path, string name, out JsonElement section)
    {
        using JsonDocument document = JsonDocument.Parse(File.ReadAllText(path));
        if (document.RootElement.TryGetProperty(name, out JsonElement value))
        {
            section = value.Clone();
            return true;
        }

        section = default;
        return false;
    }

    private static InvalidDataException ProjectProblem(string path, string problem) =>
        new($"Invalid project settings in '{path}': {problem}. No settings were applied.");
}

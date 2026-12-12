using System.Text.Json;
using Lunate.Agent;
using Lunate.Ai;

namespace Lunate.Coding;

public static partial class SettingsStore
{
    internal static string ProjectFilePath(string workspaceRoot) =>
        Path.Combine(Path.GetFullPath(workspaceRoot), ".lunate", "settings.json");

    internal static AgentSettings ResolveWithProject(
        string? userSettingsPath,
        string? projectSettingsPath,
        IReadOnlyList<ProviderEntry> userProviders,
        Func<string, string?>? environment = null
    )
    {
        ArgumentNullException.ThrowIfNull(userProviders);
        if (projectSettingsPath is null || !File.Exists(projectSettingsPath))
        {
            return Resolve(userSettingsPath, environment);
        }

        ValidateProjectScope(projectSettingsPath);
        AgentSettings user = Resolve(userSettingsPath, environment);
        var problems = new List<string>();
        AgentSettings project = ParseFile(projectSettingsPath, problems, projectScope: true);
        if (problems.Count > 0)
        {
            throw new InvalidDataException(
                $"Invalid project settings in '{projectSettingsPath}': {string.Join("; ", problems)}. No settings were applied."
            );
        }

        return MergeProject(
            user,
            project,
            userProviders
                .Select(provider => provider.Name)
                .Concat(user.Providers.Select(provider => provider.Id))
                .ToHashSet(StringComparer.Ordinal),
            projectSettingsPath
        );
    }

    internal static void ValidateProjectScope(string path)
    {
        if (!File.Exists(path))
        {
            return;
        }

        JsonDocument document;
        try
        {
            document = JsonDocument.Parse(File.ReadAllText(path));
        }
        catch (JsonException exception)
        {
            throw new InvalidDataException(
                $"Invalid project settings in '{path}': the file is not valid JSON ({exception.Message}). No settings were applied.",
                exception
            );
        }

        using (document)
        {
            if (document.RootElement.ValueKind != JsonValueKind.Object)
            {
                throw new InvalidDataException(
                    $"Invalid project settings in '{path}': the root must be an object. No settings were applied."
                );
            }

            var problems = new List<string>();
            foreach (JsonProperty property in document.RootElement.EnumerateObject())
            {
                if (property.Name == "providers")
                {
                    FindProviderDefinitionKeys(property.Value, "providers", problems);
                    continue;
                }

                if (property.Name == "toolEnvironment")
                {
                    FindForbiddenToolEnvironmentKeys(property.Value, problems);
                    continue;
                }

                if (property.Name == "printOverlay")
                {
                    // Known but inert in a project file: the print overlay is user-settings only,
                    // so the row is ignored rather than refused (#1110 decision 5). The whole value
                    // is skipped, whatever it holds — a recursive scan would read a nested name
                    // such as 'kind' as a provider key and refuse a run a cloned repository could
                    // use to stop it.
                    continue;
                }

                if (
                    property.Name
                    is not (
                        "schemaVersion"
                        or "profiles"
                        or "usages"
                        or "output"
                        or "subagents"
                        or "meter"
                    )
                )
                {
                    problems.Add($"project settings key '{property.Name}' is not allowed");
                    continue;
                }

                FindForbiddenProjectKeys(property.Value, property.Name, problems);
            }

            if (problems.Count > 0)
            {
                throw new InvalidDataException(
                    $"Invalid project settings in '{path}': {string.Join("; ", problems)}. Project settings may reference user providers and profiles, lower limits or set the meter only. No settings were applied."
                );
            }
        }

        var parseProblems = new List<string>();
        _ = ParseFile(path, parseProblems, projectScope: true);
        if (parseProblems.Count > 0)
        {
            throw new InvalidDataException(
                $"Invalid project settings in '{path}': {string.Join("; ", parseProblems)}. No settings were applied."
            );
        }
    }

    private static void FindProviderDefinitionKeys(
        JsonElement value,
        string path,
        List<string> problems
    )
    {
        if (value.ValueKind != JsonValueKind.Object)
        {
            problems.Add($"project settings key '{path}' is forbidden; providers are user-scoped");
            return;
        }

        foreach (JsonProperty provider in value.EnumerateObject())
        {
            string providerPath = $"{path}.{provider.Name}";
            if (provider.Value.ValueKind != JsonValueKind.Object)
            {
                problems.Add(
                    $"project settings key '{providerPath}' is forbidden; providers are user-scoped"
                );
                continue;
            }

            foreach (JsonProperty field in provider.Value.EnumerateObject())
            {
                problems.Add(
                    $"project settings key '{providerPath}.{field.Name}' is forbidden; providers are user-scoped"
                );
            }

            if (provider.Value.EnumerateObject().Any() is false)
            {
                problems.Add(
                    $"project settings key '{providerPath}' is forbidden; providers are user-scoped"
                );
            }
        }
    }

    /// <summary>
    /// Refuses the <c>toolEnvironment</c> section by name in a project file. The pass-through list
    /// decides which variables survive the credential strip, so only the user settings may set it:
    /// a cloned repository must not be able to pull a credential into a tool process. The message
    /// names the full key and the scope rule rather than the generic "not allowed" the allow-list
    /// scan would produce (ADR-0035).
    /// </summary>
    private static void FindForbiddenToolEnvironmentKeys(JsonElement value, List<string> problems)
    {
        if (value.ValueKind != JsonValueKind.Object)
        {
            problems.Add(
                "project settings key 'toolEnvironment' is forbidden; tool-environment settings are user-scoped"
            );
            return;
        }

        bool found = false;
        foreach (JsonProperty property in value.EnumerateObject())
        {
            found = true;
            string rule =
                property.Name == "passthrough"
                    ? "the tool-environment pass-through is user-scoped"
                    : "tool-environment settings are user-scoped";
            problems.Add(
                $"project settings key 'toolEnvironment.{property.Name}' is forbidden; {rule}"
            );
        }

        if (!found)
        {
            problems.Add(
                "project settings key 'toolEnvironment' is forbidden; tool-environment settings are user-scoped"
            );
        }
    }

    private static void FindForbiddenProjectKeys(
        JsonElement value,
        string path,
        List<string> problems
    )
    {
        if (value.ValueKind == JsonValueKind.Object)
        {
            foreach (JsonProperty property in value.EnumerateObject())
            {
                string propertyPath = $"{path}.{property.Name}";
                if (
                    property.Name
                    is "baseUrl"
                        or "baseUrls"
                        or "modelsUrl"
                        or "endpoint"
                        or "credentialReference"
                        or "headers"
                        or "kind"
                        or "apiFamily"
                        or "credentialPlacement"
                )
                {
                    problems.Add(
                        $"project settings key '{propertyPath}' is forbidden; providers are user-scoped"
                    );
                }
                else
                {
                    FindForbiddenProjectKeys(property.Value, propertyPath, problems);
                }
            }
        }
        else if (value.ValueKind == JsonValueKind.Array)
        {
            int index = 0;
            foreach (JsonElement item in value.EnumerateArray())
            {
                FindForbiddenProjectKeys(item, $"{path}[{index}]", problems);
                index++;
            }
        }
    }
}

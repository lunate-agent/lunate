using System.Runtime.InteropServices;
using System.Text.Json;
using Lunate.Agent;
using Lunate.Ai;
using Lunate.TestSupport;

namespace Lunate.Coding.Tests;

/// <summary>
/// The tool fact of <c>lunate doctor</c>: the four names a <c>-p</c> run offers, and every configured
/// name it does not, each with the reason — the print mode's reason for a name whose usage resolves
/// here but the mode withholds, the run's own reason for a name that cannot register at all. A name
/// the run does not offer is never reported as offered.
/// </summary>
public sealed class DoctorToolOfferTests
{
    private const string OfferedLine = "tools: ";

    [Fact]
    public void A_semantic_search_without_an_embeddings_profile_is_reported_not_offered()
    {
        using var fixture = new Fixture(
            """
            {
              "schemaVersion": 2,
              "model": "gpt-4.1",
              "tools": { "extra": ["grep", "semantic_search"] }
            }
            """
        );

        Result text = fixture.Run();
        Result json = fixture.Run("--json");

        Assert.Equal(DoctorCommand.ExitOk, text.ExitCode);
        Assert.Equal(["read", "write", "edit", "bash"], Offered(text));
        // grep is configured and the mode withholds it; semantic_search keeps the run's own reason
        // because its embeddings usage does not resolve, before the mode withholds it.
        string[] notices = NotOffered(text);
        Assert.Equal(2, notices.Length);
        Assert.StartsWith(
            "grep (the print mode withholds 'grep'",
            notices[0],
            StringComparison.Ordinal
        );
        Assert.StartsWith("semantic_search (", notices[1], StringComparison.Ordinal);
        Assert.Contains("usages.embeddings", notices[1], StringComparison.Ordinal);
        Assert.Contains("health: healthy", text.Output, StringComparison.Ordinal);

        using JsonDocument document = JsonDocument.Parse(json.Output);
        JsonElement root = document.RootElement;
        Assert.DoesNotContain(
            "semantic_search",
            root.GetProperty("tools").EnumerateArray().Select(name => name.GetString())
        );
        JsonElement withheld = root.GetProperty("toolsNotOffered")
            .EnumerateArray()
            .Single(entry => entry.GetProperty("name").GetString() == "semantic_search");
        Assert.Contains(
            "usages.embeddings",
            withheld.GetProperty("reason").GetString(),
            StringComparison.Ordinal
        );
        Assert.True(root.GetProperty("healthy").GetBoolean());
        Assert.Empty(root.GetProperty("problems").EnumerateArray());
    }

    [Fact]
    public void An_embeddings_profile_that_does_not_resolve_is_reported_not_offered()
    {
        using var fixture = new Fixture(
            """
            {
              "schemaVersion": 2,
              "model": "gpt-4.1",
              "usages": { "embeddings": "missing-profile" },
              "tools": { "extra": ["semantic_search"] }
            }
            """
        );

        Result result = fixture.Run();

        Assert.Equal(DoctorCommand.ExitOk, result.ExitCode);
        Assert.DoesNotContain("semantic_search", Offered(result), StringComparer.Ordinal);
        string notice = Assert.Single(NotOffered(result));
        Assert.Contains("missing-profile", notice, StringComparison.Ordinal);
        Assert.Contains("health: healthy", result.Output, StringComparison.Ordinal);
    }

    [Fact]
    public void A_resolvable_embeddings_profile_is_still_withheld_by_the_mode()
    {
        using var fixture = new Fixture(
            """
            {
              "schemaVersion": 2,
              "model": "gpt-4.1",
              "profiles": {
                "embed": {
                  "provider": "bench-openrouter",
                  "model": "openrouter/openai/text-embedding-3-small"
                }
              },
              "usages": { "embeddings": "embed" },
              "tools": { "extra": ["grep", "semantic_search"] }
            }
            """,
            providers: EvalFixture("providers.json"),
            models: EvalFixture("models.json"),
            environment: name =>
                name == "OPENROUTER_API_KEY" ? "test-key" : DefaultEnvironment(name)
        );

        Result result = fixture.Run("--json");

        Assert.Equal(DoctorCommand.ExitOk, result.ExitCode);
        using JsonDocument document = JsonDocument.Parse(result.Output);
        JsonElement root = document.RootElement;
        Assert.Equal(
            ["read", "write", "edit", "bash"],
            root.GetProperty("tools")
                .EnumerateArray()
                .Select(name => name.GetString() ?? string.Empty)
        );
        // The usage resolves here, so both configured names carry the mode's reason, not a
        // resolution failure.
        string[] reasons =
        [
            .. root.GetProperty("toolsNotOffered")
                .EnumerateArray()
                .Select(entry => entry.GetProperty("reason").GetString() ?? string.Empty),
        ];
        Assert.Equal(2, reasons.Length);
        Assert.All(reasons, reason =>
            Assert.Contains("the print mode withholds", reason, StringComparison.Ordinal)
        );
    }

    [Fact]
    public void A_resolvable_embeddings_profile_without_its_credential_is_reported_not_offered()
    {
        using var fixture = new Fixture(
            """
            {
              "schemaVersion": 2,
              "model": "gpt-4.1",
              "profiles": {
                "embed": {
                  "provider": "bench-openrouter",
                  "model": "openrouter/openai/text-embedding-3-small"
                }
              },
              "usages": { "embeddings": "embed" },
              "tools": { "extra": ["grep", "semantic_search"] }
            }
            """,
            providers: EvalFixture("providers.json"),
            models: EvalFixture("models.json")
        );

        Result result = fixture.Run("--json");

        Assert.Equal(DoctorCommand.ExitOk, result.ExitCode);
        using JsonDocument document = JsonDocument.Parse(result.Output);
        JsonElement root = document.RootElement;
        Assert.DoesNotContain(
            "semantic_search",
            root.GetProperty("tools").EnumerateArray().Select(name => name.GetString())
        );
        JsonElement withheld = root.GetProperty("toolsNotOffered")
            .EnumerateArray()
            .Single(entry => entry.GetProperty("name").GetString() == "semantic_search");
        Assert.Contains(
            "OPENROUTER_API_KEY",
            withheld.GetProperty("reason").GetString(),
            StringComparison.Ordinal
        );
        Assert.True(root.GetProperty("healthy").GetBoolean());
    }

    [Fact]
    public void A_bound_image_usage_is_reported_not_offered_and_the_mode_is_the_reason()
    {
        using var fixture = new Fixture(
            """
            {
              "schemaVersion": 2,
              "model": "gpt-4.1",
              "usages": { "image": "picture" }
            }
            """
        );

        Result result = fixture.Run();

        Assert.Equal(DoctorCommand.ExitOk, result.ExitCode);
        Assert.DoesNotContain(DoctorTools.GenerateImage, Offered(result), StringComparer.Ordinal);
        // The mode withholds the image tool whatever the profile resolves to, so the mode's reason
        // is the one the report gives.
        string notice = Assert.Single(NotOffered(result));
        Assert.StartsWith(DoctorTools.GenerateImage, notice, StringComparison.Ordinal);
        Assert.Contains("the print mode withholds", notice, StringComparison.Ordinal);
    }

    [Fact]
    public void A_resolvable_image_profile_is_still_withheld_by_the_mode()
    {
        using var fixture = new Fixture(
            """
            {
              "schemaVersion": 2,
              "model": "gpt-4.1",
              "profiles": {
                "picture": { "provider": "openai", "model": "gpt-image-1" }
              },
              "usages": { "image": "picture" }
            }
            """,
            providers: OpenAiProvider,
            models: ImageModels
        );

        Result result = fixture.Run();

        Assert.Equal(DoctorCommand.ExitOk, result.ExitCode);
        Assert.DoesNotContain(DoctorTools.GenerateImage, Offered(result), StringComparer.Ordinal);
        string notice = Assert.Single(NotOffered(result));
        Assert.StartsWith(DoctorTools.GenerateImage, notice, StringComparison.Ordinal);
        Assert.Contains("the print mode withholds", notice, StringComparison.Ordinal);
    }

    [Fact]
    public void An_enabled_decide_tool_without_a_decision_profile_is_still_withheld_by_the_mode()
    {
        using var fixture = new Fixture(
            """
            {
              "schemaVersion": 2,
              "model": "gpt-4.1",
              "decisions": { "tool": "on" }
            }
            """
        );

        Result result = fixture.Run();

        Assert.Equal(DoctorCommand.ExitOk, result.ExitCode);
        Assert.DoesNotContain(DoctorTools.Decide, Offered(result), StringComparer.Ordinal);
        string notice = Assert.Single(NotOffered(result));
        Assert.StartsWith(DoctorTools.Decide, notice, StringComparison.Ordinal);
        Assert.Contains("the print mode withholds", notice, StringComparison.Ordinal);
    }

    [Fact]
    public void An_enabled_decide_tool_with_a_resolved_profile_is_still_withheld_by_the_mode()
    {
        using var fixture = new Fixture(
            """
            {
              "schemaVersion": 2,
              "model": "gpt-4.1",
              "profiles": {
                "decider": { "provider": "openai", "model": "gpt-4.1" }
              },
              "decisions": { "tool": "on", "profile": "decider" }
            }
            """,
            providers: OpenAiProvider
        );

        Result result = fixture.Run();

        Assert.Equal(DoctorCommand.ExitOk, result.ExitCode);
        Assert.Equal(["read", "write", "edit", "bash"], Offered(result));
        Assert.DoesNotContain(DoctorTools.Decide, Offered(result), StringComparer.Ordinal);
        string notice = Assert.Single(NotOffered(result));
        Assert.StartsWith(DoctorTools.Decide, notice, StringComparison.Ordinal);
        Assert.Contains("the print mode withholds", notice, StringComparison.Ordinal);
    }

    private const string OpenAiProvider = """
        {
          "schemaVersion": 1,
          "providers": [
            {
              "name": "openai",
              "kind": "openai",
              "baseUrl": "https://api.openai.com/v1",
              "credentialReference": "env:OPENAI_API_KEY"
            }
          ]
        }
        """;

    private const string ImageModels = """
        {
          "schemaVersion": 2,
          "models": [
            {
              "id": "gpt-image-1",
              "provider": "openai",
              "contextWindow": 0,
              "supportsTools": false,
              "apiFamily": "openai-chat",
              "capabilities": { "outputModalities": ["image"] }
            }
          ]
        }
        """;

    private static string EvalFixture(string name) =>
        File.ReadAllText(
            Path.Combine(
                RepositoryRoot.Find(),
                "tests",
                "fixtures",
                "eval",
                "semantic-search-on",
                name
            )
        );

    private static string[] Offered(Result result) =>
        result
            .Output.Split('\n')
            .Single(line => line.StartsWith(OfferedLine, StringComparison.Ordinal))[
                OfferedLine.Length..
            ]
            .TrimEnd('\r')
            .Split(", ", StringSplitOptions.RemoveEmptyEntries);

    private static string[] NotOffered(Result result) =>
        [
            .. result
                .Output.Split('\n')
                .Where(line => line.StartsWith("tools not offered: ", StringComparison.Ordinal))
                .Select(line => line["tools not offered: ".Length..].TrimEnd('\r')),
        ];

    private sealed record Result(int ExitCode, string Output, string Errors);

    private sealed class Fixture : IDisposable
    {
        private readonly DoctorSeams _seams;

        internal Fixture(
            string settings,
            string? providers = null,
            string? models = null,
            Func<string, string?>? environment = null
        )
        {
            Root = Path.Combine(
                Path.GetTempPath(),
                "lunate-doctor-tool-tests",
                Guid.NewGuid().ToString("N")
            );
            Directory.CreateDirectory(Root);
            File.WriteAllText(Path.Combine(Root, "settings.json"), settings);
            if (providers is not null)
            {
                File.WriteAllText(Path.Combine(Root, "providers.json"), providers);
            }

            if (models is not null)
            {
                File.WriteAllText(Path.Combine(Root, "models.json"), models);
            }

            _seams = new DoctorSeams
            {
                StatePath = Root,
                ModelsPath = Path.Combine(Root, "models.json"),
                UpdateCheckCachePath = Path.Combine(Root, "update-check.json"),
                Environment = environment ?? DefaultEnvironment,
                ProcessPath = "/home/u/.local/bin/lunate",
                BaseDirectory = "/home/u/.local/bin",
                IsWindows = false,
                OsDescription = "macOS 15.0",
                Architecture = Architecture.Arm64,
                IsInteractive = false,
                ExecutableAvailable = _ => false,
                Clock = () => new DateTimeOffset(2026, 11, 22, 12, 0, 0, TimeSpan.Zero),
                Version = "0.6.0-test",
                BashGuardTarget = new GuardTarget(
                    Root,
                    Path.Combine(Root, "auth.json"),
                    Path.Combine(Root, "bin"),
                    Root
                ),
                BashGuardProbe = Fake.Unix(platform: GuardPlatform.Linux, bwrap: "/usr/bin/bwrap"),
                Shell = new ResolvedShell(ShellKind.Bash, "/bin/bash", "bash", ["-c"]),
                WorkingDirectory = Root,
            };
        }

        internal string Root { get; }

        internal Result Run(params string[] args)
        {
            using var output = new StringWriter();
            using var errors = new StringWriter();
            int exit = DoctorCommand.Run(args, output, errors, _seams);
            return new Result(exit, output.ToString(), errors.ToString());
        }

        public void Dispose()
        {
            try
            {
                Directory.Delete(Root, recursive: true);
            }
            catch (IOException) { }
            catch (UnauthorizedAccessException) { }
        }
    }

    private static string? DefaultEnvironment(string name) =>
        name switch
        {
            "TERM" => "xterm-256color",
            "LANG" => "en_US.UTF-8",
            "PATH" => "/usr/bin",
            _ => null,
        };
}

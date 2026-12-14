using System.Runtime.InteropServices;
using System.Text.Json;
using Lunate.Agent;
using Lunate.Ai;
using Lunate.Tui;

namespace Lunate.Coding.Tests;

/// <summary>
/// The <c>lunate doctor [--json]</c> report: one offline view of the facts a bug report needs, a
/// credential reported only as present/absent, required-path health, and the documented JSON shape.
/// Each case supplies its own state directory, environment, terminal facts, process path and
/// update-check cache, so no test depends on the machine running it.
/// </summary>
public sealed class DoctorCommandTests
{
    private const string Secret = "sk-doctor-secret";
    private const string Settings = """{"schemaVersion":2,"model":"gpt-4.1"}""";
    private static readonly DateTimeOffset Now = new(2026, 11, 22, 12, 0, 0, TimeSpan.Zero);

    [Fact]
    public void The_human_report_prints_every_fact_and_exits_zero_when_the_paths_exist()
    {
        using var fixture = new Fixture();

        Result result = fixture.Run();

        Assert.Equal(DoctorCommand.ExitOk, result.ExitCode);
        Assert.Empty(result.Errors);
        string output = result.Output;
        Assert.Contains("version: ", output, StringComparison.Ordinal);
        Assert.Contains("os: macOS 15.0", output, StringComparison.Ordinal);
        Assert.Contains("architecture: Arm64", output, StringComparison.Ordinal);
        Assert.Contains("install channel: self-contained", output, StringComparison.Ordinal);
        Assert.Contains(
            $"config: {fixture.SettingsPath} (present)",
            output,
            StringComparison.Ordinal
        );
        Assert.Contains($"state: {fixture.Root} (present)", output, StringComparison.Ordinal);
        Assert.Contains("provider: openai", output, StringComparison.Ordinal);
        Assert.Contains("model: gpt-4.1", output, StringComparison.Ordinal);
        Assert.Contains("credential: present (stored)", output, StringComparison.Ordinal);
        Assert.Contains("docker present, podman absent", output, StringComparison.Ordinal);
        Assert.Contains("update check: latest 0.6.1", output, StringComparison.Ordinal);
        Assert.Contains("health: healthy", output, StringComparison.Ordinal);
    }

    [Fact]
    public void A_seeded_key_never_appears_in_the_text_or_json_output()
    {
        using var fixture = new Fixture();

        Result text = fixture.Run();
        Result json = fixture.Run("--json");

        Assert.DoesNotContain(Secret, text.Output, StringComparison.Ordinal);
        Assert.DoesNotContain(Secret, text.Errors, StringComparison.Ordinal);
        Assert.DoesNotContain(Secret, json.Output, StringComparison.Ordinal);
        Assert.DoesNotContain(Secret, json.Errors, StringComparison.Ordinal);
        Assert.Contains("credential: present", text.Output, StringComparison.Ordinal);
        Assert.False(
            File.Exists(Path.Combine(fixture.Root, "providers.json")),
            "doctor must not migrate providers.json"
        );
        using JsonDocument document = JsonDocument.Parse(json.Output);
        Assert.Equal(
            "present",
            document.RootElement.GetProperty("credential").GetProperty("state").GetString()
        );
    }

    [Fact]
    public void Credential_state_serializes_only_present_or_absent()
    {
        using var fixture = new Fixture();
        DoctorReport report = DoctorReport.Collect(fixture.Seams);

        foreach (
            DoctorCredential credential in new DoctorCredential[]
            {
                new CredentialAbsent(),
                new CredentialPresent("stored"),
            }
        )
        {
            string state = credential switch
            {
                CredentialAbsent => "absent",
                CredentialPresent => "present",
                _ => throw new ArgumentOutOfRangeException(nameof(credential), credential, null),
            };
            string expectedText = credential is CredentialPresent present
                ? $"present ({present.Source})"
                : "absent";
            DoctorReport withCredential = report with { Credential = credential };

            using var text = new StringWriter();
            DoctorView.WriteText(withCredential, text);
            using var json = new StringWriter();
            DoctorView.WriteJson(withCredential, json);

            Assert.Contains(
                $"credential: {expectedText}",
                text.ToString(),
                StringComparison.Ordinal
            );
            using JsonDocument document = JsonDocument.Parse(json.ToString());
            Assert.Equal(
                state,
                document.RootElement.GetProperty("credential").GetProperty("state").GetString()
            );
        }
    }

    [Fact]
    public void Doctor_reports_only_supported_guard_probe_states()
    {
        using var fixture = new Fixture();
        DoctorReport report = DoctorReport.Collect(fixture.Seams);

        foreach (GuardProbeState state in Enum.GetValues<GuardProbeState>())
        {
            string expected = state switch
            {
                GuardProbeState.NotRun => "not run",
                GuardProbeState.Success => "success",
                GuardProbeState.Failure => "failure",
                _ => throw new ArgumentOutOfRangeException(nameof(state), state, null),
            };
            DoctorReport withGuard = report with
            {
                BashGuard = new DoctorGuard(
                    new BashGuardStatus("bwrap", state, Enabled: true),
                    Notice: null
                ),
            };

            using var text = new StringWriter();
            DoctorView.WriteText(withGuard, text);
            using var json = new StringWriter();
            DoctorView.WriteJson(withGuard, json);

            Assert.Contains(
                $"bash guard: bwrap; probe: {expected}",
                text.ToString(),
                StringComparison.Ordinal
            );
            using JsonDocument document = JsonDocument.Parse(json.ToString());
            Assert.Equal(
                expected,
                document.RootElement.GetProperty("bashGuard").GetProperty("probe").GetString()
            );
        }
    }

    [Fact]
    public void Missing_required_paths_exit_one_and_name_the_path()
    {
        using var temp = new TempDirectory();
        string missing = temp.File("does-not-exist");
        var seams = BaseSeams(missing);

        Result result = Run(seams);

        Assert.Equal(DoctorCommand.ExitFailure, result.ExitCode);
        Assert.Contains(
            $"state path {missing} is missing",
            result.Output,
            StringComparison.Ordinal
        );
        Assert.Contains(
            $"config path {Path.Combine(missing, "settings.json")} is missing",
            result.Output,
            StringComparison.Ordinal
        );
        Assert.Contains("health: unhealthy", result.Output, StringComparison.Ordinal);
    }

    [Fact]
    public void An_unreadable_settings_file_exits_one_and_names_the_error()
    {
        using var temp = new TempDirectory();
        string state = temp.File("state");
        Directory.CreateDirectory(state);
        File.WriteAllText(Path.Combine(state, "settings.json"), "{ not json");
        var seams = BaseSeams(state);

        Result result = Run(seams);

        Assert.Equal(DoctorCommand.ExitFailure, result.ExitCode);
        Assert.Contains("Invalid settings in", result.Output, StringComparison.Ordinal);
        Assert.Contains("health: unhealthy", result.Output, StringComparison.Ordinal);
    }

    [Fact]
    public void The_json_report_carries_every_documented_field_and_the_no_cache_answer()
    {
        using var fixture = new Fixture(updateCache: false);

        Result result = fixture.Run("--json");

        Assert.Equal(DoctorCommand.ExitOk, result.ExitCode);
        using JsonDocument document = JsonDocument.Parse(result.Output);
        JsonElement root = document.RootElement;
        foreach (
            string property in new[]
            {
                "version",
                "os",
                "architecture",
                "installChannel",
                "config",
                "state",
                "home",
                "provider",
                "model",
                "credential",
                "containerEngines",
                "bashGuard",
                "tools",
                "toolsNotOffered",
                "terminal",
                "updateCheck",
                "healthy",
                "problems",
            }
        )
        {
            Assert.True(root.TryGetProperty(property, out _), $"missing '{property}'");
        }

        JsonElement update = root.GetProperty("updateCheck");
        Assert.Equal(JsonValueKind.Null, update.GetProperty("checkedAt").ValueKind);
        Assert.Equal(JsonValueKind.Null, update.GetProperty("latestVersion").ValueKind);
        Assert.Equal(JsonValueKind.Null, update.GetProperty("changelogUrl").ValueKind);
        Assert.False(update.GetProperty("fresh").GetBoolean());
        Assert.True(root.GetProperty("healthy").GetBoolean());
        Assert.Empty(root.GetProperty("problems").EnumerateArray());
        Assert.False(
            File.Exists(Path.Combine(fixture.Root, "update-check.json")),
            "doctor must not consume the daily update-check request"
        );
    }

    [Theory]
    [InlineData("/home/u/.dotnet/tools/lunate", "dotnet tool")]
    [InlineData("/home/u/.local/bin/lunate", "self-contained")]
    [InlineData("/opt/homebrew/Cellar/lunate/0.5.0/bin/lunate", "Homebrew")]
    [InlineData("C:\\Users\\u\\scoop\\apps\\lunate\\current\\lunate.exe", "Scoop")]
    public void The_install_channel_is_read_from_the_executable_path(string path, string expected)
    {
        Assert.Equal(expected, InstallChannelDetector.Detect(path, baseDirectory: null));
    }

    [Fact]
    public void The_report_names_the_bound_home_the_guard_and_the_offered_tools()
    {
        using var fixture = new Fixture(
            settings: """{"schemaVersion":2,"model":"gpt-4.1","tools":{"extra":["grep"]}}"""
        );

        Result result = fixture.Run();

        Assert.Equal(DoctorCommand.ExitOk, result.ExitCode);
        Assert.Contains($"home: {fixture.Root} (default)", result.Output, StringComparison.Ordinal);
        Assert.Contains(
            "bash guard: bwrap; probe: success",
            result.Output,
            StringComparison.Ordinal
        );
        Assert.DoesNotContain("notice:", result.Output, StringComparison.Ordinal);
        Assert.Contains("tools: read, write, edit, bash", result.Output, StringComparison.Ordinal);
        // grep is configured, so the run composes it and the mode then withholds it: doctor
        // reports it as not offered with the mode's reason rather than claiming it.
        Assert.Contains(
            "tools not offered: grep (the print mode withholds 'grep'",
            result.Output,
            StringComparison.Ordinal
        );
    }

    [Fact]
    public void The_guard_probe_runs_once_and_its_result_is_the_reported_state()
    {
        using var fixture = new Fixture();
        GuardProbe fake = Fake.Unix(platform: GuardPlatform.Linux, bwrap: "/usr/bin/bwrap");
        int probeCalls = 0;
        GuardProbe probe = fake with
        {
            Run = (fileName, arguments) =>
            {
                probeCalls++;
                return fake.Run(fileName, arguments);
            },
        };

        Result result = Run(fixture.Seams with { BashGuardProbe = probe });

        Assert.Equal(DoctorCommand.ExitOk, result.ExitCode);
        Assert.Contains(
            "bash guard: bwrap; probe: success",
            result.Output,
            StringComparison.Ordinal
        );
        Assert.Equal(1, probeCalls);
    }

    [Fact]
    public void An_unavailable_guard_prints_the_notice_a_run_would_print()
    {
        using var fixture = new Fixture();

        Result result = Run(
            fixture.Seams with
            {
                BashGuardProbe = Fake.Unix(platform: GuardPlatform.Linux),
            }
        );

        Assert.Equal(DoctorCommand.ExitOk, result.ExitCode);
        Assert.Contains(
            "bash guard: none; probe: not run",
            result.Output,
            StringComparison.Ordinal
        );
        Assert.Contains(
            "notice: the bash guard is unavailable: bubblewrap was not found; "
                + "setpriv (Landlock) was not found; this command runs unconfined",
            result.Output,
            StringComparison.Ordinal
        );
        Assert.Contains("health: healthy", result.Output, StringComparison.Ordinal);
        Assert.DoesNotContain("problem:", result.Output, StringComparison.Ordinal);
    }

    [Fact]
    public void A_disabled_guard_is_not_probed()
    {
        using var fixture = new Fixture(
            settings: """{"schemaVersion":2,"model":"gpt-4.1","bashGuard":false}"""
        );
        GuardProbe fake = Fake.Unix(platform: GuardPlatform.Linux, bwrap: "/usr/bin/bwrap");
        int probeCalls = 0;
        GuardProbe probe = fake with
        {
            Run = (fileName, arguments) =>
            {
                probeCalls++;
                return fake.Run(fileName, arguments);
            },
        };

        Result result = Run(fixture.Seams with { BashGuardProbe = probe });

        Assert.Equal(DoctorCommand.ExitOk, result.ExitCode);
        Assert.Contains(
            "bash guard: none; probe: not run; disabled",
            result.Output,
            StringComparison.Ordinal
        );
        Assert.Equal(0, probeCalls);
    }

    [Fact]
    public void The_home_names_lunate_home_when_the_variable_supplied_the_root()
    {
        using var fixture = new Fixture(environment: name =>
            name == LunateHome.Variable ? "/tmp/bound-home" : DefaultEnvironment(name)
        );

        Result text = fixture.Run();
        Result json = fixture.Run("--json");

        Assert.Contains(
            $"home: {fixture.Root} ({LunateHome.Variable})",
            text.Output,
            StringComparison.Ordinal
        );
        using JsonDocument document = JsonDocument.Parse(json.Output);
        JsonElement home = document.RootElement.GetProperty("home");
        Assert.Equal(fixture.Root, home.GetProperty("path").GetString());
        Assert.Equal(LunateHome.Variable, home.GetProperty("variable").GetString());
    }

    [Fact]
    public void The_json_run_environment_fields_carry_the_guard_the_tools_and_the_home()
    {
        const string settings = """
            {
              "schemaVersion": 2,
              "model": "gpt-4.1",
              "tools": { "extra": ["grep"] }
            }
            """;
        using var fixture = new Fixture(settings: settings, environment: name =>
            name == LunateHome.Variable ? "/tmp/bound-home" : DefaultEnvironment(name)
        );

        Result result = fixture.Run("--json");

        Assert.Equal(DoctorCommand.ExitOk, result.ExitCode);
        using JsonDocument document = JsonDocument.Parse(result.Output);
        JsonElement root = document.RootElement;
        Assert.Equal(
            LunateHome.Variable,
            root.GetProperty("home").GetProperty("variable").GetString()
        );
        JsonElement guard = root.GetProperty("bashGuard");
        Assert.True(guard.GetProperty("enabled").GetBoolean());
        Assert.Equal("bwrap", guard.GetProperty("mechanism").GetString());
        Assert.Equal("success", guard.GetProperty("probe").GetString());
        Assert.Equal(JsonValueKind.Null, guard.GetProperty("notice").ValueKind);
        string[] tools =
        [
            .. root.GetProperty("tools")
                .EnumerateArray()
                .Select(name => name.GetString() ?? string.Empty),
        ];
        Assert.Contains("read", tools);
        Assert.DoesNotContain("grep", tools);
        Assert.Equal(
            ["grep"],
            root.GetProperty("toolsNotOffered")
                .EnumerateArray()
                .Select(refusal => refusal.GetProperty("name").GetString())
        );

        using var fallback = new Fixture(settings: settings);
        using JsonDocument fallbackDocument = JsonDocument.Parse(fallback.Run("--json").Output);
        Assert.Equal(
            JsonValueKind.Null,
            fallbackDocument.RootElement.GetProperty("home").GetProperty("variable").ValueKind
        );
    }

    [Fact]
    public void The_core_tool_table_matches_the_names_the_print_mode_factory_registers()
    {
        using var temp = new TempDirectory();
        ToolRegistry tools = HarnessFactory.CreateTools(
            new Workspace(temp.Root),
            withheld: PrintOverlay.Withholds
        );

        Assert.Equal(tools.Tools.Select(tool => tool.Name), DoctorTools.Core);
        DoctorToolPlan plan = DoctorTools.Plan(new AgentSettings(), DoctorModelSources.None);
        Assert.Equal(tools.Tools.Select(tool => tool.Name), plan.Offered);
        Assert.DoesNotContain("ask_user", plan.Offered, StringComparer.Ordinal);
        Assert.DoesNotContain("todo", plan.Offered, StringComparer.Ordinal);
        Assert.DoesNotContain("web_search", plan.Offered, StringComparer.Ordinal);
        Assert.DoesNotContain("web_fetch", plan.Offered, StringComparer.Ordinal);
        Assert.Empty(plan.NotOffered);
    }

    [Fact]
    public void The_offered_tools_are_the_four_and_a_configured_usage_is_not_offered()
    {
        var settings = new AgentSettings
        {
            Tools = new ToolsSettings { Extra = ["grep", "semantic_search", "bogus"] },
            Usages = new Dictionary<string, string>(StringComparer.Ordinal)
            {
                [ImageGenerationUsage.Usage] = "picture",
                [EmbeddingsUsage.Usage] = "vector",
            },
            Decisions = new DecisionsSettings { Tool = true },
        };

        DoctorToolPlan plan = DoctorTools.Plan(settings, DoctorModelSources.None);

        Assert.Equal(["read", "write", "edit", "bash"], plan.Offered);
        Assert.DoesNotContain("bogus", plan.Offered);
        Assert.DoesNotContain(DoctorTools.GenerateImage, plan.Offered);
        Assert.DoesNotContain(DoctorTools.Decide, plan.Offered);
        // The image tool, grep and semantic_search are configured, and the mode withholds them;
        // semantic_search keeps the run's own reason here because this environment cannot read the
        // model sources to resolve its embeddings profile; decide is configured but the mode
        // withholds it like every name outside the four.
        Assert.Equal(
            [DoctorTools.GenerateImage, "grep", OptionalTools.SemanticSearch, DoctorTools.Decide],
            plan.NotOffered.Select(refusal => refusal.Name)
        );
        Assert.Contains(
            "the print mode withholds 'generate_image'",
            plan.NotOffered[0].Reason,
            StringComparison.Ordinal
        );
        Assert.Contains(
            "the model sources could not be read",
            plan.NotOffered[2].Reason,
            StringComparison.Ordinal
        );
        Assert.Equal(plan.Offered.Count, plan.Offered.Distinct(StringComparer.Ordinal).Count());
    }

    [Fact]
    public void An_unknown_argument_is_a_usage_error_with_exit_two()
    {
        using var output = new StringWriter();
        using var errors = new StringWriter();

        int exitCode = DoctorCommand.Run(["--verbose"], output, errors);

        Assert.Equal(DoctorCommand.ExitUsage, exitCode);
        Assert.Equal(DoctorCommand.Usage + Environment.NewLine, errors.ToString());
        Assert.Empty(output.ToString());
    }

    [Fact]
    public void Cli_help_and_dispatch_name_the_doctor_command()
    {
        using var help = new StringWriter();
        Assert.Equal(
            0,
            Cli.Run(["--help"], help, TextWriter.Null, TestContext.Current.CancellationToken)
        );
        Assert.Contains("lunate doctor [--json]", help.ToString(), StringComparison.Ordinal);

        using var output = new StringWriter();
        using var errors = new StringWriter();
        Assert.Equal(
            DoctorCommand.ExitUsage,
            Cli.Run(["doctor", "--verbose"], output, errors, TestContext.Current.CancellationToken)
        );
        Assert.Equal(DoctorCommand.Usage + Environment.NewLine, errors.ToString());
    }

    private static Result Run(DoctorSeams seams)
    {
        using var output = new StringWriter();
        using var errors = new StringWriter();
        int exit = DoctorCommand.Run([], output, errors, seams);
        return new Result(exit, output.ToString(), errors.ToString());
    }

    private static DoctorSeams BaseSeams(string state, Func<string, string?>? environment = null) =>
        new()
        {
            StatePath = state,
            ModelsPath = Path.Combine(state, "models.json"),
            UpdateCheckCachePath = Path.Combine(state, "update-check.json"),
            Environment = environment ?? DefaultEnvironment,
            ProcessPath = "/home/u/.local/bin/lunate",
            BaseDirectory = "/home/u/.local/bin",
            IsWindows = false,
            OsDescription = "macOS 15.0",
            Architecture = Architecture.Arm64,
            IsInteractive = false,
            ExecutableAvailable = name => name == "docker",
            Clock = () => Now,
            Version = "0.6.0-test",
            BashGuardTarget = new GuardTarget(
                state,
                Path.Combine(state, "auth.json"),
                Path.Combine(state, "bin"),
                state
            ),
            BashGuardProbe = Fake.Unix(platform: GuardPlatform.Linux, bwrap: "/usr/bin/bwrap"),
            Shell = new ResolvedShell(ShellKind.Bash, "/bin/bash", "bash", ["-c"]),
            WorkingDirectory = state,
        };

    private static string? DefaultEnvironment(string name) =>
        name switch
        {
            "TERM" => "xterm-256color",
            "LANG" => "en_US.UTF-8",
            "PATH" => "/usr/bin",
            _ => null,
        };

    private sealed record Result(int ExitCode, string Output, string Errors);

    private sealed class Fixture : IDisposable
    {
        private readonly DoctorSeams _seams;

        internal Fixture(
            bool updateCache = true,
            string? settings = null,
            Func<string, string?>? environment = null
        )
        {
            Root = Path.Combine(
                Path.GetTempPath(),
                "lunate-doctor-tests",
                Guid.NewGuid().ToString("N")
            );
            Directory.CreateDirectory(Root);
            File.WriteAllText(SettingsPath, settings ?? Settings);
            File.WriteAllText(
                Path.Combine(Root, "auth.json"),
                "{\"schemaVersion\":1,\"keys\":{\"openai\":\"" + Secret + "\"}}"
            );
            string cachePath = Path.Combine(Root, "update-check.json");
            if (updateCache)
            {
                UpdateCheckCache.Write(
                    cachePath,
                    new UpdateCheckCache(
                        Now.AddHours(-1),
                        "0.6.1",
                        "https://example.test/CHANGELOG.md"
                    )
                );
            }

            _seams = BaseSeams(Root, environment);
        }

        internal string Root { get; }

        internal DoctorSeams Seams => _seams;

        internal string SettingsPath => Path.Combine(Root, "settings.json");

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
}

using Lunate.Agent;

namespace Lunate.Coding.Tests;

/// <summary>
/// Conditional registration of the optional search tools: off by default, additive, and never able
/// to shadow a core tool. The print-mode tests prove the resolved settings and launch list reach
/// the factory.
/// </summary>
public sealed class OptionalToolRegistrationTests
{
    [Fact]
    public void Nothing_is_registered_when_the_list_is_empty()
    {
        using var temp = new TempDirectory();

        ToolRegistry tools = HarnessFactory.CreateTools(new Workspace(temp.Root));

        Assert.Equal(CoreNames, Names(tools));
    }

    [Theory]
    [InlineData("grep")]
    [InlineData("find")]
    [InlineData("ls")]
    public void Each_name_registers_exactly_its_tool(string name)
    {
        using var temp = new TempDirectory();

        ToolRegistry tools = HarnessFactory.CreateTools(
            new Workspace(temp.Root),
            extraTools: [name]
        );

        Assert.Equal([.. CoreNames, name], Names(tools));
        Assert.Equal(ToolRisk.ReadOnly, tools.Find(name)!.Risk);
    }

    [Fact]
    public void Several_names_register_in_the_given_order()
    {
        using var temp = new TempDirectory();

        ToolRegistry tools = HarnessFactory.CreateTools(
            new Workspace(temp.Root),
            extraTools: ["grep", "ls"]
        );

        Assert.Equal([.. CoreNames, "grep", "ls"], Names(tools));
        Assert.Null(tools.Find("find"));
    }

    [Fact]
    public void An_extra_name_cannot_shadow_a_core_tool()
    {
        using var temp = new TempDirectory();

        ToolRegistry tools = HarnessFactory.CreateTools(
            new Workspace(temp.Root),
            extraTools: ["bash", "grep"]
        );

        Assert.Single(tools.Tools, tool => tool.Name == "bash");
        Assert.Equal(ToolRisk.Execute, tools.Find("bash")!.Risk);
        Assert.NotNull(tools.Find("grep"));
    }

    [Theory]
    [InlineData("web_search")]
    [InlineData("web_fetch")]
    public void An_extra_name_cannot_shadow_a_web_tool(string name)
    {
        using var temp = new TempDirectory();

        ToolRegistry tools = HarnessFactory.CreateTools(
            new Workspace(temp.Root),
            extraTools: [name]
        );

        Assert.Single(tools.Tools, tool => tool.Name == name);
        Assert.Equal(ToolRisk.Execute, tools.Find(name)!.Risk);
    }

    [Fact]
    public void The_todo_tool_is_a_core_name_and_cannot_be_an_extra()
    {
        string error = OptionalTools.Error("--extra-tools", "todo");

        Assert.Contains("core tool 'todo'", error, StringComparison.Ordinal);
    }

    [Fact]
    public void An_unknown_name_is_not_registered()
    {
        using var temp = new TempDirectory();

        ToolRegistry tools = HarnessFactory.CreateTools(
            new Workspace(temp.Root),
            extraTools: ["wat"]
        );

        Assert.Equal(CoreNames, Names(tools));
    }

    [Fact]
    public void Semantic_search_is_absent_when_no_embeddings_binding_resolves()
    {
        using var temp = new TempDirectory();

        ToolRegistry tools = HarnessFactory.CreateTools(
            new Workspace(temp.Root),
            extraTools: [OptionalTools.SemanticSearch],
            embeddings: () => null
        );

        Assert.Equal(CoreNames, Names(tools));
    }

    [Fact]
    public void The_embeddings_usage_is_never_resolved_while_the_tool_is_not_enabled()
    {
        using var temp = new TempDirectory();
        int resolutions = 0;

        ToolRegistry tools = HarnessFactory.CreateTools(
            new Workspace(temp.Root),
            extraTools: ["grep"],
            embeddings: () =>
            {
                resolutions++;
                return null;
            }
        );

        Assert.Equal(0, resolutions);
        Assert.Null(tools.Find(OptionalTools.SemanticSearch));
    }

    [Fact]
    public async Task A_run_that_does_not_enable_the_tool_stays_silent_about_it()
    {
        using var temp = new TempDirectory();
        File.WriteAllText(
            temp.File("settings.json"),
            """
            {
              "schemaVersion": 2
            }
            """
        );
        var client = new ScriptedChatClient().Enqueue(Scripts.Text("ok"), Scripts.Stop());
        PrintModeOptions options = PrintModeTestSupport.BaseOptions(
            temp,
            new FakeChatClientFactory(client)
        ) with
        {
            Prompt = "Hi",
        };

        (int exitCode, _, string errors) = await PrintModeTestSupport.RunAsync(options);

        Assert.Equal(0, exitCode);
        Assert.DoesNotContain("semantic_search", errors, StringComparison.Ordinal);
    }

    [Fact]
    public void Semantic_search_registers_when_a_binding_resolves()
    {
        using var temp = new TempDirectory();

        ToolRegistry tools = HarnessFactory.CreateTools(
            new Workspace(temp.Root),
            extraTools: ["grep", OptionalTools.SemanticSearch],
            embeddings: () =>
                new EmbeddingsBinding(
                    new StubEmbeddingsClient(),
                    "embedding-profile",
                    "fake-provider",
                    "openai",
                    "fake/embed"
                )
        );

        Assert.Equal([.. CoreNames, "grep", OptionalTools.SemanticSearch], Names(tools));
        Assert.Equal(ToolRisk.ReadOnly, tools.Find(OptionalTools.SemanticSearch)!.Risk);
    }

    [Fact]
    public void Semantic_search_takes_its_code_chunk_cap_from_the_setting()
    {
        using var temp = new TempDirectory();

        ToolRegistry tools = HarnessFactory.CreateTools(
            new Workspace(temp.Root),
            extraTools: [OptionalTools.SemanticSearch],
            embeddings: () =>
                new EmbeddingsBinding(
                    new StubEmbeddingsClient(),
                    "embedding-profile",
                    "fake-provider",
                    "openai",
                    "fake/embed"
                ),
            semanticSearchMaxChunks: 17
        );

        SemanticSearchTool tool = Assert.IsType<SemanticSearchTool>(
            tools.Find(OptionalTools.SemanticSearch)
        );
        Assert.Equal(17, tool.Index.CodeChunkCap);
    }

    [Fact]
    public void Semantic_search_is_an_accepted_optional_name()
    {
        using var temp = new TempDirectory();
        File.WriteAllText(
            temp.File("settings.json"),
            """
            {
              "schemaVersion": 2,
              "tools": { "extra": ["semantic_search"] }
            }
            """
        );

        AgentSettings settings = SettingsStore.Resolve(temp.File("settings.json"), _ => null);

        Assert.Equal([OptionalTools.SemanticSearch], settings.Tools.Extra);
    }

    [Fact]
    public void An_optional_entry_cannot_name_a_core_tool_and_lists_the_new_value()
    {
        string error = OptionalTools.Error("--extra-tools", "read");

        Assert.Contains("core tool 'read'", error, StringComparison.Ordinal);
        Assert.Contains("semantic_search", error, StringComparison.Ordinal);
    }

    private sealed class StubEmbeddingsClient : IEmbeddingsClient
    {
        public string ModelId => "fake/embed";

        public Task<EmbeddingsResponse> EmbedAsync(
            IReadOnlyList<string> inputs,
            CancellationToken cancellationToken
        ) => Task.FromResult(new EmbeddingsResponse([], Usage: null));
    }

    [Fact]
    public void The_launch_filter_can_select_a_web_tool()
    {
        using var temp = new TempDirectory();
        ToolRegistry tools = HarnessFactory.CreateTools(new Workspace(temp.Root));

        Assert.True(
            HarnessFactory.TryFilterTools(
                tools,
                null,
                new LaunchOptions { Tools = ["read", "web_fetch"] },
                out string? error
            ),
            error
        );

        Assert.Equal(["read", "web_fetch"], Names(tools));
    }

    [Fact]
    public void The_launch_filter_keeps_optional_tools_named_beside_core_tools()
    {
        using var temp = new TempDirectory();
        ToolRegistry tools = HarnessFactory.CreateTools(
            new Workspace(temp.Root),
            extraTools: ["grep"]
        );

        Assert.True(
            HarnessFactory.TryFilterTools(
                tools,
                null,
                new LaunchOptions { Tools = ["read"], ExtraTools = ["grep"] },
                out string? error
            ),
            error
        );

        Assert.Equal(["read", "grep"], Names(tools));
    }

    [Fact]
    public void The_workspace_factory_offers_the_extras_to_child_roots()
    {
        using var temp = new TempDirectory();
        using var services = new WorkspaceServices(2, root => new FakeWorkspaceBackend(root));
        Func<string, ToolRegistry> factory = RoslynTestHarness.CreateWorkspaceTools(
            services,
            [],
            extraTools: ["find"]
        );

        ToolRegistry tools = factory(temp.Root);

        Assert.NotNull(tools.Find("find"));
        Assert.NotNull(tools.Find("read"));
    }

    [Fact]
    public async Task Print_mode_exposes_a_tool_enabled_by_settings()
    {
        using var temp = new TempDirectory();
        File.WriteAllText(
            temp.File("settings.json"),
            """
            {
              "schemaVersion": 2,
              "tools": { "extra": ["grep"] }
            }
            """
        );
        var client = new ScriptedChatClient().Enqueue(Scripts.Text("ok"), Scripts.Stop());
        PrintModeOptions options = PrintModeTestSupport.BaseOptions(
            temp,
            new FakeChatClientFactory(client)
        ) with
        {
            Prompt = "Hi",
        };

        (int exitCode, _, string errors) = await PrintModeTestSupport.RunAsync(options);

        Assert.Equal(0, exitCode);
        Assert.Empty(errors);
        IReadOnlyList<string> names = Names(client.RequestOptions[0]);
        Assert.Contains("grep", names);
        Assert.Contains("read", names);
        Assert.DoesNotContain("find", names);
    }

    [Fact]
    public async Task The_launch_tools_override_the_environment_list()
    {
        using var temp = new TempDirectory();
        var client = new ScriptedChatClient().Enqueue(Scripts.Text("ok"), Scripts.Stop());
        PrintModeOptions options = PrintModeTestSupport.BaseOptions(
            temp,
            new FakeChatClientFactory(client)
        ) with
        {
            Prompt = "Hi",
            Environment = name =>
                name switch
                {
                    "LUNATE_MODEL" => PrintModeTestSupport.ModelId,
                    "LUNATE_EXTRA_TOOLS" => "grep",
                    _ => null,
                },
            Launch = new LaunchOptions { ExtraTools = ["ls"] },
        };

        (int exitCode, _, string errors) = await PrintModeTestSupport.RunAsync(options);

        Assert.Equal(0, exitCode);
        Assert.Empty(errors);
        IReadOnlyList<string> names = Names(client.RequestOptions[0]);
        Assert.Contains("ls", names);
        Assert.DoesNotContain("grep", names);
    }

    private static readonly string[] CoreNames =
    [
        "read",
        "write",
        "edit",
        "bash",
        "bash_output",
        "bash_kill",
        "todo",
        "remember",
        "web_search",
        "web_fetch",
    ];

    private static List<string> Names(ToolRegistry tools) =>
        [.. tools.Tools.Select(tool => tool.Name)];

    private static IReadOnlyList<string> Names(Microsoft.Extensions.AI.ChatOptions? options) =>
        [.. (options?.Tools ?? []).Select(tool => tool.Name ?? string.Empty)];
}

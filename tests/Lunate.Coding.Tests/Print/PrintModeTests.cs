using System.Text.Json;
using Lunate.Agent;
using Lunate.Ai;
using Microsoft.Extensions.AI;

namespace Lunate.Coding.Tests;

public sealed class PrintModeTests
{
    [Fact]
    public async Task A_text_only_run_writes_the_answer_to_stdout_and_exits_zero()
    {
        using var temp = new TempDirectory();
        var client = new ScriptedChatClient().Enqueue(
            Scripts.Text("Hello "),
            Scripts.Text("world"),
            Scripts.Stop()
        );
        PrintModeOptions options = PrintModeTestSupport.BaseOptions(
            temp,
            new FakeChatClientFactory(client)
        ) with
        {
            Prompt = "Hi",
        };

        (int exitCode, string output, string errors) = await PrintModeTestSupport.RunAsync(options);

        Assert.Equal(0, exitCode);
        Assert.Equal("Hello world", output);
        Assert.Empty(errors);
        string sessionId = PrintModeTestSupport.SingleSessionId(temp);
        Assert.Matches("^s_[0-9]{8}-[0-9]{6}-[0-9a-f]{8}$", sessionId);
        string header = File.ReadLines(Path.Combine(temp.File("sessions"), sessionId + ".jsonl"))
            .First();
        Assert.Contains($"\"id\":\"{sessionId}\"", header, StringComparison.Ordinal);
    }

    [Fact]
    public async Task A_print_run_offers_exactly_the_four_work_tools()
    {
        using var temp = new TempDirectory();
        // The unattended section is the print overlay, selected by name; the tool set is the
        // mode's own and needs no setting. grep and ls are configured, so the run resolves and
        // composes them and then withholds them from the model.
        File.WriteAllText(
            temp.File("settings.json"),
            """{"schemaVersion":2,"printOverlay":true,"tools":{"extra":["grep","ls"]}}"""
        );
        var client = new ScriptedChatClient().Enqueue(Scripts.Text("ok"), Scripts.Stop());
        PrintModeOptions options = PrintModeTestSupport.BaseOptions(
            temp,
            new FakeChatClientFactory(client)
        ) with
        {
            Prompt = "Hi",
        };

        (int exitCode, string output, string errors) = await PrintModeTestSupport.RunAsync(options);

        Assert.Equal(0, exitCode);
        Assert.Equal("ok", output);
        Assert.Empty(errors);
        string[] offered =
        [
            .. client.RequestOptions[0]!.Tools!.Select(tool => tool.Name ?? string.Empty),
        ];
        Assert.Equal(["read", "write", "edit", "bash"], offered);
        // Every tool a source can contribute today is named here and absent from the declared set:
        // the person tools, the web, the bash job controls, memory, the configured search tools,
        // the usage-backed image tool, a Roslyn tool and an MCP server's tool.
        string[] withheld =
        [
            "ask_user",
            "todo",
            "web_search",
            "web_fetch",
            "web_lookup",
            "bash_output",
            "bash_kill",
            "remember",
            "grep",
            "find",
            "ls",
            "semantic_search",
            "generate_image",
            "cs_outline",
            "decide",
            "mcp__docs__search",
        ];
        foreach (string name in withheld)
        {
            Assert.DoesNotContain(name, offered, StringComparer.Ordinal);
        }

        // The prompt names only the tools the run offers, carries the four steps and says the run
        // is unattended.
        string system = client.Requests[0][0].Text;
        Assert.Contains("You are running unattended", system, StringComparison.Ordinal);
        Assert.Contains("Reproduce the problem first", system, StringComparison.Ordinal);
        Assert.Contains("Fix it with the smallest change", system, StringComparison.Ordinal);
        Assert.Contains(
            "Verify with the targeted test that reproduces the issue",
            system,
            StringComparison.Ordinal
        );
        Assert.Contains("Stop when the fix is verified", system, StringComparison.Ordinal);
        Assert.Contains("Tools: read, write, edit, bash.", system, StringComparison.Ordinal);
        Assert.DoesNotContain("ask_user", system, StringComparison.Ordinal);
        Assert.DoesNotContain("web_search", system, StringComparison.Ordinal);
    }

    [Fact]
    public async Task The_overlay_composes_only_when_the_printOverlay_setting_selects_it()
    {
        using var temp = new TempDirectory();

        // Nothing configured: the print composition is the base, with no overlay section.
        var offClient = new ScriptedChatClient().Enqueue(Scripts.Text("ok"), Scripts.Stop());
        PrintModeOptions offOptions = PrintModeTestSupport.BaseOptions(
            temp,
            new FakeChatClientFactory(offClient)
        ) with
        {
            Prompt = "Hi",
            SessionDirectory = temp.File("off-sessions"),
            SessionsRoot = temp.File("off-sessions"),
        };
        (int offExit, _, _) = await PrintModeTestSupport.RunAsync(offOptions);

        Assert.Equal(0, offExit);
        string withoutTheRow = offClient.Requests[0][0].Text;
        Assert.DoesNotContain(PrintOverlay.Text(), withoutTheRow, StringComparison.Ordinal);
        Assert.DoesNotContain("running unattended", withoutTheRow, StringComparison.Ordinal);
        // The withheld tool set is the mode's own: the row selects text, never tools.
        string[] offeredWithoutTheRow =
        [
            .. offClient.RequestOptions[0]!.Tools!.Select(tool => tool.Name ?? string.Empty),
        ];
        Assert.DoesNotContain("ask_user", offeredWithoutTheRow, StringComparer.Ordinal);
        Assert.DoesNotContain("todo", offeredWithoutTheRow, StringComparer.Ordinal);
        Assert.DoesNotContain("web_search", offeredWithoutTheRow, StringComparer.Ordinal);
        Assert.DoesNotContain("web_fetch", offeredWithoutTheRow, StringComparer.Ordinal);

        // The row on: the section is the composition's tail, after the base.
        File.WriteAllText(
            temp.File("settings.json"),
            """{"schemaVersion":2,"printOverlay":true}"""
        );
        var onClient = new ScriptedChatClient().Enqueue(Scripts.Text("ok"), Scripts.Stop());
        PrintModeOptions onOptions = PrintModeTestSupport.BaseOptions(
            temp,
            new FakeChatClientFactory(onClient)
        ) with
        {
            Prompt = "Hi",
            SessionDirectory = temp.File("on-sessions"),
            SessionsRoot = temp.File("on-sessions"),
        };
        (int onExit, _, _) = await PrintModeTestSupport.RunAsync(onOptions);

        Assert.Equal(0, onExit);
        string withTheRow = onClient.Requests[0][0].Text;
        Assert.EndsWith(PrintOverlay.Text(), withTheRow, StringComparison.Ordinal);
        Assert.Contains("running unattended", withTheRow, StringComparison.Ordinal);
    }

    [Fact]
    public async Task A_project_settings_row_is_ignored_with_a_warning()
    {
        using var temp = new TempDirectory();
        // The switch is user-settings only (#1110 decision 5): a cloned repository must not change
        // the prompt the run composes, so this row is ignored and the run says so.
        Directory.CreateDirectory(temp.File(".lunate"));
        File.WriteAllText(
            temp.File(".lunate/settings.json"),
            """{ "schemaVersion": 2, "printOverlay": true }"""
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
        // Composition unchanged: the base alone, with no overlay section.
        string system = client.Requests[0][0].Text;
        Assert.DoesNotContain(PrintOverlay.Text(), system, StringComparison.Ordinal);
        Assert.DoesNotContain("running unattended", system, StringComparison.Ordinal);
        // And the ignored row is visible on stderr, naming the key and its scope.
        Assert.Contains("ignoring 'printOverlay'", errors, StringComparison.Ordinal);
        Assert.Contains("user-settings only", errors, StringComparison.Ordinal);
        // The session records what it ran with: the base alone.
        Session session = Session.Load(
            Path.Combine(
                temp.File("sessions"),
                PrintModeTestSupport.SingleSessionId(temp) + ".jsonl"
            )
        );
        Assert.Equal(
            "base",
            Assert
                .Single(session.Entries.OfType<SessionPromptSectionEntry>(), entry =>
                    string.Equals(entry.Section, "layers", StringComparison.Ordinal)
                )
                .Text
        );
    }

    [Fact]
    public async Task A_non_boolean_project_row_beside_a_user_row_is_ignored_with_a_warning()
    {
        using var temp = new TempDirectory();
        // The user chose the layer; the project row is ignored whatever it holds (a non-boolean
        // one included), so the run keeps the user's selection and warns instead of refusing.
        File.WriteAllText(
            temp.File("settings.json"),
            """{"schemaVersion":2,"printOverlay":true}"""
        );
        Directory.CreateDirectory(temp.File(".lunate"));
        File.WriteAllText(
            temp.File(".lunate/settings.json"),
            """{ "schemaVersion": 2, "printOverlay": "yes" }"""
        );
        var client = new ScriptedChatClient().Enqueue(Scripts.Text("ok"), Scripts.Stop());
        PrintModeOptions options = PrintModeTestSupport.BaseOptions(
            temp,
            new FakeChatClientFactory(client)
        ) with
        {
            Prompt = "Hi",
        };

        (int exitCode, string output, string errors) = await PrintModeTestSupport.RunAsync(options);

        Assert.Equal(0, exitCode);
        Assert.Equal("ok", output);
        Assert.EndsWith(PrintOverlay.Text(), client.Requests[0][0].Text, StringComparison.Ordinal);
        Assert.Contains("ignoring 'printOverlay'", errors, StringComparison.Ordinal);
    }

    [Fact]
    public async Task A_project_row_beside_a_user_row_neither_adds_nor_removes_the_selection()
    {
        using var temp = new TempDirectory();
        // The user turned the layer on; the project row says false and is still ignored, so the
        // selection stands and the run reports what it ignored (#1110 decision 5).
        File.WriteAllText(
            temp.File("settings.json"),
            """{"schemaVersion":2,"printOverlay":true}"""
        );
        Directory.CreateDirectory(temp.File(".lunate"));
        File.WriteAllText(
            temp.File(".lunate/settings.json"),
            """{ "schemaVersion": 2, "printOverlay": false }"""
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
        Assert.EndsWith(PrintOverlay.Text(), client.Requests[0][0].Text, StringComparison.Ordinal);
        Assert.Contains("ignoring 'printOverlay'", errors, StringComparison.Ordinal);
    }

    [Fact]
    public async Task The_ignored_project_row_is_a_startup_warning_in_the_json_stream()
    {
        using var temp = new TempDirectory();
        Directory.CreateDirectory(temp.File(".lunate"));
        File.WriteAllText(
            temp.File(".lunate/settings.json"),
            """{ "schemaVersion": 2, "printOverlay": true }"""
        );
        var client = new ScriptedChatClient().Enqueue(Scripts.Text("ok"), Scripts.Stop());
        PrintModeOptions options = PrintModeTestSupport.BaseOptions(
            temp,
            new FakeChatClientFactory(client)
        ) with
        {
            Prompt = "Hi",
            Json = true,
        };

        (int exitCode, string output, string errors) = await PrintModeTestSupport.RunAsync(options);

        Assert.Equal(0, exitCode);
        List<JsonElement> lines = PrintModeTestSupport.ParseLines(output);
        // It is a startup warning, so it precedes the run as the stream's own `warning` line.
        Assert.Equal("warning", PrintModeTestSupport.TypeOf(lines[0]));
        string message = lines[0].GetProperty("message").GetString()!;
        Assert.Contains("ignoring 'printOverlay'", message, StringComparison.Ordinal);
        Assert.False(lines[0].TryGetProperty("runId", out _));
        Assert.Equal("run_started", PrintModeTestSupport.TypeOf(lines[1]));
        Assert.Equal($"lunate: {message}\n", errors);
    }

    [Fact]
    public async Task A_call_to_a_withheld_tool_is_the_unknown_tool_result()
    {
        using var temp = new TempDirectory();
        var client = new ScriptedChatClient()
            .Enqueue(
                Scripts.Call("call-1", "bash_output", Scripts.Args(("job_id", "job-1"))),
                Scripts.ToolCalls()
            )
            .Enqueue(Scripts.Text("the answer"), Scripts.Stop());
        PrintModeOptions options = PrintModeTestSupport.BaseOptions(
            temp,
            new FakeChatClientFactory(client)
        ) with
        {
            Prompt = "Hi",
        };

        (int exitCode, string output, string errors) = await PrintModeTestSupport.RunAsync(options);

        Assert.Equal(0, exitCode);
        Assert.Equal("the answer", output);
        // A failed tool result is one stderr diagnostic, as for any other error result.
        Assert.Contains("tool 'bash_output' failed", errors, StringComparison.Ordinal);
        FunctionResultContent result = Assert.Single(
            client
                .Requests[1]
                .SelectMany(message => message.Contents.OfType<FunctionResultContent>())
        );
        Assert.Contains(
            "Unknown tool 'bash_output'",
            result.Result?.ToString(),
            StringComparison.Ordinal
        );
    }

    [Fact]
    public async Task The_tool_selection_cannot_add_a_withheld_tool_back()
    {
        using var temp = new TempDirectory();
        var client = new ScriptedChatClient();
        PrintModeOptions options = PrintModeTestSupport.BaseOptions(
            temp,
            new FakeChatClientFactory(client)
        ) with
        {
            Prompt = "Hi",
            Launch = new LaunchOptions { Tools = ["read", "web_search"] },
        };

        (int exitCode, string output, string errors) = await PrintModeTestSupport.RunAsync(options);

        Assert.Equal(2, exitCode);
        Assert.Empty(output);
        Assert.Contains("web_search", errors, StringComparison.Ordinal);
        Assert.Empty(client.Requests);
    }

    [Fact]
    public async Task The_print_request_carries_the_meter_after_the_prompt_when_selected()
    {
        using var temp = new TempDirectory();
        File.WriteAllText(
            temp.File("settings.json"),
            """{ "schemaVersion": 2, "meter": { "enabled": true } }"""
        );
        var client = new ScriptedChatClient().Enqueue(Scripts.Text("answer"), Scripts.Stop());
        PrintModeOptions options = PrintModeTestSupport.BaseOptions(
            temp,
            new FakeChatClientFactory(client)
        ) with
        {
            Prompt = "hi",
        };

        (int exitCode, _, _) = await PrintModeTestSupport.RunAsync(options);

        Assert.Equal(0, exitCode);
        Assert.Equal("hi", client.Requests[0].WithoutMeter()[^1].Text);
        Assert.Equal("[meter] steps 0/50 · 50 left · $0.00 · 0s", client.Requests[0][^1].Text);
        Assert.Contains(
            "\"section\":\"meter-layers\"",
            File.ReadAllText(
                Path.Combine(
                    temp.File("sessions"),
                    PrintModeTestSupport.SingleSessionId(temp) + ".jsonl"
                )
            ),
            StringComparison.Ordinal
        );
    }

    [Fact]
    public async Task An_unselected_meter_leaves_the_print_request_alone()
    {
        using var temp = new TempDirectory();
        var client = new ScriptedChatClient().Enqueue(Scripts.Text("answer"), Scripts.Stop());
        PrintModeOptions options = PrintModeTestSupport.BaseOptions(
            temp,
            new FakeChatClientFactory(client)
        ) with
        {
            Prompt = "hi",
        };

        (int exitCode, _, _) = await PrintModeTestSupport.RunAsync(options);

        Assert.Equal(0, exitCode);
        Assert.Equal("hi", client.Requests[0][^1].Text);
        Assert.DoesNotContain(client.Requests[0], message =>
            message.Text.Contains("[meter]", StringComparison.Ordinal)
        );
        Assert.DoesNotContain(
            "meter-layers",
            File.ReadAllText(
                Path.Combine(
                    temp.File("sessions"),
                    PrintModeTestSupport.SingleSessionId(temp) + ".jsonl"
                )
            ),
            StringComparison.Ordinal
        );
    }

    [Fact]
    public async Task An_explicitly_disabled_footer_is_recorded_on_the_session()
    {
        using var temp = new TempDirectory();
        File.WriteAllText(
            temp.File("settings.json"),
            """{ "schemaVersion": 2, "meter": { "footer": false } }"""
        );
        var client = new ScriptedChatClient().Enqueue(Scripts.Text("answer"), Scripts.Stop());
        PrintModeOptions options = PrintModeTestSupport.BaseOptions(
            temp,
            new FakeChatClientFactory(client)
        ) with
        {
            Prompt = "hi",
        };

        (int exitCode, _, _) = await PrintModeTestSupport.RunAsync(options);

        Assert.Equal(0, exitCode);
        Assert.Equal("hi", client.Requests[0][^1].Text);
        Assert.Contains(
            "\"text\":\"meter layers: meter.footer (chosen); model off; footer off\"",
            File.ReadAllText(
                Path.Combine(
                    temp.File("sessions"),
                    PrintModeTestSupport.SingleSessionId(temp) + ".jsonl"
                )
            ),
            StringComparison.Ordinal
        );
    }

    [Fact]
    public async Task A_class_row_changes_the_text_for_the_class_the_profile_selects()
    {
        using var temp = new TempDirectory();
        File.WriteAllText(
            temp.File("settings.json"),
            """
            {
              "schemaVersion": 2,
              "profiles": {
                "main": {
                  "provider": "gateway",
                  "model": "gpt-5",
                  "promptClass": "small"
                }
              },
              "usages": { "chat": "main" },
              "meter": {
                "enabled": true,
                "overlays": {
                  "class/small": { "class": "small", "text": "[meter] small {steps}/{max}" }
                }
              }
            }
            """
        );
        ChatUsageProfileTestSupport.SaveProvider(temp);
        var client = new ScriptedChatClient().Enqueue(Scripts.Text("answer"), Scripts.Stop());
        PrintModeOptions options = PrintModeTestSupport.BaseOptions(
            temp,
            new FakeChatClientFactory(client)
        ) with
        {
            Prompt = "hi",
        };

        (int exitCode, _, _) = await PrintModeTestSupport.RunAsync(options);

        // The class is the profile's own: a real run hands it to the meter resolver, so the row
        // its profile selects is what the model receives.
        Assert.Equal(0, exitCode);
        Assert.Equal("[meter] small 0/50", client.Requests[0][^1].Text);
    }

    [Fact]
    public async Task A_settings_print_row_gives_the_model_the_row_text()
    {
        using var temp = new TempDirectory();
        File.WriteAllText(
            temp.File("settings.json"),
            """
            {
              "schemaVersion": 2,
              "meter": {
                "enabled": true,
                "overlays": {
                  "mode/print": {
                    "mode": "print",
                    "text": "[meter] print {steps}/{max} · {remaining} left"
                  }
                }
              }
            }
            """
        );
        var client = new ScriptedChatClient().Enqueue(Scripts.Text("answer"), Scripts.Stop());
        PrintModeOptions options = PrintModeTestSupport.BaseOptions(
            temp,
            new FakeChatClientFactory(client)
        ) with
        {
            Prompt = "hi",
        };

        (int exitCode, _, _) = await PrintModeTestSupport.RunAsync(options);

        // The person's own mode row is production configuration: `-p` composes it into the request
        // the model receives, so the print-mode overlay is not a table only a test can fill.
        Assert.Equal(0, exitCode);
        Assert.Equal("[meter] print 0/50 · 50 left", client.Requests[0][^1].Text);
    }

    [Fact]
    public async Task A_bang_prefixed_prompt_stays_a_prompt()
    {
        using var temp = new TempDirectory();
        var client = new ScriptedChatClient().Enqueue(Scripts.Text("answer"), Scripts.Stop());
        PrintModeOptions options = PrintModeTestSupport.BaseOptions(
            temp,
            new FakeChatClientFactory(client)
        ) with
        {
            Prompt = "!echo hi",
        };

        (int exitCode, string output, string errors) = await PrintModeTestSupport.RunAsync(options);

        Assert.Equal(0, exitCode);
        Assert.Equal("answer", output);
        Assert.Empty(errors);
        ChatMessage prompt = client.Requests[0].WithoutMeter()[^1];
        Assert.Equal("!echo hi", Assert.Single(prompt.Contents.OfType<TextContent>()).Text);
    }

    [Fact]
    public async Task Only_the_last_assistant_message_reaches_stdout()
    {
        using var temp = new TempDirectory();
        File.WriteAllText(temp.File("note.txt"), "note");
        var client = new ScriptedChatClient()
            .Enqueue(
                Scripts.Text("Reading. "),
                Scripts.Call("call-1", "read", Scripts.Args(("path", "note.txt"))),
                Scripts.ToolCalls()
            )
            .Enqueue(Scripts.Text("Second."), Scripts.Stop());
        PrintModeOptions options = PrintModeTestSupport.BaseOptions(
            temp,
            new FakeChatClientFactory(client)
        ) with
        {
            Prompt = "Hi",
        };

        (int exitCode, string output, string errors) = await PrintModeTestSupport.RunAsync(options);

        // "Last assistant message wins": not "Reading. " (first), not
        // "Reading. Second." (joined), not "Second." (last fragment only).
        Assert.Equal(0, exitCode);
        Assert.Equal("Second.", output);
        Assert.Empty(errors);
    }

    [Fact]
    public async Task A_run_that_reports_cache_usage_writes_only_the_answer_to_stdout()
    {
        using var temp = new TempDirectory();
        var client = new ScriptedChatClient().Enqueue(
            new ChatResponseUpdate(
                ChatRole.Assistant,
                [
                    new UsageContent(
                        new UsageDetails
                        {
                            InputTokenCount = 1500,
                            OutputTokenCount = 50,
                            TotalTokenCount = 1550,
                            CachedInputTokenCount = 1200,
                            AdditionalCounts = new AdditionalPropertiesDictionary<long>
                            {
                                ["CacheCreationInputTokens"] = 300,
                            },
                        }
                    ),
                ]
            ),
            Scripts.Text("Hello"),
            Scripts.Stop()
        );
        PrintModeOptions options = PrintModeTestSupport.BaseOptions(
            temp,
            new FakeChatClientFactory(client)
        ) with
        {
            Prompt = "Hi",
        };

        (int exitCode, string output, string errors) = await PrintModeTestSupport.RunAsync(options);

        Assert.Equal(0, exitCode);
        Assert.Equal("Hello", output);
        Assert.Empty(errors);
    }

    [Fact]
    public async Task Yolo_announces_that_it_removes_the_approval_boundary()
    {
        using var temp = new TempDirectory();
        var client = new ScriptedChatClient().Enqueue(Scripts.Text("ok"), Scripts.Stop());
        PrintModeOptions options = PrintModeTestSupport.BaseOptions(
            temp,
            new FakeChatClientFactory(client)
        ) with
        {
            Prompt = "Hi",
            Yolo = true,
        };

        (int exitCode, string output, string errors) = await PrintModeTestSupport.RunAsync(options);

        Assert.Equal(0, exitCode);
        Assert.Equal("ok", output);
        Assert.Equal($"lunate: {PrintMode.YoloWarning}\n", errors);
    }

    [Fact]
    public async Task Without_yolo_no_boundary_notice_is_printed()
    {
        using var temp = new TempDirectory();
        var client = new ScriptedChatClient().Enqueue(Scripts.Text("ok"), Scripts.Stop());
        PrintModeOptions options = PrintModeTestSupport.BaseOptions(
            temp,
            new FakeChatClientFactory(client)
        ) with
        {
            Prompt = "Hi",
        };

        (int exitCode, string output, string errors) = await PrintModeTestSupport.RunAsync(options);

        Assert.Equal(0, exitCode);
        Assert.Equal("ok", output);
        Assert.Empty(errors);
    }

    [Fact]
    public async Task Json_mode_streams_every_event_in_arrival_order_with_the_session_id()
    {
        using var temp = new TempDirectory();
        var client = new ScriptedChatClient()
            .Enqueue(
                Scripts.Text("Checking. "),
                Scripts.Call(
                    "call-1",
                    "write",
                    Scripts.Args(("path", "note.txt"), ("content", "hi"))
                ),
                Scripts.ToolCalls()
            )
            .Enqueue(Scripts.Text("Done."), Scripts.Stop());
        PrintModeOptions options = PrintModeTestSupport.BaseOptions(
            temp,
            new FakeChatClientFactory(client)
        ) with
        {
            Prompt = "Write a note.",
            Json = true,
            Yolo = true,
        };

        (int exitCode, string output, string errors) = await PrintModeTestSupport.RunAsync(options);

        Assert.Equal(0, exitCode);
        Assert.Equal($"lunate: {PrintMode.YoloWarning}\n", errors);
        List<JsonElement> lines = PrintModeTestSupport.ParseLines(output);
        // The yolo warning is a startup warning: it precedes the run as the stream's `warning`
        // line (no run id), and the run's own events follow unchanged.
        Assert.Equal("warning", PrintModeTestSupport.TypeOf(lines[0]));
        Assert.Equal(PrintMode.YoloWarning, lines[0].GetProperty("message").GetString());
        Assert.False(lines[0].TryGetProperty("runId", out _));
        lines = lines[1..];
        Assert.Equal(
            [
                "run_started",
                "text_message_start",
                "text_message_content",
                "text_message_end",
                "tool_call_start",
                "tool_call_args",
                "tool_call_end",
                "tool_call_result",
                "text_message_start",
                "text_message_content",
                "text_message_end",
                "run_finished",
            ],
            lines.Select(PrintModeTestSupport.TypeOf)
        );
        string sessionId = PrintModeTestSupport.SingleSessionId(temp);
        Assert.All(lines, line =>
            Assert.Equal(sessionId, line.GetProperty("sessionId").GetString())
        );
        JsonElement result = Assert.Single(lines, line =>
            PrintModeTestSupport.TypeOf(line) == "tool_call_result"
        );
        Assert.True(result.GetProperty("details").GetProperty("created").GetBoolean());
        Assert.Equal("hi", File.ReadAllText(temp.File("note.txt")));
    }

    [Fact]
    public async Task Json_mode_streams_reasoning_events_with_the_stamped_fields()
    {
        using var temp = new TempDirectory();
        var client = new ScriptedChatClient().Enqueue(
            Scripts.Reasoning("Think "),
            Scripts.Reasoning("one"),
            Scripts.Text("Answer"),
            Scripts.Stop()
        );
        PrintModeOptions options = PrintModeTestSupport.BaseOptions(
            temp,
            new FakeChatClientFactory(client)
        ) with
        {
            Prompt = "Hi",
            Json = true,
        };

        (int exitCode, string output, string errors) = await PrintModeTestSupport.RunAsync(options);

        Assert.Equal(0, exitCode);
        Assert.Empty(errors);
        List<JsonElement> lines = PrintModeTestSupport.ParseLines(output);
        Assert.Equal(
            [
                "run_started",
                "reasoning_start",
                "reasoning_message_content",
                "reasoning_message_content",
                "reasoning_end",
                "text_message_start",
                "text_message_content",
                "text_message_end",
                "run_finished",
            ],
            lines.Select(PrintModeTestSupport.TypeOf)
        );
        string sessionId = PrintModeTestSupport.SingleSessionId(temp);
        Assert.All(lines, line =>
            Assert.Equal(sessionId, line.GetProperty("sessionId").GetString())
        );
        JsonElement start = lines[1];
        string messageId = start.GetProperty("messageId").GetString()!;
        Assert.False(string.IsNullOrEmpty(start.GetProperty("runId").GetString()));
        Assert.Equal("Think ", lines[2].GetProperty("text").GetString());
        Assert.Equal("one", lines[3].GetProperty("text").GetString());
        Assert.Equal(messageId, lines[2].GetProperty("messageId").GetString());
        Assert.Equal(messageId, lines[3].GetProperty("messageId").GetString());
        Assert.Equal(messageId, lines[4].GetProperty("messageId").GetString());
    }

    [Fact]
    public async Task No_session_writes_no_session_file()
    {
        using var temp = new TempDirectory();
        var client = new ScriptedChatClient().Enqueue(Scripts.Text("ok"), Scripts.Stop());
        PrintModeOptions options = PrintModeTestSupport.BaseOptions(
            temp,
            new FakeChatClientFactory(client)
        ) with
        {
            Prompt = "Hi",
            Launch = new LaunchOptions { NoSession = true },
        };

        (int exitCode, string output, string errors) = await PrintModeTestSupport.RunAsync(options);

        Assert.Equal(0, exitCode);
        Assert.Equal("ok", output);
        Assert.Empty(errors);
        string sessions = temp.File("sessions");
        Assert.Empty(Directory.Exists(sessions) ? Directory.GetFiles(sessions, "*.jsonl") : []);
    }

    [Fact]
    public async Task Session_flag_loads_a_session_by_id()
    {
        using var temp = new TempDirectory();
        string sessions = temp.File("sessions");
        Session seeded = SeedSession(
            sessions,
            new Workspace(temp.Root).WorktreeRoot,
            "remembered question",
            DateTime.UtcNow
        );
        var client = new ScriptedChatClient().Enqueue(Scripts.Text("ok"), Scripts.Stop());
        PrintModeOptions options = PrintModeTestSupport.BaseOptions(
            temp,
            new FakeChatClientFactory(client)
        ) with
        {
            Prompt = "Hi",
            Launch = new LaunchOptions { Session = seeded.SessionId },
        };

        (int exitCode, string output, string errors) = await PrintModeTestSupport.RunAsync(options);

        Assert.Equal(0, exitCode);
        Assert.Equal("ok", output);
        Assert.Empty(errors);
        Assert.Contains(client.Requests[0], message => message.Text == "remembered question");
        Assert.Equal(seeded.Path, Assert.Single(Directory.GetFiles(sessions, "*.jsonl")));
    }

    [Fact]
    public async Task Session_flag_loads_a_session_by_path()
    {
        using var temp = new TempDirectory();
        string sessions = temp.File("sessions");
        Session seeded = SeedSession(
            sessions,
            new Workspace(temp.Root).WorktreeRoot,
            "path question",
            DateTime.UtcNow
        );
        var client = new ScriptedChatClient().Enqueue(Scripts.Text("ok"), Scripts.Stop());
        PrintModeOptions options = PrintModeTestSupport.BaseOptions(
            temp,
            new FakeChatClientFactory(client)
        ) with
        {
            Prompt = "Hi",
            Launch = new LaunchOptions { Session = seeded.Path },
        };

        (int exitCode, string output, string errors) = await PrintModeTestSupport.RunAsync(options);

        Assert.Equal(0, exitCode);
        Assert.Equal("ok", output);
        Assert.Empty(errors);
        Assert.Contains(client.Requests[0], message => message.Text == "path question");
        Assert.Equal(seeded.Path, Assert.Single(Directory.GetFiles(sessions, "*.jsonl")));
    }

    [Fact]
    public async Task Session_id_creates_the_named_session_and_emits_it()
    {
        using var temp = new TempDirectory();
        string sessions = temp.File("sessions");
        var client = new ScriptedChatClient().Enqueue(Scripts.Text("ok"), Scripts.Stop());
        PrintModeOptions options = PrintModeTestSupport.BaseOptions(
            temp,
            new FakeChatClientFactory(client)
        ) with
        {
            Prompt = "Hi",
            Json = true,
            Launch = new LaunchOptions { SessionId = "run-870" },
        };

        (int exitCode, string output, string errors) = await PrintModeTestSupport.RunAsync(options);

        Assert.Equal(0, exitCode);
        Assert.Empty(errors);
        string path = Path.Combine(sessions, "run-870.jsonl");
        Assert.True(File.Exists(path), $"expected the caller-chosen session file at '{path}'");
        Assert.Contains(
            "\"id\":\"run-870\"",
            File.ReadLines(path).First(),
            StringComparison.Ordinal
        );
        List<JsonElement> lines = PrintModeTestSupport.ParseLines(output);
        foreach (string type in (string[])["run_started", "run_finished"])
        {
            JsonElement line = Assert.Single(lines, line =>
                PrintModeTestSupport.TypeOf(line) == type
            );
            Assert.Equal("run-870", line.GetProperty("sessionId").GetString());
        }
    }

    [Fact]
    public async Task Session_id_continues_an_existing_session()
    {
        using var temp = new TempDirectory();
        string sessions = temp.File("sessions");
        Session seeded = SeedSessionWithId(
            sessions,
            new Workspace(temp.Root).WorktreeRoot,
            "run-870",
            "chosen question"
        );
        var client = new ScriptedChatClient().Enqueue(Scripts.Text("ok"), Scripts.Stop());
        PrintModeOptions options = PrintModeTestSupport.BaseOptions(
            temp,
            new FakeChatClientFactory(client)
        ) with
        {
            Prompt = "Hi",
            Launch = new LaunchOptions { SessionId = "run-870" },
        };

        (int exitCode, string output, string errors) = await PrintModeTestSupport.RunAsync(options);

        Assert.Equal(0, exitCode);
        Assert.Equal("ok", output);
        Assert.Empty(errors);
        Assert.Contains(client.Requests[0], message => message.Text == "chosen question");
        Assert.Equal(seeded.Path, Assert.Single(Directory.GetFiles(sessions, "*.jsonl")));
        Assert.Equal("run-870", Path.GetFileNameWithoutExtension(seeded.Path));
    }

    [Fact]
    public async Task Session_id_ignores_a_same_named_session_in_another_worktree()
    {
        using var temp = new TempDirectory();
        string sessions = temp.File("sessions");
        string elsewhere = temp.File("elsewhere");
        Session other = SeedSessionWithId(
            elsewhere,
            temp.File("other-worktree"),
            "run-870",
            "other worktree question"
        );
        DateTime otherWritten = File.GetLastWriteTimeUtc(other.Path);
        var client = new ScriptedChatClient().Enqueue(Scripts.Text("ok"), Scripts.Stop());
        PrintModeOptions options = PrintModeTestSupport.BaseOptions(
            temp,
            new FakeChatClientFactory(client)
        ) with
        {
            Prompt = "Hi",
            Launch = new LaunchOptions { SessionId = "run-870" },
        };

        (int exitCode, string output, string errors) = await PrintModeTestSupport.RunAsync(options);

        Assert.Equal(0, exitCode);
        Assert.Equal("ok", output);
        Assert.Empty(errors);
        Assert.DoesNotContain(client.Requests[0], message =>
            message.Text == "other worktree question"
        );
        Assert.True(File.Exists(Path.Combine(sessions, "run-870.jsonl")));
        Assert.Equal(otherWritten, File.GetLastWriteTimeUtc(other.Path));
    }

    [Fact]
    public async Task Session_flag_with_an_unknown_id_fails_naming_it()
    {
        using var temp = new TempDirectory();
        var client = new ScriptedChatClient().Enqueue(Scripts.Text("ok"), Scripts.Stop());
        var factory = new FakeChatClientFactory(client);
        PrintModeOptions options = PrintModeTestSupport.BaseOptions(temp, factory) with
        {
            Prompt = "Hi",
            Launch = new LaunchOptions { Session = "missing-id" },
        };

        (int exitCode, string output, string errors) = await PrintModeTestSupport.RunAsync(options);

        Assert.Equal(2, exitCode);
        Assert.Empty(output);
        Assert.Contains(
            "lunate: no session with id 'missing-id'; run a prompt to start one",
            errors,
            StringComparison.Ordinal
        );
        Assert.Null(factory.CreatedModel);
        Assert.Empty(client.Requests);
    }

    [Fact]
    public async Task Session_flag_with_a_missing_path_fails_naming_it()
    {
        using var temp = new TempDirectory();
        string missing = temp.File("missing-" + Guid.NewGuid().ToString("N") + ".jsonl");
        var client = new ScriptedChatClient().Enqueue(Scripts.Text("ok"), Scripts.Stop());
        var factory = new FakeChatClientFactory(client);
        PrintModeOptions options = PrintModeTestSupport.BaseOptions(temp, factory) with
        {
            Prompt = "Hi",
            Launch = new LaunchOptions { Session = missing },
        };

        (int exitCode, string output, string errors) = await PrintModeTestSupport.RunAsync(options);

        Assert.Equal(2, exitCode);
        Assert.Empty(output);
        Assert.Contains($"could not load session '{missing}'", errors, StringComparison.Ordinal);
        Assert.Null(factory.CreatedModel);
        Assert.Empty(client.Requests);
    }

    [Fact]
    public async Task Ambiguous_session_id_names_the_matching_paths()
    {
        using var temp = new TempDirectory();
        string sessions = temp.File("sessions");
        Session seeded = SeedSession(
            sessions,
            new Workspace(temp.Root).WorktreeRoot,
            "remembered question",
            DateTime.UtcNow
        );
        string duplicate = Path.Combine(
            sessions,
            "duplicate-" + Guid.NewGuid().ToString("N") + ".jsonl"
        );
        File.Copy(seeded.Path, duplicate);
        var client = new ScriptedChatClient().Enqueue(Scripts.Text("ok"), Scripts.Stop());
        var factory = new FakeChatClientFactory(client);
        PrintModeOptions options = PrintModeTestSupport.BaseOptions(temp, factory) with
        {
            Prompt = "Hi",
            Launch = new LaunchOptions { Session = seeded.SessionId },
        };

        (int exitCode, string output, string errors) = await PrintModeTestSupport.RunAsync(options);

        Assert.Equal(2, exitCode);
        Assert.Empty(output);
        Assert.Contains(
            $"session id '{seeded.SessionId}' is ambiguous:",
            errors,
            StringComparison.Ordinal
        );
        Assert.Contains(seeded.Path, errors, StringComparison.Ordinal);
        Assert.Contains(duplicate, errors, StringComparison.Ordinal);
        Assert.Null(factory.CreatedModel);
        Assert.Empty(client.Requests);
    }

    [Fact]
    public async Task Continue_loads_the_newest_session_recorded_for_the_working_directory()
    {
        using var temp = new TempDirectory();
        string cwd = new Workspace(temp.Root).WorktreeRoot;
        string sessions = temp.File("sessions");
        SeedSession(
            sessions,
            cwd,
            "older question",
            new DateTime(2026, 10, 18, 12, 0, 0, DateTimeKind.Utc)
        );
        SeedSession(
            sessions,
            cwd,
            "newest question",
            new DateTime(2026, 10, 19, 12, 0, 0, DateTimeKind.Utc)
        );
        SeedSession(
            sessions,
            temp.File("elsewhere"),
            "other directory",
            new DateTime(2026, 10, 20, 12, 0, 0, DateTimeKind.Utc)
        );
        var client = new ScriptedChatClient().Enqueue(Scripts.Text("ok"), Scripts.Stop());
        PrintModeOptions options = PrintModeTestSupport.BaseOptions(
            temp,
            new FakeChatClientFactory(client)
        ) with
        {
            Prompt = "Hi",
            Launch = new LaunchOptions { Continue = true },
        };

        (int exitCode, string output, string errors) = await PrintModeTestSupport.RunAsync(options);

        Assert.Equal(0, exitCode);
        Assert.Equal("ok", output);
        Assert.Empty(errors);
        Assert.Contains(client.Requests[0], message => message.Text == "newest question");
        Assert.DoesNotContain(client.Requests[0], message => message.Text == "older question");
        Assert.DoesNotContain(client.Requests[0], message => message.Text == "other directory");
    }

    [Fact]
    public async Task Continue_without_a_matching_session_names_the_working_directory()
    {
        using var temp = new TempDirectory();
        string cwd = new Workspace(temp.Root).WorktreeRoot;
        var client = new ScriptedChatClient().Enqueue(Scripts.Text("ok"), Scripts.Stop());
        var factory = new FakeChatClientFactory(client);
        PrintModeOptions options = PrintModeTestSupport.BaseOptions(temp, factory) with
        {
            Prompt = "Hi",
            Launch = new LaunchOptions { Continue = true },
        };

        (int exitCode, string output, string errors) = await PrintModeTestSupport.RunAsync(options);

        Assert.Equal(2, exitCode);
        Assert.Empty(output);
        Assert.Contains(
            $"lunate: no session for '{cwd}'; run a prompt to start one",
            errors,
            StringComparison.Ordinal
        );
        Assert.Null(factory.CreatedModel);
        Assert.Empty(client.Requests);
    }

    [Fact]
    public async Task Ask_denies_a_write_with_an_error_result_and_a_stderr_line()
    {
        using var temp = new TempDirectory();
        var client = new ScriptedChatClient()
            .Enqueue(
                Scripts.Call(
                    "call-1",
                    "write",
                    Scripts.Args(("path", "note.txt"), ("content", "hi"))
                ),
                Scripts.ToolCalls()
            )
            .Enqueue(Scripts.Text("Cannot."), Scripts.Stop());
        PrintModeOptions options = PrintModeTestSupport.BaseOptions(
            temp,
            new FakeChatClientFactory(client)
        ) with
        {
            Prompt = "Write a note.",
        };

        (int exitCode, string output, string errors) = await PrintModeTestSupport.RunAsync(options);

        Assert.Equal(0, exitCode);
        Assert.Equal("Cannot.", output);
        Assert.Equal(
            "tool 'write' denied: approval policy 'ask' (pass --yolo to run unattended)\n",
            errors
        );
        Assert.False(File.Exists(temp.File("note.txt")));
    }

    [Fact]
    public async Task Auto_edit_allows_a_write_and_denies_a_command()
    {
        using var temp = new TempDirectory();
        File.WriteAllText(
            temp.File("settings.json"),
            """{ "schemaVersion": 1, "approval": "auto-edit" }"""
        );
        var client = new ScriptedChatClient()
            .Enqueue(
                Scripts.Call(
                    "call-1",
                    "write",
                    Scripts.Args(("path", "note.txt"), ("content", "hi"))
                ),
                Scripts.ToolCalls()
            )
            .Enqueue(
                Scripts.Call("call-2", "bash", Scripts.Args(("command", "echo hi"))),
                Scripts.ToolCalls()
            )
            .Enqueue(Scripts.Text("Done."), Scripts.Stop());
        PrintModeOptions options = PrintModeTestSupport.BaseOptions(
            temp,
            new FakeChatClientFactory(client)
        ) with
        {
            Prompt = "Write and run.",
        };

        (int exitCode, string output, string errors) = await PrintModeTestSupport.RunAsync(options);

        Assert.Equal(0, exitCode);
        Assert.Equal("Done.", output);
        Assert.Equal(
            "tool 'bash' denied: approval policy 'auto-edit' (pass --yolo to run unattended)\n",
            errors
        );
        Assert.Equal("hi", File.ReadAllText(temp.File("note.txt")));
    }

    [Fact]
    public async Task Yolo_allows_a_write_and_a_command_without_denials()
    {
        using var temp = new TempDirectory();
        var client = new ScriptedChatClient()
            .Enqueue(
                Scripts.Call(
                    "call-1",
                    "write",
                    Scripts.Args(("path", "note.txt"), ("content", "hi"))
                ),
                Scripts.ToolCalls()
            )
            .Enqueue(
                Scripts.Call("call-2", "bash", Scripts.Args(("command", "echo hi"))),
                Scripts.ToolCalls()
            )
            .Enqueue(Scripts.Text("Done."), Scripts.Stop());
        PrintModeOptions options = PrintModeTestSupport.BaseOptions(
            temp,
            new FakeChatClientFactory(client)
        ) with
        {
            Prompt = "Write and run.",
            Yolo = true,
        };

        (int exitCode, string output, string errors) = await PrintModeTestSupport.RunAsync(options);

        Assert.Equal(0, exitCode);
        Assert.Equal("Done.", output);
        Assert.Equal($"lunate: {PrintMode.YoloWarning}\n", errors);
        Assert.Equal("hi", File.ReadAllText(temp.File("note.txt")));
    }

    [Fact]
    public async Task A_token_budget_stop_reports_its_finish_reason()
    {
        using var temp = new TempDirectory();
        var client = new ScriptedChatClient().Enqueue(
            Scripts.Text("Partial answer. "),
            Scripts.Call("call-1", "read", Scripts.Args(("path", "note.txt"))),
            Scripts.Usage(10, 5),
            Scripts.ToolCalls()
        );
        PrintModeOptions options = PrintModeTestSupport.BaseOptions(
            temp,
            new FakeChatClientFactory(client)
        ) with
        {
            Prompt = "Spend the budget.",
            // The budget is spent by the first model call, so the harness stops before the second
            // one with the documented token_limit finish reason.
            ConfigureHarness = harness => harness with { TokenBudget = 1 },
        };

        (int exitCode, string output, string errors) = await PrintModeTestSupport.RunAsync(options);

        Assert.Equal(1, exitCode);
        Assert.Equal("Partial answer. ", output);
        Assert.Contains(
            "lunate: the run stopped at the token limit.\n",
            errors,
            StringComparison.Ordinal
        );
        Assert.DoesNotContain("without a finish event", errors, StringComparison.Ordinal);
        Assert.Single(client.Requests);
    }

    [Fact]
    public async Task A_step_limit_run_exits_two_and_streams_the_limit_event()
    {
        using var temp = new TempDirectory();
        PrintModeOptions options = PrintModeTestSupport.BaseOptions(
            temp,
            new FakeChatClientFactory(new LoopingChatClient())
        ) with
        {
            Prompt = "Loop forever.",
            Json = true,
        };

        (int exitCode, string output, string errors) = await PrintModeTestSupport.RunAsync(options);

        Assert.Equal(2, exitCode);
        string[] diagnostics = errors.Split('\n', StringSplitOptions.RemoveEmptyEntries);
        Assert.Equal(51, diagnostics.Length);
        Assert.All(diagnostics[..^1], line =>
            Assert.Equal("tool 'read' failed: file not found: missing.txt", line)
        );
        Assert.Equal("lunate: step limit reached (50 steps)", diagnostics[^1]);
        List<JsonElement> lines = PrintModeTestSupport.ParseLines(output);
        Assert.Contains(lines, line => PrintModeTestSupport.TypeOf(line) == "step_limit_reached");
        JsonElement last = lines[^1];
        Assert.Equal("run_finished", PrintModeTestSupport.TypeOf(last));
        Assert.Equal("step_limit", last.GetProperty("stopReason").GetString());
    }

    [Fact]
    public async Task A_higher_step_limit_passes_50_steps_and_stops_at_the_configured_one()
    {
        using var temp = new TempDirectory();
        PrintModeOptions options = PrintModeTestSupport.BaseOptions(
            temp,
            new FakeChatClientFactory(new LoopingChatClient())
        ) with
        {
            Prompt = "Loop past fifty.",
            Json = true,
            Launch = new LaunchOptions { MaxSteps = 55 },
        };

        (int exitCode, string output, string errors) = await PrintModeTestSupport.RunAsync(options);

        Assert.Equal(2, exitCode);
        string[] diagnostics = errors.Split('\n', StringSplitOptions.RemoveEmptyEntries);
        Assert.Equal(56, diagnostics.Length);
        Assert.All(diagnostics[..^1], line =>
            Assert.Equal("tool 'read' failed: file not found: missing.txt", line)
        );
        Assert.Equal("lunate: step limit reached (55 steps)", diagnostics[^1]);
        List<JsonElement> lines = PrintModeTestSupport.ParseLines(output);
        JsonElement limit = Assert.Single(lines, line =>
            PrintModeTestSupport.TypeOf(line) == "step_limit_reached"
        );
        Assert.Equal(55, limit.GetProperty("maxSteps").GetInt32());
        JsonElement last = lines[^1];
        Assert.Equal("run_finished", PrintModeTestSupport.TypeOf(last));
        Assert.Equal("step_limit", last.GetProperty("stopReason").GetString());
    }

    [Fact]
    public async Task The_maxSteps_setting_sets_a_print_runs_step_limit()
    {
        using var temp = new TempDirectory();
        File.WriteAllText(temp.File("settings.json"), """{"schemaVersion":2,"maxSteps":3}""");
        PrintModeOptions options = PrintModeTestSupport.BaseOptions(
            temp,
            new FakeChatClientFactory(new LoopingChatClient())
        ) with
        {
            Prompt = "Loop three times.",
            Json = true,
        };

        (int exitCode, string output, string errors) = await PrintModeTestSupport.RunAsync(options);

        Assert.Equal(2, exitCode);
        Assert.EndsWith("lunate: step limit reached (3 steps)\n", errors, StringComparison.Ordinal);
        List<JsonElement> lines = PrintModeTestSupport.ParseLines(output);
        JsonElement limit = Assert.Single(lines, line =>
            PrintModeTestSupport.TypeOf(line) == "step_limit_reached"
        );
        Assert.Equal(3, limit.GetProperty("maxSteps").GetInt32());
    }

    [Fact]
    public async Task Cancellation_exits_130()
    {
        using var temp = new TempDirectory();
        using var cancellation = new CancellationTokenSource();
        var client = new CancellingChatClient(cancellation);
        PrintModeOptions options = PrintModeTestSupport.BaseOptions(
            temp,
            new FakeChatClientFactory(client)
        ) with
        {
            Prompt = "Hi",
        };
        using var output = new StringWriter();
        using var errors = new StringWriter();

        int exitCode = await PrintMode.RunAsync(options, output, errors, cancellation.Token);

        Assert.Equal(130, exitCode);
        Assert.Empty(output.ToString());
        Assert.Empty(errors.ToString());
    }

    [Fact]
    public async Task Environment_model_wins_over_the_settings_file()
    {
        using var temp = new TempDirectory();
        File.WriteAllText(
            temp.File("settings.json"),
            """{ "schemaVersion": 1, "model": "claude-sonnet-5-5" }"""
        );
        var factory = new FakeChatClientFactory(
            new ScriptedChatClient().Enqueue(Scripts.Text("ok"), Scripts.Stop())
        );
        PrintModeOptions options = PrintModeTestSupport.BaseOptions(temp, factory) with
        {
            Prompt = "Hi",
        };

        (int exitCode, _, _) = await PrintModeTestSupport.RunAsync(options);

        Assert.Equal(0, exitCode);
        Assert.Equal(PrintModeTestSupport.ModelId, factory.CreatedModel!.Id);
    }

    [Fact]
    public async Task A_launch_model_wins_over_the_resolved_settings()
    {
        // The settings file names one model and LUNATE_MODEL another; the launch flag wins over both.
        using var temp = new TempDirectory();
        File.WriteAllText(
            temp.File("settings.json"),
            """{ "schemaVersion": 1, "model": "claude-sonnet-5-5" }"""
        );
        var factory = new FakeChatClientFactory(
            new ScriptedChatClient().Enqueue(Scripts.Text("ok"), Scripts.Stop())
        );
        PrintModeOptions options = PrintModeTestSupport.BaseOptions(temp, factory) with
        {
            Prompt = "Hi",
            Launch = new LaunchOptions { Model = "gpt-4o" },
        };

        (int exitCode, string output, string errors) = await PrintModeTestSupport.RunAsync(options);

        Assert.Equal(0, exitCode);
        Assert.Equal("ok", output);
        Assert.Empty(errors);
        Assert.Equal("gpt-4o", factory.CreatedModel!.Id);
    }

    [Fact]
    public async Task A_launch_thinking_level_turns_thinking_on_over_the_default()
    {
        using var temp = new TempDirectory();
        File.WriteAllText(
            temp.File("models.json"),
            """
            {
              "schemaVersion": 1,
              "models": [
                { "id": "effort-model", "provider": "openai", "endpoint": null, "contextWindow": 128000, "supportsTools": true, "reasoning": "effort" }
              ]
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
            Environment = PrintModeTestSupport.Environment(model: "effort-model"),
            Launch = new LaunchOptions { Thinking = ThinkingLevel.High },
        };

        (int exitCode, string output, string errors) = await PrintModeTestSupport.RunAsync(options);

        Assert.Equal(0, exitCode);
        Assert.Equal("ok", output);
        Assert.Empty(errors);
        Assert.Equal(ReasoningEffort.High, Assert.Single(client.RequestOptions)?.Reasoning?.Effort);
    }

    [Fact]
    public async Task A_launch_thinking_level_wins_over_the_settings_file()
    {
        using var temp = new TempDirectory();
        File.WriteAllText(
            temp.File("settings.json"),
            """{ "schemaVersion": 1, "thinking": "low" }"""
        );
        File.WriteAllText(
            temp.File("models.json"),
            """
            {
              "schemaVersion": 1,
              "models": [
                { "id": "effort-model", "provider": "openai", "endpoint": null, "contextWindow": 128000, "supportsTools": true, "reasoning": "effort" }
              ]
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
            Environment = PrintModeTestSupport.Environment(model: "effort-model"),
            Launch = new LaunchOptions { Thinking = ThinkingLevel.High },
        };

        (int exitCode, string output, string errors) = await PrintModeTestSupport.RunAsync(options);

        Assert.Equal(0, exitCode);
        Assert.Equal("ok", output);
        Assert.Empty(errors);
        Assert.Equal(ReasoningEffort.High, Assert.Single(client.RequestOptions)?.Reasoning?.Effort);
    }

    [Fact]
    public async Task A_launch_model_not_in_the_catalog_fails_naming_it()
    {
        using var temp = new TempDirectory();
        var client = new ScriptedChatClient().Enqueue(Scripts.Text("ok"), Scripts.Stop());
        var factory = new FakeChatClientFactory(client);
        PrintModeOptions options = PrintModeTestSupport.BaseOptions(temp, factory) with
        {
            Prompt = "Hi",
            Launch = new LaunchOptions { Model = "nope-9000" },
        };

        (int exitCode, string output, string errors) = await PrintModeTestSupport.RunAsync(options);

        Assert.Equal(2, exitCode);
        Assert.Empty(output);
        Assert.Contains(
            "Model 'nope-9000' is not in the catalog",
            errors,
            StringComparison.Ordinal
        );
        Assert.Null(factory.CreatedModel);
        Assert.Empty(client.Requests);
    }

    [Fact]
    public async Task An_ambiguous_launch_model_is_a_usage_error_naming_both_candidates()
    {
        using var temp = new TempDirectory();
        WriteAmbiguousCatalog(temp);
        var factory = new FakeChatClientFactory(
            new ScriptedChatClient().Enqueue(Scripts.Text("ok"), Scripts.Stop())
        );
        PrintModeOptions options = PrintModeTestSupport.BaseOptions(temp, factory) with
        {
            Prompt = "Hi",
            Environment = PrintModeTestSupport.Environment(model: null),
            Launch = new LaunchOptions { Model = "shared-wire-id" },
        };

        (int exitCode, string output, string errors) = await PrintModeTestSupport.RunAsync(options);

        Assert.Equal(2, exitCode);
        Assert.Empty(output);
        Assert.Contains("ambiguous", errors, StringComparison.Ordinal);
        Assert.Contains("openai/shared-model", errors, StringComparison.Ordinal);
        Assert.Contains("groq/shared-model", errors, StringComparison.Ordinal);
        Assert.Null(factory.CreatedModel);
    }

    [Fact]
    public async Task An_ambiguous_configured_model_names_both_candidates_and_exits_one()
    {
        using var temp = new TempDirectory();
        WriteAmbiguousCatalog(temp);
        File.WriteAllText(
            temp.File("settings.json"),
            """{ "schemaVersion": 2, "model": "shared-wire-id" }"""
        );
        var factory = new FakeChatClientFactory(
            new ScriptedChatClient().Enqueue(Scripts.Text("ok"), Scripts.Stop())
        );
        PrintModeOptions options = PrintModeTestSupport.BaseOptions(temp, factory) with
        {
            Prompt = "Hi",
            Environment = PrintModeTestSupport.Environment(model: null),
        };

        (int exitCode, string output, string errors) = await PrintModeTestSupport.RunAsync(options);

        Assert.Equal(1, exitCode);
        Assert.Empty(output);
        Assert.Contains("ambiguous", errors, StringComparison.Ordinal);
        Assert.Contains("openai/shared-model", errors, StringComparison.Ordinal);
        Assert.Contains("groq/shared-model", errors, StringComparison.Ordinal);
        Assert.DoesNotContain("Unhandled exception", errors, StringComparison.Ordinal);
        Assert.DoesNotContain("   at ", errors, StringComparison.Ordinal);
        Assert.Null(factory.CreatedModel);
    }

    [Fact]
    public async Task A_missing_model_is_the_configure_it_refusal()
    {
        using var temp = new TempDirectory();
        PrintModeOptions options = PrintModeTestSupport.BaseOptions(
            temp,
            new FakeChatClientFactory(
                new ScriptedChatClient().Enqueue(Scripts.Text("ok"), Scripts.Stop())
            )
        ) with
        {
            Prompt = "Hi",
            Environment = PrintModeTestSupport.Environment(model: null),
        };

        (int exitCode, string output, string errors) = await PrintModeTestSupport.RunAsync(options);

        // Spec (The wizard trigger): a machine mode never opens the wizard, and the configure-it
        // refusal names `lunate setup` and its flags and exits 2 — not the pre-0.3 'model' text.
        Assert.Equal(2, exitCode);
        Assert.Empty(output);
        Assert.Contains("lunate setup", errors, StringComparison.Ordinal);
        Assert.Contains("--provider", errors, StringComparison.Ordinal);
        Assert.Contains("--model", errors, StringComparison.Ordinal);
        Assert.Contains("--credential", errors, StringComparison.Ordinal);
    }

    [Fact]
    public async Task An_unknown_model_points_at_discover()
    {
        using var temp = new TempDirectory();
        PrintModeOptions options = PrintModeTestSupport.BaseOptions(
            temp,
            new FakeChatClientFactory(
                new ScriptedChatClient().Enqueue(Scripts.Text("ok"), Scripts.Stop())
            )
        ) with
        {
            Prompt = "Hi",
            Environment = PrintModeTestSupport.Environment(model: "nope-9000"),
        };

        (int exitCode, string output, string errors) = await PrintModeTestSupport.RunAsync(options);

        Assert.Equal(1, exitCode);
        Assert.Empty(output);
        Assert.Contains("nope-9000", errors, StringComparison.Ordinal);
        Assert.Contains("--discover", errors, StringComparison.Ordinal);
    }

    [Fact]
    public async Task A_chat_usage_profile_runs_with_no_top_level_model()
    {
        using var temp = new TempDirectory();
        File.WriteAllText(temp.File("settings.json"), ChatUsageProfileTestSupport.SettingsJson());
        ChatUsageProfileTestSupport.SaveProvider(temp);
        var client = new ScriptedChatClient().Enqueue(Scripts.Text("ok"), Scripts.Stop());
        var factory = new FakeChatClientFactory(client);
        PrintModeOptions options = PrintModeTestSupport.BaseOptions(temp, factory) with
        {
            Prompt = "Hi",
            Environment = PrintModeTestSupport.Environment(model: null),
        };

        (int exitCode, string output, string errors) = await PrintModeTestSupport.RunAsync(options);

        Assert.Equal(0, exitCode);
        Assert.Equal("ok", output);
        Assert.Empty(errors);
        ModelInfo model = Assert.IsType<ModelInfo>(factory.CreatedModel);
        Assert.Equal(ChatUsageProfileTestSupport.ModelId, model.Id);
        Assert.Equal(new Uri(ChatUsageProfileTestSupport.Endpoint), model.Endpoint);
        Assert.Equal("openai-chat", model.ApiFamily);
        Assert.Equal(
            ChatUsageProfileTestSupport.HeaderValue,
            model.ProviderHeaders![ChatUsageProfileTestSupport.HeaderName]
        );
        Assert.Equal(ChatUsageProfileTestSupport.CredentialPlacement, model.CredentialPlacement);
        // The profile's reasoning level is the session's thinking level.
        Assert.Equal(ReasoningEffort.High, Assert.Single(client.RequestOptions)?.Reasoning?.Effort);
    }

    [Fact]
    public async Task A_chat_usage_profile_wins_over_a_top_level_model()
    {
        using var temp = new TempDirectory();
        File.WriteAllText(
            temp.File("settings.json"),
            ChatUsageProfileTestSupport.SettingsJson(ChatUsageProfileTestSupport.LegacyModelId)
        );
        ChatUsageProfileTestSupport.SaveProvider(temp);
        var factory = new FakeChatClientFactory(
            new ScriptedChatClient().Enqueue(Scripts.Text("ok"), Scripts.Stop())
        );
        PrintModeOptions options = PrintModeTestSupport.BaseOptions(temp, factory) with
        {
            Prompt = "Hi",
            Environment = PrintModeTestSupport.Environment(model: null),
        };

        (int exitCode, _, string errors) = await PrintModeTestSupport.RunAsync(options);

        Assert.Equal(0, exitCode);
        Assert.Empty(errors);
        Assert.Equal(ChatUsageProfileTestSupport.ModelId, factory.CreatedModel?.Id);
    }

    [Fact]
    public async Task A_legacy_top_level_model_still_runs_without_a_chat_usage()
    {
        using var temp = new TempDirectory();
        File.WriteAllText(
            temp.File("settings.json"),
            $$"""
            { "schemaVersion": 2, "model": "{{ChatUsageProfileTestSupport.LegacyModelId}}" }
            """
        );
        var factory = new FakeChatClientFactory(
            new ScriptedChatClient().Enqueue(Scripts.Text("ok"), Scripts.Stop())
        );
        PrintModeOptions options = PrintModeTestSupport.BaseOptions(temp, factory) with
        {
            Prompt = "Hi",
            Environment = PrintModeTestSupport.Environment(model: null),
        };

        (int exitCode, string output, string errors) = await PrintModeTestSupport.RunAsync(options);

        Assert.Equal(0, exitCode);
        Assert.Equal("ok", output);
        Assert.Empty(errors);
        ModelInfo model = Assert.IsType<ModelInfo>(factory.CreatedModel);
        Assert.Equal(ChatUsageProfileTestSupport.LegacyModelId, model.Id);
        Assert.Null(model.Endpoint);
    }

    private static void WriteAmbiguousCatalog(TempDirectory temp) =>
        File.WriteAllText(
            temp.File("models.json"),
            """
            {
              "schemaVersion": 2,
              "models": [
                { "id": "openai/shared-model", "provider": "openai", "wireId": "shared-wire-id" },
                { "id": "groq/shared-model", "provider": "groq", "wireId": "shared-wire-id" }
              ]
            }
            """
        );

    private static Session SeedSession(string root, string cwd, string text, DateTime modified)
    {
        Directory.CreateDirectory(root);
        string provisional = Path.Combine(root, Path.GetRandomFileName());
        Session created = Session.Create(provisional, cwd, null, cwd);
        created.AppendMessage(new ChatMessage(ChatRole.User, text));
        string path = Path.Combine(root, SessionPaths.SessionFileName(created.SessionId));
        File.Move(provisional, path);
        File.SetLastWriteTimeUtc(path, modified);
        return Session.Load(path);
    }

    private static Session SeedSessionWithId(string root, string cwd, string id, string text)
    {
        Directory.CreateDirectory(root);
        string provisional = Path.Combine(root, Path.GetRandomFileName());
        Session created = Session.Create(provisional, cwd, null, cwd, id, TimeProvider.System);
        created.AppendMessage(new ChatMessage(ChatRole.User, text));
        string path = Path.Combine(root, SessionPaths.SessionFileName(id));
        File.Move(provisional, path);
        return Session.Load(path);
    }
}

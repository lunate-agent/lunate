using System.Text.Json;

namespace Lunate.Coding.Tests;

/// <summary>
/// A print run composes and starts the configured MCP servers but offers none of their tools: the
/// mode's allowlist is the four work tools, so an MCP tool is never declared and a call to it is the
/// loop's teaching unknown-tool result. Approval of an MCP call is the interactive session's path
/// (its end-to-end test covers it) and the policy mapping itself is
/// <see cref="NonInteractiveApproverTests"/>'s; print mode cannot reach a call to apply it to.
/// </summary>
[Collection("mcp-processes")]
public sealed class McpPrintModeWithholdingTests
{
    [Fact]
    public async Task An_mcp_tool_is_withheld_while_its_server_starts()
    {
        using var temp = new TempDirectory();
        string marker = temp.File("marker.txt");
        string config = temp.File("mcp.json");
        File.WriteAllText(config, McpTestServerSupport.ConfigJson("test", marker));
        var client = new ScriptedChatClient()
            .Enqueue(
                Scripts.Call("call-1", "test__echo", Scripts.Args(("text", "round trip"))),
                Scripts.ToolCalls()
            )
            .Enqueue(Scripts.Text("Done."), Scripts.Stop());
        PrintModeOptions options = PrintModeTestSupport.BaseOptions(
            temp,
            new FakeChatClientFactory(client)
        ) with
        {
            Prompt = "Echo it.",
            Json = true,
            Yolo = true,
            McpConfigPath = config,
        };

        (int exitCode, string output, string errors) = await PrintModeTestSupport.RunAsync(options);

        Assert.Equal(0, exitCode);
        Assert.Contains($"lunate: {PrintMode.YoloWarning}\n", errors, StringComparison.Ordinal);
        // The configured server still starts and its tools are composed, then withheld.
        Assert.True(File.Exists(marker), "the configured MCP server must still start");
        Assert.Equal(
            ["read", "write", "edit", "bash"],
            client.RequestOptions[0]!.Tools!.Select(tool => tool.Name)
        );
        JsonElement result = Assert.Single(PrintModeTestSupport.ParseLines(output), line =>
            PrintModeTestSupport.TypeOf(line) == "tool_call_result"
        );
        Assert.True(result.GetProperty("isError").GetBoolean());
        Assert.Contains(
            "Unknown tool 'test__echo'",
            result.GetProperty("output").GetString()!,
            StringComparison.Ordinal
        );
        Assert.Contains("Done.", output, StringComparison.Ordinal);
    }
}

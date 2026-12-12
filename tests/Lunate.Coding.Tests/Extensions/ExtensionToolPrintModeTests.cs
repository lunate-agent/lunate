using System.Text.Json;
using Lunate.Extensibility;

namespace Lunate.Coding.Tests;

/// <summary>
/// A print run composes the extension host but not its tools: the print overlay's allowlist is the
/// four work tools, so an extension-contributed tool is never declared and a call to it is the
/// loop's teaching unknown-tool result. The extension tool's own execution path is covered by the
/// interactive session's end-to-end tests, where the tool is offered.
/// </summary>
public sealed class ExtensionToolPrintModeTests
{
    [Fact]
    public async Task A_print_run_withholds_a_tool_an_extension_contributes()
    {
        using var temp = new TempDirectory();
        string store = temp.File("store");
        ToolFixture.Install(store, settings: """{"tools":[{"name":"echo"}]}""");
        var log = new RecordingExtensionLog();
        var client = new ScriptedChatClient()
            .Enqueue(
                Scripts.Call("call-1", "tools__echo", Scripts.Args(("q", "hello"))),
                Scripts.ToolCalls()
            )
            .Enqueue(Scripts.Text("final answer"), Scripts.Stop());
        PrintModeOptions options = PrintModeTestSupport.BaseOptions(
            temp,
            new FakeChatClientFactory(client)
        ) with
        {
            Prompt = "go",
            Json = true,
            Yolo = true,
            Extensions = new ExtensionSeams { StorePath = store, Log = log },
        };

        (int exitCode, string output, string errors) = await PrintModeTestSupport.RunAsync(options);

        Assert.Equal(0, exitCode);
        string[] offered =
        [
            .. client.RequestOptions[0]!.Tools!.Select(tool => tool.Name ?? string.Empty),
        ];
        Assert.Equal(["read", "write", "edit", "bash"], offered);
        // The run composed the extension (its log is clean) but not the tool it contributed.
        Assert.False(log.Contains("error"), string.Join("\n", log.Messages));
        List<JsonElement> lines = PrintModeTestSupport.ParseLines(output);
        JsonElement call = Assert.Single(lines, line =>
            PrintModeTestSupport.TypeOf(line) == "tool_call_result"
        );
        Assert.True(call.GetProperty("isError").GetBoolean());
        Assert.Contains(
            "Unknown tool 'tools__echo'",
            call.GetProperty("output").GetString()!,
            StringComparison.Ordinal
        );
        Assert.Contains("final answer", output, StringComparison.Ordinal);
    }
}

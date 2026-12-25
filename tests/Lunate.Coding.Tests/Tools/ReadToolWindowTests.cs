using System.Text.Json;
using Lunate.Agent;

namespace Lunate.Coding.Tests;

public sealed class ReadToolWindowTests
{
    [Fact]
    public async Task The_default_read_window_follows_the_tool_context()
    {
        using var temp = new TempDirectory();
        string content = string.Join('\n', Enumerable.Range(1, 2505)) + "\n";
        File.WriteAllText(temp.File("Many.txt"), content);

        ToolResult result = await ReadAsync(temp, """{"path":"Many.txt"}""", readWindow: 2_000);

        Assert.False(result.IsError);
        string[] lines = result.Output.Split('\n');
        Assert.Equal(2_001, lines.Length);
        Assert.Equal("  2000|2000", lines[1999]);
        Assert.Equal("[lines 1\u20132000 of 2505, use offset to continue]", lines[^1]);
    }

    [Fact]
    public async Task The_limit_is_clamped_to_the_tool_context_read_window()
    {
        using var temp = new TempDirectory();
        string content = string.Join('\n', Enumerable.Range(1, 3005)) + "\n";
        File.WriteAllText(temp.File("Many.txt"), content);

        ToolResult result = await ReadAsync(
            temp,
            """{"path":"Many.txt","limit":9000}""",
            readWindow: 3_000
        );

        Assert.False(result.IsError);
        string[] lines = result.Output.Split('\n');
        Assert.Equal(3_001, lines.Length);
        Assert.Equal("  3000|3000", lines[2999]);
        Assert.Equal("[lines 1\u20133000 of 3005, use offset to continue]", lines[^1]);
    }

    [Fact]
    public async Task A_larger_read_window_admits_more_lines_by_default()
    {
        using var temp = new TempDirectory();
        string content = string.Join('\n', Enumerable.Range(1, 9000)) + "\n";
        File.WriteAllText(temp.File("Many.txt"), content);

        ToolResult result = await ReadAsync(temp, """{"path":"Many.txt"}""", readWindow: 8_000);

        Assert.False(result.IsError);
        string[] lines = result.Output.Split('\n');
        Assert.Equal(8_001, lines.Length);
        Assert.Equal("  8000|8000", lines[7999]);
        Assert.Equal("[lines 1\u20138000 of 9000, use offset to continue]", lines[^1]);
    }

    private static async Task<ToolResult> ReadAsync(
        TempDirectory temp,
        string arguments,
        int readWindow
    )
    {
        var tool = new ReadTool(new Workspace(temp.Root));
        var args = JsonDocument.Parse(arguments).RootElement.Clone();
        return await tool.ExecuteAsync(
            args,
            new ToolContext(temp.Root, new NullAgentEvents()) { ReadWindowLines = readWindow },
            CancellationToken.None
        );
    }
}

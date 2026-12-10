using Lunate.Agent;
using Microsoft.Extensions.AI;

namespace Lunate.Coding.Tests;

/// <summary>
/// The web tools sit on the <c>bash</c> approval tier: Execute risk, declined by an unattended
/// approver and allowed only by the explicit yolo flag. A print run offers no web tool at all
/// (ADR-0048's mode layer), so there is no call for either rule to decide.
/// </summary>
public sealed class WebToolApprovalTests
{
    [Fact]
    public void Both_web_tools_declare_execute_risk()
    {
        Assert.Equal(ToolRisk.Execute, new WebSearchTool().Risk);
        Assert.Equal(ToolRisk.Execute, new WebFetchTool().Risk);
        Assert.Equal("web_search", new WebSearchTool().Name);
        Assert.Equal("web_fetch", new WebFetchTool().Name);
    }

    [Theory]
    [InlineData(ApprovalPolicy.Ask)]
    [InlineData(ApprovalPolicy.AutoEdit)]
    public async Task No_unattended_policy_allows_a_web_call(ApprovalPolicy policy)
    {
        var approver = new NonInteractiveApprover(policy, yolo: false);

        Assert.False(
            await approver.ApproveAsync(
                Request(new WebSearchTool()),
                TestContext.Current.CancellationToken
            )
        );
        Assert.False(
            await approver.ApproveAsync(
                Request(new WebFetchTool()),
                TestContext.Current.CancellationToken
            )
        );
    }

    [Fact]
    public async Task Yolo_allows_a_web_call()
    {
        var approver = new NonInteractiveApprover(ApprovalPolicy.Ask, yolo: true);

        Assert.True(
            await approver.ApproveAsync(
                Request(new WebFetchTool()),
                TestContext.Current.CancellationToken
            )
        );
    }

    [Fact]
    public async Task Print_mode_offers_no_web_tool_to_deny()
    {
        using var temp = new TempDirectory();
        var client = new ScriptedChatClient()
            .Enqueue(
                Scripts.Call("call-1", "web_fetch", Scripts.Args(("url", "https://example.test/"))),
                Scripts.ToolCalls()
            )
            .Enqueue(Scripts.Text("Cannot."), Scripts.Stop());
        PrintModeOptions options = PrintModeTestSupport.BaseOptions(
            temp,
            new FakeChatClientFactory(client)
        ) with
        {
            Prompt = "Fetch that page.",
        };

        (int exitCode, string output, string errors) = await PrintModeTestSupport.RunAsync(options);

        Assert.Equal(0, exitCode);
        Assert.Equal("Cannot.", output);
        // No approval decision: the print overlay withholds the web tools, so the call is the
        // loop's unknown-tool result and the one diagnostic is the failed tool, not a policy.
        Assert.DoesNotContain("approval policy", errors, StringComparison.Ordinal);
        Assert.Contains("tool 'web_fetch' failed", errors, StringComparison.Ordinal);
        Assert.DoesNotContain(client.RequestOptions[0]!.Tools!, tool =>
            string.Equals(tool.Name, "web_fetch", StringComparison.Ordinal)
            || string.Equals(tool.Name, "web_search", StringComparison.Ordinal)
        );
        FunctionResultContent result = Assert.Single(
            client.Requests[1].WithoutMeter()[^1].Contents.OfType<FunctionResultContent>()
        );
        Assert.Contains(
            "Unknown tool 'web_fetch'",
            result.Result!.ToString()!,
            StringComparison.Ordinal
        );
    }

    private static ApprovalRequest Request(ITool tool) =>
        new(
            tool,
            WebTestSupport.Args("""{"url":"https://example.test/","query":"x"}"""),
            "run_1",
            null,
            0
        );
}

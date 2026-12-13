using System.ComponentModel;
using System.Diagnostics;
using System.Text.Json;
using Lunate.Agent;

namespace Lunate.Coding.Tests;

public sealed partial class BashBackgroundJobTests
{
    private static async Task<(string Id, ToolResult Start)> StartAsync(
        BashTool tool,
        string command
    )
    {
        ToolResult start = await tool.ExecuteAsync(
            Args(JsonSerializer.Serialize(new { command, background = true })),
            Context,
            CancellationToken.None
        );
        Assert.False(start.IsError, start.Output);
        const string marker = "started background job ";
        int begin = start.Output.IndexOf(marker, StringComparison.Ordinal) + marker.Length;
        int end = start.Output.IndexOf(';', begin);
        Assert.True(begin >= marker.Length && end > begin, start.Output);
        return (start.Output[begin..end], start);
    }

    private static async Task<ToolResult> ReadUntilAsync(
        BashOutputTool tool,
        string id,
        Func<string, bool> done
    )
    {
        DateTime deadline = DateTime.UtcNow + WaitBudgets.SpawnWindow;
        var text = new System.Text.StringBuilder();
        ToolResult last;
        do
        {
            last = await tool.ExecuteAsync(JobArgs(id), Context, CancellationToken.None);
            text.Append(last.Output);
            if (done(text.ToString()))
            {
                return last with { Output = text.ToString() };
            }

            await Task.Delay(WaitBudgets.PollInterval);
        } while (DateTime.UtcNow < deadline);

        return last with
        {
            Output = text.ToString(),
        };
    }

    private static async Task WaitUntilEndedAsync(BashTool tool, string id)
    {
        DateTime deadline = DateTime.UtcNow + WaitBudgets.SpawnWindow;
        while (tool.Jobs.Find(id) is { IsRunning: true })
        {
            if (DateTime.UtcNow > deadline)
            {
                Assert.Fail($"background job {id} did not end within the spawn window");
            }

            await Task.Delay(WaitBudgets.PollInterval);
        }
    }

    /// <summary>
    /// A background job that starts a child and leaves it behind: the shell keeps running until the
    /// test releases it, then exits, so the child it started stays in the job's process group after
    /// the direct shell is reaped — the state #1155's kill missed, and one a test can only observe
    /// if it pins the child before the shell goes.
    /// </summary>
    private static string LeftoverChildCommand(string leftover) =>
        $"{leftover} & while [ ! -f pinned ]; do sleep 0.05; done";

    private static string TreeCommand() =>
        OperatingSystem.IsWindows()
            ? "powershell.exe -NoProfile -Command 'Set-Content -Path grandchild.pid -Value $PID; Start-Sleep 300' & sleep 300"
            : "sh -c 'echo $$ > grandchild.pid; exec sleep 300' & sleep 300";

    /// <summary>
    /// Kills the pinned child if a failed assertion left it running, so the suite never inherits a
    /// <c>sleep 300</c> a broken job kill abandoned.
    /// </summary>
    private static void KillIfAlive(ChildProcess child)
    {
        if (child.Pid == 0 || !ChildProcessProbe.IsStillAlive(child))
        {
            return;
        }

        try
        {
            using Process process = Process.GetProcessById(child.Pid);
            process.Kill();
        }
        catch (Exception exception)
            when (exception is ArgumentException or InvalidOperationException or Win32Exception)
        {
            // Already gone between the check and the kill: the cleanup is best effort.
        }
    }

    private static JsonElement JobArgs(string id) =>
        JsonSerializer.SerializeToElement(new { job_id = id });

    /// <summary>
    /// A background process whose command has already ended: its streams are at end-of-file and
    /// its exit is immediate, which is the state a natural shell exit leaves behind.
    /// </summary>
    private sealed class EndedProcess : IExecutionProcess
    {
        private readonly StreamReader _stdout;
        private readonly StreamReader _stderr;

        public int CancelCalls { get; private set; }

        public int Id => 4242;

        public StreamReader StandardOutput => _stdout;

        public StreamReader StandardError => _stderr;

        public StreamWriter? StandardInput => null;

        public EndedProcess()
        {
            _stdout = new StreamReader(new MemoryStream());
            _stderr = new StreamReader(new MemoryStream());
        }

        public Task<int> WaitForExitAsync(CancellationToken cancellationToken) =>
            Task.FromResult(0);

        public ValueTask CancelAsync()
        {
            CancelCalls++;
            return ValueTask.CompletedTask;
        }

        public void Dispose()
        {
            _stdout.Dispose();
            _stderr.Dispose();
        }
    }

    private static JsonElement Args(string arguments) =>
        JsonDocument.Parse(arguments).RootElement.Clone();

    private sealed class NullAgentEvents : IAgentEvents
    {
        public void Emit(AgentEvent agentEvent) { }
    }
}

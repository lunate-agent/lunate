using Lunate.Agent;

namespace Lunate.Coding.Tests;

/// <summary>
/// The finish dispatch: each way a print run can end maps onto the print-mode contract's exit code
/// and one stderr diagnostic, and the answer is written for every finish reason — a limit stop
/// included — never for a run that produced none.
/// </summary>
public sealed class PrintFinishTests
{
    [Fact]
    public void A_token_limit_stop_keeps_the_answer_and_names_the_limit()
    {
        (int exitCode, string output, string errors) = Finish(
            new RunFinished("run_1", StopReasons.TokenLimit),
            answer: "Partial answer."
        );

        Assert.Equal(1, exitCode);
        Assert.Equal("Partial answer.", output);
        Assert.Equal("lunate: the run stopped at the token limit.\n", errors);
        Assert.DoesNotContain("without a finish event", errors, StringComparison.Ordinal);
    }

    [Fact]
    public void A_stream_without_a_stop_reason_keeps_the_no_finish_diagnostic()
    {
        (int exitCode, string output, string errors) = Finish(terminal: null, answer: null);

        Assert.Equal(1, exitCode);
        Assert.Equal("", output);
        Assert.Equal("lunate: the run ended without a finish event.\n", errors);
    }

    [Fact]
    public void An_unmapped_stop_reason_is_reported_as_itself()
    {
        (int exitCode, string output, string errors) = Finish(
            new RunFinished("run_1", "future_reason"),
            answer: null
        );

        Assert.Equal(1, exitCode);
        Assert.Equal("", output);
        Assert.Equal("lunate: the run ended with the finish reason 'future_reason'.\n", errors);
        Assert.DoesNotContain("without a finish event", errors, StringComparison.Ordinal);
    }

    private static (int ExitCode, string Output, string Errors) Finish(
        RunFinished? terminal,
        string? answer
    )
    {
        var summary = new PrintRunSummary(ApprovalPolicy.Ask);
        if (answer is not null)
        {
            summary.Observe(new TextMessageStart("run_1", "msg_1"));
            summary.Observe(new TextMessageContent("run_1", "msg_1", answer));
            summary.Observe(new TextMessageEnd("run_1", "msg_1"));
        }

        if (terminal is not null)
        {
            summary.Observe(terminal);
        }

        using var output = new StringWriter();
        using var errors = new StringWriter();
        int exitCode = PrintMode.Finish(
            summary,
            cancelled: false,
            json: false,
            output,
            new PrintUserInteraction(errors)
        );
        // stderr diagnostics use the platform newline by design; the tests compare lines.
        return (
            exitCode,
            output.ToString(),
            errors.ToString().Replace("\r\n", "\n", StringComparison.Ordinal)
        );
    }
}

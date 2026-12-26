using System.Globalization;
using System.Text.Json;

namespace Lunate.Coding.Tests;

/// <summary>
/// The timestamp contract of a written trajectory: every line is ISO-8601 UTC, non-decreasing,
/// shares the session record's clock, and a tool call's start and end bracket its execution so its
/// duration is a subtraction from the trajectory alone.
/// </summary>
public sealed class PrintEventTimestampTests
{
    private static readonly DateTimeOffset Origin = new(2030, 1, 2, 3, 4, 5, TimeSpan.Zero);
    private static readonly TimeSpan Step = TimeSpan.FromMilliseconds(1);

    [Fact]
    public async Task Trajectory_events_carry_iso_utc_non_decreasing_timestamps_and_agree_with_the_session()
    {
        using var temp = new TempDirectory();
        File.WriteAllText(temp.File("note.txt"), "hello\n");
        var clock = new SteppingClock(Origin, Step);
        var client = new ScriptedChatClient()
            .Enqueue(
                Scripts.Text("Checking. "),
                Scripts.Call("call-1", "read", Scripts.Args(("path", "note.txt"))),
                Scripts.ToolCalls()
            )
            .Enqueue(Scripts.Text("Done."), Scripts.Stop());
        PrintModeOptions options = PrintModeTestSupport.BaseOptions(
            temp,
            new FakeChatClientFactory(client)
        ) with
        {
            Prompt = "Read the note.",
            Json = true,
            Yolo = true,
            TimeProvider = clock,
        };

        (int exitCode, string output, _) = await PrintModeTestSupport.RunAsync(options);

        Assert.Equal(0, exitCode);
        List<JsonElement> lines = PrintModeTestSupport.ParseLines(output);
        Assert.NotEmpty(lines);
        Assert.Contains(lines, line => PrintModeTestSupport.TypeOf(line) == "warning");

        DateTimeOffset previous = DateTimeOffset.MinValue;
        List<DateTimeOffset> trajectoryStamps = [];
        foreach (JsonElement line in lines)
        {
            string text = line.GetProperty("timestamp").GetString()!;
            Assert.True(
                DateTimeOffset.TryParse(
                    text,
                    CultureInfo.InvariantCulture,
                    DateTimeStyles.RoundtripKind,
                    out DateTimeOffset stamp
                ),
                $"line '{PrintModeTestSupport.TypeOf(line)}' has no parseable timestamp: '{text}'"
            );
            Assert.Equal(TimeSpan.Zero, stamp.Offset);
            Assert.Equal(stamp.UtcDateTime.ToString("O", CultureInfo.InvariantCulture), text);
            Assert.True(
                stamp >= previous,
                $"timestamp {text} of '{PrintModeTestSupport.TypeOf(line)}' moved before {previous:O}"
            );
            previous = stamp;
            trajectoryStamps.Add(stamp);
        }

        Assert.InRange(trajectoryStamps[0], Origin, Origin + TimeSpan.FromSeconds(5));
        Assert.InRange(previous, Origin, Origin + TimeSpan.FromSeconds(5));

        string sessionPath = Path.Combine(
            temp.File("sessions"),
            PrintModeTestSupport.SingleSessionId(temp) + ".jsonl"
        );
        List<DateTimeOffset> sessionStamps = [];
        foreach (string line in File.ReadLines(sessionPath))
        {
            using JsonDocument document = JsonDocument.Parse(line);
            JsonElement root = document.RootElement;
            string property = root.TryGetProperty("timestamp", out _) ? "timestamp" : "created";
            sessionStamps.Add(
                DateTimeOffset.Parse(
                    root.GetProperty(property).GetString()!,
                    CultureInfo.InvariantCulture,
                    DateTimeStyles.RoundtripKind
                )
            );
        }

        Assert.NotEmpty(sessionStamps);
        TimeSpan tolerance = TimeSpan.FromSeconds(5);
        Assert.All(sessionStamps, sessionStamp =>
            Assert.InRange(sessionStamp, Origin, Origin + tolerance)
        );
        foreach (DateTimeOffset trajectoryStamp in trajectoryStamps)
        {
            Assert.All(sessionStamps, sessionStamp =>
                Assert.True(
                    (trajectoryStamp - sessionStamp).Duration() <= tolerance,
                    $"trajectory timestamp {trajectoryStamp:O} and session timestamp {sessionStamp:O} drifted apart"
                )
            );
        }
    }

    [Fact]
    public async Task Trajectory_tool_call_start_and_end_are_present_ordered_and_give_its_duration()
    {
        using var temp = new TempDirectory();
        File.WriteAllText(temp.File("note.txt"), "hello\n");
        var clock = new SteppingClock(Origin, TimeSpan.FromMilliseconds(25));
        var client = new ScriptedChatClient()
            .Enqueue(
                Scripts.Call("call-1", "read", Scripts.Args(("path", "note.txt"))),
                Scripts.ToolCalls()
            )
            .Enqueue(Scripts.Text("Done."), Scripts.Stop());
        PrintModeOptions options = PrintModeTestSupport.BaseOptions(
            temp,
            new FakeChatClientFactory(client)
        ) with
        {
            Prompt = "Read the note.",
            Json = true,
            TimeProvider = clock,
        };

        (int exitCode, string output, _) = await PrintModeTestSupport.RunAsync(options);

        Assert.Equal(0, exitCode);
        List<JsonElement> lines = PrintModeTestSupport.ParseLines(output);
        int startIndex = lines.FindIndex(line =>
            PrintModeTestSupport.TypeOf(line) == "tool_call_start"
            && line.GetProperty("callId").GetString() == "call-1"
        );
        int endIndex = lines.FindIndex(line =>
            PrintModeTestSupport.TypeOf(line) == "tool_call_end"
            && line.GetProperty("callId").GetString() == "call-1"
        );
        int resultIndex = lines.FindIndex(line =>
            PrintModeTestSupport.TypeOf(line) == "tool_call_result"
            && line.GetProperty("callId").GetString() == "call-1"
        );
        Assert.True(startIndex >= 0, "the trajectory has no tool_call_start for call-1");
        Assert.True(endIndex > startIndex, "the trajectory has no tool_call_end after the start");
        Assert.True(resultIndex > endIndex, "tool_call_end must precede tool_call_result");

        DateTimeOffset start = TimestampOf(lines[startIndex]);
        DateTimeOffset end = TimestampOf(lines[endIndex]);
        Assert.True(end >= start, "the call's end timestamp moved before its start");
        Assert.True(
            end - start >= TimeSpan.FromMilliseconds(25),
            $"the call's duration {end - start} does not come from the trajectory timestamps"
        );
    }

    private static DateTimeOffset TimestampOf(JsonElement line) =>
        DateTimeOffset.Parse(
            line.GetProperty("timestamp").GetString()!,
            CultureInfo.InvariantCulture,
            DateTimeStyles.RoundtripKind
        );

    private sealed class SteppingClock(DateTimeOffset origin, TimeSpan step) : TimeProvider
    {
        private readonly object _gate = new();
        private DateTimeOffset _now = origin;

        public override DateTimeOffset GetUtcNow()
        {
            lock (_gate)
            {
                _now += step;
                return _now;
            }
        }
    }
}

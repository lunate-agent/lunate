using System.Globalization;
using Lunate.Ai;
using Microsoft.Extensions.AI;
using static Lunate.Agent.Tests.AgentTestSupport;

namespace Lunate.Agent.Tests;

/// <summary>
/// The turn meter: the numbers it renders (culture-invariantly, with the footer's money rules and
/// the elapsed-time shapes) and its two independent layers — the model request's transient trailing
/// message, which is absent when the model layer is off, and the host's observer, which runs for a
/// footer-only meter without changing the request.
/// </summary>
public sealed class TurnMeterTests
{
    private static readonly TurnMeter Sample = new(
        StepsUsed: 3,
        MaxSteps: 50,
        SpendUsd: 1.25m,
        Elapsed: TimeSpan.FromSeconds(62)
    );

    [Fact]
    public void The_default_text_renders_every_number()
    {
        Assert.Equal(
            "[meter] steps 3/50 · 47 left · $1.25 · 1m02s",
            Sample.Format(TurnMeter.DefaultText)
        );
    }

    [Fact]
    public void The_template_renders_the_placeholders_it_names()
    {
        Assert.Equal("3/50 left=47", Sample.Format("{steps}/{max} left={remaining}"));
    }

    [Theory]
    [InlineData(0, "0s")]
    [InlineData(45, "45s")]
    [InlineData(62, "1m02s")]
    [InlineData(123, "2m03s")]
    [InlineData(3720, "1h02m")]
    public void Elapsed_renders_in_seconds_minutes_and_hours(int seconds, string expected)
    {
        var meter = new TurnMeter(0, 50, 0m, TimeSpan.FromSeconds(seconds));

        Assert.Equal(expected, meter.Format("{elapsed}"));
    }

    [Fact]
    public void A_negative_elapsed_renders_as_zero()
    {
        var meter = new TurnMeter(0, 50, 0m, TimeSpan.FromSeconds(-5));

        Assert.Equal("0s", meter.Format("{elapsed}"));
    }

    [Fact]
    public void An_unpriced_spend_is_never_zero()
    {
        var meter = new TurnMeter(0, 50, null, TimeSpan.Zero);

        Assert.Equal("unpriced", meter.Format("{spend}"));
    }

    [Fact]
    public void A_sub_cent_spend_keeps_the_footer_money_format()
    {
        var meter = new TurnMeter(0, 50, 0.00003m, TimeSpan.Zero);

        Assert.Equal("<$0.0001", meter.Format("{spend}"));
    }

    [Fact]
    public void Remaining_never_reads_negative()
    {
        var meter = new TurnMeter(51, 50, 0m, TimeSpan.Zero);

        Assert.Equal(0, meter.StepsRemaining);
    }

    [Fact]
    public void The_meter_ignores_the_machine_culture()
    {
        CultureInfo original = CultureInfo.CurrentCulture;
        try
        {
            CultureInfo.CurrentCulture = new CultureInfo("de-AT");

            Assert.Equal(
                "[meter] steps 3/50 · 47 left · $1.25 · 1m02s",
                Sample.Format(TurnMeter.DefaultText)
            );
        }
        finally
        {
            CultureInfo.CurrentCulture = original;
        }
    }

    [Fact]
    public async Task Every_model_call_carries_the_meter_and_the_observer_sees_it()
    {
        List<string> observed = [];
        var client = new ScriptedChatClient()
            .Enqueue(
                LoopScripts.Call("call_1", "read", LoopScripts.Args(("path", "a.txt"))),
                LoopScripts.ToolCalls()
            )
            .Enqueue(LoopScripts.Text("Done"), LoopScripts.Stop());
        var harness = new AgentHarness(
            client,
            Registry(ReadTool("contents")),
            new AgentHarnessOptions { Meter = new TurnMeterOptions { Observe = observed.Add } }
        );

        await Run(harness);

        Assert.Equal(2, client.Requests.Count);
        Assert.Equal(
            "[meter] steps 0/50 · 50 left · $0.00 · 0s",
            client.Requests[0].Messages[^1].Text
        );
        Assert.Equal(
            "[meter] steps 1/50 · 49 left · $0.00 · 0s",
            client.Requests[1].Messages[^1].Text
        );
        Assert.Equal(client.Requests[0].Messages[^1].Text, observed[0]);
        Assert.Equal(client.Requests[1].Messages[^1].Text, observed[1]);
    }

    [Fact]
    public async Task The_meter_leaves_the_prompt_prefix_untouched()
    {
        var client = new ScriptedChatClient()
            .Enqueue(
                LoopScripts.Call("call_1", "read", LoopScripts.Args(("path", "a.txt"))),
                LoopScripts.ToolCalls()
            )
            .Enqueue(LoopScripts.Text("Done"), LoopScripts.Stop());
        var harness = new AgentHarness(
            client,
            Registry(ReadTool("contents")),
            new AgentHarnessOptions
            {
                SystemPrompt = "You are Lunate.",
                Meter = new TurnMeterOptions(),
            }
        );

        await Run(harness);

        IReadOnlyList<ChatMessage> first = client.Requests[0].Messages;
        IReadOnlyList<ChatMessage> second = client.Requests[1].Messages;
        // Every message of the first request except its trailing meter is the second request's
        // opening prefix, byte for byte — the system message included.
        Assert.Equal(
            first.Take(first.Count - 1).Select(Described),
            second.Take(first.Count - 1).Select(Described)
        );
    }

    [Fact]
    public async Task The_meter_is_not_persisted()
    {
        using var temp = new TempDirectory();
        Session session = Session.Create(temp.File("s.jsonl"), temp.Root);
        var client = new ScriptedChatClient().Enqueue(LoopScripts.Text("Done"), LoopScripts.Stop());
        var harness = new AgentHarness(
            client,
            Registry(),
            new AgentHarnessOptions
            {
                Session = session,
                WorkingDirectory = temp.Root,
                Meter = new TurnMeterOptions(),
            }
        );

        await Run(harness);

        Assert.Contains("[meter]", client.Requests[0].Messages[^1].Text, StringComparison.Ordinal);
        Assert.DoesNotContain(
            "[meter]",
            File.ReadAllText(temp.File("s.jsonl")),
            StringComparison.Ordinal
        );
    }

    [Fact]
    public async Task A_footer_only_meter_observes_without_touching_the_request()
    {
        List<string> observed = [];
        var client = new ScriptedChatClient().Enqueue(LoopScripts.Text("Done"), LoopScripts.Stop());
        var harness = new AgentHarness(
            client,
            Registry(),
            new AgentHarnessOptions
            {
                Meter = new TurnMeterOptions { AppendToRequest = false, Observe = observed.Add },
            }
        );

        await Run(harness);

        // The TUI layer runs while the model-context layer is off, so the request stays
        // byte-for-byte the unmetered one and the observer still gets the model's numbers.
        Assert.DoesNotContain(client.Requests[0].Messages, message =>
            message.Text.Contains("[meter]", StringComparison.Ordinal)
        );
        Assert.Equal(["[meter] steps 0/50 · 50 left · $0.00 · 0s"], observed);
    }

    [Fact]
    public async Task A_disabled_meter_adds_no_message()
    {
        var client = new ScriptedChatClient().Enqueue(LoopScripts.Text("Done"), LoopScripts.Stop());
        var harness = new AgentHarness(client, Registry());

        await Run(harness);

        Assert.DoesNotContain(client.Requests[0].Messages, message =>
            message.Text.Contains("[meter]", StringComparison.Ordinal)
        );
    }

    [Fact]
    public async Task The_meter_message_is_marked_as_transient_context()
    {
        var client = new ScriptedChatClient().Enqueue(LoopScripts.Text("Done"), LoopScripts.Stop());
        var harness = new AgentHarness(
            client,
            Registry(),
            new AgentHarnessOptions { Meter = new TurnMeterOptions() }
        );

        await Run(harness);

        // The recording digest leaves a marked message out, so the meter's text and on/off never
        // invalidate a committed replay fixture.
        Assert.True(
            client
                .Requests[0]
                .Messages[^1]
                .AdditionalProperties?.ContainsKey(FixtureFormat.TransientContextMarker) == true
        );
    }

    [Fact]
    public async Task Priced_usage_reaches_the_next_meter()
    {
        // $1 per million input tokens: 1000 tokens cost $0.001.
        ModelInfo model = new("priced", "fixture", null, 1_000, true)
        {
            Pricing = new ModelPricing(Input: 1m, Output: 0m),
        };
        var client = new ScriptedChatClient()
            .Enqueue(
                LoopScripts.Usage(1000, 0),
                LoopScripts.Call("call_1", "read", LoopScripts.Args(("path", "a.txt"))),
                LoopScripts.ToolCalls()
            )
            .Enqueue(LoopScripts.Text("Done"), LoopScripts.Stop());
        var harness = new AgentHarness(
            client,
            Registry(ReadTool("contents")),
            new AgentHarnessOptions
            {
                Model = model,
                ModelId = model.Id,
                ModelCatalog = ModelCatalog.Single(model),
                Meter = new TurnMeterOptions(),
            }
        );

        await Run(harness);

        // The first request sees no usage yet; the second request carries the first call's priced
        // spend.
        Assert.Equal(
            "[meter] steps 0/50 · 50 left · $0.00 · 0s",
            client.Requests[0].Messages[^1].Text
        );
        Assert.Equal(
            "[meter] steps 1/50 · 49 left · $0.0010 · 0s",
            client.Requests[1].Messages[^1].Text
        );
    }

    [Fact]
    public async Task An_unpriced_usage_reads_unpriced_on_the_next_meter()
    {
        var client = new ScriptedChatClient()
            .Enqueue(
                LoopScripts.Usage(1000, 0),
                LoopScripts.Call("call_1", "read", LoopScripts.Args(("path", "a.txt"))),
                LoopScripts.ToolCalls()
            )
            .Enqueue(LoopScripts.Text("Done"), LoopScripts.Stop());
        var harness = new AgentHarness(
            client,
            Registry(ReadTool("contents")),
            new AgentHarnessOptions { Meter = new TurnMeterOptions() }
        );

        await Run(harness);

        Assert.Contains(
            "· unpriced ·",
            client.Requests[1].Messages[^1].Text,
            StringComparison.Ordinal
        );
    }

    [Fact]
    public void The_tree_spend_sums_its_runs_and_marks_an_unpriced_record()
    {
        var tree = new SubagentTreeState(new SubagentLimits());

        tree.AddSpend(0.25m);
        tree.AddSpend(0.5m);

        Assert.Equal(0.75m, tree.Spend);

        tree.AddSpend(null);

        Assert.Null(tree.Spend);
    }

    private static string Described(ChatMessage message) => $"{message.Role.Value}:{message.Text}";
}

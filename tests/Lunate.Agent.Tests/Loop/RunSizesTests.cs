using Lunate.Ai;
using Microsoft.Extensions.AI;
using static Lunate.Agent.Tests.AgentTestSupport;

namespace Lunate.Agent.Tests;

public sealed class RunSizesTests
{
    [Theory]
    [InlineData(32_000, 2_000)]
    [InlineData(32_768, 2_000)]
    [InlineData(128_000, 7_952)]
    [InlineData(131_072, 8_144)]
    [InlineData(1_000_000, 16_000)]
    public void Sizes_derive_from_the_context_window_with_floor_and_cap(int window, int expected)
    {
        var options = new AgentHarnessOptions
        {
            ModelId = TestCatalog.ModelId,
            ModelCatalog = TestCatalog.WithWindow(window),
        };

        RunSizes.Resolved sizes = RunSizes.Resolve(options);

        Assert.Equal(window, sizes.ContextWindow);
        Assert.Equal(expected, sizes.SpillThresholdTokens);
        Assert.Equal(expected, sizes.ReadWindowLines);
    }

    [Fact]
    public void Derived_sizes_increase_with_the_context_window()
    {
        int[] windows = [32_000, 128_000, 1_000_000];
        int[] spill = [.. windows.Select(Window => Resolve(Window).SpillThresholdTokens)];
        int[] read = [.. windows.Select(Window => Resolve(Window).ReadWindowLines)];

        Assert.True(spill[0] < spill[1] && spill[1] < spill[2]);
        Assert.True(read[0] < read[1] && read[1] < read[2]);
        Assert.Equal(spill, read);
        Assert.Equal([2_000, 7_952, 16_000], spill);

        static RunSizes.Resolved Resolve(int window) =>
            RunSizes.Resolve(
                new AgentHarnessOptions
                {
                    ModelId = TestCatalog.ModelId,
                    ModelCatalog = TestCatalog.WithWindow(window),
                }
            );
    }

    [Fact]
    public void A_32k_model_resolves_to_the_current_numbers_exactly()
    {
        foreach (int window in new[] { 32_000, 32_768 })
        {
            RunSizes.Resolved sizes = Resolve(window);

            Assert.Equal(window, sizes.ContextWindow);
            Assert.Equal(2_000, sizes.SpillThresholdTokens);
            Assert.Equal(2_000, sizes.ReadWindowLines);
        }

        static RunSizes.Resolved Resolve(int window) =>
            RunSizes.Resolve(
                new AgentHarnessOptions
                {
                    ModelId = TestCatalog.ModelId,
                    ModelCatalog = TestCatalog.WithWindow(window),
                }
            );
    }

    [Fact]
    public void An_unknown_or_unmapped_model_resolves_to_the_floor_fallback()
    {
        RunSizes.Resolved noModel = RunSizes.Resolve(new AgentHarnessOptions());
        RunSizes.Resolved unmapped = RunSizes.Resolve(
            new AgentHarnessOptions
            {
                ModelId = "not-in-this-catalog",
                ModelCatalog = TestCatalog.WithWindow(128_000),
            }
        );

        Assert.Null(noModel.ContextWindow);
        Assert.Equal(2_000, noModel.SpillThresholdTokens);
        Assert.Equal(2_000, noModel.ReadWindowLines);
        Assert.Null(unmapped.ContextWindow);
        Assert.Equal(2_000, unmapped.SpillThresholdTokens);
        Assert.Equal(2_000, unmapped.ReadWindowLines);
    }

    [Fact]
    public void Overrides_win_in_both_directions()
    {
        RunSizes.Resolved low = RunSizes.Resolve(
            new AgentHarnessOptions
            {
                ModelId = TestCatalog.ModelId,
                ModelCatalog = TestCatalog.WithWindow(128_000),
                SpillThresholdTokens = 500,
                ReadWindowLines = 500,
            }
        );
        RunSizes.Resolved high = RunSizes.Resolve(
            new AgentHarnessOptions
            {
                ModelId = TestCatalog.ModelId,
                ModelCatalog = TestCatalog.WithWindow(32_000),
                SpillThresholdTokens = 12_000,
                ReadWindowLines = 12_000,
            }
        );

        Assert.Equal((500, 500), (low.SpillThresholdTokens, low.ReadWindowLines));
        Assert.Equal((12_000, 12_000), (high.SpillThresholdTokens, high.ReadWindowLines));
    }

    [Fact]
    public async Task A_run_stamps_its_resolved_sizes_into_the_tool_context()
    {
        ToolContext? seen = null;
        var tool = new ScriptedTool("capture", "Captures context.", """{"type":"object"}""")
        {
            OnExecuteAsync = (_, ctx, _) =>
            {
                seen = ctx;
                return Task.FromResult(new ToolResult("ok", IsError: false));
            },
        };
        var client = new ScriptedChatClient()
            .Enqueue(
                LoopScripts.Call("call_1", "capture", LoopScripts.Args()),
                LoopScripts.ToolCalls()
            )
            .Enqueue(LoopScripts.Text("done"), LoopScripts.Stop());
        var harness = new AgentHarness(
            client,
            Registry(tool),
            new AgentHarnessOptions
            {
                ModelId = TestCatalog.ModelId,
                ModelCatalog = TestCatalog.WithWindow(128_000),
                WorkingDirectory = Path.GetTempPath(),
            }
        );

        await Run(harness);

        Assert.NotNull(seen);
        Assert.Equal(7_952, seen.SpillThresholdTokens);
        Assert.Equal(7_952, seen.ReadWindowLines);
    }

    [Fact]
    public async Task A_run_records_its_resolved_sizes_once_per_changed_record()
    {
        using var temp = new TempDirectory();
        Session session = Session.Create(temp.File("s.jsonl"), "/work");
        var client = new ScriptedChatClient()
            .Enqueue(LoopScripts.Text("one"), LoopScripts.Stop())
            .Enqueue(LoopScripts.Text("two"), LoopScripts.Stop());
        var harness = new AgentHarness(
            client,
            new ToolRegistry(),
            new AgentHarnessOptions
            {
                Session = session,
                ModelId = TestCatalog.ModelId,
                ModelCatalog = TestCatalog.WithWindow(128_000),
            }
        );

        await Run(harness);
        await Run(harness);

        SessionPromptSectionEntry entry = Assert.Single(
            session.Entries.OfType<SessionPromptSectionEntry>(),
            candidate => candidate.Section == RunSizes.Section
        );
        Assert.Equal(
            "run sizes: context window 128000; spill threshold 7952 tokens; read window 7952 lines",
            entry.Text
        );
    }

    [Fact]
    public async Task A_named_unmapped_model_records_the_unknown_window_fallback()
    {
        using var temp = new TempDirectory();
        Session session = Session.Create(temp.File("s.jsonl"), "/work");
        var client = new ScriptedChatClient().Enqueue(LoopScripts.Text("done"), LoopScripts.Stop());
        var harness = new AgentHarness(
            client,
            new ToolRegistry(),
            new AgentHarnessOptions
            {
                Session = session,
                ModelId = "unmapped-model",
                ModelCatalog = TestCatalog.WithWindow(128_000),
            }
        );

        await Run(harness);

        SessionPromptSectionEntry entry = Assert.Single(
            session.Entries.OfType<SessionPromptSectionEntry>(),
            candidate => candidate.Section == RunSizes.Section
        );
        Assert.Equal(
            "run sizes: context window unknown; spill threshold 2000 tokens; read window 2000 lines",
            entry.Text
        );
    }
}

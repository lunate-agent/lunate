using Lunate.Agent;

namespace Lunate.Coding.Tests;

public sealed class InteractiveSessionRunSizesTests
{
    [Fact]
    public async Task A_run_records_its_sizes_and_session_prints_them_without_a_model_call()
    {
        using var temp = new TempDirectory();
        string models = WriteModels(temp, ("size-128k", 128_000));
        using var host = new InteractiveSessionHost(
            launch: new LaunchOptions { Model = "size-128k" },
            modelsPath: models
        );
        host.Scrollback.Profile.Width = 400;
        host.Client.Enqueue(Scripts.Text("done"), Scripts.Stop());
        Task run = host.RunAsync();
        await host.WaitUntilAsync(() => host.Session.IsComposed);

        await RunOneTurnAsync(host);
        string path = Assert.Single(Directory.GetFiles(host.Temp.File("sessions"), "*.jsonl"));
        Assert.Contains(
            "run sizes: context window 128000; spill threshold 7952 tokens; read window 7952 lines",
            File.ReadAllText(path),
            StringComparison.Ordinal
        );

        host.Console.SendText("/session");
        host.Console.SendEnter();
        string report = await InteractiveSessionCommandTests.WaitForScrollbackAsync(
            host,
            "tokens: 0 in / 0 out"
        );
        Assert.Contains(
            "run sizes: context window 128000; spill threshold 7952 tokens; read window 7952 lines",
            report,
            StringComparison.Ordinal
        );
        Assert.Single(host.Client.Requests);

        host.Console.Complete();
        await run;
    }

    [Fact]
    public async Task Settings_overrides_win_in_both_directions_and_are_recorded()
    {
        using var host = new InteractiveSessionHost(
            settingsJson: """
            {"schemaVersion":2,"output":{"spillThresholdTokens":500,"readWindowLines":12000}}
            """
        );
        host.Client.Enqueue(Scripts.Text("done"), Scripts.Stop());
        Task run = host.RunAsync();
        await host.WaitUntilAsync(() => host.Session.IsComposed);

        await RunOneTurnAsync(host);
        string path = Assert.Single(Directory.GetFiles(host.Temp.File("sessions"), "*.jsonl"));
        Assert.Contains(
            "run sizes: context window 128000; spill threshold 500 tokens; read window 12000 lines",
            File.ReadAllText(path),
            StringComparison.Ordinal
        );

        host.Console.Complete();
        await run;
    }

    [Fact]
    public void Settings_output_sizes_override_the_derived_values_in_both_directions()
    {
        using var temp = new TempDirectory();
        string models = WriteModels(temp, ("size-32k", 32_000), ("size-128k", 128_000));
        var catalog = Lunate.Ai.ModelCatalog.Load(models);

        AgentSettings low = ResolveSettings(
            temp,
            """{"schemaVersion":2,"output":{"spillThresholdTokens":500,"readWindowLines":500}}"""
        );
        AgentSettings high = ResolveSettings(
            temp,
            """{"schemaVersion":2,"output":{"spillThresholdTokens":12000,"readWindowLines":12000}}"""
        );

        RunSizes.Resolved below = RunSizes.Resolve(
            new AgentHarnessOptions
            {
                ModelId = "size-128k",
                ModelCatalog = catalog,
                SpillThresholdTokens = low.SpillThresholdTokens,
                ReadWindowLines = low.ReadWindowLines,
            }
        );
        RunSizes.Resolved above = RunSizes.Resolve(
            new AgentHarnessOptions
            {
                ModelId = "size-32k",
                ModelCatalog = catalog,
                SpillThresholdTokens = high.SpillThresholdTokens,
                ReadWindowLines = high.ReadWindowLines,
            }
        );

        Assert.Equal((500, 500), (low.SpillThresholdTokens, low.ReadWindowLines));
        Assert.Equal((500, 500), (below.SpillThresholdTokens, below.ReadWindowLines));
        Assert.Equal((12_000, 12_000), (above.SpillThresholdTokens, above.ReadWindowLines));
    }

    private static AgentSettings ResolveSettings(TempDirectory temp, string json)
    {
        File.WriteAllText(temp.File("settings.json"), json);
        return SettingsStore.Resolve(temp.File("settings.json"), _ => null);
    }

    private static string WriteModels(TempDirectory temp, params (string Id, int Window)[] models)
    {
        string path = temp.File("models.json");
        string items = string.Join(
            ",",
            models.Select(model =>
                $$"""{"id":"{{model.Id}}","provider":"openai","contextWindow":{{model.Window}},"supportsTools":true}"""
            )
        );
        File.WriteAllText(path, $$"""{"schemaVersion":1,"models":[{{items}}]}""");
        return path;
    }

    private static async Task RunOneTurnAsync(InteractiveSessionHost host)
    {
        host.Console.SendText("go");
        host.Console.SendEnter();
        await host.Client.WaitForCallAsync(1);
        await InteractiveSessionCommandTests.WaitForScrollbackAsync(host, "done");
    }
}

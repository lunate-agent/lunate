using System.Text.Json;
using Lunate.Ai;
using Microsoft.Extensions.Logging.Abstractions;

namespace Lunate.Coding.Tests;

/// <summary>
/// A tool the user named explicitly is a request: <c>tools.extra</c> naming
/// <c>semantic_search</c> without a bindable <c>usages.embeddings</c> profile fails the startup with
/// the reason — non-zero exit and a stderr line in print mode, a <c>warning</c> line too under
/// <c>--json</c>, and an error notice that ends the interactive startup — instead of running with
/// the tool silently dropped. The healthy path resolves the tool without a warning and the print
/// mode then withholds it from the model.
/// </summary>
public sealed class OptionalToolStartupTests
{
    private const string UnboundSettings = """
        {
          "schemaVersion": 2,
          "tools": { "extra": ["semantic_search"] }
        }
        """;

    [Fact]
    public async Task A_json_run_with_an_unbindable_tool_extra_exits_non_zero_with_a_warning_line()
    {
        using var temp = new TempDirectory();
        File.WriteAllText(temp.File("settings.json"), UnboundSettings);
        var client = new ScriptedChatClient().Enqueue(Scripts.Text("ok"), Scripts.Stop());
        PrintModeOptions options = PrintModeTestSupport.BaseOptions(
            temp,
            new FakeChatClientFactory(client)
        ) with
        {
            Prompt = "Hi",
            Json = true,
        };

        (int exitCode, string output, string errors) = await PrintModeTestSupport.RunAsync(options);

        Assert.Equal(2, exitCode);
        Assert.Empty(client.RequestOptions);
        Assert.Contains("usages.embeddings", errors, StringComparison.Ordinal);
        List<JsonElement> lines = PrintModeTestSupport.ParseLines(output);
        JsonElement warning = Assert.Single(lines, line =>
            PrintModeTestSupport.TypeOf(line) == "warning"
        );
        string message = warning.GetProperty("message").GetString()!;
        Assert.Contains("usages.embeddings", message, StringComparison.Ordinal);
        Assert.Contains("semantic_search", message, StringComparison.Ordinal);
        Assert.False(warning.TryGetProperty("runId", out _));
    }

    [Fact]
    public async Task A_plain_run_with_an_unbindable_tool_extra_exits_non_zero_with_the_reason()
    {
        using var temp = new TempDirectory();
        File.WriteAllText(temp.File("settings.json"), UnboundSettings);
        var client = new ScriptedChatClient().Enqueue(Scripts.Text("ok"), Scripts.Stop());
        PrintModeOptions options = PrintModeTestSupport.BaseOptions(
            temp,
            new FakeChatClientFactory(client)
        ) with
        {
            Prompt = "Hi",
        };

        (int exitCode, string output, string errors) = await PrintModeTestSupport.RunAsync(options);

        Assert.Equal(2, exitCode);
        Assert.Empty(client.RequestOptions);
        Assert.Equal("", output);
        Assert.Contains("lunate: semantic_search is enabled", errors, StringComparison.Ordinal);
        Assert.Contains("usages.embeddings", errors, StringComparison.Ordinal);
    }

    [Fact]
    public async Task An_interactive_session_refuses_the_startup_with_an_error_notice()
    {
        using var host = new InteractiveSessionHost(settingsJson: UnboundSettings);
        host.Client.Enqueue(Scripts.Text("unused"), Scripts.Stop());
        host.Console.Complete();

        await host.RunAsync();

        // The explicit request cannot be honoured, so the session never composes and no prompt
        // reaches a model: the same refusal print mode makes, presented as an error notice.
        Assert.False(host.Session.IsComposed);
        Assert.Equal(2, host.Session.ExitCode);
        Assert.Empty(host.Client.RequestOptions);
        UserNotice refusal = Assert.Single(host.UserNotices, notice =>
            notice.Message.Contains("usages.embeddings", StringComparison.Ordinal)
        );
        Assert.Equal(NoticeLevel.Error, refusal.Level);
        Assert.Contains("usages.embeddings", host.Diagnostics, StringComparison.Ordinal);
        Assert.Contains(
            "lunate: semantic_search is enabled",
            host.Scrollback.Output,
            StringComparison.Ordinal
        );
    }

    [Fact]
    public async Task A_bindable_embeddings_profile_resolves_the_tool_and_warns_about_nothing()
    {
        using var temp = new TempDirectory();
        string modelsPath = temp.File("models.json");
        File.WriteAllText(
            modelsPath,
            """
            {
              "schemaVersion": 2,
              "models": [
                { "id": "chat-model", "provider": "openai", "contextWindow": 64000,
                  "supportsTools": true },
                { "id": "embedding-model", "provider": "openai", "contextWindow": 8192,
                  "supportsTools": false }
              ]
            }
            """
        );
        File.WriteAllText(
            temp.File("settings.json"),
            """
            {
              "schemaVersion": 2,
              "profiles": {
                "chat-profile": { "provider": "chat-provider", "model": "chat-model" },
                "embedding-profile": {
                  "provider": "chat-provider",
                  "model": "embedding-model"
                }
              },
              "usages": { "chat": "chat-profile", "embeddings": "embedding-profile" },
              "tools": { "extra": ["semantic_search"] }
            }
            """
        );
        ProviderStore.Save(
            AuthStore.ProviderStoreFilePath(temp.File("auth.json")),
            [Provider("chat-provider")]
        );
        var client = new ScriptedChatClient().Enqueue(Scripts.Text("ok"), Scripts.Stop());
        var factory = new ChatClientFactory(
            NullLoggerFactory.Instance,
            providerClientFactory: (_, _) => client,
            namedKeySource: _ => "sk-test"
        );
        PrintModeOptions options = PrintModeTestSupport.BaseOptions(temp, factory) with
        {
            Prompt = "Hi",
            ModelsPath = modelsPath,
            Json = true,
        };

        (int exitCode, string output, string errors) = await PrintModeTestSupport.RunAsync(options);

        Assert.Equal(0, exitCode);
        Assert.Equal("", errors);
        // The tool resolved and registered, so nothing warns; the print mode's allowlist then
        // withholds it from the model, which is why it is absent from the declarations.
        Assert.DoesNotContain(client.RequestOptions[0]!.Tools ?? [], tool =>
            tool.Name == OptionalTools.SemanticSearch
        );
        Assert.Equal(
            ["read", "write", "edit", "bash"],
            client.RequestOptions[0]!.Tools!.Select(tool => tool.Name)
        );
        List<JsonElement> lines = PrintModeTestSupport.ParseLines(output);
        Assert.DoesNotContain(lines, line => PrintModeTestSupport.TypeOf(line) == "warning");
    }

    private static ProviderEntry Provider(string name)
    {
        bool valid = ProviderEntry.TryCreate(
            name,
            "openai",
            new Uri("https://provider.example.test/v1"),
            $"auth:{name}",
            headers: null,
            region: null,
            out ProviderEntry? provider,
            out string? error
        );

        Assert.True(valid, error);
        return Assert.IsType<ProviderEntry>(provider);
    }
}

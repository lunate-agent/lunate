using System.Globalization;

namespace Lunate.Coding.Tests;

/// <summary>
/// Structure-aware code chunking: brace-delimited declarations and Python indentation symbols
/// become regions, oversized symbols split into nested symbols or at line boundaries, and plain
/// text keeps bounded line windows.
/// </summary>
public sealed class CodeChunksTests
{
    [Fact]
    public void Brace_declarations_are_chunks_by_symbol()
    {
        using var temp = new TempDirectory();
        File.WriteAllText(
            temp.File("sample.cs"),
            """
            using System;

            public class Alpha
            {
                public int One()
                {
                    return 1;
                }
            }

            public class Beta
            {
                public int Two()
                {
                    return 2;
                }
            }
            """
        );

        List<SemanticIndex.ChunkSource> sources = Sources(temp, "sample.cs");

        Assert.Contains(sources, source =>
            source.Text.Contains("class Alpha", StringComparison.Ordinal)
        );
        Assert.Contains(sources, source =>
            source.Text.Contains("class Beta", StringComparison.Ordinal)
        );
        Assert.DoesNotContain(sources, source =>
            source.Text.Contains("class Alpha", StringComparison.Ordinal)
            && source.Text.Contains("class Beta", StringComparison.Ordinal)
        );
    }

    [Fact]
    public void Single_line_declarations_are_chunks_by_symbol()
    {
        using var temp = new TempDirectory();
        File.WriteAllText(
            temp.File("sample.cs"),
            """
            class A { string One() { return "alpha"; } }
            class B { string Two() { return "beta"; } }
            """
        );

        List<SemanticIndex.ChunkSource> sources = Sources(temp, "sample.cs");

        Assert.Contains(sources, source =>
            source.Text.Contains("class A", StringComparison.Ordinal)
        );
        Assert.Contains(sources, source =>
            source.Text.Contains("class B", StringComparison.Ordinal)
        );
        Assert.DoesNotContain(sources, source =>
            source.Text.Contains("class A", StringComparison.Ordinal)
            && source.Text.Contains("class B", StringComparison.Ordinal)
        );
    }

    [Fact]
    public void Python_definitions_are_chunks_by_symbol()
    {
        using var temp = new TempDirectory();
        File.WriteAllText(
            temp.File("sample.py"),
            """
            import os

            def alpha():
                return 1

            class Beta:
                def one(self):
                    return 2

                def two(self):
                    return 3

            def gamma():
                return 4
            """
        );

        List<SemanticIndex.ChunkSource> sources = Sources(temp, "sample.py");

        Assert.Contains(sources, source =>
            source.Text.StartsWith("def alpha", StringComparison.Ordinal)
        );
        Assert.Contains(sources, source =>
            source.Text.StartsWith("class Beta", StringComparison.Ordinal)
        );
        Assert.Contains(sources, source =>
            source.Text.StartsWith("def gamma", StringComparison.Ordinal)
        );
        Assert.DoesNotContain(sources, source =>
            source.Text.Contains("def alpha", StringComparison.Ordinal)
            && source.Text.Contains("def gamma", StringComparison.Ordinal)
        );
    }

    [Fact]
    public void An_oversized_class_splits_at_method_boundaries()
    {
        using var temp = new TempDirectory();
        File.WriteAllText(
            temp.File("sample.cs"),
            """
            public class Big
            {
                public int Alpha()
                {
                    return 1111111111;
                }

                public int Beta()
                {
                    return 2222222222;
                }
            }
            """
        );

        const int limit = 45;
        List<SemanticIndex.ChunkSource> sources = Sources(temp, "sample.cs", limit);

        Assert.True(sources.Count > 1);
        Assert.All(sources, source =>
            Assert.True(SemanticIndex.EstimatedTokens(source.Text) <= limit)
        );
        Assert.Contains(sources, source =>
            source.Text.Contains("public int Alpha()", StringComparison.Ordinal)
        );
        Assert.Contains(sources, source =>
            source.Text.Contains("public int Beta()", StringComparison.Ordinal)
        );
        Assert.DoesNotContain(sources, source =>
            source.Text.Contains("public int Alpha()", StringComparison.Ordinal)
            && source.Text.Contains("public int Beta()", StringComparison.Ordinal)
        );
    }

    [Fact]
    public void An_oversized_symbol_without_children_splits_at_line_boundaries()
    {
        using var temp = new TempDirectory();
        List<string> lines = ["int big() {"];
        for (var index = 0; index < 30; index++)
        {
            lines.Add(
                $"    value{index.ToString(CultureInfo.InvariantCulture)} = {index.ToString(CultureInfo.InvariantCulture)};"
            );
        }

        lines.Add("}");
        File.WriteAllText(temp.File("big.cs"), string.Join('\n', lines));

        const int limit = 30;
        List<SemanticIndex.ChunkSource> sources = Sources(temp, "big.cs", limit);

        Assert.True(sources.Count > 1);
        Assert.All(sources, source =>
            Assert.True(SemanticIndex.EstimatedTokens(source.Text) <= limit)
        );
        Assert.Equal(1, sources[0].StartLine);
        Assert.Equal(lines.Count, sources[^1].EndLine);
    }

    [Fact]
    public void Plain_text_keeps_bounded_line_windows()
    {
        using var temp = new TempDirectory();
        File.WriteAllLines(
            temp.File("notes.txt"),
            [
                .. Enumerable
                    .Range(0, 85)
                    .Select(index => $"line {index.ToString(CultureInfo.InvariantCulture)}"),
            ]
        );

        List<SemanticIndex.ChunkSource> sources = Sources(temp, "notes.txt");

        Assert.Equal(3, sources.Count);
        Assert.Equal((1, 40), (sources[0].StartLine, sources[0].EndLine));
        Assert.Equal((41, 80), (sources[1].StartLine, sources[1].EndLine));
        Assert.Equal((81, 85), (sources[2].StartLine, sources[2].EndLine));
    }

    private static List<SemanticIndex.ChunkSource> Sources(
        TempDirectory temp,
        string name,
        int limit = SemanticIndex.DefaultInputTokenLimit
    )
    {
        string cache = Path.Combine(temp.Root, ".cache", "index.sqlite");
        var index = new SemanticIndex(temp.Root, cache, "fake/embed", limit);
        (List<SemanticIndex.ChunkSource> sources, _) = index.CollectSources(CancellationToken.None);
        return sources;
    }
}

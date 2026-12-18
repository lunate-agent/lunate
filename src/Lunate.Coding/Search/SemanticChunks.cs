using System.Text;
using ChunkSource = Lunate.Coding.SemanticIndex.ChunkSource;

namespace Lunate.Coding;

/// <summary>
/// Chunk construction for the semantic index: structure-aware code chunks, line chunks for plain
/// text and Markdown sections, each bounded by the embedding model's input token limit. An
/// over-limit region is split at line boundaries; a single over-limit line is split at a character
/// boundary. The token estimate is deliberately conservative (UTF-8 bytes at three bytes per
/// token), and a request the provider still rejects is split again by the index at send time.
/// </summary>
internal static class SemanticChunks
{
    internal const int ChunkLines = 40;
    private const int BytesPerToken = 3;

    private static readonly UTF8Encoding Utf8 = new(encoderShouldEmitUTF8Identifier: false);

    internal static bool IsMarkdown(string path) =>
        path.EndsWith(".md", StringComparison.OrdinalIgnoreCase);

    internal static List<ChunkSource> Of(string path, string text, int room, int inputTokenLimit)
    {
        string[] lines = TextFile.SplitLines(text);
        if (IsMarkdown(path))
        {
            return MarkdownChunksOf(path, lines, room, inputTokenLimit);
        }

        return CodeStructure.IsStructured(path)
            ? CodeChunks.Of(path, lines, room, inputTokenLimit)
            : LineChunksOf(path, lines, room, inputTokenLimit);
    }

    /// <summary>
    /// Line chunks of at most 40 lines and the input token limit. A line that alone exceeds the
    /// limit is cut at a character boundary into chunks of its own, so no request is built over the
    /// limit and the rest of the file still indexes.
    /// </summary>
    private static List<ChunkSource> LineChunksOf(
        string path,
        string[] lines,
        int room,
        int inputTokenLimit
    )
    {
        var chunks = new List<ChunkSource>();
        var current = new List<string>();
        var start = 0;
        var end = 0;

        void Flush()
        {
            if (current.Count == 0)
            {
                return;
            }

            string text = string.Join('\n', current);
            if (!string.IsNullOrWhiteSpace(text) && chunks.Count < room)
            {
                chunks.Add(new ChunkSource(path, start, end, text, SemanticIndex.Digest(text)));
            }

            current.Clear();
        }

        for (var index = 0; index < lines.Length && chunks.Count < room; index++)
        {
            string line = lines[index];
            string[] pieces = Pieces(line, inputTokenLimit);
            if (pieces.Length == 1)
            {
                if (
                    current.Count >= ChunkLines
                    || (
                        current.Count > 0
                        && EstimatedTokens(string.Join('\n', current.Append(line)))
                            > inputTokenLimit
                    )
                )
                {
                    Flush();
                }

                if (current.Count == 0)
                {
                    start = index + 1;
                }

                current.Add(line);
                end = index + 1;
                continue;
            }

            Flush();
            foreach (string piece in pieces)
            {
                if (chunks.Count >= room)
                {
                    break;
                }

                if (!string.IsNullOrWhiteSpace(piece))
                {
                    chunks.Add(
                        new ChunkSource(
                            path,
                            index + 1,
                            index + 1,
                            piece,
                            SemanticIndex.Digest(piece)
                        )
                    );
                }
            }
        }

        Flush();
        return chunks;
    }

    /// <summary>
    /// A Markdown section is one chunk while it fits the input limit; only an oversized section is
    /// cut, at line boundaries, so a requirement keeps its scenarios whenever the model can take
    /// them.
    /// </summary>
    private static List<ChunkSource> MarkdownChunksOf(
        string path,
        string[] lines,
        int room,
        int inputTokenLimit
    )
    {
        var chunks = new List<ChunkSource>();
        foreach ((int start, int end, string text) in MarkdownSections.Of(lines))
        {
            if (chunks.Count >= room)
            {
                break;
            }

            if (EstimatedTokens(text) <= inputTokenLimit)
            {
                chunks.Add(new ChunkSource(path, start, end, text, SemanticIndex.Digest(text)));
                continue;
            }

            chunks.AddRange(
                SectionPieces(path, lines, start, end, room - chunks.Count, inputTokenLimit)
            );
        }

        return chunks;
    }

    internal static List<ChunkSource> SectionPieces(
        string path,
        string[] lines,
        int startLine,
        int endLine,
        int room,
        int inputTokenLimit
    )
    {
        var chunks = new List<ChunkSource>();
        var current = new List<string>();
        var start = startLine;
        var end = startLine;

        void Flush()
        {
            if (current.Count == 0)
            {
                return;
            }

            string text = string.Join('\n', current);
            if (!string.IsNullOrWhiteSpace(text) && chunks.Count < room)
            {
                chunks.Add(new ChunkSource(path, start, end, text, SemanticIndex.Digest(text)));
            }

            current.Clear();
        }

        for (var index = startLine - 1; index < endLine && chunks.Count < room; index++)
        {
            string line = lines[index];
            string[] pieces = Pieces(line, inputTokenLimit);
            if (pieces.Length == 1)
            {
                if (
                    current.Count > 0
                    && EstimatedTokens(string.Join('\n', current.Append(line))) > inputTokenLimit
                )
                {
                    Flush();
                }

                if (current.Count == 0)
                {
                    start = index + 1;
                }

                current.Add(line);
                end = index + 1;
                continue;
            }

            Flush();
            foreach (string piece in pieces)
            {
                if (chunks.Count >= room)
                {
                    break;
                }

                if (!string.IsNullOrWhiteSpace(piece))
                {
                    chunks.Add(
                        new ChunkSource(
                            path,
                            index + 1,
                            index + 1,
                            piece,
                            SemanticIndex.Digest(piece)
                        )
                    );
                }
            }
        }

        Flush();
        return chunks;
    }

    /// <summary>
    /// The text of one line, cut at a UTF-16 boundary into pieces whose estimated tokens fit the
    /// limit. The estimate assumes three UTF-8 bytes per token, so the byte budget is exact for the
    /// conservative rate the index uses.
    /// </summary>
    private static string[] Pieces(string line, int inputTokenLimit)
    {
        if (EstimatedTokens(line) <= inputTokenLimit)
        {
            return [line];
        }

        int maxBytes = inputTokenLimit * BytesPerToken;
        var pieces = new List<string>();
        var index = 0;
        while (index < line.Length)
        {
            int start = index;
            var bytes = 0;
            while (index < line.Length)
            {
                int size =
                    char.IsHighSurrogate(line[index])
                    && index + 1 < line.Length
                    && char.IsLowSurrogate(line[index + 1])
                        ? 2
                        : 1;
                int charBytes = Utf8.GetByteCount(line.AsSpan(index, size));
                if (bytes + charBytes > maxBytes)
                {
                    break;
                }

                bytes += charBytes;
                index += size;
            }

            if (index == start)
            {
                index += char.IsHighSurrogate(line[index]) && index + 1 < line.Length ? 2 : 1;
            }

            pieces.Add(line[start..index]);
        }

        return [.. pieces];
    }

    /// <summary>The conservative token estimate the chunk caps use: UTF-8 bytes at 3 bytes/token.</summary>
    internal static int EstimatedTokens(string text) =>
        text.Length == 0 ? 0 : (Utf8.GetByteCount(text) + BytesPerToken - 1) / BytesPerToken;
}

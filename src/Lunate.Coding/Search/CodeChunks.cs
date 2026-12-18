using ChunkSource = Lunate.Coding.SemanticIndex.ChunkSource;

namespace Lunate.Coding;

/// <summary>Turns the structural regions of a recognized code file into chunks: a region that fits
/// the input token limit stays whole, an oversized region splits into its nested symbols when it has
/// them, otherwise at line boundaries.</summary>
internal static class CodeChunks
{
    internal static List<ChunkSource> Of(string path, string[] lines, int room, int inputTokenLimit)
    {
        List<ChunkSource> chunks = [];

        void Emit(CodeRegion region)
        {
            if (chunks.Count >= room || region.StartLine > region.EndLine)
            {
                return;
            }

            string text = string.Join('\n', lines[(region.StartLine - 1)..region.EndLine]);
            if (string.IsNullOrWhiteSpace(text))
            {
                return;
            }

            if (SemanticChunks.EstimatedTokens(text) <= inputTokenLimit)
            {
                chunks.Add(
                    new ChunkSource(
                        path,
                        region.StartLine,
                        region.EndLine,
                        text,
                        SemanticIndex.Digest(text)
                    )
                );
                return;
            }

            if (region.Parts is { Count: > 0 } parts)
            {
                foreach (CodeRegion part in parts)
                {
                    Emit(part);
                }

                return;
            }

            chunks.AddRange(
                SemanticChunks.SectionPieces(
                    path,
                    lines,
                    region.StartLine,
                    region.EndLine,
                    room - chunks.Count,
                    inputTokenLimit
                )
            );
        }

        foreach (CodeRegion region in CodeStructure.Regions(path, lines))
        {
            Emit(region);
        }

        return chunks;
    }
}

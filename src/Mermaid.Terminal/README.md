# Mermaid.Terminal

Render a Mermaid `flowchart`/`graph` or `sequenceDiagram` as text for a terminal. The layout and
drawing are a C# port of the MIT-licensed
[`mermaid-ascii`](https://github.com/AlexanderGrooff/mermaid-ascii) renderer, so the output is the
picture that renderer has already been proven to produce. It has no dependency on Lunate and no
dependency outside the base class library.

## Installation

```sh
dotnet add package Mermaid.Terminal
```

## Usage

The source:

```mermaid
flowchart LR
    Loop["The harness<br/>the loop"] --> Rec["recorder"] -.->|"new events"| Acc[accumulator]
    Loop --> Log[logging]
```

Rendered by:

```csharp
using Mermaid.Terminal;

MermaidRenderResult result = MermaidRenderer.Render(
    """
    flowchart LR
        Loop["The harness<br/>the loop"] --> Rec["recorder"] -.->|"new events"| Acc[accumulator]
        Loop --> Log[logging]
    """,
    width: 100,
    glyphs: MermaidGlyphSet.Unicode
);

switch (result)
{
    case MermaidDiagramResult diagram:
        foreach (MermaidLine line in diagram.Lines)
        {
            Console.WriteLine(line.Text);
        }

        break;
    case MermaidFallbackResult fallback:
        Console.WriteLine($"mermaid: {fallback.Reason}");
        break;
}
```

The result is `closed`: the drawing and the fallback are the whole set, so a host's switch over it is
exhaustive and a result it does not handle is a build error.

That program prints the Unicode drawing:

![The left-to-right flowchart drawn with Unicode box glyphs](https://raw.githubusercontent.com/lunate-agent/lunate/main/docs/media/mermaid/flowchart-lr.png)

With `MermaidGlyphSet.Ascii`, the same source prints:

```text
+-------------+     +----------+             +-------------+
|             |     |          |             |             |
| The harness |     |          |             |             |
|             |---->| recorder |-new-events >| accumulator |
|   the loop  |     |          |             |             |
|             |     |          |             |             |
+-------------+     +----------+             +-------------+
       |
       |
       |
       |
       |
       |            +----------+
       |            |          |
       +----------->| logging  |
                    |          |
                    +----------+
```

Each line carries runs tagged `MermaidSpanKind.Frame` (box borders, lines and arrowheads) or
`MermaidSpanKind.Label` (the text the diagram supplied), so a host can paint the drawing dim and
the labels plain, as Lunate's TUI does.

`MermaidGlyphSet.Ascii` keeps the same layout and swaps in `+ - |` and `> < ^ v`, as above. A diagram
that does not fit the supplied width, a source outside the bounded grammar, or a diagram type this
renderer does not support comes back as `MermaidFallbackResult`: the source lines and one reason,
never a partial picture. `MermaidRenderer.MinimumWidth` is the narrowest width that draws anything; below it the
source is shown.

## What is supported

- `graph`/`flowchart` with `TD`, `TB` or `LR`, node labels in `[]`, `()`, `([])` and `{}`,
  quoted labels and `<br/>` line breaks, and the links `-->`, `---` and `-.->`, with an edge label
  as `-->|text|` or `-- text -->`.
- `sequenceDiagram` with `participant A as Name`, messages over `->`, `-->`, `->>` and `-->>`, and
  `Note over A, B: text`.

Everything else — subgraphs, styles, `classDef`, `click`, other diagram types, fragments such as
`alt`/`loop`, activation and actors — falls back to the source rather than drawing a broken box.

## Licence

MIT. The ported renderer is MIT-licensed; see Lunate's
[third-party licences](https://github.com/lunate-agent/lunate/blob/main/docs/third-party-licences.md).

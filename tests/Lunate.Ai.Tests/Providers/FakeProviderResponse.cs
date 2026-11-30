using System.ClientModel.Primitives;

namespace Lunate.Ai.Tests;

/// <summary>
/// A provider response with a status and body, for tests that construct a
/// <see cref="System.ClientModel.ClientResultException"/> without a network.
/// </summary>
internal sealed class FakeProviderResponse(int status, string body) : PipelineResponse
{
    public override int Status => status;

    public override string ReasonPhrase => string.Empty;

    public override BinaryData Content => BinaryData.FromString(body);

    public override Stream? ContentStream { get; set; } = Stream.Null;

    protected override PipelineResponseHeaders HeadersCore => throw new NotSupportedException();

    public override BinaryData BufferContent(CancellationToken cancellationToken = default) =>
        Content;

    public override ValueTask<BinaryData> BufferContentAsync(
        CancellationToken cancellationToken = default
    ) => new(Content);

    public override void Dispose() { }
}

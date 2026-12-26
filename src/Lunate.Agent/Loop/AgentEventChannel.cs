using System.Threading.Channels;

namespace Lunate.Agent;

/// <summary>
/// The harness boundary: emits are ordered and non-blocking, and <see cref="Complete"/> ends the stream.
/// Unbounded by design: a run's event volume is bounded by the loop's structure (steps and streamed
/// fragments) and the harness reads continuously, while a bounded channel plus the synchronous
/// <see cref="IAgentEvents.Emit"/> would need a sync-over-async wait that risks deadlocking.
/// </summary>
internal sealed class AgentEventChannel(string? sessionId = null, TimeProvider? timeProvider = null)
    : IAgentEvents
{
    private readonly Channel<AgentEvent> _channel = Channel.CreateUnbounded<AgentEvent>(
        new UnboundedChannelOptions { SingleReader = true, SingleWriter = false }
    );
    private readonly TimeProvider _timeProvider = timeProvider ?? TimeProvider.System;
    private readonly object _stampGate = new();
    private DateTimeOffset _lastTimestamp = DateTimeOffset.MinValue;

    public void Emit(AgentEvent agentEvent) => _channel.Writer.TryWrite(Stamp(agentEvent));

    public void Complete() => _channel.Writer.TryComplete();

    /// <summary>
    /// Reads what a per-call buffer already holds and closes it. The parallel read-only batch uses
    /// one channel per tool body and replays these events in call order after the bodies finish.
    /// </summary>
    internal IReadOnlyList<AgentEvent> Drain()
    {
        _channel.Writer.TryComplete();
        List<AgentEvent> events = [];
        while (_channel.Reader.TryRead(out AgentEvent agentEvent))
        {
            events.Add(agentEvent);
        }

        return events;
    }

    public IAsyncEnumerable<AgentEvent> ReadAllAsync(
        CancellationToken cancellationToken = default
    ) => _channel.Reader.ReadAllAsync(cancellationToken);

    /// <summary>
    /// Stamps the session and the emission timestamp onto every event. The stamp goes through the
    /// record base, because a union has no state of its own; the conversion back to the union is
    /// the one place an event is re-wrapped. The timestamp is UTC and never moves backwards on
    /// this channel, even when a clock steps back or a buffered event is replayed.
    /// </summary>
    private AgentEvent Stamp(AgentEvent agentEvent)
    {
        if (agentEvent.Value is not AgentEventBase record)
        {
            return agentEvent;
        }

        DateTimeOffset timestamp = NextTimestamp();
        return record with { SessionId = record.SessionId ?? sessionId, Timestamp = timestamp };
    }

    private DateTimeOffset NextTimestamp()
    {
        lock (_stampGate)
        {
            DateTimeOffset now = _timeProvider.GetUtcNow().ToUniversalTime();
            if (now < _lastTimestamp)
            {
                now = _lastTimestamp;
            }

            _lastTimestamp = now;
            return now;
        }
    }
}

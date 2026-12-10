namespace Lunate.Extensibility.Remote.Tests;

/// <summary>
/// The bound a wait takes when what it waits on is a step this process owns — a peer's read loop
/// dispatching a request, the token that fires when a cancel lands on it — and the runner's
/// scheduler, not the wire, decides when it happens. It is this assembly's member of the budget
/// family the session tests sized (<c>tests/Lunate.Coding.Tests/Process/WaitBudgets.cs</c>): the
/// <see cref="TaskCompletionSource"/> a test waits on is starved for tens of seconds on a loaded
/// leg, which is the runner's queue and never a broken wire.
/// </summary>
internal static class RemoteWaitBudget
{
    /// <summary>
    /// A handler the peer's read loop runs, and the cancel it observes: both land on a thread the
    /// shared shard may not hand out for a while. The merge queue's loaded shard failed
    /// <c>A_call_timeout_sends_cancel_and_throws</c> and
    /// <c>A_cancelled_hook_call_sends_a_cancel_request_to_the_child</c> at exactly the 15 s these
    /// waits used to carry (run 48640140819, <c>verify (ubuntu-latest, 4/4)</c>) while the rest of
    /// the module finished in the same 16 s — and the timeout the first test catches is thrown only
    /// after the wire queued <c>$/cancelRequest</c> for the call's id
    /// (<c>src/Lunate.Extensibility.Remote/Wire/RemoteWire.cs</c>, <c>AbandonAsync</c>), so what was
    /// late was the peer's own scheduling, not the cancel. The ceiling costs nothing when the
    /// machine is fast, because every wait exits the moment its event fires; the price is that a
    /// genuine hang reports itself at 60 s instead of 15 s.
    /// </summary>
    public static readonly TimeSpan Scheduling = TimeSpan.FromSeconds(60);
}

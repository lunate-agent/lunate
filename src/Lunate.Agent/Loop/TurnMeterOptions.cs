namespace Lunate.Agent;

/// <summary>
/// The meter's text and the two places it can appear, resolved by the host from settings and its
/// overlay table. A null <see cref="AgentHarnessOptions.Meter"/> is the disabled meter: no request
/// carries a meter and no observer is called. The model-context layer and the host's display layer
/// are independent: <see cref="AppendToRequest"/> says whether the request carries the rendered
/// meter, and <see cref="Observe"/> is the host's display seam — it receives the exact text the
/// request got, so the TUI shows the model's own numbers rather than a second computation. A
/// footer-only meter appends nothing and still observes, which keeps the request byte-for-byte
/// identical to an unmetered run. The observer is never persisted, so a host without a display
/// leaves it null.
/// </summary>
public sealed record TurnMeterOptions
{
    /// <summary>The text template; defaults to <see cref="TurnMeter.DefaultText"/>.</summary>
    public string Text { get; init; } = TurnMeter.DefaultText;

    /// <summary>
    /// Whether the model request carries the rendered meter as its trailing context message; a
    /// false value leaves the request unchanged and only feeds <see cref="Observe"/>.
    /// </summary>
    public bool AppendToRequest { get; init; } = true;

    /// <summary>The display callback with the rendered meter text; null when the host shows nothing.</summary>
    public Action<string>? Observe { get; init; }
}

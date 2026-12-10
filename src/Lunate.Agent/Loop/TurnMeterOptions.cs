namespace Lunate.Agent;

/// <summary>
/// The meter's on/off and text, resolved by the host from settings and its overlay table. A null
/// <see cref="AgentHarnessOptions.Meter"/> is the disabled meter: no request carries a meter and no
/// observer is called. <see cref="Observe"/> is the host's display seam — it receives the exact text
/// the request got, so the TUI shows the model's own numbers rather than a second computation — and
/// is never persisted, so a host without a display leaves it null.
/// </summary>
public sealed record TurnMeterOptions
{
    /// <summary>The text template; defaults to <see cref="TurnMeter.DefaultText"/>.</summary>
    public string Text { get; init; } = TurnMeter.DefaultText;

    /// <summary>The display callback with the rendered meter text; null when the host shows nothing.</summary>
    public Action<string>? Observe { get; init; }
}

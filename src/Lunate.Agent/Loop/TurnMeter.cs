using System.Globalization;
using Lunate.Ai;

namespace Lunate.Agent;

/// <summary>
/// The numbers one meter line shows: the run's completed model calls against its step ceiling, the
/// run's priced spend in US dollars (null when any usage was unpriced) and the run's elapsed time.
/// The text is rendered from a template so the host owns the wording (ADR-0048's overlay setting);
/// every value is formatted culture-invariantly. The meter is display and context only: it never
/// changes tokens, budgets, approvals or the cost limit.
/// </summary>
/// <param name="StepsUsed">The run's completed model calls.</param>
/// <param name="MaxSteps">The resolved step ceiling of the run.</param>
/// <param name="SpendUsd">The run's priced spend; null when one of its usages could not be priced.</param>
/// <param name="Elapsed">The run's elapsed time from its monotonic start.</param>
public readonly record struct TurnMeter(
    int StepsUsed,
    int MaxSteps,
    decimal? SpendUsd,
    TimeSpan Elapsed
)
{
    /// <summary>The shipped meter text; every placeholder the renderer accepts.</summary>
    public const string DefaultText =
        "[meter] steps {steps}/{max} · {remaining} left · {spend} · {elapsed}";

    /// <summary>The placeholders <see cref="Format"/> replaces, in the order the error lists them.</summary>
    public static readonly IReadOnlyList<string> Placeholders =
    [
        "{steps}",
        "{max}",
        "{remaining}",
        "{spend}",
        "{elapsed}",
    ];

    /// <summary>The steps the run still has; never negative, even after the ceiling stopped it.</summary>
    public int StepsRemaining => Math.Max(0, MaxSteps - StepsUsed);

    /// <summary>
    /// Renders the meter from <paramref name="text"/>. Plain ordinal replacement, like the prompt
    /// composer, so a user's braces never throw; an unknown placeholder is refused where the text is
    /// validated, not here. The spend keeps the footer's money rules — unpriced is never zero — and
    /// the elapsed time reads in seconds below a minute, minutes and seconds below an hour, hours and
    /// minutes above it.
    /// </summary>
    public string Format(string text)
    {
        ArgumentNullException.ThrowIfNull(text);
        return text.Replace("{steps}", Steps(), StringComparison.Ordinal)
            .Replace("{max}", Max(), StringComparison.Ordinal)
            .Replace("{remaining}", Remaining(), StringComparison.Ordinal)
            .Replace("{spend}", Spend(), StringComparison.Ordinal)
            .Replace("{elapsed}", ElapsedText(), StringComparison.Ordinal);
    }

    private string Steps() => StepsUsed.ToString(CultureInfo.InvariantCulture);

    private string Max() => MaxSteps.ToString(CultureInfo.InvariantCulture);

    private string Remaining() => StepsRemaining.ToString(CultureInfo.InvariantCulture);

    private string Spend() => SpendUsd is { } spend ? CostCalculator.Format(spend) : "unpriced";

    private string ElapsedText()
    {
        long seconds = (long)Elapsed.TotalSeconds;
        if (seconds < 0)
        {
            seconds = 0;
        }

        if (seconds >= 3600)
        {
            return FormattableString.Invariant($"{seconds / 3600}h{seconds % 3600 / 60:00}m");
        }

        return seconds >= 60
            ? FormattableString.Invariant($"{seconds / 60}m{seconds % 60:00}s")
            : seconds.ToString(CultureInfo.InvariantCulture) + "s";
    }
}

namespace Lunate.Coding;

/// <summary>
/// Print mode's interaction: notices become <c>lunate: …</c> lines on stderr; status and extension
/// blocks are no-ops. Stdout stays byte-pure in both the text and JSON variants, except for the one
/// kind of notice a machine consumer needs too: a startup warning joins the <c>--json</c> stream
/// through <see cref="PrintStartupWarnings"/> while that sink is open.
/// </summary>
internal sealed class PrintUserInteraction(TextWriter errors, PrintStartupWarnings? startup = null)
    : IUserInteraction
{
    public void Notify(UserNotice notice)
    {
        errors.WriteLine($"lunate: {notice.Message}");
        startup?.Write(notice);
    }

    public void UpdateStatus(UserStatus status) { }

    public void RenderExtension(ExtensionBlock block) { }
}

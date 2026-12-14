using System.ComponentModel;
using Lunate.Agent;
using Lunate.Extensibility.Abstractions;

namespace Lunate.Coding;

/// <summary>
/// The clipboard probe result: exactly one outcome, each carrying only the fields it uses.
/// <see cref="Image"/> carries the bytes and the helper that produced them, <see cref="TooLarge"/>
/// the helper's output size, and every other case only the helper's name. The union makes the
/// exclusive shape a compile-time fact, so no status can arrive beside data the producer excluded.
/// </summary>
internal union ClipboardImageResult(
    ClipboardImageResult.Image,
    ClipboardImageResult.Empty,
    ClipboardImageResult.Unavailable,
    ClipboardImageResult.TooLarge,
    ClipboardImageResult.TimedOut
)
{
    /// <summary>One image, read from the helper's private temporary file.</summary>
    internal sealed record Image(ReadOnlyMemory<byte> Data, string Helper);

    /// <summary>The helper produced no image.</summary>
    internal sealed record Empty(string Helper);

    /// <summary>No platform helper resolved.</summary>
    internal sealed record Unavailable(string Helper);

    /// <summary>The helper's output was over the cap, so it was never read.</summary>
    internal sealed record TooLarge(long Length, string Helper);

    /// <summary>The helper did not finish in time.</summary>
    internal sealed record TimedOut(string Helper);
}

/// <summary>The seam behind <c>@clipboard</c>; tests substitute a fake instead of a real clipboard.</summary>
internal interface IClipboardImageSource
{
    Task<ClipboardImageResult> ReadAsync(CancellationToken cancellationToken);
}

/// <summary>
/// The platform helper chain: <c>pngpaste</c> on macOS, <c>wl-paste</c> on Linux and PowerShell's
/// <c>Get-Clipboard -Format Image</c> on Windows. Helpers write to a private temporary directory
/// because the process seam decodes text; the output is size-capped before it is read, and the
/// directory is removed after the bytes are read.
/// </summary>
internal sealed class PlatformClipboardImageSource(IProcessRunner? runner = null)
    : IClipboardImageSource
{
    // Clipboard capture is host support: a future execution environment must not move it.
    private readonly IProcessRunner _runner = runner ?? ProcessRunner.Local;

    public async Task<ClipboardImageResult> ReadAsync(CancellationToken cancellationToken)
    {
        string helper = Helper();
        string? directory = null;
        try
        {
            // CreateTempSubdirectory is 0700 on Unix, so the image is not readable by other
            // local users while the helper writes it.
            directory = Directory.CreateTempSubdirectory("lunate-clipboard-").FullName;
            string path = Path.Combine(directory, "clipboard.png");
            ProcessRunResult result;
            try
            {
                result = await _runner
                    .RunAsync(
                        new ProcessRunRequest(Executable(), Arguments(path), directory)
                        {
                            Timeout = TimeSpan.FromSeconds(10),
                        },
                        cancellationToken
                    )
                    .ConfigureAwait(false);
            }
            catch (Exception exception)
                when (exception is Win32Exception or IOException or InvalidOperationException)
            {
                return new ClipboardImageResult.Unavailable(helper);
            }

            if (result.TimedOut)
            {
                return new ClipboardImageResult.TimedOut(helper);
            }

            if (result.ExitCode != 0 || !File.Exists(path))
            {
                return new ClipboardImageResult.Empty(helper);
            }

            using var stream = new FileStream(path, FileMode.Open, FileAccess.Read, FileShare.Read);
            long length = stream.Length;
            if (length > ImageLimits.MaxBytes)
            {
                return new ClipboardImageResult.TooLarge(length, helper);
            }

            if (length == 0)
            {
                return new ClipboardImageResult.Empty(helper);
            }

            byte[] data = new byte[length];
            stream.ReadExactly(data);
            return new ClipboardImageResult.Image(data, helper);
        }
        catch (Exception exception) when (exception is IOException or UnauthorizedAccessException)
        {
            return new ClipboardImageResult.Empty(helper);
        }
        finally
        {
            if (directory is not null)
            {
                try
                {
                    Directory.Delete(directory, recursive: true);
                }
                catch (Exception exception)
                    when (exception is IOException or UnauthorizedAccessException) { }
            }
        }
    }

    private static string Helper() =>
        OperatingSystem.IsWindows() ? "PowerShell Get-Clipboard -Format Image"
        : OperatingSystem.IsMacOS() ? "pngpaste"
        : "wl-paste";

    private static string Executable() =>
        OperatingSystem.IsWindows() ? "powershell"
        : OperatingSystem.IsMacOS() ? "pngpaste"
        : "wl-paste";

    private static IReadOnlyList<string> Arguments(string path)
    {
        if (OperatingSystem.IsWindows())
        {
            string escaped = path.Replace("'", "''", StringComparison.Ordinal);
            return
            [
                "-NoProfile",
                "-NonInteractive",
                "-Command",
                "Add-Type -AssemblyName System.Windows.Forms; "
                    + "Add-Type -AssemblyName System.Drawing; "
                    + "$image = [System.Windows.Forms.Clipboard]::GetImage(); "
                    + $"if ($image -ne $null) {{ $image.Save('{escaped}', "
                    + "[System.Drawing.Imaging.ImageFormat]::Png) }",
            ];
        }

        if (OperatingSystem.IsMacOS())
        {
            return [path];
        }

        return ["--type", "image/png", "--output", path];
    }
}

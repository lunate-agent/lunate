using System.Reflection;
using System.Runtime.CompilerServices;
using Lunate.Agent;
using Lunate.Extensibility.Abstractions;

namespace Lunate.Coding.Tests;

/// <summary>The platform clipboard helper: temp directory, size cap and timeout reporting.</summary>
public sealed class ClipboardImageTests
{
    private static readonly CancellationToken Ct = TestContext.Current.CancellationToken;

    [Fact]
    public async Task An_oversize_helper_output_is_refused_before_reading_it()
    {
        if (OperatingSystem.IsWindows())
        {
            return;
        }

        long length = ImageLimits.MaxBytes + 1;
        var runner = new FakeRunner(request =>
        {
            using var stream = new FileStream(
                request.Arguments[^1],
                FileMode.Create,
                FileAccess.Write
            );
            stream.SetLength(length);
            return Ok();
        });
        var source = new PlatformClipboardImageSource(runner);

        ClipboardImageResult result = await source.ReadAsync(Ct);

        ClipboardImageResult.TooLarge tooLarge = Assert.IsType<ClipboardImageResult.TooLarge>(
            result.Value
        );
        Assert.Equal(length, tooLarge.Length);
        Assert.Contains("paste", tooLarge.Helper, StringComparison.OrdinalIgnoreCase);
        Assert.False(Directory.Exists(Assert.Single(runner.Requests).WorkingDirectory));
    }

    [Fact]
    public async Task A_timed_out_helper_is_reported_as_a_timeout()
    {
        if (OperatingSystem.IsWindows())
        {
            return;
        }

        var runner = new FakeRunner(_ => new ProcessRunResult(
            null,
            string.Empty,
            string.Empty,
            TimedOut: true
        ));
        var source = new PlatformClipboardImageSource(runner);

        ClipboardImageResult result = await source.ReadAsync(Ct);

        ClipboardImageResult.TimedOut timedOut = Assert.IsType<ClipboardImageResult.TimedOut>(
            result.Value
        );
        Assert.Contains("paste", timedOut.Helper, StringComparison.OrdinalIgnoreCase);
    }

    [Fact]
    public async Task The_helper_writes_into_a_private_directory_that_is_removed()
    {
        if (OperatingSystem.IsWindows())
        {
            return;
        }

        UnixFileMode? mode = null;
        string? directory = null;
        var runner = new FakeRunner(request =>
        {
            string dir = request.WorkingDirectory;
            directory = dir;
            mode = OperatingSystem.IsWindows() ? null : File.GetUnixFileMode(dir);
            File.WriteAllBytes(request.Arguments[^1], ImageSamples.Png(2, 3));
            return Ok();
        });
        var source = new PlatformClipboardImageSource(runner);

        ClipboardImageResult result = await source.ReadAsync(Ct);

        ClipboardImageResult.Image image = Assert.IsType<ClipboardImageResult.Image>(result.Value);
        Assert.Equal(ImageSamples.Png(2, 3), image.Data.ToArray());
        Assert.NotNull(directory);
        Assert.NotEqual(Path.GetTempPath(), directory);
        Assert.StartsWith(
            "lunate-clipboard-",
            Path.GetFileName(directory!),
            StringComparison.Ordinal
        );
        Assert.Equal(
            UnixFileMode.UserRead | UnixFileMode.UserWrite | UnixFileMode.UserExecute,
            mode
        );
        Assert.False(Directory.Exists(directory));
    }

    [Fact]
    public void A_clipboard_outcome_is_exactly_one_exclusive_case()
    {
        // Every outcome by name and no wildcard: a new outcome fails this match, and no case can
        // carry a field another case owns.
        static string Describe(ClipboardImageResult result) =>
            result switch
            {
                ClipboardImageResult.Image image => $"image {image.Data.Length} {image.Helper}",
                ClipboardImageResult.Empty empty => $"empty {empty.Helper}",
                ClipboardImageResult.Unavailable unavailable => $"unavailable {unavailable.Helper}",
                ClipboardImageResult.TooLarge tooLarge =>
                    $"too large {tooLarge.Length} {tooLarge.Helper}",
                ClipboardImageResult.TimedOut timedOut => $"timed out {timedOut.Helper}",
            };

        Assert.Equal(
            "image 4 pngpaste",
            Describe(new ClipboardImageResult.Image(new byte[4], "pngpaste"))
        );
        Assert.Equal("empty wl-paste", Describe(new ClipboardImageResult.Empty("wl-paste")));
        Assert.Equal(
            "unavailable pngpaste",
            Describe(new ClipboardImageResult.Unavailable("pngpaste"))
        );
        Assert.Equal(
            "too large 99 pngpaste",
            Describe(new ClipboardImageResult.TooLarge(99, "pngpaste"))
        );
        Assert.Equal("timed out pngpaste", Describe(new ClipboardImageResult.TimedOut("pngpaste")));
        Assert.True(typeof(IUnion).IsAssignableFrom(typeof(ClipboardImageResult)));
        Assert.Equal(
            ["Empty", "Image", "TimedOut", "TooLarge", "Unavailable"],
            typeof(ClipboardImageResult)
                .GetConstructors()
                .Select(constructor => constructor.GetParameters()[0].ParameterType.Name)
                .Order(StringComparer.Ordinal)
        );
        Assert.Equal(["Data", "Helper"], FieldsOf(typeof(ClipboardImageResult.Image)));
        Assert.Equal(["Helper"], FieldsOf(typeof(ClipboardImageResult.Empty)));
        Assert.Equal(["Helper"], FieldsOf(typeof(ClipboardImageResult.Unavailable)));
        Assert.Equal(["Helper", "Length"], FieldsOf(typeof(ClipboardImageResult.TooLarge)));
        Assert.Equal(["Helper"], FieldsOf(typeof(ClipboardImageResult.TimedOut)));
    }

    private static ProcessRunResult Ok() => new(0, string.Empty, string.Empty, TimedOut: false);

    private static string[] FieldsOf(Type type) =>
        [
            .. type.GetProperties(BindingFlags.Public | BindingFlags.Instance)
                .Select(property => property.Name)
                .Order(StringComparer.Ordinal),
        ];

    private sealed class FakeRunner(Func<ProcessRunRequest, ProcessRunResult> run) : IProcessRunner
    {
        public List<ProcessRunRequest> Requests { get; } = [];

        public Task<ProcessRunResult> RunAsync(
            ProcessRunRequest request,
            CancellationToken cancellationToken
        )
        {
            Requests.Add(request);
            return Task.FromResult(run(request));
        }

        public Task<IProcessSession> StartSessionAsync(
            ProcessSessionRequest request,
            CancellationToken cancellationToken
        ) => throw new NotSupportedException();
    }
}

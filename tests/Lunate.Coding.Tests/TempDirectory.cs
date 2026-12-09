namespace Lunate.Coding.Tests;

internal sealed class TempDirectory : IDisposable
{
    public TempDirectory()
    {
        Root = Path.Combine(
            Path.GetTempPath(),
            "lunate-coding-tests",
            Guid.NewGuid().ToString("N")
        );
        Directory.CreateDirectory(Root);
    }

    public string Root { get; }

    /// <summary>
    /// The root a session resolves for this directory: <see cref="Workspace"/> canonicalizes a
    /// working directory with its symlinks resolved, so a test that pins a path a session or a
    /// command keys by (the semantic index's cache, for one) compares against this spelling, never
    /// the one <see cref="Root"/> carries. On macOS a temp root is reached through <c>/var</c>, a
    /// symlink into <c>/var/folders</c>'s target <c>/private/var</c>; the two spellings name two
    /// different paths.
    /// </summary>
    public string WorkspaceRoot => new Workspace(Root).WorktreeRoot;

    public string File(string name) => Path.Combine(Root, name);

    public void Dispose()
    {
        try
        {
            Directory.Delete(Root, recursive: true);
        }
        catch (IOException) { }
        catch (UnauthorizedAccessException) { }
    }
}

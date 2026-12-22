using Lunate.Ai;

namespace Lunate.Agent.Tests;

/// <summary>
/// The contract's path canonicalizer resolves every existing symlink component, including a
/// dangling link's declared target, so the workspace boundary compares real paths.
/// </summary>
public sealed class PathCanonicalTests
{
    [Fact]
    public void A_path_resolves_every_symlinked_component()
    {
        using var temp = new TempDirectory();
        string target = temp.File("real");
        Directory.CreateDirectory(target);
        string link = temp.File("link");
        Directory.CreateSymbolicLink(link, target);

        Assert.Equal(
            PathCanonical.Canonicalize(Path.Combine(target, "file.txt")),
            PathCanonical.Canonicalize(Path.Combine(link, "file.txt"))
        );
    }

    [Fact]
    public void A_dangling_link_resolves_to_its_declared_target()
    {
        using var temp = new TempDirectory();
        string target = temp.File("missing.txt");
        string link = temp.File("link.txt");
        File.CreateSymbolicLink(link, target);

        Assert.Equal(PathCanonical.Canonicalize(target), PathCanonical.Canonicalize(link));
    }
}

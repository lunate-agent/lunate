using Lunate.TestSupport;

namespace Lunate.Coding.Tests;

/// <summary>
/// <c>lunate index status</c> and <c>lunate index clear</c>: the semantic index cache of the
/// workspace the command runs in, reported and deleted without resolving a profile or sending an
/// embeddings request. Another workspace's cache and the workspace's own files are never touched,
/// and a state root inside the workspace is refused before anything is deleted.
/// </summary>
public sealed class IndexCommandTests
{
    [Fact]
    public void Status_lists_each_cache_with_its_model_chunks_size_limit_and_path()
    {
        using var workspace = new TempDirectory();
        string first = WriteCache(workspace.Root, "fake/embed", "alpha", "beta");
        string second = WriteCache(workspace.Root, "other/embed", "alpha");
        try
        {
            (int exitCode, string output, string errors) = Run(["status"], workspace.Root);

            Assert.Equal(0, exitCode);
            Assert.Equal("", errors);
            Assert.Contains(workspace.WorkspaceRoot, output, StringComparison.Ordinal);
            Assert.Contains("fake/embed", output, StringComparison.Ordinal);
            Assert.Contains("2 chunks", output, StringComparison.Ordinal);
            Assert.Contains("input limit 8192", output, StringComparison.Ordinal);
            Assert.Contains(first, output, StringComparison.Ordinal);
            Assert.Contains("other/embed", output, StringComparison.Ordinal);
            Assert.Contains(second, output, StringComparison.Ordinal);
        }
        finally
        {
            DeleteCache(workspace.Root, "fake/embed", "other/embed");
        }
    }

    [Fact]
    public void Status_without_a_cache_says_so_and_creates_nothing()
    {
        using var workspace = new TempDirectory();

        (int exitCode, string output, string errors) = Run(["status"], workspace.Root);

        Assert.Equal(0, exitCode);
        Assert.Equal("", errors);
        Assert.Contains("no cached index", output, StringComparison.Ordinal);
        Assert.Empty(SemanticIndex.CacheFilesFor(workspace.WorkspaceRoot));
    }

    [Fact]
    public void Status_reports_an_unreadable_cache_as_unreadable()
    {
        using var workspace = new TempDirectory();
        string file = SemanticIndex.CacheFile(workspace.Root, "fake/embed");
        Directory.CreateDirectory(Path.GetDirectoryName(file)!);
        File.WriteAllText(file, "{not json");
        try
        {
            (int exitCode, string output, _) = Run(["status"], workspace.Root);

            Assert.Equal(0, exitCode);
            Assert.Contains("unreadable", output, StringComparison.Ordinal);
            Assert.Contains(file, output, StringComparison.Ordinal);
        }
        finally
        {
            DeleteCache(workspace.Root, "fake/embed");
        }
    }

    [Fact]
    public void Clear_deletes_only_this_workspaces_caches()
    {
        using var workspace = new TempDirectory();
        using var other = new TempDirectory();
        string mine = WriteCache(workspace.Root, "fake/embed", "alpha");
        string theirs = WriteCache(other.Root, "fake/embed", "alpha");
        string source = workspace.File("keep.txt");
        File.WriteAllText(source, "alpha\n");
        try
        {
            (int exitCode, string output, string errors) = Run(["clear"], workspace.Root);

            Assert.Equal(0, exitCode);
            Assert.Equal("", errors);
            Assert.Contains("cleared 1 cache", output, StringComparison.Ordinal);
            Assert.False(File.Exists(mine));
            Assert.True(File.Exists(theirs));
            Assert.True(File.Exists(source));
        }
        finally
        {
            DeleteCache(workspace.Root, "fake/embed");
            DeleteCache(other.Root, "fake/embed");
        }
    }

    [Fact]
    public void Clear_with_nothing_says_there_was_nothing_to_clear()
    {
        using var workspace = new TempDirectory();

        (int exitCode, string output, _) = Run(["clear"], workspace.Root);

        Assert.Equal(0, exitCode);
        Assert.Contains("nothing to clear", output, StringComparison.Ordinal);
    }

    /// <summary>
    /// One workspace has one cache whatever spelling its root arrives in: a working directory
    /// reached through a symbolic link names the same cache as its target. On macOS that is how a
    /// temp root arrives (<c>/var/folders/…</c> is a link into <c>/private/var</c>), which is what
    /// reddened <c>verify (macos-latest, 1/2)</c> in run 48004469306 while the harness wrote the
    /// cache under the link's spelling. The link is built here on every platform, so the check
    /// covers the class on Linux too, where it is cheap.
    /// </summary>
    [Fact]
    public void One_workspace_has_one_cache_whatever_spelling_its_root_arrives_in()
    {
        using var temp = new TempDirectory();
        string target = temp.File("target");
        Directory.CreateDirectory(target);
        string link = temp.File("link");
        try
        {
            Directory.CreateSymbolicLink(link, target);
        }
        catch (Exception exception)
            when (exception
                    is IOException
                        or UnauthorizedAccessException
                        or PlatformNotSupportedException
            )
        {
            Assert.Skip("this platform does not let the test create a directory symlink");
        }

        string written = WriteCache(link, "fake/embed", "alpha");
        try
        {
            Assert.Equal(written, SemanticIndex.CacheFile(target, "fake/embed"));
            Assert.Equal([written], SemanticIndex.CacheFilesFor(target));

            (int exitCode, string output, string errors) = Run(["status"], target);

            Assert.Equal(0, exitCode);
            Assert.Equal("", errors);
            Assert.Contains(written, output, StringComparison.Ordinal);
        }
        finally
        {
            DeleteCache(link, "fake/embed");
            DeleteCache(target, "fake/embed");
        }
    }

    /// <summary>
    /// A cache directory the process may not read is a failure (exit 1), not "no cache":
    /// <see cref="Directory.Exists(string)"/> is false both for an absent directory and for one it
    /// was denied, so only a genuinely absent directory may become the empty list. The permissions
    /// are process-wide, so this runs in its own process with its own <c>LUNATE_HOME</c>.
    /// </summary>
    [PosixFact]
    public async Task An_unreadable_cache_directory_is_a_failure_not_an_empty_cache()
    {
        const string Method = nameof(An_unreadable_cache_directory_is_a_failure_not_an_empty_cache);
        if (TestChildProcess.IsChild(Method))
        {
            ProbeUnreadableCacheDirectory();
            return;
        }

        using var temp = new TempDirectory();
        string worktree = temp.File("worktree");
        Directory.CreateDirectory(worktree);
        var environment = new Dictionary<string, string?>(StringComparer.Ordinal)
        {
            ["LUNATE_HOME"] = Path.Combine(temp.Root, "state"),
            [WorktreeVariable] = worktree,
        };

        (int exitCode, string output) = await TestChildProcess.RunAsync(
            typeof(IndexCommandTests),
            Method,
            environment
        );

        if (output.Contains(SkipRootMarker, StringComparison.Ordinal))
        {
            Assert.Skip("Unix permissions do not deny root; the probe needs a non-root process.");
        }

        Assert.True(
            exitCode == 0,
            $"the unreadable-cache-directory probe failed (exit {exitCode}):{Environment.NewLine}{output}"
        );
    }

    [Fact]
    public void An_unknown_command_is_a_usage_error()
    {
        using var workspace = new TempDirectory();

        (int exitCode, string output, string errors) = Run(["prune"], workspace.Root);

        Assert.Equal(2, exitCode);
        Assert.Equal("", output);
        Assert.Equal(IndexCommand.Usage, errors.Trim());
    }

    [Fact]
    public void An_extra_argument_is_a_usage_error()
    {
        using var workspace = new TempDirectory();

        (int exitCode, string output, string errors) = Run(["status", "extra"], workspace.Root);

        Assert.Equal(2, exitCode);
        Assert.Equal("", output);
        Assert.Equal(IndexCommand.Usage, errors.Trim());
    }

    [Fact]
    public void The_cli_dispatches_the_index_commands()
    {
        using var workspace = new TempDirectory();
        using var output = new StringWriter();
        using var errors = new StringWriter();

        int exitCode = Cli.Run(
            ["index", "status"],
            output,
            errors,
            ct: TestContext.Current.CancellationToken,
            workingDirectory: workspace.Root
        );

        Assert.Equal(0, exitCode);
        Assert.Contains("no cached index", output.ToString(), StringComparison.Ordinal);
        Assert.Empty(errors.ToString());
    }

    [Fact]
    public void Byte_sizes_are_invariant()
    {
        Assert.Equal("900 B", IndexCommand.FormatBytes(900));
        Assert.Equal("2 KiB", IndexCommand.FormatBytes(2048));
        Assert.Equal("1.5 KiB", IndexCommand.FormatBytes(1536));
        Assert.Equal("2 MiB", IndexCommand.FormatBytes(2 * 1024 * 1024));
    }

    [Fact]
    public async Task A_store_inside_the_workspace_is_refused_before_anything_is_deleted()
    {
        const string Method = nameof(
            A_store_inside_the_workspace_is_refused_before_anything_is_deleted
        );
        if (TestChildProcess.IsChild(Method))
        {
            ProbeInsideWorkspace();
            return;
        }

        using var temp = new TempDirectory();
        string worktree = temp.File("worktree");
        Directory.CreateDirectory(worktree);
        var environment = new Dictionary<string, string?>(StringComparer.Ordinal)
        {
            ["LUNATE_HOME"] = Path.Combine(worktree, ".state"),
            [WorktreeVariable] = worktree,
        };

        (int exitCode, string output) = await TestChildProcess.RunAsync(
            typeof(IndexCommandTests),
            Method,
            environment
        );

        Assert.True(
            exitCode == 0,
            $"the inside-workspace probe failed (exit {exitCode}):{Environment.NewLine}{output}"
        );
    }

    private const string WorktreeVariable = "LUNATE_TEST_INDEX_WORKTREE";

    private const string SkipRootMarker = "lunate-test: unix permissions do not deny root";

    /// <summary>
    /// The child-process half: the cache's parent directory is made unreadable, both commands must
    /// fail instead of claiming there is nothing cached, and the mode is restored so the temp tree
    /// can be deleted.
    /// </summary>
    private static void ProbeUnreadableCacheDirectory()
    {
        if (OperatingSystem.IsWindows())
        {
            return;
        }

        string worktree = Environment.GetEnvironmentVariable(WorktreeVariable)!;
        string cacheDirectory = Path.GetDirectoryName(SemanticIndex.CacheDirectory)!;
        Directory.CreateDirectory(cacheDirectory);
        UnixFileMode mode = File.GetUnixFileMode(cacheDirectory);
        File.SetUnixFileMode(cacheDirectory, UnixFileMode.None);
        try
        {
            bool denied;
            try
            {
                _ = Directory.GetFileSystemEntries(cacheDirectory);
                denied = false;
            }
            catch (UnauthorizedAccessException)
            {
                denied = true;
            }

            if (!denied)
            {
                Console.Out.WriteLine(SkipRootMarker);
                return;
            }

            (int statusExit, string statusOutput, string statusErrors) = Run(["status"], worktree);
            Assert.Equal(IndexCommand.ExitFailure, statusExit);
            Assert.Equal("", statusOutput);
            Assert.Contains("lunate: ", statusErrors, StringComparison.Ordinal);

            (int clearExit, string clearOutput, string clearErrors) = Run(["clear"], worktree);
            Assert.Equal(IndexCommand.ExitFailure, clearExit);
            Assert.Equal("", clearOutput);
            Assert.Contains("lunate: ", clearErrors, StringComparison.Ordinal);
        }
        finally
        {
            File.SetUnixFileMode(cacheDirectory, mode);
        }
    }

    /// <summary>
    /// The child-process half: the store is inside the worktree, so <c>clear</c> refuses with the
    /// guard's message and the cache file it would have deleted is still there.
    /// </summary>
    private static void ProbeInsideWorkspace()
    {
        string worktree = Environment.GetEnvironmentVariable(WorktreeVariable)!;
        string file = SemanticIndex.CacheFile(worktree, "fake/embed");
        Directory.CreateDirectory(Path.GetDirectoryName(file)!);
        File.WriteAllText(file, "{}");

        using var output = new StringWriter();
        using var errors = new StringWriter();
        int exitCode = IndexCommand.Run(["clear"], worktree, output, errors);

        Assert.Equal(IndexCommand.ExitFailure, exitCode);
        Assert.Equal("", output.ToString().Trim());
        Assert.Contains(
            "LUNATE_HOME points inside the workspace",
            errors.ToString(),
            StringComparison.Ordinal
        );
        Assert.True(File.Exists(file), "the refused clear deleted the cache file");
    }

    private static (int ExitCode, string Output, string Errors) Run(
        string[] arguments,
        string workingDirectory
    )
    {
        using var output = new StringWriter();
        using var errors = new StringWriter();
        int exitCode = IndexCommand.Run(arguments, workingDirectory, output, errors);
        return (exitCode, output.ToString(), errors.ToString());
    }

    private static string WriteCache(string workspaceRoot, string model, params string[] chunks)
    {
        string file = SemanticIndex.CacheFile(workspaceRoot, model);
        List<(string Path, string Digest, float[] Vector)> entries = [];
        for (var index = 0; index < chunks.Length; index++)
        {
            entries.Add(
                (
                    string.Create(
                        System.Globalization.CultureInfo.InvariantCulture,
                        $"chunk{index}.txt"
                    ),
                    SemanticIndex.Digest(chunks[index]),
                    [1f, 0f]
                )
            );
        }

        SemanticIndexCache.Save(file, model, 8_192, entries);
        return file;
    }

    private static void DeleteCache(string workspaceRoot, params string[] models)
    {
        foreach (string model in models)
        {
            string file = SemanticIndex.CacheFile(workspaceRoot, model);
            if (File.Exists(file))
            {
                File.Delete(file);
            }
        }
    }
}

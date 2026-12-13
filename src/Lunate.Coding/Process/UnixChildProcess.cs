using System.IO;
using System.IO.Pipes;
using System.Runtime.InteropServices;
using Lunate.Extensibility.Abstractions;

namespace Lunate.Coding;

/// <summary>
/// The POSIX half of <see cref="ChildProcess"/>: <c>posix_spawn</c> with
/// <c>POSIX_SPAWN_SETSID</c> so the child starts in a new session with no controlling terminal.
/// Its stdin is <c>/dev/null</c> (or a pipe when a line handler answers it) and its stdout/stderr
/// are captured pipes, so a build tool inside the child cannot open <c>/dev/tty</c> and undo the
/// session's raw mode.
/// </summary>
internal sealed class UnixChildProcess : ChildProcess
{
    // POSIX_SPAWN_SETSID's numeric value is per libc, not part of POSIX: Darwin 0x0400
    // (usr/include/spawn.h on macOS 26), glibc 0x0080 (glibc 2.26+, measured on 2.39; musl
    // matches 0x0080). The macOS value on Linux returns EINVAL from setflags — measured, not
    // assumed — which is how the first Linux CI leg of this method crashed (#621).
    private static readonly short PosixSpawnSetSid = OperatingSystem.IsMacOS()
        ? (short)0x0400
        : (short)0x0080;

    // POSIX_SPAWN_CLOEXEC_DEFAULT is Darwin-only: 0x4000 in usr/include/spawn.h on macOS 26. It
    // closes every descriptor the child's file actions did not name, which is the same guarantee
    // a Linux child gets from inheriting close-on-exec handles and having the actions dup2 them
    // onto 0/1/2. glibc and musl define no equivalent flag, and passing this value on Linux would
    // be rejected by setflags (measured the same way as the SETSID value above, #621).
    private static readonly short PosixSpawnCloExecDefault = OperatingSystem.IsMacOS()
        ? (short)0x4000
        : (short)0;
    private const int OpenReadOnly = 0;
    private const int WaitNoHang = 1;
    private const int SignalKill = 9;
    private static readonly TimeSpan ReapTimeout = TimeSpan.FromSeconds(5);
    private static readonly TimeSpan WaitPoll = TimeSpan.FromMilliseconds(10);
    private static readonly System.Text.UTF8Encoding Utf8 = new(
        encoderShouldEmitUTF8Identifier: false
    );

    private readonly int _pid;
    private readonly StreamReader _stdout;
    private readonly StreamReader _stderr;
    private readonly StreamWriter? _stdin;
    private readonly AnonymousPipeServerStream? _stdoutPipe;
    private readonly AnonymousPipeServerStream? _stderrPipe;
    private readonly AnonymousPipeServerStream? _stdinPipe;
    private bool _reaped;
    private bool _disposed;

    private UnixChildProcess(
        int pid,
        StreamReader stdout,
        StreamReader stderr,
        StreamWriter? stdin,
        AnonymousPipeServerStream? stdoutPipe,
        AnonymousPipeServerStream? stderrPipe,
        AnonymousPipeServerStream? stdinPipe
    )
    {
        _pid = pid;
        _stdout = stdout;
        _stderr = stderr;
        _stdin = stdin;
        _stdoutPipe = stdoutPipe;
        _stderrPipe = stderrPipe;
        _stdinPipe = stdinPipe;
    }

    public override int Id => _pid;

    public override StreamReader StandardOutput => _stdout;

    public override StreamReader StandardError => _stderr;

    public override StreamWriter? StandardInput => _stdin;

    public static UnixChildProcess Spawn(
        ProcessRunRequest request,
        IReadOnlyList<string>? passthrough = null
    )
    {
        AnonymousPipeServerStream? stdoutPipe = null;
        AnonymousPipeServerStream? stderrPipe = null;
        AnonymousPipeServerStream? stdinPipe = null;
        try
        {
            // Invariant: no descriptor another spawn created may be visible to this child. The
            // pipes are created close-on-exec (None leaves FD_CLOEXEC set on Unix), so a concurrent
            // spawn cannot inherit these ends while they wait for posix_spawn. The child still
            // receives its own ends because the file actions dup2 them onto 0/1/2 before exec,
            // and dup2 clears close-on-exec on the new descriptors.
            stdoutPipe = new AnonymousPipeServerStream(PipeDirection.In, HandleInheritability.None);
            stderrPipe = new AnonymousPipeServerStream(PipeDirection.In, HandleInheritability.None);
            stdinPipe = request.LineHandler is null
                ? null
                : new AnonymousPipeServerStream(PipeDirection.Out, HandleInheritability.None);

            int stdoutWrite = stdoutPipe.ClientSafePipeHandle.DangerousGetHandle().ToInt32();
            int stderrWrite = stderrPipe.ClientSafePipeHandle.DangerousGetHandle().ToInt32();
            int stdoutRead = stdoutPipe.SafePipeHandle.DangerousGetHandle().ToInt32();
            int stderrRead = stderrPipe.SafePipeHandle.DangerousGetHandle().ToInt32();

            var attributes = new byte[SpawnStructBuffer];
            var actions = new byte[SpawnStructBuffer];
            ThrowIfNegative(posix_spawnattr_init(attributes), "posix_spawnattr_init");
            try
            {
                ThrowIfNegative(
                    posix_spawnattr_setflags(
                        attributes,
                        (short)(PosixSpawnSetSid | PosixSpawnCloExecDefault)
                    ),
                    "posix_spawnattr_setflags"
                );
                ThrowIfNegative(
                    posix_spawn_file_actions_init(actions),
                    "posix_spawn_file_actions_init"
                );
                try
                {
                    if (stdinPipe is null)
                    {
                        ThrowIfNegative(
                            posix_spawn_file_actions_addopen(
                                actions,
                                0,
                                "/dev/null",
                                OpenReadOnly,
                                0
                            ),
                            "posix_spawn_file_actions_addopen(stdin)"
                        );
                    }
                    else
                    {
                        int stdinRead = stdinPipe
                            .ClientSafePipeHandle.DangerousGetHandle()
                            .ToInt32();
                        ThrowIfNegative(
                            posix_spawn_file_actions_adddup2(actions, stdinRead, 0),
                            "posix_spawn_file_actions_adddup2(stdin)"
                        );
                        ThrowIfNegative(
                            posix_spawn_file_actions_addclose(actions, stdinRead),
                            "posix_spawn_file_actions_addclose(stdin)"
                        );
                    }

                    ThrowIfNegative(
                        posix_spawn_file_actions_adddup2(actions, stdoutWrite, 1),
                        "posix_spawn_file_actions_adddup2(stdout)"
                    );
                    ThrowIfNegative(
                        posix_spawn_file_actions_addclose(actions, stdoutWrite),
                        "posix_spawn_file_actions_addclose(stdout)"
                    );
                    ThrowIfNegative(
                        posix_spawn_file_actions_adddup2(actions, stderrWrite, 2),
                        "posix_spawn_file_actions_adddup2(stderr)"
                    );
                    ThrowIfNegative(
                        posix_spawn_file_actions_addclose(actions, stderrWrite),
                        "posix_spawn_file_actions_addclose(stderr)"
                    );
                    ThrowIfNegative(
                        posix_spawn_file_actions_addclose(actions, stdoutRead),
                        "posix_spawn_file_actions_addclose(stdout-read)"
                    );
                    ThrowIfNegative(
                        posix_spawn_file_actions_addclose(actions, stderrRead),
                        "posix_spawn_file_actions_addclose(stderr-read)"
                    );
                    ThrowIfNegative(
                        posix_spawn_file_actions_addchdir_np(actions, request.WorkingDirectory),
                        "posix_spawn_file_actions_addchdir_np"
                    );

                    string[] argv = [request.FileName, .. request.Arguments];
                    string[] envp = BuildEnvp(request, passthrough);
                    string executable = ResolveExecutable(request.FileName);

                    // argv/envp are built as raw NUL-terminated UTF-8 pointer arrays. Managed
                    // marshalling of a string[] is not documented to keep those buffers pinned
                    // through the spawn, and a diagnostic with an unstable argv/envp pointer is
                    // indistinguishable from a bad path; the explicit pointers are what the
                    // syscall contract asks for. Size abuse surfaces as E2BIG (verified on
                    // macOS 26 with a 1 MiB environment; on Linux the kernel caps a single exec
                    // string at MAX_ARG_STRLEN, 128 KiB, measured the same way), not EFAULT.
                    IntPtr argvPtr = AllocArgv(argv);
                    IntPtr envpPtr = AllocArgv(envp);
                    try
                    {
                        int spawn = posix_spawn(
                            out int pid,
                            executable,
                            actions,
                            attributes,
                            argvPtr,
                            envpPtr
                        );
                        if (spawn != 0)
                        {
                            throw new InvalidOperationException(
                                $"could not start {request.FileName}: posix_spawn failed with error {spawn}"
                            );
                        }

                        var stdout = new StreamReader(stdoutPipe, Utf8);
                        var stderr = new StreamReader(stderrPipe, Utf8);
                        StreamWriter? stdin = stdinPipe is null
                            ? null
                            : new StreamWriter(stdinPipe, Utf8) { AutoFlush = true };

                        var child = new UnixChildProcess(
                            pid,
                            stdout,
                            stderr,
                            stdin,
                            stdoutPipe,
                            stderrPipe,
                            stdinPipe
                        );

                        // The parent's copies of the child-side ends are closed so EOF propagates
                        // when the child exits; the read/write ends stay open through the streams.
                        stdoutPipe.ClientSafePipeHandle.Close();
                        stderrPipe.ClientSafePipeHandle.Close();
                        stdinPipe?.ClientSafePipeHandle.Close();

                        // Ownership of the pipes passes to the child; the local references are
                        // cleared so a later failure does not double-dispose them.
                        stdoutPipe = null;
                        stderrPipe = null;
                        stdinPipe = null;
                        return child;
                    }
                    finally
                    {
                        FreeArgv(argvPtr);
                        FreeArgv(envpPtr);
                    }
                }
                finally
                {
                    posix_spawn_file_actions_destroy(actions);
                }
            }
            finally
            {
                posix_spawnattr_destroy(attributes);
            }
        }
        finally
        {
            stdoutPipe?.Dispose();
            stderrPipe?.Dispose();
            stdinPipe?.Dispose();
        }
    }

    public override async Task<int> WaitForExitAsync(CancellationToken cancellationToken)
    {
        while (true)
        {
            cancellationToken.ThrowIfCancellationRequested();
            int reaped = waitpid(_pid, out int status, WaitNoHang);
            if (reaped == _pid)
            {
                _reaped = true;
                return status >> 8;
            }

            if (reaped < 0)
            {
                _reaped = true;
                return -1;
            }

            await Task.Delay(WaitPoll, cancellationToken).ConfigureAwait(false);
        }
    }

    public override async Task KillTreeAsync()
    {
        if (_reaped)
        {
            // The root is already reaped, so a `ps` walk from it finds nothing: a descendant that
            // outlived the root was reparented away from it but is still in the group the root
            // created, and the group is the only handle left on it (#1155).
            KillOwnedGroup();
            return;
        }

        ProcessRunner.KillPosixTree(_pid);
        // The walk reaches the tree the root still parents, children before parents; the group
        // kill reaches what the walk cannot see — a descendant that was reparented to init while
        // the walk ran, or one whose parent had already gone (#1155).
        KillOwnedGroup();
        var deadline = DateTime.UtcNow + ReapTimeout;
        while (DateTime.UtcNow < deadline)
        {
            int reaped = waitpid(_pid, out _, WaitNoHang);
            if (reaped == _pid || reaped < 0)
            {
                _reaped = true;
                return;
            }

            await Task.Delay(WaitPoll).ConfigureAwait(false);
        }
    }

    /// <summary>
    /// Kills the process group this child leads. The spawn makes the child a session and group
    /// leader (<c>POSIX_SPAWN_SETSID</c>), so its pid is its group id, and the group outlives the
    /// leader while anything stays in it — a backgrounded grandchild the shell started keeps the
    /// id after the shell is reaped. The number can be handed to another process once the leader is
    /// reaped, which is the one way this could name a stranger; the alternative is leaving the
    /// command's own descendants running with the captured pipes, which is what #1155 was.
    /// </summary>
    private void KillOwnedGroup()
    {
        if (_pid > 0)
        {
            _ = kill(-_pid, SignalKill);
        }
    }

    public override void Dispose()
    {
        if (_disposed)
        {
            return;
        }

        _disposed = true;
        try
        {
            _stdin?.Dispose();
        }
        catch (Exception exception) when (exception is IOException or ObjectDisposedException)
        {
            // The child closed its stdin; the final flush lands on a broken pipe.
        }

        _stdout.Dispose();
        _stderr.Dispose();
        _stdoutPipe?.Dispose();
        _stderrPipe?.Dispose();
        _stdinPipe?.Dispose();
    }

    private static string[] BuildEnvp(
        ProcessRunRequest request,
        IReadOnlyList<string>? passthrough
    ) =>
        BuildEnvironment(request, passthrough)
            .Select(entry => $"{entry.Key}={entry.Value}")
            .ToArray();

    /// <summary>Allocates a NUL-terminated array of UTF-8 string pointers, plus a trailing NULL.</summary>
    private static IntPtr AllocArgv(IReadOnlyList<string> values)
    {
        IntPtr array = Marshal.AllocCoTaskMem((values.Count + 1) * IntPtr.Size);
        for (var index = 0; index < values.Count; index++)
        {
            Marshal.WriteIntPtr(
                array,
                index * IntPtr.Size,
                Marshal.StringToCoTaskMemUTF8(values[index])
            );
        }

        Marshal.WriteIntPtr(array, values.Count * IntPtr.Size, IntPtr.Zero);
        return array;
    }

    private static void FreeArgv(IntPtr array)
    {
        for (var index = 0; ; index++)
        {
            IntPtr entry = Marshal.ReadIntPtr(array, index * IntPtr.Size);
            if (entry == IntPtr.Zero)
            {
                break;
            }

            Marshal.FreeCoTaskMem(entry);
        }

        Marshal.FreeCoTaskMem(array);
    }

    /// <summary>
    /// Resolves a bare executable name against the parent's PATH, matching how
    /// <see cref="System.Diagnostics.Process.Start(string)"/> finds the file; <c>posix_spawn</c>
    /// does not search PATH itself. A name with a directory separator is used as given.
    /// </summary>
    private static string ResolveExecutable(string fileName)
    {
        if (fileName.Contains('/'))
        {
            return fileName;
        }

        string? path = Environment.GetEnvironmentVariable("PATH");
        if (string.IsNullOrWhiteSpace(path))
        {
            return fileName;
        }

        foreach (string directory in path.Split(Path.PathSeparator))
        {
            string candidate = Path.Combine(directory.Length == 0 ? "." : directory, fileName);
            if (File.Exists(candidate))
            {
                return candidate;
            }
        }

        return fileName;
    }

    private static void ThrowIfNegative(int result, string what)
    {
        if (result != 0)
        {
            throw new InvalidOperationException(
                $"{what} failed with error {result} ({Marshal.GetLastPInvokeError()})"
            );
        }
    }

    // The posix_spawn opaque types differ by ABI: on Darwin they are pointer handles
    // (`posix_spawnattr_t` is `struct _posix_spawnattr*`, so every entry point takes the address of
    // the handle); on glibc and musl they are in-place structs (measured 336 B and 80 B on glibc
    // LP64). One buffer contract covers both: pass an over-sized zeroed byte buffer and the same
    // call shape works everywhere — Darwin's init stores the handle pointer in the buffer's first
    // bytes and destroy dereferences it; glibc's init memsets its struct inside the buffer and the
    // other entry points treat the buffer's address as the struct. 1024 B covers the real sizes
    // with room for a future libc that grows them; a struct that ever outgrew the buffer would be
    // memory corruption, so the buffer is larger than any current libc needs and the sizes are
    // pinned by the libc ABI, not by us.
    private const int SpawnStructBuffer = 1024;

    [DllImport("libc", SetLastError = true)]
    private static extern int posix_spawn(
        out int pid,
        string path,
        byte[] fileActions,
        byte[] attributes,
        IntPtr argv,
        IntPtr envp
    );

    [DllImport("libc", SetLastError = true)]
    private static extern int posix_spawnattr_init([In, Out] byte[] attributes);

    [DllImport("libc", SetLastError = true)]
    private static extern int posix_spawnattr_setflags(byte[] attributes, short flags);

    [DllImport("libc", SetLastError = true)]
    private static extern int posix_spawnattr_destroy(byte[] attributes);

    [DllImport("libc", SetLastError = true)]
    private static extern int posix_spawn_file_actions_init([In, Out] byte[] actions);

    [DllImport("libc", SetLastError = true)]
    private static extern int posix_spawn_file_actions_destroy(byte[] actions);

    [DllImport("libc", SetLastError = true)]
    private static extern int posix_spawn_file_actions_addopen(
        byte[] actions,
        int fd,
        string path,
        int oflag,
        uint mode
    );

    [DllImport("libc", SetLastError = true)]
    private static extern int posix_spawn_file_actions_adddup2(byte[] actions, int src, int dst);

    [DllImport("libc", SetLastError = true)]
    private static extern int posix_spawn_file_actions_addclose(byte[] actions, int fd);

    [DllImport("libc", SetLastError = true)]
    private static extern int posix_spawn_file_actions_addchdir_np(byte[] actions, string path);

    [DllImport("libc", SetLastError = true)]
    private static extern int waitpid(int pid, out int status, int options);

    [DllImport("libc", SetLastError = true)]
    private static extern int kill(int pid, int signal);
}

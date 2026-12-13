using System.Runtime.InteropServices;

namespace Lunate.Coding.Tests;

internal static partial class ChildProcessProbe
{
    private const int PidTypePid = 1;
    private const int WaitNoHang = 1;
    private const int WaitExited = 4;

    // WNOWAIT is the one wait flag whose value differs: Darwin's <sys/wait.h> uses 0x20, while
    // glibc and musl pass the kernel's own 0x01000000.
    private static readonly int WaitNoWait = OperatingSystem.IsLinux() ? 0x01000000 : 0x00000020;

    /// <summary>
    /// Whether <paramref name="pid"/> has exited while still being unreaped. The state is read
    /// with <c>WNOWAIT</c>, so asking does not reap the process; a test can observe that the
    /// spawn left its root as a zombie whose pid — and process group id — is still reserved, and
    /// the production code remains the one that reaps it.
    /// <para>
    /// The answer comes from <c>si_signo</c>, the first field of siginfo_t in every libc, not from
    /// <c>si_pid</c>: the pid field sits at a different offset under glibc than under Darwin, and a
    /// probe that guessed wrong would report "still running" forever rather than fail (#1155).
    /// </para>
    /// </summary>
    public static bool HasExitedUnreaped(int pid)
    {
        var info = new byte[256];
        int observed = waitid(PidTypePid, pid, info, WaitExited | WaitNoHang | WaitNoWait);
        return observed == 0 && MemoryMarshal.Read<int>(info) != 0;
    }

    [DllImport("libc", SetLastError = true)]
    private static extern int waitid(int idType, int id, [In, Out] byte[] info, int options);
}

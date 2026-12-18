using System.Reflection;
using System.Runtime.InteropServices;

namespace Lunate.Coding;

/// <summary>One SQLite failure as the cache surfaces it to its own callers.</summary>
internal sealed class SqliteException(string message) : Exception(message);

/// <summary>
/// The small native SQLite surface the semantic index cache needs: open/close, a prepared statement
/// with text/blob/integer bindings, stepping rows and reading columns, and one-shot schema/transaction
/// statements. The library is the operating system's own (winsqlite3 on Windows, libsqlite3 on
/// macOS/Linux), resolved at runtime so no NuGet package is added.
/// </summary>
internal sealed class SqliteConnection : IDisposable
{
    private const int SqliteOk = 0;
    private const int SqliteReadOnly = 1;
    private const int SqliteReadWrite = 2;
    private const int SqliteCreate = 4;

    private IntPtr _database;

    private SqliteConnection(IntPtr database) => _database = database;

    internal static SqliteConnection Open(string path, bool readOnly)
    {
        int flags = readOnly ? SqliteReadOnly : SqliteReadWrite | SqliteCreate;
        int result = SqliteNative.sqlite3_open_v2(path, out IntPtr database, flags, IntPtr.Zero);
        if (result != SqliteOk)
        {
            string message =
                database != IntPtr.Zero ? SqliteNative.ErrorMessage(database) : $"code {result}";
            if (database != IntPtr.Zero)
            {
                SqliteNative.sqlite3_close_v2(database);
            }

            throw new SqliteException($"could not open the index cache: {message}");
        }

        SqliteNative.sqlite3_busy_timeout(database, 2_000);
        return new SqliteConnection(database);
    }

    internal void Execute(string sql)
    {
        using SqliteStatement statement = Prepare(sql);
        while (statement.Step()) { }
    }

    internal SqliteStatement Prepare(string sql)
    {
        int result = SqliteNative.sqlite3_prepare_v2(
            Database,
            sql,
            -1,
            out IntPtr statement,
            out _
        );
        if (result != SqliteOk)
        {
            throw Failure(result);
        }

        return new SqliteStatement(this, statement);
    }

    internal SqliteException Failure(int result) =>
        new($"{SqliteNative.ErrorMessage(Database)} (code {result})");

    internal IntPtr Database =>
        _database != IntPtr.Zero
            ? _database
            : throw new ObjectDisposedException(nameof(SqliteConnection));

    public void Dispose()
    {
        if (_database != IntPtr.Zero)
        {
            SqliteNative.sqlite3_close_v2(_database);
            _database = IntPtr.Zero;
        }
    }
}

internal sealed class SqliteStatement : IDisposable
{
    private const int SqliteOk = 0;
    private const int SqliteRow = 100;
    private const int SqliteDone = 101;
    private static readonly IntPtr Transient = new(-1);

    private readonly SqliteConnection _connection;
    private IntPtr _statement;

    internal SqliteStatement(SqliteConnection connection, IntPtr statement)
    {
        _connection = connection;
        _statement = statement;
    }

    internal SqliteStatement BindText(int index, string value)
    {
        byte[] bytes = System.Text.Encoding.UTF8.GetBytes(value);
        PinAndRun(bytes, (pointer, length) =>
            SqliteNative.sqlite3_bind_text(_statement, index, pointer, length, Transient)
        );
        return this;
    }

    internal SqliteStatement BindBlob(int index, byte[] value)
    {
        PinAndRun(value, (pointer, length) =>
            SqliteNative.sqlite3_bind_blob(_statement, index, pointer, length, Transient)
        );
        return this;
    }

    internal SqliteStatement BindInt64(int index, long value)
    {
        Check(SqliteNative.sqlite3_bind_int64(_statement, index, value));
        return this;
    }

    internal bool Step()
    {
        int result = SqliteNative.sqlite3_step(_statement);
        if (result == SqliteRow)
        {
            return true;
        }

        if (result == SqliteDone)
        {
            return false;
        }

        throw _connection.Failure(result);
    }

    internal void Reset()
    {
        Check(SqliteNative.sqlite3_reset(_statement));
    }

    internal string? ColumnText(int index)
    {
        IntPtr pointer = SqliteNative.sqlite3_column_text(_statement, index);
        if (pointer == IntPtr.Zero)
        {
            return null;
        }

        int length = SqliteNative.sqlite3_column_bytes(_statement, index);
        return Marshal.PtrToStringUTF8(pointer, length);
    }

    internal byte[]? ColumnBlob(int index)
    {
        IntPtr pointer = SqliteNative.sqlite3_column_blob(_statement, index);
        int length = SqliteNative.sqlite3_column_bytes(_statement, index);
        if (pointer == IntPtr.Zero)
        {
            return null;
        }

        if (length == 0)
        {
            return [];
        }

        byte[] bytes = new byte[length];
        Marshal.Copy(pointer, bytes, 0, length);
        return bytes;
    }

    internal long ColumnInt64(int index) => SqliteNative.sqlite3_column_int64(_statement, index);

    public void Dispose()
    {
        if (_statement != IntPtr.Zero)
        {
            SqliteNative.sqlite3_finalize(_statement);
            _statement = IntPtr.Zero;
        }
    }

    private void PinAndRun(byte[] bytes, Func<IntPtr, int, int> action)
    {
        int length = bytes.Length;
        byte[] pinned = length == 0 ? new byte[1] : bytes;
        GCHandle handle = GCHandle.Alloc(pinned, GCHandleType.Pinned);
        try
        {
            Check(action(handle.AddrOfPinnedObject(), length));
        }
        finally
        {
            handle.Free();
        }
    }

    private void Check(int result)
    {
        if (result != SqliteOk)
        {
            throw _connection.Failure(result);
        }
    }
}

internal static class SqliteNative
{
    private const string Library = "lunate-sqlite3";
    private const int SqliteOk = 0;

    static SqliteNative()
    {
        try
        {
            NativeLibrary.SetDllImportResolver(typeof(SqliteNative).Assembly, Resolve);
        }
        catch (InvalidOperationException)
        {
            // Another initializer in this assembly already installed the resolver.
        }
    }

    private static IntPtr Resolve(
        string libraryName,
        Assembly assembly,
        DllImportSearchPath? searchPath
    )
    {
        if (!string.Equals(libraryName, Library, StringComparison.Ordinal))
        {
            return IntPtr.Zero;
        }

        string[] candidates =
            OperatingSystem.IsWindows() ? ["winsqlite3.dll", "sqlite3.dll"]
            : OperatingSystem.IsMacOS()
                ? ["libsqlite3.dylib", "/usr/lib/libsqlite3.dylib", "sqlite3"]
            : ["libsqlite3.so.0", "libsqlite3.so", "sqlite3"];
        foreach (string candidate in candidates)
        {
            if (NativeLibrary.TryLoad(candidate, out IntPtr handle))
            {
                return handle;
            }
        }

        return IntPtr.Zero;
    }

    internal static string ErrorMessage(IntPtr database)
    {
        IntPtr pointer = sqlite3_errmsg(database);
        return pointer == IntPtr.Zero
            ? "unknown SQLite error"
            : Marshal.PtrToStringUTF8(pointer) ?? "unknown SQLite error";
    }

    [DllImport(
        Library,
        EntryPoint = "sqlite3_open_v2",
        CallingConvention = CallingConvention.Cdecl
    )]
    internal static extern int sqlite3_open_v2(
        [MarshalAs(UnmanagedType.LPUTF8Str)] string filename,
        out IntPtr database,
        int flags,
        IntPtr vfs
    );

    [DllImport(
        Library,
        EntryPoint = "sqlite3_close_v2",
        CallingConvention = CallingConvention.Cdecl
    )]
    internal static extern int sqlite3_close_v2(IntPtr database);

    [DllImport(Library, EntryPoint = "sqlite3_errmsg", CallingConvention = CallingConvention.Cdecl)]
    internal static extern IntPtr sqlite3_errmsg(IntPtr database);

    [DllImport(
        Library,
        EntryPoint = "sqlite3_busy_timeout",
        CallingConvention = CallingConvention.Cdecl
    )]
    internal static extern int sqlite3_busy_timeout(IntPtr database, int milliseconds);

    [DllImport(
        Library,
        EntryPoint = "sqlite3_prepare_v2",
        CallingConvention = CallingConvention.Cdecl
    )]
    internal static extern int sqlite3_prepare_v2(
        IntPtr database,
        [MarshalAs(UnmanagedType.LPUTF8Str)] string sql,
        int bytes,
        out IntPtr statement,
        out IntPtr tail
    );

    [DllImport(
        Library,
        EntryPoint = "sqlite3_finalize",
        CallingConvention = CallingConvention.Cdecl
    )]
    internal static extern int sqlite3_finalize(IntPtr statement);

    [DllImport(Library, EntryPoint = "sqlite3_step", CallingConvention = CallingConvention.Cdecl)]
    internal static extern int sqlite3_step(IntPtr statement);

    [DllImport(Library, EntryPoint = "sqlite3_reset", CallingConvention = CallingConvention.Cdecl)]
    internal static extern int sqlite3_reset(IntPtr statement);

    [DllImport(
        Library,
        EntryPoint = "sqlite3_bind_int64",
        CallingConvention = CallingConvention.Cdecl
    )]
    internal static extern int sqlite3_bind_int64(IntPtr statement, int index, long value);

    [DllImport(
        Library,
        EntryPoint = "sqlite3_bind_text",
        CallingConvention = CallingConvention.Cdecl
    )]
    internal static extern int sqlite3_bind_text(
        IntPtr statement,
        int index,
        IntPtr value,
        int bytes,
        IntPtr destructor
    );

    [DllImport(
        Library,
        EntryPoint = "sqlite3_bind_blob",
        CallingConvention = CallingConvention.Cdecl
    )]
    internal static extern int sqlite3_bind_blob(
        IntPtr statement,
        int index,
        IntPtr value,
        int bytes,
        IntPtr destructor
    );

    [DllImport(
        Library,
        EntryPoint = "sqlite3_column_text",
        CallingConvention = CallingConvention.Cdecl
    )]
    internal static extern IntPtr sqlite3_column_text(IntPtr statement, int column);

    [DllImport(
        Library,
        EntryPoint = "sqlite3_column_blob",
        CallingConvention = CallingConvention.Cdecl
    )]
    internal static extern IntPtr sqlite3_column_blob(IntPtr statement, int column);

    [DllImport(
        Library,
        EntryPoint = "sqlite3_column_bytes",
        CallingConvention = CallingConvention.Cdecl
    )]
    internal static extern int sqlite3_column_bytes(IntPtr statement, int column);

    [DllImport(
        Library,
        EntryPoint = "sqlite3_column_int64",
        CallingConvention = CallingConvention.Cdecl
    )]
    internal static extern long sqlite3_column_int64(IntPtr statement, int column);
}

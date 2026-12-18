using System.Threading.Channels;

namespace Lunate.Coding;

/// <summary>
/// The workspace file watcher behind the semantic index: one recursive <c>FileSystemWatcher</c> over
/// the canonical workspace root, coalescing a burst of events into one debounced batch and handing
/// the changed absolute paths (or <c>null</c> for a full reconcile after an error/overflow) to the
/// index's background reconcile. The pump never runs embedding work itself and never throws into the
/// watcher's callback thread.
/// </summary>
internal sealed class SemanticIndexWatcher : IDisposable
{
    private readonly int _debounceMilliseconds;
    private readonly FileSystemWatcher _watcher;
    private readonly Action<IReadOnlySet<string>?> _onChanged;
    private readonly CancellationTokenSource _cancellation;
    private readonly CancellationTokenRegistration _registration;
    private readonly Channel<string> _events = Channel.CreateUnbounded<string>();
    private int _disposed;

    internal SemanticIndexWatcher(
        string root,
        Action<IReadOnlySet<string>?> onChanged,
        CancellationToken cancellationToken,
        int debounceMilliseconds = 150
    )
    {
        ArgumentException.ThrowIfNullOrWhiteSpace(root);
        ArgumentNullException.ThrowIfNull(onChanged);
        _debounceMilliseconds = debounceMilliseconds;
        _onChanged = onChanged;
        _watcher = new FileSystemWatcher(root)
        {
            IncludeSubdirectories = true,
            NotifyFilter =
                NotifyFilters.FileName
                | NotifyFilters.DirectoryName
                | NotifyFilters.LastWrite
                | NotifyFilters.Size
                | NotifyFilters.CreationTime,
            InternalBufferSize = 64 * 1024,
        };
        _watcher.Changed += (_, args) => Enqueue(args.FullPath);
        _watcher.Created += (_, args) => Enqueue(args.FullPath);
        _watcher.Deleted += (_, args) => Enqueue(args.FullPath);
        _watcher.Renamed += (_, args) =>
        {
            Enqueue(args.OldFullPath);
            Enqueue(args.FullPath);
        };
        _watcher.Error += (_, _) => Enqueue(string.Empty);
        _cancellation = CancellationTokenSource.CreateLinkedTokenSource(cancellationToken);
        _watcher.EnableRaisingEvents = true;
        _ = Task.Run(() => PumpAsync(_cancellation.Token));
        _registration = cancellationToken.Register(
            static state => ((SemanticIndexWatcher)state!).Dispose(),
            this
        );
        if (cancellationToken.IsCancellationRequested)
        {
            Dispose();
        }
    }

    public void Dispose()
    {
        if (Interlocked.Exchange(ref _disposed, 1) != 0)
        {
            return;
        }

        _registration.Unregister();
        try
        {
            _watcher.EnableRaisingEvents = false;
        }
        catch (ObjectDisposedException) { }
        _watcher.Dispose();
        _cancellation.Cancel();
        _events.Writer.TryComplete();
        _cancellation.Dispose();
    }

    private void Enqueue(string path)
    {
        if (Volatile.Read(ref _disposed) != 0)
        {
            return;
        }

        _events.Writer.TryWrite(path);
    }

    private async Task PumpAsync(CancellationToken cancellationToken)
    {
        try
        {
            while (await _events.Reader.WaitToReadAsync(cancellationToken).ConfigureAwait(false))
            {
                await Task.Delay(_debounceMilliseconds, cancellationToken).ConfigureAwait(false);
                var full = false;
                HashSet<string> paths = new(StringComparer.Ordinal);
                while (_events.Reader.TryRead(out string? path))
                {
                    if (path.Length == 0)
                    {
                        full = true;
                    }
                    else
                    {
                        paths.Add(path);
                    }
                }

                if (!full && paths.Count == 0)
                {
                    continue;
                }

                try
                {
                    _onChanged(full ? null : paths);
                }
                catch (Exception exception) when (exception is not OperationCanceledException)
                {
                    // A watcher callback failure leaves the previous index usable; the next search
                    // reconciles synchronously and reports any provider reason.
                }
            }
        }
        catch (OperationCanceledException) { }
        catch (ObjectDisposedException) { }
        catch (ChannelClosedException) { }
    }
}

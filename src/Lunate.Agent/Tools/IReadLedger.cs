namespace Lunate.Agent;

/// <summary>The per-harness record of text versions served to tools.</summary>
internal interface IReadLedger
{
    /// <summary>Records a successful read of the canonical path.</summary>
    void Record(string path, string text, string callId, string displayPath);

    /// <summary>Seeds a read from history when its original file version is no longer known.</summary>
    void Seed(string path, string callId, string displayPath);

    /// <summary>Returns an instructing refusal when the current file is not the live read version.</summary>
    string? Check(string path, string text, string displayPath);

    /// <summary>Invalidates a live read after a published file change.</summary>
    void Invalidate(string path);

    /// <summary>Refreshes the live version after an agent file mutation succeeds.</summary>
    void Refresh(string path, string text, string displayPath);

    /// <summary>
    /// Records the excerpt a stale refusal handed the model: the lines it was shown, of the file
    /// version it was shown from, so a retry over exactly them needs no read.
    /// </summary>
    void RecordExcerpt(string path, string text, int? start, int count);

    /// <summary>
    /// Whether a match is a retry over the excerpt last handed out for this path: the file is still
    /// the version the excerpt came from, and the matched lines lie inside the excerpt.
    /// </summary>
    bool IsExcerptRetry(string path, string text, int start, int count);

    /// <summary>Call ids of read results that should be replaced in the in-memory request history.</summary>
    IReadOnlyDictionary<string, string> StaleReadNotices { get; }
}

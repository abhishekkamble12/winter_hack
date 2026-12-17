import { useCallback, useEffect, useState } from 'react';
import { api, getApiBaseUrl } from './api/client';
import type { Board, ItemEdit, ParserKind, Stats } from './types/api';
import { BoardColumns } from './views/BoardColumns';
import { IngestBox } from './views/IngestBox';
import { ReviewList } from './views/ReviewList';
import { StatsStrip } from './views/StatsStrip';

const KEY_STORAGE = 'blanket_run_coordinator_key';

export function App() {
  const [coordinatorKey, setCoordinatorKey] = useState<string>(
    () => sessionStorage.getItem(KEY_STORAGE) ?? ''
  );
  const [board, setBoard] = useState<Board | null>(null);
  const [stats, setStats] = useState<Stats | null>(null);
  const [lastParser, setLastParser] = useState<ParserKind | null>(null);
  const [loading, setLoading] = useState<boolean>(false);
  const [busy, setBusy] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);

  const loadData = useCallback(async (key: string) => {
    if (!key.trim()) {
      setBoard(null);
      setStats(null);
      setError(null);
      return;
    }
    setLoading(true);
    setError(null);
    try {
      const [nextBoard, nextStats] = await Promise.all([
        api.getBoard(key),
        api.getStats(key),
      ]);
      setBoard(nextBoard);
      setStats(nextStats);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load dashboard');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadData(coordinatorKey);
  }, [coordinatorKey, loadData]);

  const handleKeyChange = (value: string) => {
    setCoordinatorKey(value);
    if (value) {
      sessionStorage.setItem(KEY_STORAGE, value);
    } else {
      sessionStorage.removeItem(KEY_STORAGE);
    }
  };

  const handleIngest = async (text: string) => {
    if (!coordinatorKey.trim()) return;
    setBusy(true);
    setError(null);
    try {
      const res = await api.ingest(coordinatorKey, text);
      setLastParser(res.parser);
      await loadData(coordinatorKey);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Ingest failed');
    } finally {
      setBusy(false);
    }
  };

  const handleEdit = async (itemId: string, patch: ItemEdit) => {
    if (!coordinatorKey.trim()) return;
    setBusy(true);
    setError(null);
    try {
      await api.editItem(coordinatorKey, itemId, patch);
      await loadData(coordinatorKey);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Edit failed');
    } finally {
      setBusy(false);
    }
  };

  const handleApprove = async (itemId: string) => {
    if (!coordinatorKey.trim()) return;
    setBusy(true);
    setError(null);
    try {
      await api.approveItem(coordinatorKey, itemId);
      await loadData(coordinatorKey);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Approve failed');
    } finally {
      setBusy(false);
    }
  };

  const handleReject = async (itemId: string) => {
    if (!coordinatorKey.trim()) return;
    setBusy(true);
    setError(null);
    try {
      await api.rejectItem(coordinatorKey, itemId);
      await loadData(coordinatorKey);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Reject failed');
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="app-shell">
      <header className="topbar">
        <div>
          <h1>Blanket Run</h1>
          <p className="subtitle">
            Winter shelter coordination · API: <code>{getApiBaseUrl()}</code>
          </p>
        </div>

        <div className="topbar-controls">
          <input
            type="password"
            className="key-input"
            placeholder="Enter X-Coordinator-Key"
            value={coordinatorKey}
            onChange={(e) => handleKeyChange(e.target.value)}
            aria-label="Coordinator Key"
          />
          <button
            type="button"
            className="btn btn-ghost"
            onClick={() => void loadData(coordinatorKey)}
            disabled={!coordinatorKey.trim() || loading}
          >
            Refresh
          </button>
        </div>
      </header>

      {!coordinatorKey.trim() && (
        <div className="empty-inline">
          Enter your <code>X-Coordinator-Key</code> above to load the live board.
        </div>
      )}

      {loading && (
        <div className="banner banner-loading" role="status">
          Loading board and nightly counters from coordinator API...
        </div>
      )}

      {error && (
        <div className="banner banner-error" role="alert">
          <div>
            <strong>API Error:</strong> {error}
          </div>
          <button
            type="button"
            className="btn btn-primary"
            onClick={() => void loadData(coordinatorKey)}
          >
            Retry
          </button>
        </div>
      )}

      {coordinatorKey.trim() && !loading && board && stats && (
        <main className="main-content">
          <StatsStrip stats={stats} />
          <div className="top-grid">
            <IngestBox onIngest={handleIngest} lastParser={lastParser} disabled={busy} />
            <ReviewList
              items={board.items.pending_review}
              onApprove={handleApprove}
              onReject={handleReject}
              onEdit={handleEdit}
            />
          </div>
          <BoardColumns board={board} />
        </main>
      )}
    </div>
  );
}

export default App;

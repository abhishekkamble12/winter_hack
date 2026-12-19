import { useCallback, useEffect, useState } from 'react';
import { api, getApiBaseUrl, type TaskAction } from './api/client';
import type { Board, ProposalEdit, ItemEdit, ParserKind, Stats, TaskBoardEntry } from './types/api';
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
  const [volunteer, setVolunteer] = useState('Asha');
  const [matchNote, setMatchNote] = useState('');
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

  const timed = !!board && !!(board.tasks.offered.length || board.tasks.claimed.length || board.tasks.picked_up.length);
  useEffect(() => {
    if (!timed || !coordinatorKey || busy || loading) return;
    let stopped = false;
    let timer: number;
    const refresh = async () => {
      try {
        const [next, totals] = await Promise.all([api.getBoard(coordinatorKey), api.getStats(coordinatorKey)]);
        if (!stopped) {
          setBoard(next);
          setStats(totals);
          setMatchNote('');
        }
      } catch {
        if (!stopped) setMatchNote('Waiting for the local server...');
      } finally {
        if (!stopped) timer = window.setTimeout(refresh, 1000);
      }
    };
    timer = window.setTimeout(refresh, 1000);
    return () => { stopped = true; window.clearTimeout(timer); };
  }, [timed, coordinatorKey, busy, loading]);

  const handleProposal = async (id: string, patch: ProposalEdit) => {
    setBusy(true);
    try {
      await api.editProposal(coordinatorKey, id, patch);
      await loadData(coordinatorKey);
      setMatchNote('Proposal updated.');
    } finally {
      setBusy(false);
    }
  };

  const handleKeyChange = (value: string) => {
    setCoordinatorKey(value);
    if (value) {
      sessionStorage.setItem(KEY_STORAGE, value);
    } else {
      sessionStorage.removeItem(KEY_STORAGE);
    }
  };

  const handleTask = async (task: TaskBoardEntry, action: TaskAction) => {
    setBusy(true);
    const notes = {
      dispatch: 'Dispatched. A volunteer can now claim this pickup.',
      cancel: task.status === 'proposed' ? 'Proposal cancelled.' : 'Cancelled. Reserved items are available again.',
      claim: `${volunteer} claimed this pickup.`,
      pickup: `${volunteer} confirmed pickup.`,
      delivery: `Delivery confirmed. ${task.qty} items delivered.`,
    };
    try {
      await api.task(coordinatorKey, task.taskId, action, volunteer);
      setMatchNote(notes[action]);
    } catch (err) {
      const message = err instanceof Error ? err.message : '';
      setMatchNote(message === 'already_taken' ? 'Already taken. The original volunteer keeps this task.'
        : 'Task update failed. Check the latest status and try again.');
    } finally {
      await loadData(coordinatorKey);
      setBusy(false);
    }
  };

  const handleMatch = async () => {
    setBusy(true);
    setMatchNote('');
    try {
      const result = await api.match(coordinatorKey);
      await loadData(coordinatorKey);
      setMatchNote(result.proposals.length ? `New proposals: ${result.proposals.length}` : 'No new matches available.');
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Matching failed');
    } finally {
      setBusy(false);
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
          <div className="task-toolbar">
            {import.meta.env.VITE_LOCAL_SIMULATION === '1' && (
              <label>Simulated volunteer
                <select value={volunteer} disabled={busy} onChange={e => setVolunteer(e.target.value)}>
                  {['Asha', 'Kabir', 'Meera', 'Ravi', 'Nisha', 'Dev', 'Isha', 'Aman', 'Sana'].map(name => <option key={name}>{name}</option>)}
                </select>
              </label>
            )}
            <span role="status">{matchNote}</span>
            <button className="btn btn-primary" onClick={handleMatch}
              disabled={busy || !(board.items.open.length || board.items.partially_assigned.length)}>Find matches</button>
          </div>
          <BoardColumns onEdit={handleProposal} board={board} busy={busy} volunteer={volunteer} onAction={handleTask} />
        </main>
      )}
    </div>
  );
}

export default App;

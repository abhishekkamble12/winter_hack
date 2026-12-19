import { useCallback, useEffect, useRef, useState } from 'react';
import { api, getApiBaseUrl, type TaskAction } from './api/client';
import type { Board, ProposalEdit, ItemEdit, ParserKind, Stats, TaskBoardEntry } from './types/api';
import { BoardColumns } from './views/BoardColumns';
import { IngestBox } from './views/IngestBox';
import { ReviewList } from './views/ReviewList';
import { StatsStrip } from './views/StatsStrip';

export function App() {
  const [coordinatorKey, setCoordinatorKey] = useState('');
  const session = useRef(0);
  const request = useRef(0);
  const writing = useRef(false);
  const [board, setBoard] = useState<Board | null>(null);
  const [stats, setStats] = useState<Stats | null>(null);
  const [volunteer, setVolunteer] = useState('Asha');
  const [matchNote, setMatchNote] = useState('');
  const [lastParser, setLastParser] = useState<ParserKind | null>(null);
  const [loading, setLoading] = useState<boolean>(false);
  const [busy, setBusy] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    // Remove keys saved by older versions, including on shared devices.
    try {
      sessionStorage.removeItem('blanket_run_coordinator_key');
    } catch {
      // Storage can be unavailable in private browsing.
    }
    return () => { session.current++; };
  }, []);

  const signOut = useCallback((expired = false) => {
    session.current++;
    request.current++;
    writing.current = false;
    setCoordinatorKey('');
    setBoard(null);
    setStats(null);
    setLastParser(null);
    setVolunteer('Asha');
    setMatchNote('');
    setLoading(false);
    setBusy(false);
    setError(expired ? 'Access denied. Enter a valid coordinator key.' : null);
  }, []);

  const denied = useCallback((err: unknown) => {
    const status = (err as {status?: number} | null)?.status;
    if (status !== 401 && status !== 403) return false;
    signOut(true);
    return true;
  }, [signOut]);

  const loadData = useCallback(async (key: string, background = false) => {
    if (!key) return;
    const current = session.current;
    const id = ++request.current;
    const active = () => session.current === current && request.current === id;
    if (!background) {
      setLoading(true);
      setError(null);
    }
    // Inspect both failures even if Promise.all has already rejected the first one.
    const checkAccess = (err: unknown): never => {
      if (current === session.current) denied(err);
      throw err;
    };
    try {
      const [nextBoard, nextStats] = await Promise.all([
        api.getBoard(key).catch(checkAccess),
        api.getStats(key).catch(checkAccess),
      ]);
      if (!active()) return;
      setBoard(nextBoard);
      setStats(nextStats);
      if (background) setMatchNote('');
    } catch {
      if (!active()) return;
      if (background) setMatchNote('Waiting for the server...');
      else setError('Failed to load the dashboard. Please retry.');
    } finally {
      if (active() && !background) setLoading(false);
    }
  }, [denied]);

  const timed = !!board && !!(board.tasks.offered.length || board.tasks.claimed.length || board.tasks.picked_up.length);
  useEffect(() => {
    if (!timed || !coordinatorKey || busy || loading) return;
    const current = session.current;
    let stopped = false;
    let timer: number;
    const refresh = async () => {
      if (stopped || current !== session.current || writing.current) return;
      await loadData(coordinatorKey, true);
      if (!stopped && current === session.current) timer = window.setTimeout(refresh, 1000);
    };
    timer = window.setTimeout(refresh, 1000);
    return () => { stopped = true; window.clearTimeout(timer); };
  }, [timed, coordinatorKey, busy, loading, loadData]);

  async function mutate<T>(
    action: () => Promise<T>,
    failure: string,
    success?: (result: T) => void,
    mode?: 'proposal' | 'task',
  ) {
    if (!coordinatorKey || writing.current || loading) {
      if (mode === 'proposal') throw new Error('conflict');
      return;
    }
    const current = session.current;
    request.current++;
    writing.current = true;
    setBusy(true);
    setError(null);
    setMatchNote('');
    try {
      const result = await action();
      if (session.current !== current) return;
      success?.(result);
      await loadData(coordinatorKey);
    } catch (err) {
      if (session.current !== current || denied(err)) return;
      if (mode === 'proposal') throw err;
      if (mode === 'task') {
        setMatchNote(err instanceof Error && err.message === 'already_taken'
          ? 'Already taken. The original volunteer keeps this task.' : failure);
        await loadData(coordinatorKey);
      } else setError(failure);
    } finally {
      if (session.current === current) {
        writing.current = false;
        setBusy(false);
      }
    }
  }

  const handleProposal = (id: string, patch: ProposalEdit) =>
    mutate(() => api.editProposal(coordinatorKey, id, patch), 'Proposal update failed.',
      () => setMatchNote('Proposal updated.'), 'proposal');

  const handleTask = (task: TaskBoardEntry, action: TaskAction) => {
    const notes = {
      dispatch: 'Dispatched. A volunteer can now claim this pickup.',
      cancel: task.status === 'proposed' ? 'Proposal cancelled.' : 'Cancelled. Reserved items are available again.',
      claim: `${volunteer} claimed this pickup.`,
      pickup: `${volunteer} confirmed pickup.`,
      delivery: `Delivery confirmed. ${task.qty} items delivered.`,
    };
    return mutate(() => api.task(coordinatorKey, task.taskId, action, volunteer),
      'Task update failed. Check the latest status and try again.',
      () => setMatchNote(notes[action]), 'task');
  };

  const handleMatch = () => mutate(() => api.match(coordinatorKey), 'Matching failed.',
    result => setMatchNote(result.proposals.length
      ? `New proposals: ${result.proposals.length}` : 'No new matches available.'));

  const handleIngest = (text: string) =>
    mutate(() => api.ingest(coordinatorKey, text), 'Ingest failed.', res => setLastParser(res.parser));

  const handleEdit = (itemId: string, patch: ItemEdit) =>
    mutate(() => api.editItem(coordinatorKey, itemId, patch), 'Edit failed.');

  const handleApprove = (itemId: string) =>
    mutate(() => api.approveItem(coordinatorKey, itemId), 'Approval failed.');

  const handleReject = (itemId: string) =>
    mutate(() => api.rejectItem(coordinatorKey, itemId), 'Rejection failed.');

  return (
    <div className="app-shell">
      <header className="topbar">
        <div>
          <h1>Blanket Run</h1>
          <p className="subtitle">
            Winter shelter coordination · API: <code>{getApiBaseUrl()}</code>
          </p>
        </div>

        {coordinatorKey ? (
          <div className="topbar-controls">
            <button className="btn btn-ghost" onClick={() => void loadData(coordinatorKey)}
              disabled={busy || loading}>Refresh</button>
            <button className="btn btn-ghost" onClick={() => signOut()}>Log out</button>
          </div>
        ) : (
          <form className="topbar-controls" autoComplete="off" onSubmit={event => {
            event.preventDefault();
            const input = event.currentTarget.querySelector('input')!;
            const key = input.value.trim();
            input.value = '';
            if (!key) return;
            session.current++;
            setCoordinatorKey(key);
            void loadData(key);
          }}>
            <input type="password" className="key-input" placeholder="Enter X-Coordinator-Key"
              autoComplete="off" required aria-label="Coordinator Key" />
            <button className="btn btn-primary" type="submit">Sign in</button>
          </form>
        )}
      </header>

      {!coordinatorKey && !error && (
        <div className="empty-inline">
          Sign in with your coordinator key to load the live board.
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
          {coordinatorKey && (
            <button type="button" className="btn btn-primary"
              onClick={() => void loadData(coordinatorKey)} disabled={busy || loading}>
              Refresh board
            </button>
          )}
        </div>
      )}

      {coordinatorKey.trim() && !loading && board && stats && (
        <main className="main-content" inert={busy}>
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

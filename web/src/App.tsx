import { useState } from 'react';
import { getApiBaseUrl } from './api/client';
import {
  MOCK_BOARD_EMPTY,
  MOCK_BOARD_POPULATED,
  MOCK_STATS_EMPTY,
  MOCK_STATS_POPULATED,
  mockIngestParse,
} from './mocks/data';
import type { Board, ItemEdit, ParserKind, Stats } from './types/api';
import { BoardColumns } from './views/BoardColumns';
import { IngestBox } from './views/IngestBox';
import { ReviewList } from './views/ReviewList';
import { StatsStrip } from './views/StatsStrip';

type ViewState = 'populated' | 'empty' | 'loading' | 'error';

export function App() {
  const [viewState, setViewState] = useState<ViewState>('populated');
  const [board, setBoard] = useState<Board>(MOCK_BOARD_POPULATED);
  const [stats, setStats] = useState<Stats>(MOCK_STATS_POPULATED);
  const [lastParser, setLastParser] = useState<ParserKind | null>('bedrock-strands');
  const [coordinatorKey, setCoordinatorKey] = useState<string>('');

  const switchState = (next: ViewState) => {
    setViewState(next);
    if (next === 'populated') {
      setBoard(MOCK_BOARD_POPULATED);
      setStats(MOCK_STATS_POPULATED);
    } else if (next === 'empty') {
      setBoard(MOCK_BOARD_EMPTY);
      setStats(MOCK_STATS_EMPTY);
    }
  };

  const handleIngest = (text: string) => {
    const result = mockIngestParse(text);
    setLastParser(result.parser);
    setBoard((prev) => ({
      ...prev,
      generatedAt: new Date().toISOString(),
      items: {
        ...prev.items,
        pending_review: [...result.items, ...prev.items.pending_review],
      },
    }));
    if (viewState === 'empty') {
      setViewState('populated');
    }
  };

  const handleEdit = (itemId: string, patch: ItemEdit) => {
    setBoard((prev) => ({
      ...prev,
      items: {
        ...prev.items,
        pending_review: prev.items.pending_review.map((it) =>
          it.itemId === itemId
            ? {
                ...it,
                ...patch,
                needsReview: !(patch.locationId ?? it.locationId),
                version: it.version + 1,
              }
            : it
        ),
      },
    }));
  };

  const handleApprove = (itemId: string) => {
    setBoard((prev) => {
      const target = prev.items.pending_review.find((it) => it.itemId === itemId);
      if (!target || !target.locationId) return prev;
      return {
        ...prev,
        items: {
          ...prev.items,
          pending_review: prev.items.pending_review.filter((it) => it.itemId !== itemId),
          open: [{ ...target, status: 'open', version: target.version + 1 }, ...prev.items.open],
        },
      };
    });
  };

  const handleReject = (itemId: string) => {
    setBoard((prev) => {
      const target = prev.items.pending_review.find((it) => it.itemId === itemId);
      if (!target) return prev;
      return {
        ...prev,
        items: {
          ...prev.items,
          pending_review: prev.items.pending_review.filter((it) => it.itemId !== itemId),
          rejected: [
            { ...target, status: 'rejected', version: target.version + 1 },
            ...prev.items.rejected,
          ],
        },
      };
    });
  };

  return (
    <div className="app-shell">
      <header className="topbar">
        <div>
          <h1>Blanket Run</h1>
          <p className="subtitle">
            Winter shelter coordination · API: <code>{getApiBaseUrl()}</code> (Mock mode)
          </p>
        </div>

        <div className="topbar-controls">
          <input
            type="password"
            className="key-input"
            placeholder="X-Coordinator-Key (runtime)"
            value={coordinatorKey}
            onChange={(e) => setCoordinatorKey(e.target.value)}
            aria-label="Coordinator Key"
          />
          <div className="state-switcher" role="group" aria-label="Dashboard state">
            {(['populated', 'empty', 'loading', 'error'] as ViewState[]).map((s) => (
              <button
                key={s}
                type="button"
                className={`btn btn-sm ${viewState === s ? 'btn-primary' : 'btn-ghost'}`}
                onClick={() => switchState(s)}
              >
                {s}
              </button>
            ))}
          </div>
        </div>
      </header>

      {viewState === 'loading' && (
        <div className="banner banner-loading" role="status">
          Loading board and nightly counters from coordinator API...
        </div>
      )}

      {viewState === 'error' && (
        <div className="banner banner-error" role="alert">
          <div>
            <strong>Failed to load board</strong> — API returned <code>503 Service Unavailable</code>{' '}
            (mock error state).
          </div>
          <button type="button" className="btn btn-primary" onClick={() => switchState('populated')}>
            Retry
          </button>
        </div>
      )}

      {viewState !== 'loading' && viewState !== 'error' && (
        <main className="main-content">
          <StatsStrip stats={stats} />
          <div className="top-grid">
            <IngestBox onIngest={handleIngest} lastParser={lastParser} />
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

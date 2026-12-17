import type { Board, Item, TaskBoardEntry } from '../types/api';

interface BoardColumnsProps {
  board: Board;
}

export function BoardColumns({ board }: BoardColumnsProps) {
  const incomingItems: Item[] = [
    ...board.items.open,
    ...board.items.partially_assigned,
  ];
  const proposedTasks: TaskBoardEntry[] = board.tasks.proposed;
  const approvedTasks: TaskBoardEntry[] = [
    ...board.tasks.offered,
    ...board.tasks.claimed,
  ];
  const inTransitTasks: TaskBoardEntry[] = [
    ...board.tasks.picked_up,
    ...board.tasks.reassigning,
    ...board.tasks.escalated,
  ];
  const deliveredTasks: TaskBoardEntry[] = board.tasks.delivered;

  const isBoardEmpty =
    incomingItems.length === 0 &&
    proposedTasks.length === 0 &&
    approvedTasks.length === 0 &&
    inTransitTasks.length === 0 &&
    deliveredTasks.length === 0;

  return (
    <section className="panel board-panel" aria-label="Live coordination board">
      <div className="panel-header">
        <h2>3. Live Board</h2>
        <span className="muted">Updated {new Date(board.generatedAt).toLocaleTimeString()}</span>
      </div>

      {isBoardEmpty ? (
        <div className="empty-inline">
          Board is empty. Paste messages above and approve items to start matching.
        </div>
      ) : (
        <div className="board-grid">
          <div className="board-col">
            <h3>
              Incoming <span className="count">{incomingItems.length + proposedTasks.length}</span>
            </h3>
            {incomingItems.map((it) => (
              <div key={it.itemId} className="card">
                <div className="card-top">
                  <span className={`badge ${it.type === 'offer' ? 'badge-offer' : 'badge-request'}`}>
                    {it.type}
                  </span>
                  <span className="badge badge-neutral">{it.status}</span>
                </div>
                <div className="card-title">
                  {it.qtyRemaining}/{it.qtyTotal} {it.itemKind}
                </div>
                <div className="card-sub">{it.rawLocation ?? it.locationId ?? '—'}</div>
              </div>
            ))}
            {proposedTasks.map((tk) => (
              <div key={tk.taskId} className="card card-task">
                <div className="card-top">
                  <span className="badge badge-neutral">proposal</span>
                  <span className="muted">v{tk.version}</span>
                </div>
                <div className="card-title">{tk.qty} blankets matched</div>
                <div className="card-sub">
                  {tk.offerId} → {tk.requestId}
                </div>
              </div>
            ))}
          </div>

          <div className="board-col">
            <h3>
              Approved <span className="count">{approvedTasks.length}</span>
            </h3>
            {approvedTasks.map((tk) => (
              <div key={tk.taskId} className="card">
                <div className="card-top">
                  <span className="badge badge-ok">{tk.status}</span>
                  <span className="muted">attempt {tk.attempt}</span>
                </div>
                <div className="card-title">{tk.qty} blankets</div>
                <div className="card-sub">
                  Volunteer: {tk.claimedBy ?? 'waiting claim'}
                </div>
              </div>
            ))}
          </div>

          <div className="board-col">
            <h3>
              In Transit <span className="count">{inTransitTasks.length}</span>
            </h3>
            {inTransitTasks.map((tk) => (
              <div key={tk.taskId} className="card">
                <div className="card-top">
                  <span
                    className={`badge ${
                      tk.status === 'escalated'
                        ? 'badge-danger'
                        : tk.status === 'reassigning'
                        ? 'badge-warn'
                        : 'badge-ok'
                    }`}
                  >
                    {tk.status}
                  </span>
                  <span className="muted">attempt {tk.attempt}</span>
                </div>
                <div className="card-title">{tk.qty} blankets</div>
                <div className="card-sub">
                  Volunteer: {tk.claimedBy ?? 'reassigning'}
                </div>
              </div>
            ))}
          </div>

          <div className="board-col">
            <h3>
              Delivered <span className="count">{deliveredTasks.length}</span>
            </h3>
            {deliveredTasks.map((tk) => (
              <div key={tk.taskId} className="card card-delivered">
                <div className="card-top">
                  <span className="badge badge-ok">delivered</span>
                  <span className="muted">v{tk.version}</span>
                </div>
                <div className="card-title">{tk.qty} blankets</div>
                <div className="card-sub">By {tk.claimedBy ?? 'volunteer'}</div>
              </div>
            ))}
          </div>
        </div>
      )}
    </section>
  );
}

import { useState } from 'react';
import { ProposalEditor } from './ProposalEditor';
import type { Board, ProposalEdit, TaskBoardEntry } from '../types/api';
import type { TaskAction } from '../api/client';

interface BoardColumnsProps {
  board: Board;
  volunteer: string;
  busy: boolean;
  onEdit: (id: string, patch: ProposalEdit) => Promise<void>;
  onAction: (task: TaskBoardEntry, action: TaskAction) => void;
}

const simulation = import.meta.env.VITE_LOCAL_SIMULATION === '1';

export function BoardColumns({ board, volunteer, busy, onAction, onEdit }: BoardColumnsProps) {
  const [editing, setEditing] = useState<string | null>(null);
  const incoming = [...board.items.open, ...board.items.partially_assigned];
  const items = new Map(Object.values(board.items).flat().map(item => [item.itemId, item]));
  const tasks = board.tasks;
  const columns: [string, TaskBoardEntry[]][] = [
    ['Incoming', tasks.proposed],
    ['Dispatched', [...tasks.offered, ...tasks.claimed]],
    ['In transit', [...tasks.picked_up, ...tasks.reassigning, ...tasks.escalated]],
    ['Delivered', tasks.delivered],
  ];

  function card(task: TaskBoardEntry) {
    const offer = items.get(task.offerId);
    const request = items.get(task.requestId);
    const owner = task.claimedBy === volunteer;
    const state = task.status;
    const eligible = !task.offeredTo?.length || task.offeredTo.includes(volunteer);
    const due = Date.parse(task.leaseExpiresAt || '');
    const seconds = Math.max(0, Math.ceil((due - Date.now()) / 1000));
    const phase = state === 'offered' ? 'Claim' : state === 'claimed' ? 'Pickup' : 'Delivery';
    const action = (name: TaskAction, label: string, danger = false) => (
      <button className={danger ? 'btn btn-ghost' : 'btn btn-primary'}
        disabled={busy} onClick={() => onAction(task, name)}>{label}</button>
    );
    return (
      <article key={task.taskId} className={`card ${state === 'delivered' ? 'card-delivered' : 'card-task'}`}>
        <div className="card-top">
          <span className={`badge ${state === 'delivered' ? 'badge-ok' : 'badge-neutral'}`}>
            {state.replace('_', ' ')}
          </span>
          <span className="muted">{task.taskId.slice(-6)}</span>
        </div>
        <div className="card-title">{task.qty} {offer?.itemKind ?? 'item'}{task.qty === 1 ? '' : 's'}</div>
        <div className="card-sub">
          {offer?.rawLocation || offer?.locationId || task.offerId} → {request?.rawLocation || request?.locationId || task.requestId}
        </div>
        {task.claimedBy && <div className="card-sub">Volunteer · {task.claimedBy}</div>}
        {state === 'escalated' && <div className="deadline expired">
          {task.timeoutReason === 'delivery' ? 'Delivery overdue. Check with the volunteer before taking further action.' : 'No pickup after three rounds. Coordinator review required.'}
        </div>}
        {simulation && ['offered','claimed','picked_up'].includes(state) && Number.isFinite(due) &&
          <div className="deadline">
            <strong>{phase} in {seconds}s · Round {task.attempt}/3</strong>
            {state === 'offered' && <div>{task.timeoutReason === 'pickup' ? 'Pickup missed. Reassigned to ' : 'Offered to '}{task.offeredTo?.join(', ')}</div>}
          </div>}
        {editing === task.taskId && state === 'proposed'
          ? <ProposalEditor task={task} items={incoming} save={onEdit} close={() => setEditing(null)}/>
          : <div className="task-actions">
          {state === 'proposed' && <button className="btn btn-ghost" disabled={busy} onClick={() => setEditing(task.taskId)}>Edit proposal</button>}
          {state === 'proposed' && action('dispatch', 'Dispatch')}
          {simulation && state === 'offered' && eligible && action('claim', 'Claim')}
          {simulation && state === 'claimed' && eligible && (owner
            ? action('pickup', 'Confirm pickup')
            : action('claim', 'Try claim'))}
          {simulation && state === 'picked_up' && (owner
            ? action('delivery', 'Confirm delivery')
            : <span className="muted">Switch to {task.claimedBy} to confirm delivery.</span>)}
          {['proposed', 'offered', 'escalated'].includes(state) && task.timeoutReason !== 'delivery' && action('cancel', 'Cancel', true)}
        </div>}
      </article>
    );
  }

  return (
    <section className="panel board-panel" aria-label="Live coordination board">
      <div className="panel-header">
        <h2>3. Live Board</h2>
        <span className="muted">Updated {new Date(board.generatedAt).toLocaleTimeString()}</span>
      </div>
      <div className="board-grid">
        {columns.map(([title, group], i) => (
          <div key={title} className="board-col">
            <h3>{title} <span className="count">{group.length + (i === 0 ? incoming.length : 0)}</span></h3>
            {group.map(card)}
            {i === 0 && incoming.map(item => (
              <div key={item.itemId} className="card">
                <div className="card-top">
                  <span className={`badge badge-${item.type}`}>{item.type}</span>
                  <span className="muted">{item.type === 'offer' ? 'available' : 'needed'}</span>
                </div>
                <div className="card-title">{item.qtyRemaining}/{item.qtyTotal} {item.itemKind}</div>
                <div className="card-sub">{item.rawLocation ?? item.locationId}</div>
              </div>
            ))}
            {!group.length && !(i === 0 && incoming.length) && <div className="muted">No tasks</div>}
          </div>
        ))}
      </div>
      {!!tasks.cancelled.length && <details className="cancelled-tasks">
        <summary>Cancelled tasks ({tasks.cancelled.length})</summary>
        <div className="board-grid">{tasks.cancelled.map(card)}</div>
      </details>}
    </section>
  );
}

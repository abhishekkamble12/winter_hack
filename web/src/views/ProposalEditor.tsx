import { useState } from 'react';
import type { Item, ProposalEdit, TaskBoardEntry } from '../types/api';

interface Props {
  task: TaskBoardEntry;
  items: Item[];
  save: (id: string, patch: ProposalEdit) => Promise<void>;
  close: () => void;
}

export function ProposalEditor({task, items, save, close}: Props) {
  const [draft, setDraft] = useState<ProposalEdit>({
    offerId: task.offerId, requestId: task.requestId, qty: task.qty, version: task.version,
  });
  const [error, setError] = useState('');
  const [saving, setSaving] = useState(false);
  const choices = (type: Item['type']) => items.filter(item => item.type === type).map(item =>
    <option key={item.itemId} value={item.itemId}>
      {item.rawLocation || item.locationId} · {item.qtyRemaining} {item.itemKind} · {item.itemId.slice(-4)}
    </option>
  );
  return (
    <form className="proposal-editor" onSubmit={async event => {
      event.preventDefault();
      setSaving(true);
      try {
        await save(task.taskId, draft);
        close();
      } catch (err) {
        const messages: Record<string,string> = {
          insufficient_quantity: 'Reduce the quantity. Other tasks may already use these items.',
          incompatible_items: 'Select the same item type and overlapping time windows.',
          conflict: 'This proposal changed. Refresh the board before editing again.',
        };
        setError(messages[err instanceof Error ? err.message : ''] || 'Check the selected items and quantity.');
        setSaving(false);
      }
    }}>
      <label>Offer<select value={draft.offerId} onChange={e => setDraft({...draft, offerId:e.target.value})}>{choices('offer')}</select></label>
      <label>Request<select value={draft.requestId} onChange={e => setDraft({...draft, requestId:e.target.value})}>{choices('request')}</select></label>
      <label>Quantity<input type="number" min="1" required value={draft.qty || ''} onChange={e => setDraft({...draft, qty:Number(e.target.value)})}/></label>
      {error && <small role="alert">{error}</small>}
      <div className="task-actions">
        <button disabled={saving} className="btn btn-primary">Save changes</button>
        <button type="button" disabled={saving} className="btn btn-ghost" onClick={close}>Discard</button>
      </div>
    </form>
  );
}

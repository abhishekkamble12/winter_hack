import { useState } from 'react';
import type { Item, ItemEdit } from '../types/api';

interface ReviewListProps {
  items: Item[];
  onApprove: (itemId: string) => void;
  onReject: (itemId: string) => void;
  onEdit: (itemId: string, patch: ItemEdit) => void;
}

export function ReviewList({ items, onApprove, onReject, onEdit }: ReviewListProps) {
  const [editingId, setEditingId] = useState<string | null>(null);
  const [draftQty, setDraftQty] = useState<number>(1);
  const [draftLocationId, setDraftLocationId] = useState<string>('');

  const startEdit = (item: Item) => {
    setEditingId(item.itemId);
    setDraftQty(item.qtyTotal);
    setDraftLocationId(item.locationId ?? '');
  };

  const saveEdit = (itemId: string) => {
    onEdit(itemId, {
      qtyTotal: draftQty,
      qtyRemaining: draftQty,
      locationId: draftLocationId.trim() || null,
    });
    setEditingId(null);
  };

  return (
    <section className="panel review-panel" aria-label="Pending review">
      <div className="panel-header">
        <h2>2. Review Queue ({items.length})</h2>
        <span className="muted">Parser suggests · Coordinator approves</span>
      </div>

      {items.length === 0 ? (
        <div className="empty-inline">No items waiting for review.</div>
      ) : (
        <ul className="review-list">
          {items.map((item) => {
            const isEditing = editingId === item.itemId;
            const canApprove = Boolean(item.locationId);

            return (
              <li
                key={item.itemId}
                className={`review-row ${item.needsReview ? 'review-pinned' : ''}`}
              >
                <div className="review-meta">
                  <span className={`badge ${item.type === 'offer' ? 'badge-offer' : 'badge-request'}`}>
                    {item.type}
                  </span>
                  <span className="badge badge-neutral">
                    {item.qtyTotal} {item.itemKind}
                  </span>
                  <span className="badge badge-neutral">lang: {item.language}</span>
                  <span
                    className={`badge ${item.confidence >= 0.75 ? 'badge-ok' : 'badge-warn'}`}
                  >
                    conf {Math.round(item.confidence * 100)}%
                  </span>
                  {item.needsReview && <span className="badge badge-pin">needsReview</span>}
                </div>

                <p className="raw-text">"{item.rawText}"</p>

                <div className="location-line">
                  <span>
                    Raw location: <strong>{item.rawLocation ?? '—'}</strong>
                  </span>
                  <span>
                    Resolved ID:{' '}
                    {item.locationId ? (
                      <code>{item.locationId}</code>
                    ) : (
                      <span className="text-warn">unresolved (edit to approve)</span>
                    )}
                  </span>
                </div>

                {isEditing ? (
                  <div className="edit-inline">
                    <label>
                      Qty
                      <input
                        type="number"
                        min={1}
                        value={draftQty}
                        onChange={(e) => setDraftQty(Math.max(1, Number(e.target.value)))}
                      />
                    </label>
                    <label>
                      Location ID
                      <input
                        type="text"
                        value={draftLocationId}
                        placeholder="e.g. loc_flyover_north"
                        onChange={(e) => setDraftLocationId(e.target.value)}
                      />
                    </label>
                    <button
                      type="button"
                      className="btn btn-primary"
                      onClick={() => saveEdit(item.itemId)}
                    >
                      Save
                    </button>
                    <button
                      type="button"
                      className="btn btn-ghost"
                      onClick={() => setEditingId(null)}
                    >
                      Cancel
                    </button>
                  </div>
                ) : (
                  <div className="review-actions">
                    <button
                      type="button"
                      className="btn btn-primary"
                      disabled={!canApprove}
                      title={!canApprove ? 'Resolve locationId before approving' : 'Approve item'}
                      onClick={() => onApprove(item.itemId)}
                    >
                      Approve
                    </button>
                    <button
                      type="button"
                      className="btn btn-ghost"
                      onClick={() => startEdit(item)}
                    >
                      Edit
                    </button>
                    <button
                      type="button"
                      className="btn btn-danger"
                      onClick={() => onReject(item.itemId)}
                    >
                      Reject
                    </button>
                  </div>
                )}
              </li>
            );
          })}
        </ul>
      )}
    </section>
  );
}

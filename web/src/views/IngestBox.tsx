import { useState } from 'react';
import type { ParserKind } from '../types/api';

interface IngestBoxProps {
  onIngest: (text: string) => void;
  lastParser: ParserKind | null;
  disabled?: boolean;
}

const SAMPLE_TEXT =
  '30 kambal ready hai Station gate 2 ke paas, 11:30pm tak pick kar lo\nShelter needs 15 blankets at Bus Depot Shelter tonight';

export function IngestBox({ onIngest, lastParser, disabled }: IngestBoxProps) {
  const [text, setText] = useState('');

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    const trimmed = text.trim();
    if (!trimmed) return;
    onIngest(trimmed);
    setText('');
  };

  return (
    <section className="panel ingest-panel" aria-label="Paste messages">
      <div className="panel-header">
        <h2>1. Paste Messages</h2>
        {lastParser && (
          <span className={`badge ${lastParser === 'rule-based-fallback' ? 'badge-warn' : 'badge-neutral'}`}>
            parser: {lastParser}
          </span>
        )}
      </div>
      <form onSubmit={handleSubmit} className="ingest-form">
        <textarea
          rows={3}
          value={text}
          onChange={(e) => setText(e.target.value)}
          placeholder="Paste messy English, Hindi, or Hinglish messages (one per line)..."
          disabled={disabled}
        />
        <div className="ingest-actions">
          <button
            type="button"
            className="btn btn-ghost"
            onClick={() => setText(SAMPLE_TEXT)}
            disabled={disabled}
          >
            Load sample
          </button>
          <button type="submit" className="btn btn-primary" disabled={disabled || !text.trim()}>
            Parse to Review
          </button>
        </div>
      </form>
    </section>
  );
}

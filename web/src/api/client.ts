import type { Board, IngestResult, Item, ItemEdit, Stats } from '../types/api';

const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL as string | undefined) || 'http://localhost:3000';

export function getApiBaseUrl(): string {
  return API_BASE_URL;
}

export async function apiFetch<T>(
  path: string,
  coordinatorKey: string,
  options: RequestInit = {}
): Promise<T> {
  const res = await fetch(`${API_BASE_URL}${path}`, {
    ...options,
    headers: {
      'Content-Type': 'application/json',
      'X-Coordinator-Key': coordinatorKey,
      ...(options.headers || {}),
    },
  });

  if (!res.ok) {
    let message = `HTTP ${res.status}`;
    try {
      const errBody = (await res.json()) as { error?: string };
      if (errBody.error) message = errBody.error;
    } catch {
      // ignore non-JSON error body
    }
    throw new Error(message);
  }

  return (await res.json()) as T;
}

export const api = {
  getBoard: (key: string) => apiFetch<Board>('/board', key),
  getStats: (key: string) => apiFetch<Stats>('/stats', key),
  ingest: (key: string, text: string) =>
    apiFetch<IngestResult>('/ingest', key, {
      method: 'POST',
      body: JSON.stringify({ text }),
    }),
  editItem: (key: string, itemId: string, patch: ItemEdit) =>
    apiFetch<Item>(`/items/${encodeURIComponent(itemId)}`, key, {
      method: 'PATCH',
      body: JSON.stringify(patch),
    }),
  approveItem: (key: string, itemId: string) =>
    apiFetch<Record<string, unknown>>(`/items/${encodeURIComponent(itemId)}/approve`, key, {
      method: 'POST',
    }),
  rejectItem: (key: string, itemId: string) =>
    apiFetch<Record<string, unknown>>(`/items/${encodeURIComponent(itemId)}/reject`, key, {
      method: 'POST',
    }),
};

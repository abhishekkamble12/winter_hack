import type { Board, ProposalEdit, IngestResult, Item, ItemEdit, Stats } from '../types/api';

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
    redirect: 'error',
    cache: 'no-store',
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
    throw Object.assign(new Error(message), { status: res.status });
  }

  return (await res.json()) as T;
}

export type TaskAction = 'dispatch' | 'cancel' | 'claim' | 'pickup' | 'delivery';

export const api = {
  editProposal: (key: string, id: string, patch: ProposalEdit) =>
    apiFetch(`/tasks/${encodeURIComponent(id)}`, key, {method: 'PATCH', body: JSON.stringify(patch)}),
  task: (key: string, taskId: string, action: TaskAction, volunteerId: string) => {
    const coordinator = action === 'dispatch' || action === 'cancel';
    const path = coordinator ? `/tasks/${encodeURIComponent(taskId)}/${action}` : '/telegram/webhook';
    return apiFetch<{ status: string }>(path, key, {
      method: 'POST',
      body: JSON.stringify(coordinator ? {} : { taskId, action, volunteerId }),
    });
  },
  match: (key: string) =>
    apiFetch<{ proposals: unknown[] }>('/match/run', key, { method: 'POST' }),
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

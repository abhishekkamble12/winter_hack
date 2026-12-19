// Types matching docs/openapi.yaml (v0.1.0)

export type ItemType = 'offer' | 'request';
export type ItemKind = 'blanket' | 'jacket' | 'other';
export type ItemStatus =
  | 'pending_review'
  | 'open'
  | 'partially_assigned'
  | 'fulfilled'
  | 'expired'
  | 'rejected';
export type ItemLanguage = 'en' | 'hi' | 'mr' | 'hinglish';

export interface Item {
  itemId: string;
  type: ItemType;
  itemKind: ItemKind;
  qtyTotal: number;
  qtyRemaining: number;
  rawLocation: string | null;
  locationId: string | null;
  windowStart: string | null;
  windowEnd: string | null;
  status: ItemStatus;
  confidence: number;
  language: ItemLanguage;
  rawText: string;
  needsReview: boolean;
  version: number;
}

export interface ItemEdit {
  type?: ItemType;
  itemKind?: ItemKind;
  qtyTotal?: number;
  qtyRemaining?: number;
  locationId?: string | null;
  windowStart?: string | null;
  windowEnd?: string | null;
}

export type ParserKind = 'bedrock-strands' | 'rule-based-fallback';

export interface IngestResult {
  parser: ParserKind;
  items: Item[];
}

export type TaskStatus =
  | 'proposed'
  | 'offered'
  | 'claimed'
  | 'picked_up'
  | 'delivered'
  | 'reassigning'
  | 'escalated'
  | 'cancelled';

export interface TaskBoardEntry {
  taskId: string;
  offerId: string;
  requestId: string;
  qty: number;
  claimedBy: string | null;
  attempt: number;
  leaseExpiresAt?: string | null;
  offeredTo?: string[];
  timeoutReason?: string | null;
  status: TaskStatus;
  version: number;
}

export type ProposalEdit = Pick<TaskBoardEntry, 'offerId' | 'requestId' | 'qty' | 'version'>;

export interface Board {
  generatedAt: string;
  items: Record<ItemStatus, Item[]>;
  tasks: Record<TaskStatus, TaskBoardEntry[]>;
}

export interface Stats {
  peopleCovered: number;
  doubleClaimsPrevented: number;
  autoReassigned: number;
  deliveries: number;
  assumptions: {
    peopleCovered: string;
    [key: string]: string;
  };
}

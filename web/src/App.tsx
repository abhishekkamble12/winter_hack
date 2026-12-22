import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  AlertTriangle,
  ArrowRight,
  BadgeCheck,
  Check,
  Clock,
  Hand,
  Heart,
  KeyRound,
  Loader2,
  Lock,
  LogOut,
  MapPin,
  Package,
  PartyPopper,
  PhoneOff,
  Play,
  RotateCcw,
  Search,
  Send,
  ShieldCheck,
  Snowflake,
  Sparkles,
  Timer,
  Truck,
  UserCheck,
  Users,
} from 'lucide-react';
import { api, getApiBaseUrl, type TaskAction } from './api/client';
import type { Board, Item, ItemKind, ParserKind, Stats, TaskBoardEntry } from './types/api';

const OFFER_SAMPLE =
  '30 kambal ready hai Station gate 2 ke paas, 11:30pm tak pick kar lo';
const REQUEST_SAMPLE =
  'Shelter needs 15 blankets at Bus Depot Shelter tonight';

const STEPS = ['Intake', 'Review', 'Match', 'Dispatch', 'Deliver'] as const;
const VOLUNTEERS = [
  { name: 'Asha', color: '#fb7c3c' },
  { name: 'Kabir', color: '#2dd4bf' },
  { name: 'Ravi', color: '#f5c04e' },
] as const;
type Volunteer = (typeof VOLUNTEERS)[number]['name'];
type Phase = 'intake' | 'review' | 'match' | 'dispatch' | 'deliver' | 'done';
type Toast = { id: number; kind: 'success' | 'blocked' | 'info'; text: string };

const PHASE_INDEX: Record<Phase, number> = {
  intake: 0,
  review: 1,
  match: 2,
  dispatch: 3,
  deliver: 4,
  done: 5,
};

const SNOW = Array.from({ length: 42 }, (_, i) => ({
  left: (i * 37.7 + 3) % 100,
  size: 2 + ((i * 7) % 4),
  duration: 9 + ((i * 13) % 9),
  delay: -((i * 2.3) % 14),
  opacity: 0.25 + ((i * 11) % 55) / 100,
}));

const CONFETTI_COLORS = ['#ffb347', '#fb7c3c', '#ffe9c4', '#2dd4bf', '#f5c04e', '#fff7e8'];
const CONFETTI = Array.from({ length: 44 }, (_, i) => ({
  left: (i * 23.9 + 2) % 98,
  delay: (i % 12) * 0.09,
  color: CONFETTI_COLORS[i % CONFETTI_COLORS.length],
  round: i % 4 === 0,
}));

function Chip({
  children,
  tone = 'muted',
}: {
  children: React.ReactNode;
  tone?: 'muted' | 'amber' | 'teal' | 'red';
}) {
  const styles = {
    muted: 'bg-[var(--surface-3)] text-[var(--muted)]',
    amber: 'bg-[rgba(255,179,71,0.16)] text-[var(--amber)]',
    teal: 'bg-[rgba(45,212,191,0.14)] text-[var(--teal)]',
    red: 'bg-[rgba(251,113,133,0.15)] text-[var(--red)]',
  }[tone];
  return (
    <span className={`inline-flex items-center gap-1 rounded-full px-2.5 py-1 text-xs font-bold ${styles}`}>
      {children}
    </span>
  );
}

function ConfidenceBadge({ confidence }: { confidence: number }) {
  const pct = Math.round(confidence * 100);
  const tone = confidence >= 0.8 ? 'teal' : 'amber';
  return <Chip tone={tone}>{pct}% conf.</Chip>;
}

function SectionShell({
  step,
  title,
  children,
  sectionRef,
}: {
  step: number;
  title: string;
  children: React.ReactNode;
  sectionRef?: React.RefObject<HTMLElement | null>;
}) {
  return (
    <section
      ref={sectionRef}
      aria-label={title}
      className="rise-in rounded-[1.75rem] border border-[var(--line)] bg-[var(--surface)] p-5 shadow-[0_18px_50px_rgba(0,0,0,0.35)] sm:p-7"
    >
      <div className="mb-5 flex items-center gap-3">
        <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-[var(--amber)] font-display text-base font-black text-[#231303]">
          {step}
        </span>
        <h2 className="font-display text-2xl font-black text-[var(--ink)]">{title}</h2>
      </div>
      {children}
    </section>
  );
}

const inputCls =
  'w-full min-h-[44px] rounded-xl border border-[var(--line-soft)] bg-[var(--bg)] px-3 py-2 text-base font-semibold text-[var(--ink)] placeholder:font-medium placeholder:text-[var(--faint)] disabled:opacity-60';
const labelCls = 'mb-1.5 block text-sm font-bold text-[var(--muted)]';

function PrimaryButton({
  children,
  onClick,
  disabled,
  type = 'button',
}: {
  children: React.ReactNode;
  onClick?: () => void;
  disabled?: boolean;
  type?: 'button' | 'submit';
}) {
  return (
    <button
      type={type}
      onClick={onClick}
      disabled={disabled}
      className="inline-flex min-h-[48px] items-center justify-center gap-2 rounded-full bg-[var(--amber)] px-6 py-3 font-display text-base font-black text-[#231303] shadow-[0_8px_24px_rgba(245,158,11,0.35)] transition hover:bg-[var(--cream)] active:scale-[0.98] disabled:cursor-not-allowed disabled:bg-[var(--surface-3)] disabled:text-[var(--faint)] disabled:shadow-none"
    >
      {children}
    </button>
  );
}

function GhostButton({
  children,
  onClick,
  disabled,
}: {
  children: React.ReactNode;
  onClick: () => void;
  disabled?: boolean;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      disabled={disabled}
      className="inline-flex min-h-[48px] items-center justify-center gap-2 rounded-full border border-[var(--line)] bg-[var(--surface-2)] px-5 py-3 font-display text-base font-black text-[var(--ink)] transition hover:border-[var(--amber)] active:scale-[0.98] disabled:cursor-not-allowed disabled:opacity-45"
    >
      {children}
    </button>
  );
}

function formatWindow(start: string | null, end: string | null): string {
  if (!start && !end) return '';
  const fmt = (iso: string) => {
    const d = new Date(iso);
    if (Number.isNaN(d.getTime())) return iso;
    return d.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
  };
  if (start && end) return `${fmt(start)} – ${fmt(end)}`;
  if (end) return `Until ${fmt(end)}`;
  return `From ${fmt(start!)}`;
}

function findTaskById(board: Board | null, taskId: string | null): TaskBoardEntry | null {
  if (!board || !taskId) return null;
  const all = [
    ...board.tasks.proposed,
    ...board.tasks.offered,
    ...board.tasks.claimed,
    ...board.tasks.picked_up,
    ...board.tasks.delivered,
    ...board.tasks.reassigning,
    ...board.tasks.escalated,
    ...board.tasks.cancelled,
  ];
  return all.find((t) => t.taskId === taskId) ?? null;
}

export function App() {
  const localSim = import.meta.env.VITE_LOCAL_SIMULATION === '1';

  // Auth & backend state
  const [coordinatorKey, setCoordinatorKey] = useState('');
  const [keyInput, setKeyInput] = useState('');
  const session = useRef(0);
  const request = useRef(0);
  const writing = useRef(false);
  const [board, setBoard] = useState<Board | null>(null);
  const [stats, setStats] = useState<Stats | null>(null);
  const [loading, setLoading] = useState(false);
  const [busy, setBusy] = useState(false);
  const [authError, setAuthError] = useState<string | null>(null);

  // Stepper / workflow state
  const [phase, setPhase] = useState<Phase>('intake');
  const [offerText, setOfferText] = useState('');
  const [requestText, setRequestText] = useState('');
  const [typing, setTyping] = useState(false);
  const [sampleLoaded, setSampleLoaded] = useState(false);
  const [lastParser, setLastParser] = useState<ParserKind | null>(null);

  // Review items backed by POST /ingest
  const [offerItem, setOfferItem] = useState<Item | null>(null);
  const [requestItem, setRequestItem] = useState<Item | null>(null);
  const [offerKind, setOfferKind] = useState<ItemKind>('blanket');
  const [offerQty, setOfferQty] = useState(0);
  const [offerLoc, setOfferLoc] = useState('');
  const [requestKind, setRequestKind] = useState<ItemKind>('blanket');
  const [requestQty, setRequestQty] = useState(0);
  const [requestLoc, setRequestLoc] = useState('');
  const [approvedOffer, setApprovedOffer] = useState(false);
  const [approvedRequest, setApprovedRequest] = useState(false);

  // Match & task state backed by /match/run + /tasks/* + /telegram/webhook
  const [matchState, setMatchState] = useState<'idle' | 'searching' | 'matched'>('idle');
  const [activeTaskId, setActiveTaskId] = useState<string | null>(null);
  const [volunteer, setVolunteer] = useState<Volunteer>('Asha');
  const [blockedMsg, setBlockedMsg] = useState<string | null>(null);
  const [secondsLeft, setSecondsLeft] = useState(8);
  const [expiryCount, setExpiryCount] = useState(0);
  const prevAttemptRef = useRef<number | null>(null);
  const prevClaimedRef = useRef<string | null>(null);

  const [toasts, setToasts] = useState<Toast[]>([]);
  const toastId = useRef(0);
  const typingTimer = useRef<ReturnType<typeof setInterval> | null>(null);
  const reviewRef = useRef<HTMLElement | null>(null);
  const matchRef = useRef<HTMLElement | null>(null);
  const dispatchRef = useRef<HTMLElement | null>(null);
  const doneRef = useRef<HTMLDivElement | null>(null);
  const firstPhase = useRef(true);

  const pushToast = useCallback((kind: Toast['kind'], text: string) => {
    const id = ++toastId.current;
    setToasts((t) => [...t.slice(-2), { id, kind, text }]);
    window.setTimeout(() => setToasts((t) => t.filter((x) => x.id !== id)), 4500);
  }, []);

  useEffect(() => {
    try {
      sessionStorage.removeItem('blanket_run_coordinator_key');
    } catch {
      // Storage can be unavailable in private browsing.
    }
    return () => {
      session.current++;
      if (typingTimer.current) clearInterval(typingTimer.current);
    };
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
    setLoading(false);
    setBusy(false);
    setAuthError(expired ? 'Access denied. Enter a valid coordinator key.' : null);
  }, []);

  const denied = useCallback(
    (err: unknown) => {
      const status = (err as { status?: number } | null)?.status;
      if (status !== 401 && status !== 403) return false;
      signOut(true);
      return true;
    },
    [signOut],
  );

  const loadData = useCallback(
    async (key: string, background = false) => {
      if (!key) return;
      const current = session.current;
      const id = ++request.current;
      const active = () => session.current === current && request.current === id;
      if (!background) {
        setLoading(true);
        setAuthError(null);
      }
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
      } catch {
        if (!active()) return;
        if (!background) setAuthError('Failed to connect to the API. Please check the server and retry.');
      } finally {
        if (active() && !background) setLoading(false);
      }
    },
    [denied],
  );

  const activeTask = useMemo(() => findTaskById(board, activeTaskId), [board, activeTaskId]);

  const timed =
    !!board &&
    !!(board.tasks.offered.length || board.tasks.claimed.length || board.tasks.picked_up.length);

  // Poll board & stats every 1s while a timed task is active.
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
    return () => {
      stopped = true;
      window.clearTimeout(timer);
    };
  }, [timed, coordinatorKey, busy, loading, loadData]);

  // Track real lease expiry & phase transitions from polled Board state.
  useEffect(() => {
    if (!activeTask) return;
    if (
      prevAttemptRef.current !== null &&
      activeTask.attempt > prevAttemptRef.current &&
      activeTask.status === 'offered'
    ) {
      const prevClaimer = prevClaimedRef.current;
      setExpiryCount((c) => c + 1);
      setBlockedMsg(null);
      pushToast(
        'info',
        prevClaimer
          ? `Time's up — ${prevClaimer}'s claim expired. Task re-offered (round ${activeTask.attempt}).`
          : `Nobody claimed in time — task expired and was re-offered (round ${activeTask.attempt}).`,
      );
    }
    prevAttemptRef.current = activeTask.attempt;
    prevClaimedRef.current = activeTask.claimedBy;

    if (activeTask.status === 'picked_up' && phase === 'dispatch') {
      setPhase('deliver');
    } else if (activeTask.status === 'delivered' && phase !== 'done') {
      setPhase('done');
    }
  }, [activeTask, phase, pushToast]);

  // Smooth countdown ring driven by activeTask.leaseExpiresAt.
  const timerActive =
    !!activeTask && (activeTask.status === 'offered' || activeTask.status === 'claimed');

  useEffect(() => {
    if (!timerActive || !activeTask) return;
    const updateClock = () => {
      if (activeTask.leaseExpiresAt) {
        const ms = new Date(activeTask.leaseExpiresAt).getTime() - Date.now();
        setSecondsLeft(Math.max(0, Math.min(8, +(ms / 1000).toFixed(1))));
      }
    };
    updateClock();
    const id = window.setInterval(updateClock, 100);
    return () => window.clearInterval(id);
  }, [timerActive, activeTask]);

  // Scroll newly unlocked section into view.
  useEffect(() => {
    if (firstPhase.current) {
      firstPhase.current = false;
      return;
    }
    const target =
      phase === 'review'
        ? reviewRef.current
        : phase === 'match'
          ? matchRef.current
          : phase === 'dispatch' || phase === 'deliver'
            ? dispatchRef.current
            : phase === 'done'
              ? doneRef.current
              : null;
    target?.scrollIntoView({ behavior: 'smooth', block: 'start' });
  }, [phase]);

  function resetWizard(announce = true) {
    if (typingTimer.current) clearInterval(typingTimer.current);
    setPhase('intake');
    setOfferText('');
    setRequestText('');
    setTyping(false);
    setSampleLoaded(false);
    setOfferItem(null);
    setRequestItem(null);
    setApprovedOffer(false);
    setApprovedRequest(false);
    setMatchState('idle');
    setActiveTaskId(null);
    setVolunteer('Asha');
    setBlockedMsg(null);
    setSecondsLeft(8);
    setExpiryCount(0);
    prevAttemptRef.current = null;
    prevClaimedRef.current = null;
    if (announce) pushToast('info', 'Ready for a new run.');
    window.scrollTo({ top: 0, behavior: 'smooth' });
  }

  function loadSample() {
    resetWizard(false);
    setTyping(true);
    let i = 0;
    const total = Math.max(OFFER_SAMPLE.length, REQUEST_SAMPLE.length);
    typingTimer.current = setInterval(() => {
      i += 3;
      setOfferText(OFFER_SAMPLE.slice(0, i));
      setRequestText(REQUEST_SAMPLE.slice(0, i));
      if (i >= total) {
        if (typingTimer.current) clearInterval(typingTimer.current);
        setTyping(false);
        setSampleLoaded(true);
      }
    }, 22);
  }

  async function handleSignIn(e: React.FormEvent) {
    e.preventDefault();
    const trimmed = keyInput.trim();
    if (!trimmed) return;
    setCoordinatorKey(trimmed);
    setKeyInput('');
    await loadData(trimmed);
  }

  async function parse() {
    if (!coordinatorKey || writing.current) return;
    writing.current = true;
    setBusy(true);
    try {
      const combined = `${offerText.trim()}\n${requestText.trim()}`;
      const res = await api.ingest(coordinatorKey, combined);
      setLastParser(res.parser);
      const nextOffer = res.items.find((it) => it.type === 'offer') ?? res.items[0] ?? null;
      const nextReq =
        res.items.find((it) => it.type === 'request' && it.itemId !== nextOffer?.itemId) ??
        res.items[1] ??
        null;
      setOfferItem(nextOffer);
      setRequestItem(nextReq);
      if (nextOffer) {
        setOfferKind(nextOffer.itemKind);
        setOfferQty(nextOffer.qtyTotal);
        setOfferLoc(nextOffer.locationId ?? nextOffer.rawLocation ?? '');
      }
      if (nextReq) {
        setRequestKind(nextReq.itemKind);
        setRequestQty(nextReq.qtyTotal);
        setRequestLoc(nextReq.locationId ?? nextReq.rawLocation ?? '');
      }
      setApprovedOffer(false);
      setApprovedRequest(false);
      setPhase('review');
      await loadData(coordinatorKey, true);
      pushToast('success', `Parsed with ${res.parser}. Check fields before approving.`);
    } catch (err) {
      if (!denied(err)) pushToast('blocked', 'Could not parse messages. Please retry.');
    } finally {
      writing.current = false;
      setBusy(false);
    }
  }

  async function approveSide(side: 'offer' | 'request') {
    if (!coordinatorKey || writing.current) return;
    const item = side === 'offer' ? offerItem : requestItem;
    if (!item) return;
    if (side === 'offer' && approvedOffer) return;
    if (side === 'request' && approvedRequest) return;

    writing.current = true;
    setBusy(true);
    try {
      const kind = side === 'offer' ? offerKind : requestKind;
      const qty = side === 'offer' ? offerQty : requestQty;
      const loc = side === 'offer' ? offerLoc : requestLoc;
      const patch: Record<string, unknown> = {};
      if (kind !== item.itemKind) patch.itemKind = kind;
      if (qty !== item.qtyTotal) patch.qtyTotal = qty;
      if (loc && loc !== (item.locationId ?? item.rawLocation ?? '')) patch.locationId = loc;

      if (Object.keys(patch).length > 0) {
        await api.editItem(coordinatorKey, item.itemId, patch);
      }
      await api.approveItem(coordinatorKey, item.itemId);
      if (side === 'offer') setApprovedOffer(true);
      else setApprovedRequest(true);
      await loadData(coordinatorKey, true);
      pushToast('success', `${side === 'offer' ? 'Offer' : 'Request'} approved.`);
    } catch (err) {
      if (!denied(err)) pushToast('blocked', `Failed to approve ${side}. Check location/quantity.`);
    } finally {
      writing.current = false;
      setBusy(false);
    }
  }

  async function findMatches() {
    if (!coordinatorKey || writing.current) return;
    writing.current = true;
    setBusy(true);
    setMatchState('searching');
    try {
      await api.match(coordinatorKey);
      const nextBoard = await api.getBoard(coordinatorKey);
      const nextStats = await api.getStats(coordinatorKey);
      setBoard(nextBoard);
      setStats(nextStats);
      const proposed =
        nextBoard.tasks.proposed.find(
          (t) =>
            (offerItem && t.offerId === offerItem.itemId) ||
            (requestItem && t.requestId === requestItem.itemId),
        ) ?? nextBoard.tasks.proposed[0];

      if (!proposed) {
        setMatchState('idle');
        pushToast('blocked', 'No match proposal created. Ensure one open offer and request exist.');
        return;
      }
      setActiveTaskId(proposed.taskId);
      setMatchState('matched');
      pushToast('success', `Match found: ${proposed.qty} blankets proposed.`);
    } catch (err) {
      setMatchState('idle');
      if (!denied(err)) pushToast('blocked', 'Matching failed. Please retry.');
    } finally {
      writing.current = false;
      setBusy(false);
    }
  }

  async function dispatchTask() {
    if (!coordinatorKey || !activeTaskId || writing.current) return;
    writing.current = true;
    setBusy(true);
    try {
      await api.task(coordinatorKey, activeTaskId, 'dispatch', volunteer);
      setBlockedMsg(null);
      setSecondsLeft(8);
      prevAttemptRef.current = 1;
      prevClaimedRef.current = null;
      await loadData(coordinatorKey, true);
      setPhase('dispatch');
      pushToast('info', 'Pickup dispatched. Claim clock is running!');
    } catch (err) {
      if (!denied(err)) pushToast('blocked', 'Could not dispatch pickup.');
    } finally {
      writing.current = false;
      setBusy(false);
    }
  }

  async function runVolunteerAction(action: TaskAction) {
    if (!coordinatorKey || !activeTaskId || writing.current) return;
    writing.current = true;
    setBusy(true);
    try {
      await api.task(coordinatorKey, activeTaskId, action, volunteer);
      setBlockedMsg(null);
      await loadData(coordinatorKey, true);
      if (action === 'claim') {
        pushToast('success', `${volunteer} claimed the pickup! Confirm pickup before the clock runs out.`);
      } else if (action === 'pickup') {
        setPhase('deliver');
        pushToast('success', `Picked up by ${volunteer}. Clock stopped — deliver to the shelter.`);
      } else if (action === 'delivery') {
        setPhase('done');
        pushToast('success', `Delivered! ${activeTask?.qty ?? allocated} blankets reached the shelter.`);
      }
    } catch (err) {
      if (!denied(err)) {
        const status = (err as { status?: number } | null)?.status;
        const msg = err instanceof Error ? err.message : 'Action rejected';
        await loadData(coordinatorKey, true);
        if (action === 'claim' && status === 409) {
          const text = `Already claimed by ${activeTask?.claimedBy ?? 'another volunteer'} — double claim prevented`;
          setBlockedMsg(text);
          pushToast('blocked', text);
        } else {
          pushToast('blocked', msg);
        }
      }
    } finally {
      writing.current = false;
      setBusy(false);
    }
  }

  const allocated = activeTask?.qty ?? Math.max(0, Math.min(offerQty || 0, requestQty || 0));
  const remaining = Math.max(0, (offerQty || 0) - allocated);
  const bothApproved = approvedOffer && approvedRequest;
  const claimedBy = activeTask?.claimedBy ?? null;
  const delivered = activeTask?.status === 'delivered';
  const taskStatus = activeTask?.status ?? 'proposed';
  const reoffered = (activeTask?.attempt ?? 1) > 1 && taskStatus === 'offered';

  const hint = useMemo(() => {
    if (phase === 'intake') {
      if (typing) return 'Next: watch the messages arrive…';
      if (!sampleLoaded && !offerText) return 'Next: tap “Load sample” to load a Hinglish offer and English request.';
      return 'Next: edit if you like, then tap “Parse to Review”.';
    }
    if (phase === 'review') {
      if (!bothApproved) {
        return `Next: approve both records (${[approvedOffer, approvedRequest].filter(Boolean).length} of 2 approved).`;
      }
      return 'Next: continue to matching.';
    }
    if (phase === 'match') {
      if (matchState === 'idle') return 'Next: tap “Find matches”.';
      if (matchState === 'searching') return 'Matching offer to request…';
      return 'Next: approve and dispatch the pickup.';
    }
    if (phase === 'dispatch') {
      if (!claimedBy) {
        return reoffered
          ? `Next: it expired and was re-offered — claim it as ${volunteer} (try Ravi!).`
          : `Next: claim the pickup as ${volunteer} before the clock runs out.`;
      }
      if (claimedBy !== volunteer) {
        return `Next: try claiming as ${volunteer} to see the double-claim block, then switch back to ${claimedBy}.`;
      }
      return `Next: ${claimedBy}, confirm pickup before the clock runs out!`;
    }
    if (phase === 'deliver') return `Next: ${claimedBy ?? volunteer} confirms delivery at the shelter.`;
    return 'Delivery confirmed — run another pair or let the timer expire on round two.';
  }, [
    phase,
    typing,
    sampleLoaded,
    offerText,
    bothApproved,
    approvedOffer,
    approvedRequest,
    matchState,
    claimedBy,
    volunteer,
    reoffered,
  ]);

  const ringR = 34;
  const ringC = 2 * Math.PI * ringR;
  const urgent = timerActive && secondsLeft < 3;

  const counters = [
    { icon: Truck, value: stats?.deliveries ?? 0, label: 'Deliveries completed' },
    { icon: Lock, value: stats?.doubleClaimsPrevented ?? 0, label: 'Double claims blocked' },
    { icon: Users, value: stats?.peopleCovered ?? 0, label: 'Est. people covered' },
  ];

  // Gate on coordinator key sign-in (never stored in sessionStorage/localStorage).
  if (!coordinatorKey) {
    return (
      <div className="min-h-screen bg-[var(--bg)] text-[var(--ink)] flex items-center justify-center px-4">
        <div className="w-full max-w-md rounded-[1.75rem] border border-[var(--line)] bg-[var(--surface)] p-6 shadow-[0_18px_50px_rgba(0,0,0,0.45)] sm:p-8">
          <div className="flex items-center gap-2 font-display text-sm font-black uppercase tracking-widest text-[var(--amber)]">
            <Snowflake size={16} aria-hidden /> Blanket Run
          </div>
          <h1 className="mt-3 font-display text-2xl font-black">Coordinator sign-in</h1>
          <p className="mt-2 text-sm text-[var(--muted)]">
            {localSim
              ? 'Local simulation is active. Sign in with key "local" to start.'
              : `Enter your coordinator key to connect to ${getApiBaseUrl()}.`}
          </p>
          <form onSubmit={handleSignIn} className="mt-5 flex flex-col gap-3">
            <label htmlFor="coordinator-key" className={labelCls}>
              Coordinator key
            </label>
            <input
              id="coordinator-key"
              type="password"
              value={keyInput}
              onChange={(e) => setKeyInput(e.target.value)}
              placeholder={localSim ? 'local' : 'Enter coordinator key'}
              autoComplete="off"
              className={inputCls}
            />
            {authError && (
              <p role="alert" className="text-sm font-bold text-[var(--red)]">
                {authError}
              </p>
            )}
            <PrimaryButton type="submit" disabled={!keyInput.trim() || loading}>
              <KeyRound size={18} aria-hidden /> {loading ? 'Signing in…' : 'Open dashboard'}
            </PrimaryButton>
          </form>
        </div>
      </div>
    );
  }

  return (
    <div
      data-safe-area-inset-root
      className="min-h-screen overflow-x-clip bg-[var(--bg)] text-[var(--ink)]"
      style={{ boxSizing: 'border-box', paddingTop: 'var(--safe-area-inset-top)' }}
    >
      {/* Snow + warm glow backdrop */}
      <div aria-hidden="true" className="pointer-events-none fixed inset-0 overflow-hidden">
        <div className="warm-glow absolute -top-32 right-[-10%] h-96 w-96 rounded-full bg-[radial-gradient(circle,rgba(251,124,60,0.28),transparent_65%)]" />
        <div className="warm-glow absolute bottom-[-20%] left-[-12%] h-[28rem] w-[28rem] rounded-full bg-[radial-gradient(circle,rgba(255,179,71,0.16),transparent_65%)]" />
        {SNOW.map((f, i) => (
          <span
            key={i}
            className="snowflake"
            style={{
              left: `${f.left}%`,
              width: f.size,
              height: f.size,
              opacity: f.opacity,
              animationDuration: `${f.duration}s`,
              animationDelay: `${f.delay}s`,
            }}
          />
        ))}
      </div>

      <div className="relative mx-auto w-full max-w-5xl px-4 pb-28 sm:px-6">
        {/* Header */}
        <header className="pt-8 sm:pt-12">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex flex-wrap items-center gap-2">
              <span className="inline-flex items-center gap-1.5 font-display text-sm font-black uppercase tracking-widest text-[var(--amber)]">
                <Snowflake size={16} aria-hidden /> Blanket Run
              </span>
              <Chip tone="amber">
                {localSim ? 'Local simulation · fictional data' : 'Live AWS · synthetic data'}
              </Chip>
              <Chip tone="teal">
                <UserCheck size={13} aria-hidden /> Coordinator
              </Chip>
              {lastParser && <Chip tone="muted">parser: {lastParser}</Chip>}
            </div>
            <button
              type="button"
              onClick={() => signOut(false)}
              className="inline-flex items-center gap-1.5 rounded-full border border-[var(--line-soft)] bg-[var(--surface)] px-3 py-1.5 text-xs font-bold text-[var(--muted)] hover:border-[var(--amber)] hover:text-[var(--ink)]"
            >
              <LogOut size={13} aria-hidden /> Sign out
            </button>
          </div>

          <h1 className="mt-4 font-display text-[clamp(2rem,6vw,3.4rem)] font-black leading-[1.05]">
            Winter supplies, matched and delivered —{' '}
            <span className="text-[var(--amber)]">no double pickups.</span>
          </h1>
          <p className="mt-3 max-w-2xl text-base leading-relaxed text-[var(--muted)] sm:text-lg">
            A donor offers blankets. A shelter needs them. Follow the “Next” hints — every click
            hits the live DynamoDB/workflow backend.
          </p>

          <div className="mt-6 grid grid-cols-3 gap-2 sm:gap-3" aria-label="Impact counters">
            {counters.map(({ icon: Icon, value, label }) => (
              <div
                key={label}
                className="rounded-3xl border border-[var(--line)] bg-[var(--surface)] px-3 py-4 text-center sm:px-5"
              >
                <Icon className="mx-auto text-[var(--amber)]" size={20} aria-hidden />
                <div className="mt-1 font-display text-[clamp(1.6rem,5vw,2.4rem)] font-black leading-none tabular-nums">
                  {value}
                </div>
                <div className="mt-1 text-xs font-bold leading-tight text-[var(--muted)] sm:text-sm">
                  {label}
                </div>
              </div>
            ))}
          </div>
          <p className="mt-2 text-right text-xs text-[var(--faint)]">
            {stats?.assumptions?.peopleCovered ?? 'Estimate assumes 1 blanket per person'}
          </p>
        </header>

        {/* Stepper */}
        <div
          data-safe-area-sticky-top
          className="sticky z-30 -mx-4 mt-4 border-y border-[var(--line-soft)] bg-[rgba(7,20,38,0.92)] px-4 py-3 backdrop-blur sm:-mx-6 sm:px-6"
          style={{ top: 'var(--safe-area-inset-top)' }}
        >
          <ol className="flex items-start" aria-label="Demo progress">
            {STEPS.map((label, i) => {
              const state =
                i < PHASE_INDEX[phase] ? 'done' : i === PHASE_INDEX[phase] ? 'current' : 'todo';
              return (
                <li key={label} className="flex flex-1 items-start last:flex-none">
                  <div className="flex flex-col items-center gap-1">
                    <span
                      aria-current={state === 'current' ? 'step' : undefined}
                      className={`flex h-9 w-9 items-center justify-center rounded-full font-display text-sm font-black transition-all ${
                        state === 'done'
                          ? 'bg-[var(--teal)] text-[#04241f]'
                          : state === 'current'
                            ? 'bg-[var(--amber)] text-[#231303] shadow-[0_0_0_5px_rgba(255,179,71,0.25)]'
                            : 'bg-[var(--surface-3)] text-[var(--faint)]'
                      }`}
                    >
                      {state === 'done' ? <Check size={17} strokeWidth={3.5} aria-hidden /> : i + 1}
                    </span>
                    <span
                      className={`text-[11px] font-black sm:text-sm ${
                        state === 'current'
                          ? 'text-[var(--amber)]'
                          : state === 'done'
                            ? 'text-[var(--teal)]'
                            : 'text-[var(--faint)]'
                      }`}
                    >
                      {label}
                    </span>
                  </div>
                  {i < STEPS.length - 1 && (
                    <span
                      aria-hidden
                      className={`mx-1 mt-[18px] h-1 flex-1 rounded-full transition-colors sm:mx-2 ${
                        i < PHASE_INDEX[phase] ? 'bg-[var(--teal)]' : 'bg-[var(--surface-3)]'
                      }`}
                    />
                  )}
                </li>
              );
            })}
          </ol>
          <p aria-live="polite" className="mt-2 flex items-center gap-2 text-sm font-bold text-[var(--cream)]">
            <Sparkles size={16} className="shrink-0 text-[var(--amber)]" aria-hidden />
            <span>{hint}</span>
          </p>
        </div>

        <main className="mt-6 flex flex-col gap-6">
          {/* 1 — Intake */}
          <SectionShell step={1} title="Intake">
            <p className="mb-5 text-[var(--muted)]">
              Paste a Hinglish/Hindi/English offer and a shelter request. Both go through{' '}
              <code>POST /ingest</code>.
            </p>
            <div className="grid gap-4 md:grid-cols-2">
              <div className="rounded-3xl rounded-bl-md border border-[var(--line)] bg-[var(--surface-2)] p-4">
                <div className="mb-2 flex flex-wrap items-center gap-2">
                  <span className="flex h-8 w-8 items-center justify-center rounded-full bg-[var(--orange)] font-display text-sm font-black text-white">
                    D
                  </span>
                  <span className="font-display font-black">Donor (Hinglish)</span>
                  <Chip tone="amber">Offer</Chip>
                </div>
                <label htmlFor="offer-text" className="sr-only">
                  Donor offer message
                </label>
                <textarea
                  id="offer-text"
                  value={offerText}
                  onChange={(e) => setOfferText(e.target.value)}
                  disabled={typing || phase !== 'intake'}
                  rows={4}
                  placeholder="No message yet — tap “Load sample”…"
                  className={`${inputCls} resize-none leading-relaxed ${typing ? 'typing-caret' : ''}`}
                />
              </div>
              <div className="rounded-3xl rounded-br-md border border-[var(--line)] bg-[var(--surface-2)] p-4">
                <div className="mb-2 flex flex-wrap items-center gap-2">
                  <span className="flex h-8 w-8 items-center justify-center rounded-full bg-[var(--teal)] font-display text-sm font-black text-[#04241f]">
                    S
                  </span>
                  <span className="font-display font-black">Bus Depot Shelter</span>
                  <Chip tone="teal">Request</Chip>
                </div>
                <label htmlFor="request-text" className="sr-only">
                  Shelter request message
                </label>
                <textarea
                  id="request-text"
                  value={requestText}
                  onChange={(e) => setRequestText(e.target.value)}
                  disabled={typing || phase !== 'intake'}
                  rows={4}
                  placeholder="No message yet — tap “Load sample”…"
                  className={`${inputCls} resize-none leading-relaxed`}
                />
              </div>
            </div>
            <div className="mt-5 flex flex-wrap items-center gap-3">
              <GhostButton onClick={loadSample} disabled={typing || busy}>
                {typing ? <Loader2 size={18} className="animate-spin" aria-hidden /> : <Play size={18} aria-hidden />}
                {typing ? 'Messages arriving…' : sampleLoaded || offerText ? 'Load sample again' : 'Load sample'}
              </GhostButton>
              <PrimaryButton
                onClick={parse}
                disabled={typing || busy || phase !== 'intake' || !offerText.trim() || !requestText.trim()}
              >
                {busy && phase === 'intake' ? (
                  <>
                    <Loader2 size={18} className="animate-spin" aria-hidden /> Parsing…
                  </>
                ) : (
                  <>
                    Parse to Review <ArrowRight size={18} aria-hidden />
                  </>
                )}
              </PrimaryButton>
            </div>
          </SectionShell>

          {/* 2 — Review */}
          {PHASE_INDEX[phase] >= 1 && offerItem && requestItem && (
            <SectionShell step={2} title="Review" sectionRef={reviewRef}>
              <p className="mb-1 text-[var(--muted)]">
                Check the parsed fields beside the original messages, edit if needed, and approve both.
              </p>
              <p className="mb-5 text-sm font-semibold text-[var(--faint)]">
                Fallback parser averaged 90.2% field accuracy on 48 synthetic messages.
              </p>

              <div className="grid gap-4 lg:grid-cols-2">
                {/* Offer review */}
                <article
                  className={`rounded-3xl border-2 p-4 transition-colors sm:p-5 ${
                    approvedOffer
                      ? 'border-[var(--teal)] bg-[rgba(45,212,191,0.06)]'
                      : 'border-[var(--line-soft)] bg-[var(--surface-2)]'
                  }`}
                >
                  <div className="mb-3 flex items-center justify-between gap-2">
                    <h3 className="font-display text-lg font-black">Donor offer</h3>
                    <div className="flex items-center gap-2">
                      <Chip tone="muted">{offerItem.language}</Chip>
                      <ConfidenceBadge confidence={offerItem.confidence} />
                    </div>
                  </div>
                  <blockquote className="mb-4 rounded-2xl bg-[var(--bg)] p-3 text-sm leading-relaxed text-[var(--muted)] [overflow-wrap:anywhere]">
                    “{offerItem.rawText}”
                  </blockquote>
                  <div className="flex flex-col gap-4">
                    <div>
                      <label htmlFor="f-offer-kind" className={labelCls}>
                        Item
                      </label>
                      <select
                        id="f-offer-kind"
                        className={inputCls}
                        value={offerKind}
                        disabled={approvedOffer}
                        onChange={(e) => setOfferKind(e.target.value as ItemKind)}
                      >
                        <option value="blanket">blanket</option>
                        <option value="jacket">jacket</option>
                        <option value="other">other</option>
                      </select>
                    </div>
                    <div>
                      <label htmlFor="f-qty-offered" className={labelCls}>
                        Quantity offered
                      </label>
                      <input
                        id="f-qty-offered"
                        type="number"
                        min={0}
                        className={inputCls}
                        value={offerQty}
                        disabled={approvedOffer}
                        onChange={(e) => setOfferQty(parseInt(e.target.value, 10) || 0)}
                      />
                    </div>
                    <div>
                      <label htmlFor="f-pickup" className={labelCls}>
                        Matched location ID
                      </label>
                      <div className="flex items-center gap-2">
                        <input
                          id="f-pickup"
                          className={`${inputCls} ${offerLoc ? '' : 'border-[var(--red)]'}`}
                          value={offerLoc}
                          disabled={approvedOffer}
                          onChange={(e) => setOfferLoc(e.target.value)}
                          placeholder="Not found — enter locationId"
                        />
                        {!offerLoc && (
                          <Chip tone="red">
                            <PhoneOff size={13} aria-hidden /> Not found
                          </Chip>
                        )}
                      </div>
                      {offerItem.rawLocation && (
                        <p className="mt-1 text-xs text-[var(--faint)]">
                          Raw location text: “{offerItem.rawLocation}”
                        </p>
                      )}
                    </div>
                    <div>
                      <span className={labelCls}>Time window</span>
                      <div className="rounded-xl border border-[var(--line-soft)] bg-[var(--bg)] px-3 py-2 text-sm font-semibold text-[var(--muted)]">
                        {formatWindow(offerItem.windowStart, offerItem.windowEnd) || (
                          <span className="inline-flex items-center gap-1.5 text-[var(--red)]">
                            <AlertTriangle size={14} aria-hidden /> Not found
                          </span>
                        )}
                      </div>
                    </div>
                  </div>
                  <button
                    type="button"
                    aria-pressed={approvedOffer}
                    disabled={busy || approvedOffer}
                    onClick={() => approveSide('offer')}
                    className={`mt-5 inline-flex min-h-[48px] w-full items-center justify-center gap-2 rounded-full font-display text-base font-black transition active:scale-[0.98] ${
                      approvedOffer
                        ? 'bg-[var(--teal)] text-[#04241f]'
                        : 'border border-[var(--teal)] text-[var(--teal)] hover:bg-[rgba(45,212,191,0.12)]'
                    }`}
                  >
                    {approvedOffer ? (
                      <>
                        <BadgeCheck size={19} aria-hidden /> Approved
                      </>
                    ) : (
                      'Approve offer'
                    )}
                  </button>
                </article>

                {/* Request review */}
                <article
                  className={`rounded-3xl border-2 p-4 transition-colors sm:p-5 ${
                    approvedRequest
                      ? 'border-[var(--teal)] bg-[rgba(45,212,191,0.06)]'
                      : 'border-[var(--line-soft)] bg-[var(--surface-2)]'
                  }`}
                >
                  <div className="mb-3 flex items-center justify-between gap-2">
                    <h3 className="font-display text-lg font-black">Shelter request</h3>
                    <div className="flex items-center gap-2">
                      <Chip tone="muted">{requestItem.language}</Chip>
                      <ConfidenceBadge confidence={requestItem.confidence} />
                    </div>
                  </div>
                  <blockquote className="mb-4 rounded-2xl bg-[var(--bg)] p-3 text-sm leading-relaxed text-[var(--muted)] [overflow-wrap:anywhere]">
                    “{requestItem.rawText}”
                  </blockquote>
                  <div className="flex flex-col gap-4">
                    <div>
                      <label htmlFor="f-req-kind" className={labelCls}>
                        Item
                      </label>
                      <select
                        id="f-req-kind"
                        className={inputCls}
                        value={requestKind}
                        disabled={approvedRequest}
                        onChange={(e) => setRequestKind(e.target.value as ItemKind)}
                      >
                        <option value="blanket">blanket</option>
                        <option value="jacket">jacket</option>
                        <option value="other">other</option>
                      </select>
                    </div>
                    <div>
                      <label htmlFor="f-qty-needed" className={labelCls}>
                        Quantity needed
                      </label>
                      <input
                        id="f-qty-needed"
                        type="number"
                        min={0}
                        className={inputCls}
                        value={requestQty}
                        disabled={approvedRequest}
                        onChange={(e) => setRequestQty(parseInt(e.target.value, 10) || 0)}
                      />
                    </div>
                    <div>
                      <label htmlFor="f-drop" className={labelCls}>
                        Matched location ID
                      </label>
                      <div className="flex items-center gap-2">
                        <input
                          id="f-drop"
                          className={`${inputCls} ${requestLoc ? '' : 'border-[var(--red)]'}`}
                          value={requestLoc}
                          disabled={approvedRequest}
                          onChange={(e) => setRequestLoc(e.target.value)}
                          placeholder="Not found — enter locationId"
                        />
                        {!requestLoc && (
                          <Chip tone="red">
                            <PhoneOff size={13} aria-hidden /> Not found
                          </Chip>
                        )}
                      </div>
                      {requestItem.rawLocation && (
                        <p className="mt-1 text-xs text-[var(--faint)]">
                          Raw location text: “{requestItem.rawLocation}”
                        </p>
                      )}
                    </div>
                    <div>
                      <span className={labelCls}>Time window</span>
                      <div className="rounded-xl border border-[var(--line-soft)] bg-[var(--bg)] px-3 py-2 text-sm font-semibold text-[var(--muted)]">
                        {formatWindow(requestItem.windowStart, requestItem.windowEnd) || (
                          <span className="inline-flex items-center gap-1.5 text-[var(--amber)]">
                            <Clock size={14} aria-hidden /> Not specified in message
                          </span>
                        )}
                      </div>
                    </div>
                  </div>
                  <button
                    type="button"
                    aria-pressed={approvedRequest}
                    disabled={busy || approvedRequest}
                    onClick={() => approveSide('request')}
                    className={`mt-5 inline-flex min-h-[48px] w-full items-center justify-center gap-2 rounded-full font-display text-base font-black transition active:scale-[0.98] ${
                      approvedRequest
                        ? 'bg-[var(--teal)] text-[#04241f]'
                        : 'border border-[var(--teal)] text-[var(--teal)] hover:bg-[rgba(45,212,191,0.12)]'
                    }`}
                  >
                    {approvedRequest ? (
                      <>
                        <BadgeCheck size={19} aria-hidden /> Approved
                      </>
                    ) : (
                      'Approve request'
                    )}
                  </button>
                </article>
              </div>

              <div className="mt-5 flex flex-wrap items-center gap-3">
                <PrimaryButton
                  onClick={() => setPhase('match')}
                  disabled={!bothApproved || phase !== 'review'}
                >
                  Continue to Match <ArrowRight size={18} aria-hidden />
                </PrimaryButton>
                <span className="text-sm font-semibold text-[var(--faint)]">
                  {phase !== 'review'
                    ? 'Both approved ✓'
                    : bothApproved
                      ? 'Both approved — matching unlocked.'
                      : 'Locked until both records are approved.'}
                </span>
              </div>
            </SectionShell>
          )}

          {/* 3 — Match */}
          {PHASE_INDEX[phase] >= 2 && (
            <SectionShell step={3} title="Match" sectionRef={matchRef}>
              <div className="grid items-stretch gap-3 sm:grid-cols-[1fr_auto_1fr] sm:gap-0">
                <div className="rounded-3xl border border-[var(--line)] bg-[var(--surface-2)] p-4 text-center">
                  <Chip tone="amber">Offer</Chip>
                  <div className="mt-2 font-display text-4xl font-black tabular-nums">{offerQty}</div>
                  <div className="font-bold text-[var(--muted)]">{offerKind}s offered</div>
                  <div className="mt-1 flex items-center justify-center gap-1 text-sm text-[var(--faint)]">
                    <MapPin size={14} aria-hidden />{' '}
                    <span className="[overflow-wrap:anywhere]">{offerLoc || 'Unassigned'}</span>
                  </div>
                </div>

                <div className="relative flex items-center justify-center px-1 py-2 sm:w-36 sm:py-0" aria-hidden>
                  <svg className="hidden h-8 w-full sm:block" viewBox="0 0 144 32" preserveAspectRatio="none">
                    <line
                      x1="2"
                      y1="16"
                      x2="142"
                      y2="16"
                      stroke={matchState === 'matched' ? 'var(--teal)' : 'var(--surface-3)'}
                      strokeWidth="3"
                      strokeLinecap="round"
                      className={matchState !== 'idle' ? 'flow-line' : ''}
                    />
                  </svg>
                  <span
                    className={`flex h-11 w-11 shrink-0 items-center justify-center rounded-full font-display font-black sm:absolute ${
                      matchState === 'matched'
                        ? 'pop-in bg-[var(--teal)] text-[#04241f]'
                        : 'bg-[var(--surface-3)] text-[var(--faint)]'
                    }`}
                  >
                    {matchState === 'searching' ? (
                      <Loader2 size={20} className="animate-spin" />
                    ) : matchState === 'matched' ? (
                      <Heart size={20} />
                    ) : (
                      '?'
                    )}
                  </span>
                </div>

                <div className="rounded-3xl border border-[var(--line)] bg-[var(--surface-2)] p-4 text-center">
                  <Chip tone="teal">Request</Chip>
                  <div className="mt-2 font-display text-4xl font-black tabular-nums">{requestQty}</div>
                  <div className="font-bold text-[var(--muted)]">{requestKind}s needed</div>
                  <div className="mt-1 flex items-center justify-center gap-1 text-sm text-[var(--faint)]">
                    <MapPin size={14} aria-hidden />{' '}
                    <span className="[overflow-wrap:anywhere]">{requestLoc || 'Unassigned'}</span>
                  </div>
                </div>
              </div>

              {matchState === 'searching' && (
                <div
                  className="relative mt-5 h-2 overflow-hidden rounded-full bg-[var(--surface-3)]"
                  role="status"
                  aria-label="Searching for matches"
                >
                  <div className="search-sweep absolute inset-y-0 w-2/5 rounded-full bg-[var(--amber)]" />
                </div>
              )}

              {matchState === 'matched' && (
                <div className="pop-in mt-5 rounded-3xl border border-[rgba(45,212,191,0.4)] bg-[rgba(45,212,191,0.07)] p-4 sm:p-5">
                  <div className="flex flex-wrap items-center justify-center gap-x-3 gap-y-2 text-center font-display text-lg font-black sm:text-xl">
                    <span>{offerQty} offered</span>
                    <ArrowRight className="text-[var(--teal)]" aria-hidden />
                    <span className="text-[var(--teal)]">{allocated} reserved</span>
                    <ArrowRight className="text-[var(--teal)]" aria-hidden />
                    <span className="text-[var(--muted)]">{remaining} remaining open</span>
                  </div>
                  <p className="mt-2 text-center text-sm font-semibold text-[var(--muted)]">
                    Deterministic matcher proposed {allocated} blankets. Dispatch reserves them in DynamoDB.
                  </p>
                </div>
              )}

              <div className="mt-5 flex flex-wrap items-center gap-3">
                {matchState !== 'matched' ? (
                  <PrimaryButton onClick={findMatches} disabled={busy || matchState === 'searching'}>
                    {matchState === 'searching' ? (
                      <>
                        <Loader2 size={18} className="animate-spin" aria-hidden /> Finding matches…
                      </>
                    ) : (
                      <>
                        <Search size={18} aria-hidden /> Find matches
                      </>
                    )}
                  </PrimaryButton>
                ) : (
                  <PrimaryButton onClick={dispatchTask} disabled={busy || phase !== 'match'}>
                    <Send size={18} aria-hidden /> Dispatch pickup
                  </PrimaryButton>
                )}
              </div>
            </SectionShell>
          )}

          {/* 4 + 5 — Dispatch & Deliver */}
          {PHASE_INDEX[phase] >= 3 && activeTask && (
            <SectionShell
              step={phase === 'deliver' || phase === 'done' ? 5 : 4}
              title={phase === 'deliver' || phase === 'done' ? 'Deliver' : 'Dispatch'}
              sectionRef={dispatchRef}
            >
              <p className="mb-5 text-[var(--muted)]">
                Switch volunteers and test the atomic claim lock. Only one volunteer can hold this task.
              </p>

              {localSim && (
                <div className="mb-4 flex flex-wrap items-center gap-2" role="group" aria-label="Act as volunteer">
                  <span className="text-sm font-black text-[var(--muted)]">Act as:</span>
                  {VOLUNTEERS.map((v) => (
                    <button
                      key={v.name}
                      type="button"
                      aria-pressed={volunteer === v.name}
                      onClick={() => setVolunteer(v.name)}
                      className={`inline-flex min-h-[44px] items-center gap-2 rounded-full py-1.5 pl-1.5 pr-4 font-display font-black transition active:scale-[0.97] ${
                        volunteer === v.name
                          ? 'bg-[var(--cream)] text-[#231303] shadow-[0_6px_18px_rgba(255,233,196,0.25)]'
                          : 'border border-[var(--line-soft)] bg-[var(--surface-2)] text-[var(--muted)] hover:text-[var(--ink)]'
                      }`}
                    >
                      <span
                        className="flex h-8 w-8 items-center justify-center rounded-full text-sm font-black text-[#231303]"
                        style={{ background: v.color }}
                        aria-hidden
                      >
                        {v.name[0]}
                      </span>
                      {v.name}
                      {claimedBy === v.name && <BadgeCheck size={16} aria-label="has claimed" />}
                    </button>
                  ))}
                </div>
              )}

              <article
                className={`relative overflow-hidden rounded-[1.75rem] border-2 bg-[var(--surface-2)] p-5 transition-colors sm:p-6 ${
                  claimedBy || delivered ? 'border-[var(--teal)]' : 'border-[var(--line)]'
                }`}
              >
                <div className="flex flex-wrap items-start justify-between gap-4">
                  <div className="min-w-0">
                    <h3 className="font-display text-xl font-black leading-snug sm:text-2xl">
                      Pickup {activeTask.qty} {offerKind}s → deliver to shelter
                    </h3>
                    <p className="mt-1.5 flex flex-wrap items-center gap-x-2 gap-y-1 text-sm font-semibold text-[var(--muted)]">
                      <span className="inline-flex items-center gap-1">
                        <MapPin size={14} aria-hidden /> {offerLoc}
                      </span>
                      <ArrowRight size={14} aria-hidden />
                      <span className="inline-flex items-center gap-1">
                        <MapPin size={14} aria-hidden /> {requestLoc}
                      </span>
                    </p>
                  </div>

                  {timerActive ? (
                    <div className="flex items-center gap-3">
                      <div className={`relative h-[84px] w-[84px] shrink-0 ${urgent ? 'urgent' : ''}`}>
                        <svg viewBox="0 0 84 84" className="h-full w-full -rotate-90">
                          <circle cx="42" cy="42" r={ringR} fill="none" stroke="var(--surface-3)" strokeWidth="8" />
                          <circle
                            cx="42"
                            cy="42"
                            r={ringR}
                            fill="none"
                            stroke={urgent ? 'var(--red)' : 'var(--amber)'}
                            strokeWidth="8"
                            strokeLinecap="round"
                            strokeDasharray={ringC}
                            strokeDashoffset={ringC * (1 - secondsLeft / 8)}
                            style={{ transition: 'stroke-dashoffset 0.1s linear, stroke 0.3s' }}
                          />
                        </svg>
                        <span
                          className={`absolute inset-0 flex items-center justify-center font-display text-xl font-black tabular-nums ${
                            urgent ? 'text-[var(--red)]' : ''
                          }`}
                        >
                          {secondsLeft.toFixed(1)}
                        </span>
                      </div>
                      <div className="max-w-[140px] text-sm font-bold leading-snug text-[var(--muted)]">
                        <Timer size={15} className="mb-0.5 text-[var(--amber)]" aria-hidden /> seconds left (round{' '}
                        {activeTask.attempt})
                      </div>
                    </div>
                  ) : (
                    <Chip tone={delivered ? 'teal' : 'amber'}>{taskStatus}</Chip>
                  )}
                </div>

                <div className="mt-4 flex flex-wrap items-center gap-2">
                  <Chip tone={claimedBy ? 'teal' : 'amber'}>
                    {claimedBy ? `Claimed by ${claimedBy}` : `Status: ${taskStatus}`}
                  </Chip>
                  <Chip tone="muted">Attempt #{activeTask.attempt}</Chip>
                  {expiryCount > 0 && <Chip tone="red">Expired {expiryCount}× so far</Chip>}
                </div>

                {blockedMsg && (
                  <div
                    role="alert"
                    className="pop-in mt-4 flex items-start gap-2.5 rounded-2xl border border-[rgba(251,113,133,0.5)] bg-[rgba(251,113,133,0.12)] p-3.5 font-bold text-[#ffd7de]"
                  >
                    <Lock size={19} className="mt-0.5 shrink-0 text-[var(--red)]" aria-hidden />
                    <span>{blockedMsg}.</span>
                  </div>
                )}

                {claimedBy && !delivered && (
                  <div className="pop-in mt-4 flex items-start gap-2.5 rounded-2xl border border-[rgba(45,212,191,0.45)] bg-[rgba(45,212,191,0.1)] p-3.5 font-bold text-[#c9fff4]">
                    <PartyPopper size={19} className="mt-0.5 shrink-0 text-[var(--teal)]" aria-hidden />
                    <span>
                      {taskStatus === 'picked_up'
                        ? `${claimedBy} picked up the blankets and is on the way.`
                        : `Claimed by ${claimedBy} — locked in DynamoDB.`}
                    </span>
                  </div>
                )}

                {localSim && (
                  <div className="mt-5 flex flex-wrap items-center gap-3">
                    {timerActive && (
                      <PrimaryButton
                        onClick={() => runVolunteerAction('claim')}
                        disabled={busy || claimedBy === volunteer}
                      >
                        <Hand size={18} aria-hidden />
                        {claimedBy === volunteer
                          ? `Claimed by you (${volunteer})`
                          : `Claim pickup as ${volunteer}`}
                      </PrimaryButton>
                    )}
                    {taskStatus === 'claimed' && (
                      <PrimaryButton
                        onClick={() => runVolunteerAction('pickup')}
                        disabled={busy || claimedBy !== volunteer}
                      >
                        <Package size={18} aria-hidden /> Confirm pickup
                      </PrimaryButton>
                    )}
                    {taskStatus === 'picked_up' && (
                      <PrimaryButton
                        onClick={() => runVolunteerAction('delivery')}
                        disabled={busy || claimedBy !== volunteer}
                      >
                        <Heart size={18} aria-hidden /> Confirm delivery
                      </PrimaryButton>
                    )}
                    <GhostButton onClick={() => resetWizard()}>
                      <RotateCcw size={17} aria-hidden /> New run
                    </GhostButton>
                  </div>
                )}
              </article>

              {delivered && (
                <div
                  ref={doneRef}
                  className="pop-in relative mt-5 overflow-hidden rounded-[1.75rem] border border-[rgba(255,179,71,0.55)] bg-[radial-gradient(120%_160%_at_50%_0%,rgba(251,124,60,0.35),rgba(20,48,79,0.9)_70%)] p-6 text-center sm:p-8"
                >
                  {CONFETTI.map((c, i) => (
                    <span
                      key={i}
                      aria-hidden
                      className="confetti-piece"
                      style={{
                        left: `${c.left}%`,
                        background: c.color,
                        animationDelay: `${c.delay}s`,
                        borderRadius: c.round ? '9999px' : '2px',
                      }}
                    />
                  ))}
                  <ShieldCheck className="mx-auto text-[var(--amber)]" size={40} aria-hidden />
                  <h3 className="mt-3 font-display text-2xl font-black sm:text-3xl">
                    Delivered — {activeTask.qty} {offerKind}s, zero double pickups.
                  </h3>
                  <p className="mx-auto mt-2 max-w-md font-semibold text-[var(--cream)]">
                    {claimedBy} confirmed delivery. Total stats: {stats?.deliveries ?? 1} deliveries,{' '}
                    {stats?.doubleClaimsPrevented ?? 0} double claims blocked, est.{' '}
                    {stats?.peopleCovered ?? activeTask.qty} people covered.
                  </p>
                  <div className="mt-5">
                    <PrimaryButton onClick={() => resetWizard(false)}>
                      <RotateCcw size={18} aria-hidden /> Run another
                    </PrimaryButton>
                  </div>
                </div>
              )}
            </SectionShell>
          )}
        </main>

        <footer className="mt-8 text-center text-sm font-semibold text-[var(--faint)]">
          Blanket Run · synthetic data · wired to {getApiBaseUrl()}
        </footer>
      </div>

      {/* Toasts */}
      <div
        className="pointer-events-none fixed inset-x-0 bottom-0 z-50 flex flex-col items-center gap-2 px-4 pb-5"
        aria-live="polite"
      >
        {toasts.map((t) => (
          <div
            key={t.id}
            className={`toast-in flex max-w-md items-start gap-2.5 rounded-2xl px-4 py-3 font-bold shadow-[0_14px_36px_rgba(0,0,0,0.45)] ${
              t.kind === 'success'
                ? 'bg-[var(--teal)] text-[#04241f]'
                : t.kind === 'blocked'
                  ? 'border border-[rgba(251,113,133,0.6)] bg-[#5b1220] text-[#ffd7de]'
                  : 'bg-[var(--cream)] text-[#231303]'
            }`}
          >
            {t.kind === 'success' ? (
              <BadgeCheck size={19} className="mt-0.5 shrink-0" aria-hidden />
            ) : t.kind === 'blocked' ? (
              <Lock size={19} className="mt-0.5 shrink-0" aria-hidden />
            ) : (
              <Timer size={19} className="mt-0.5 shrink-0" aria-hidden />
            )}
            <span>{t.text}</span>
          </div>
        ))}
      </div>
    </div>
  );
}

export default App;

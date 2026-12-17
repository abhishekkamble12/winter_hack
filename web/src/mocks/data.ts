import type { Board, IngestResult, Item, Stats } from '../types/api';

// Synthetic data only — matches docs/openapi.yaml response shapes.

export const MOCK_STATS_POPULATED: Stats = {
  peopleCovered: 87,
  doubleClaimsPrevented: 19,
  autoReassigned: 2,
  deliveries: 60,
  assumptions: {
    peopleCovered: 'one delivered item = one person covered (assumes 1 blanket per person)',
  },
};

export const MOCK_STATS_EMPTY: Stats = {
  peopleCovered: 0,
  doubleClaimsPrevented: 0,
  autoReassigned: 0,
  deliveries: 0,
  assumptions: {
    peopleCovered: 'one delivered item = one person covered (assumes 1 blanket per person)',
  },
};

export const MOCK_BOARD_POPULATED: Board = {
  generatedAt: '2026-12-17T21:00:00+05:30',
  items: {
    pending_review: [
      {
        itemId: 'it_rev_01',
        type: 'offer',
        itemKind: 'blanket',
        qtyTotal: 30,
        qtyRemaining: 30,
        rawLocation: 'Station gate 2 ke paas',
        locationId: 'loc_dadar_station',
        windowStart: '2026-12-17T20:00:00+05:30',
        windowEnd: '2026-12-17T23:30:00+05:30',
        status: 'pending_review',
        confidence: 0.91,
        language: 'hinglish',
        rawText: '30 kambal ready hai Station gate 2 ke paas, 11:30pm tak pick kar lo',
        needsReview: false,
        version: 1,
      },
      {
        itemId: 'it_rev_02',
        type: 'request',
        itemKind: 'blanket',
        qtyTotal: 15,
        qtyRemaining: 15,
        rawLocation: 'flyover niche',
        locationId: null,
        windowStart: null,
        windowEnd: null,
        status: 'pending_review',
        confidence: 0.54,
        language: 'hinglish',
        rawText: 'flyover niche 15 log thand me hai, jaldi bhejo',
        needsReview: true,
        version: 1,
      },
    ],
    open: [
      {
        itemId: 'it_open_01',
        type: 'offer',
        itemKind: 'blanket',
        qtyTotal: 25,
        qtyRemaining: 25,
        rawLocation: 'Community Hall, Sector 4',
        locationId: 'loc_sector4_hall',
        windowStart: '2026-12-17T19:30:00+05:30',
        windowEnd: '2026-12-17T23:00:00+05:30',
        status: 'open',
        confidence: 0.95,
        language: 'en',
        rawText: '25 wool blankets at Community Hall Sector 4 till 11pm',
        needsReview: false,
        version: 2,
      },
      {
        itemId: 'it_open_02',
        type: 'request',
        itemKind: 'blanket',
        qtyTotal: 18,
        qtyRemaining: 18,
        rawLocation: 'Bus Depot Shelter',
        locationId: 'loc_bus_depot',
        windowStart: '2026-12-17T20:00:00+05:30',
        windowEnd: '2026-12-18T01:00:00+05:30',
        status: 'open',
        confidence: 0.89,
        language: 'en',
        rawText: 'Need 18 blankets at Bus Depot Shelter tonight',
        needsReview: false,
        version: 1,
      },
    ],
    partially_assigned: [
      {
        itemId: 'it_part_01',
        type: 'offer',
        itemKind: 'blanket',
        qtyTotal: 40,
        qtyRemaining: 15,
        rawLocation: 'Old Market Yard',
        locationId: 'loc_market_yard',
        windowStart: '2026-12-17T19:00:00+05:30',
        windowEnd: '2026-12-17T23:59:00+05:30',
        status: 'partially_assigned',
        confidence: 0.94,
        language: 'en',
        rawText: '40 blankets at Old Market Yard',
        needsReview: false,
        version: 3,
      },
    ],
    fulfilled: [],
    expired: [],
    rejected: [],
  },
  tasks: {
    proposed: [
      {
        taskId: 'tk_prop_01',
        offerId: 'it_open_01',
        requestId: 'it_open_02',
        qty: 18,
        claimedBy: null,
        attempt: 0,
        status: 'proposed',
        version: 1,
      },
    ],
    offered: [
      {
        taskId: 'tk_off_01',
        offerId: 'it_part_01',
        requestId: 'it_req_east',
        qty: 15,
        claimedBy: null,
        attempt: 1,
        status: 'offered',
        version: 2,
      },
    ],
    claimed: [
      {
        taskId: 'tk_clm_01',
        offerId: 'it_part_01',
        requestId: 'it_req_west',
        qty: 10,
        claimedBy: 'vol_arjun',
        attempt: 1,
        status: 'claimed',
        version: 3,
      },
    ],
    picked_up: [
      {
        taskId: 'tk_pk_01',
        offerId: 'it_off_north',
        requestId: 'it_req_north',
        qty: 20,
        claimedBy: 'vol_meera',
        attempt: 1,
        status: 'picked_up',
        version: 4,
      },
    ],
    reassigning: [
      {
        taskId: 'tk_rea_01',
        offerId: 'it_off_south',
        requestId: 'it_req_south',
        qty: 12,
        claimedBy: null,
        attempt: 2,
        status: 'reassigning',
        version: 5,
      },
    ],
    escalated: [
      {
        taskId: 'tk_esc_01',
        offerId: 'it_off_bridge',
        requestId: 'it_req_bridge',
        qty: 8,
        claimedBy: null,
        attempt: 3,
        status: 'escalated',
        version: 6,
      },
    ],
    delivered: [
      {
        taskId: 'tk_del_01',
        offerId: 'it_off_00',
        requestId: 'it_req_00',
        qty: 30,
        claimedBy: 'vol_kabir',
        attempt: 1,
        status: 'delivered',
        version: 5,
      },
      {
        taskId: 'tk_del_02',
        offerId: 'it_off_02',
        requestId: 'it_req_02',
        qty: 22,
        claimedBy: 'vol_sana',
        attempt: 1,
        status: 'delivered',
        version: 4,
      },
    ],
    cancelled: [],
  },
};

export const MOCK_BOARD_EMPTY: Board = {
  generatedAt: '2026-12-17T21:00:00+05:30',
  items: {
    pending_review: [],
    open: [],
    partially_assigned: [],
    fulfilled: [],
    expired: [],
    rejected: [],
  },
  tasks: {
    proposed: [],
    offered: [],
    claimed: [],
    picked_up: [],
    delivered: [],
    reassigning: [],
    escalated: [],
    cancelled: [],
  },
};

export function mockIngestParse(text: string): IngestResult {
  const lines = text
    .split(/\n+/)
    .map((l) => l.trim())
    .filter(Boolean);

  const items: Item[] = lines.map((line, idx) => {
    const qtyMatch = line.match(/(\d+)/);
    const qty = qtyMatch ? Math.max(1, parseInt(qtyMatch[1], 10)) : 10;
    const isRequest = /need|chahiye|thand|shelter|bhejo/i.test(line);
    const isHinglish = /kambal|paas|niche|chahiye|thand|bhejo|jaldi/i.test(line);
    const hasKnownLoc = /station|hall|depot|market|sector/i.test(line);

    return {
      itemId: `it_mock_${Date.now()}_${idx}`,
      type: isRequest ? 'request' : 'offer',
      itemKind: /jacket/i.test(line) ? 'jacket' : 'blanket',
      qtyTotal: qty,
      qtyRemaining: qty,
      rawLocation: hasKnownLoc ? 'Parsed Area' : 'Unknown area',
      locationId: hasKnownLoc ? 'loc_parsed_area' : null,
      windowStart: null,
      windowEnd: null,
      status: 'pending_review',
      confidence: hasKnownLoc ? 0.88 : 0.52,
      language: isHinglish ? 'hinglish' : 'en',
      rawText: line,
      needsReview: !hasKnownLoc,
      version: 1,
    };
  });

  return {
    parser: 'bedrock-strands',
    items,
  };
}

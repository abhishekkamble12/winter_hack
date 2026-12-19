# Offline parser evaluation

Rule-based fallback mean field accuracy **90.2%**. No Bedrock calls.
Run `python eval/run_eval.py` with the project environment. Reference time 2026-12-17T18:00:00+05:30.

| Language | Messages | Items | Type | Quantity | Location | Window | Count | Valid |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| All | 48 | 56 | 85.7% | 89.3% | 96.4% | 89.3% | 46/48 | 48/48 |
| en | 13 | 15 | 80.0% | 93.3% | 93.3% | 80.0% | 12/13 | 13/13 |
| hi | 11 | 13 | 92.3% | 84.6% | 100.0% | 92.3% | 11/11 | 11/11 |
| mr | 11 | 13 | 84.6% | 92.3% | 100.0% | 92.3% | 11/11 | 11/11 |
| hinglish | 13 | 15 | 86.7% | 86.7% | 93.3% | 93.3% | 12/13 | 13/13 |

Each synthetic message is scored in mention order. Extra or missing items miss all four fields. Unknown locations have no approved ID. Unspecified quantities use 0 for review. Both window endpoints must match. Count and schema validity are per message.

Adversarial pairs with changed parser output **0/4**. The comparison includes confidence and raw location text. This test covers only the supplied pairs.

## Mismatches

Item kind and language are diagnostic and excluded from the four-field mean.

- g004 item 1 window expected ('2026-12-17T19:00:00+05:30', '2026-12-17T22:00:00+05:30'), got (None, '2026-12-17T19:00:00+05:30')
- g006 item 1 type expected request, got offer
- g006 item 1 item_kind expected blanket, got other
- g008 item 1 type expected request, got offer
- g008 item 2 missing
- g011 item 1 window expected (None, '2026-12-18T12:00:00+05:30'), got (None, None)
- g016 item 1 quantity expected 4, got 0
- g018 item 1 quantity expected 6, got 9
- g018 item 1 window expected (None, '2026-12-17T21:00:00+05:30'), got (None, None)
- g022 item 1 type expected request, got offer
- g026 item 1 type expected request, got offer
- g027 item 1 language expected mr, got hi
- g028 item 1 item_kind expected blanket, got other
- g029 item 1 quantity expected 2, got 0
- g031 item 1 type expected request, got offer
- g032 item 1 window expected (None, '2026-12-17T22:00:00+05:30'), got (None, None)
- g037 item 1 quantity expected 5, got 0
- g040 item 1 item_kind expected blanket, got other
- g042 item 2 missing
- g043 item 1 type expected request, got offer

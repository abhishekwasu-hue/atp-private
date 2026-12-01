# NIFTY (synthetic fixture) · AMW A1 आगाऊ ट्रेड प्लॅन

आगाऊ पातळ्या निरीक्षणासाठी आहेत. Pullback, बंद break आणि त्यानंतरचा बंद directional retest आवश्यक आहे. Broker execution बंद आहे.
स्क्रीनशॉटचे भाव अंदाजे आहेत. TOUCHED म्हणजे दिसलेल्या wave-leg च्या किंमत पट्ट्यात पातळी येते.

## Elliott Wave

### Primary · zigzag · PROVISIONAL · `P-zigzag`

| Role | Input label | Pixel (x, y) | भाव | भाव स्रोत |
|---|---|---|---:|---|
| Start | Start | 215, 90 | 22,450.00 | screenshot अंदाज (pixel) |
| A | A | 465, 390 | 22,150.00 | screenshot अंदाज (pixel) |
| B | B | 665, 170 | 22,370.00 | screenshot अंदाज (pixel) |
| C | C | 1015, 440 | 22,100.00 | screenshot अंदाज (pixel) |

- B retracement (मोजलेले, याच anchors वरून): 73.3%
- Subdivisions: 5–3–5 आवश्यक — UNVERIFIED; C completion: UNVERIFIED
- Invalidation: 22,450.00 (ZIGZAG_ORIGIN (B must not move beyond the origin; rule reference))
- Provisional कारण: 5–3–5 subdivisions and C completion are not verified on a screenshot
- Guidelines (नियम नाहीत; पुस्तकात 'usually / almost always'): C_beyond_A_end = MET

| Wave | प्रकार | Ratio | Formula | भाव | Chart | स्थिती |
|---|---|---:|---|---:|---|---|
| C | C = r × A (B पासून) | 0.618 | C+r*(B-A) = 22,370.00 + 0.618×(22,150.00 − 22,450.00) | ≈ 22,184.60 | chart वर | TOUCHED |
| C | C = r × A (B पासून) | 1 | C+r*(B-A) = 22,370.00 + 1×(22,150.00 − 22,450.00) | ≈ 22,070.00 | chart वर | PENDING |
| C | C = r × A (B पासून) | 1.618 | C+r*(B-A) = 22,370.00 + 1.618×(22,150.00 − 22,450.00) | ≈ 21,884.60 | chart बाहेर ↓ | PENDING |
| C | C = .618 × A, A च्या पलीकडे (VG p.273) | 0.618 | A_end + r*(A_end-Start) = 22,150.00 + 0.618×(22,150.00 − 22,450.00) | ≈ 21,964.60 | chart वर | PENDING |

### Alternate · zigzag · PROVISIONAL · `ALT-zigzag`

| Role | Input label | Pixel (x, y) | भाव | भाव स्रोत |
|---|---|---|---:|---|
| Start | — | 665, 170 | 22,370.00 | screenshot अंदाज (pixel) |
| A | — | 815, 340 | 22,200.00 | screenshot अंदाज (pixel) |
| B | — | 885, 280 | 22,260.00 | screenshot अंदाज (pixel) |
| C | C | 1015, 440 | 22,100.00 | screenshot अंदाज (pixel) |

- B retracement (मोजलेले, याच anchors वरून): 35.3%
- Subdivisions: 5–3–5 आवश्यक — UNVERIFIED; C completion: UNVERIFIED
- Invalidation: 22,370.00 (ZIGZAG_ORIGIN (B must not move beyond the origin; rule reference))
- Provisional कारण: 5–3–5 subdivisions and C completion are not verified on a screenshot
- Guidelines (नियम नाहीत; पुस्तकात 'usually / almost always'): C_beyond_A_end = MET

| Wave | प्रकार | Ratio | Formula | भाव | Chart | स्थिती |
|---|---|---:|---|---:|---|---|
| C | C = r × A (B पासून) | 0.618 | C+r*(B-A) = 22,260.00 + 0.618×(22,200.00 − 22,370.00) | ≈ 22,154.94 | chart वर | TOUCHED |
| C | C = r × A (B पासून) | 1 | C+r*(B-A) = 22,260.00 + 1×(22,200.00 − 22,370.00) | ≈ 22,090.00 | chart वर | PENDING |
| C | C = r × A (B पासून) | 1.618 | C+r*(B-A) = 22,260.00 + 1.618×(22,200.00 − 22,370.00) | ≈ 21,984.94 | chart वर | PENDING |
| C | C = .618 × A, A च्या पलीकडे (VG p.273) | 0.618 | A_end + r*(A_end-Start) = 22,200.00 + 0.618×(22,200.00 − 22,370.00) | ≈ 22,094.94 | chart वर | PENDING |

- Parent context: Possible higher-degree Wave 4 — CONTEXT_ONLY (स्वतंत्र count नाही; anchors, validation किंवा projections नाहीत).

## Intraday प्लॅन

| बाजू | Timeframes (context → setup → execution) | Watch area | Trigger | Confirmed entry | SL | Targets | R:R | स्थिती |
|---|---|---|---:|---:|---:|---|---:|---|
| Buy | 1H/30m → 15m → 5m | — | — | — | — | — | — | WAIT (WATCH) |
| Sell | 1H/30m → 15m → 5m | ≈ 22,344.00–22,358.00 (potential supply zone, 15m) | — | — | — | — | — | WAIT (WATCH) |

- **Buy** · execution TF: 5m · अपुरा पुरावा: 1H/30m context, 5m execution evidence, Closed 5m OHLC for the break and the later retest, Visible Demand base and departure, Trade clearance (planned entry to verified opposing zone)
  - Trigger rule: Pullback into the watch area, then a closed 5m candle above the local lower high, then a LATER bullish 5m close on the retest of that same level.
  - Trigger: Pending: the 5m local lower high is not identifiable from a 15m screenshot
- **Sell** · execution TF: 5m · अपुरा पुरावा: 1H/30m context, 5m execution evidence, Closed 5m OHLC for the break and the later retest, Trade clearance (planned entry to verified opposing zone)
  - Trigger rule: Pullback into the watch area, then a closed 5m candle below the local higher low, then a LATER bearish 5m close on the retest of that same level.
  - Trigger: Pending: the 5m local higher low is not identifiable from a 15m screenshot

## Swing प्लॅन

| बाजू | Timeframes (context → setup → execution) | Watch area | Trigger | Confirmed entry | SL | Targets | R:R | स्थिती |
|---|---|---|---:|---:|---:|---|---:|---|
| Buy | Daily/4H → 1H | — | — | — | — | — | — | WAIT (WATCH) |
| Sell | Daily/4H → 1H | — | — | — | — | — | — | WAIT (WATCH) |

- **Buy** · execution TF: 1H · अपुरा पुरावा: Daily/4H context, 1H execution evidence, Closed 1H OHLC for the break and the later retest, Trade clearance (planned entry to verified opposing zone)
  - Trigger rule: Pullback into the watch area, then a closed 1H candle above the local lower high, then a LATER bullish 1H close on the retest of that same level.
  - Trigger: Pending: the 1H local lower high is not identifiable from a 15m screenshot
- **Sell** · execution TF: 1H · अपुरा पुरावा: Daily/4H context, 1H execution evidence, Closed 1H OHLC for the break and the later retest, Trade clearance (planned entry to verified opposing zone)
  - Trigger rule: Pullback into the watch area, then a closed 1H candle below the local higher low, then a LATER bearish 1H close on the retest of that same level.
  - Trigger: Pending: the 1H local higher low is not identifiable from a 15m screenshot

## 15m Chart References

हे फक्त 15m chart वरचे संदर्भ आहेत — trigger, entry किंवा Swing पातळी नाहीत.

| ID | संदर्भ | निवड नियम | Pixel (x, y) | भाव | भाव स्रोत |
|---|---|---|---|---:|---|
| R1 | Alternate zigzag B | Latest visible swing high (rightmost wick-verified high anchor) | 885, 280 | ≈ 22,260.00 | SCREENSHOT_ESTIMATE |
| R2 | Primary zigzag Start | Highest visible swing high (extreme wick-verified high anchor) | 215, 90 | ≈ 22,450.00 | SCREENSHOT_ESTIMATE |
| R3 | Primary zigzag C | Latest visible swing low (rightmost wick-verified low anchor); Lowest visible swing low (extreme wick-verified low anchor) | 1015, 440 | ≈ 22,100.00 | SCREENSHOT_ESTIMATE |

## Demand–Supply

| TF | प्रकार | Proximal | Distal | स्थिती | Role | पुरावा गुणवत्ता |
|---|---|---:|---:|---|---|---|
| 15m | Demand | ≈ 22,170.00 | ≈ 22,156.00 | BROKEN_BY_LAST_PRICE | POTENTIAL_RETEST_AREA | VISUAL: base candles + departure candle ink check; no OHLC, ATR or freshness |
| 15m | Supply | ≈ 22,344.00 | ≈ 22,358.00 | ACTIVE_POTENTIAL | Supply | VISUAL: base candles + departure candle ink check; no OHLC, ATR or freshness |

## Clearance

| प्लॅन | मोजणी आधार | Opposing zone | अंतर | Trade clearance |
|---|---|---|---:|---|
| Intraday Buy | visual distance from LAST_PRICE 22,120.00 | Potential Supply proximal (15m, visual) ≈ 22,344.00 | ≈ 224.00 (visual distance) | PENDING — Opposing zone is visual-only (no OHLC freshness) |
| Intraday Sell | — | — | — | PENDING — No active opposing Demand zone visible |
| Swing Buy | — | — | — | PENDING — Swing evidence unavailable on this chart |
| Swing Sell | — | — | — | PENDING — Swing evidence unavailable on this chart |

## पुष्टीचे नियम

- **Intraday Buy** · पात्र watch area मध्ये pullback, स्थानिक lower high वर बंद 5m break आणि नंतर त्याच पातळीवर bullish 5m retest close.
- **Intraday Sell** · पात्र watch area मध्ये pullback, स्थानिक higher low खाली बंद 5m break आणि नंतर त्याच पातळीवर bearish 5m retest close.
- **Swing Buy** · पात्र watch area मध्ये pullback, स्थानिक lower high वर बंद 1H break आणि नंतर त्याच पातळीवर bullish 1H retest close.
- **Swing Sell** · पात्र watch area मध्ये pullback, स्थानिक higher low खाली बंद 1H break आणि नंतर त्याच पातळीवर bearish 1H retest close.

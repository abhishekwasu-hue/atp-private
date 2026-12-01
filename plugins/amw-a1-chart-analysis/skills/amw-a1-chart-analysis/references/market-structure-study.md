# Elliott Wave आणि Demand–Supply
## AMW A1 चार्ट विश्लेषणासाठी अभ्यास-सारांश

### स्रोत आणि वाचनाची मर्यादा

मूळ पुस्तके `abhishekwasu-hue/trade-data` च्या `research/books/` मध्ये सापडली. या अभ्यासात GitHub वर उपलब्ध सविस्तर अभ्यास-टिपणे, संदर्भित पानांचे निर्देशांक, Trade मधील Elliott नियम आणि ATP private मधील पुस्तकाधारित Chart Reader सूचना वाचल्या. GitHub जोडणीतून मूळ PDF चे बायनरी वाचन शक्य झाले नाही. त्यामुळे खालील पानसंदर्भ निर्देशांक आणि टिपणांवर आधारित आहेत. चित्रातील किमती किंवा लेखकाचे उदाहरण स्वतंत्रपणे पडताळल्याचा दावा नाही.

| अभ्यासस्रोत | महत्त्वाचे संदर्भ | चार्टवरील उपयोग |
|---|---|---|
| Gorman आणि Kennedy, *Visual Guide to Elliott Wave Trading* | प्रकरण 1, Appendix A. PDF पृ. 28, 260–274. छापील क्रमांक आणि PDF क्रमांक वेगळे आहेत. | मुख्य व पर्यायी count, pattern rules, invalidation व Fibonacci projections |
| *Elliott Wave Theory* deck | स्लाइड 3–15 | motive/corrective रचना आणि pattern ओळख |
| Ryan Sanden, *Introduction to Elliott Wave & Fibonacci Spread Trading* | स्लाइड 23–31, 43–50, 72–104 | projection cluster, reversal आणि continuation वेगळे ओळखणे |
| Wayne Gorman, *Turning Points Using Fibonacci, Part 2* | PDF पानांच्या निर्देशांकातील Cocoa, Starbucks आणि EUR/USD उदाहरणे | स्वतंत्र price projections जवळ आल्यावर संभाव्य reaction area |
| MK Trading School, *Supply & Demand Strategy* | PDF पृ. 22–25, 33 | leg-in, base, leg-out व proximal/distal |
| *Supply and Demand 2024*, AceGazette संकलन | PDF पृ. 5–8, 11–16, 23–25, 27–41 | confirmed swing mapping, base mapping, zone retest, role reversal व compression |

[पुस्तकांची सूची](https://github.com/abhishekwasu-hue/trade-data/blob/main/research/books/README.md) · [अभ्यास-टिपणे](https://github.com/abhishekwasu-hue/trade-data/tree/main/research/books/notes) · [पाननिहाय निर्देशांक](https://github.com/abhishekwasu-hue/trade-data/tree/main/research/books/images)

### 1. Elliott Wave ने दिशा आणि रचनेचा टप्पा ठरवा

| रचना | पडताळणी | निर्णयात अर्थ |
|---|---|---|
| Standard impulse | Wave 2 ने wave 1 चा प्रारंभ ओलांडू नये. Wave 3 ही 1, 3, 5 मध्ये सर्वांत लहान नसावी. Wave 4 ने wave 1 च्या price territory मध्ये प्रवेश करू नये. | अपूर्ण wave 5 असताना अंतिम लांबीची तपासणी प्रलंबित दाखवा. वैध count सुद्धा entry trigger देत नाही. |
| Leading diagonal | Wave 1 किंवा zigzag च्या A मध्ये शोधा. Wedge geometry, overlap आणि अंतर्गत subdivision पाहा. | तीव्र pullback येऊ शकतो. एका wedge वरून trend reversal गृहीत धरू नका. |
| Ending diagonal | Wave 5 किंवा C मध्ये शोधा. Gorman–Kennedy मध्ये 3–3–3–3–3. | Exhaustion शक्य. रचनेच्या विरुद्ध दिशेचा closed-bar break आणि retest पडताळा. |
| Zigzag | 5–3–5. B ने A चा प्रारंभ ओलांडू नये. C साधारण A च्या टोकापलीकडे जाते. | A आणि C वेगळे मोजा. C=A हे संभाव्य मोजमाप. |
| Flat | 3–3–5. B साधारण A च्या किमान 90% परतते. Expanded मध्ये B प्रारंभापलीकडे आणि C, A च्या टोकापलीकडे. Running मध्ये B प्रारंभापलीकडे पण C, A च्या टोकापर्यंत पोहोचत नाही. | B चा नवीन high किंवा low एकट्याने trend बदल सिद्ध करत नाही. C अपूर्ण असेल तर subtype provisional. |
| Triangle | A–B–C–D–E, पाच corrective legs. साधारण wave 4 किंवा B. काही X किंवा अंतिम combination संदर्भही ग्राह्य. Standalone wave 2 म्हणून घेऊ नका. | Wave 4 आणि B या पर्यायी अर्थांनी दिशा बदलत असेल तर WAIT. |
| Combination | W–X–Y किंवा W–X–Y–X–Z. Triangle असल्यास शेवटच्या भागात. | खोली आणि subdivision दोन्ही पाहा. Price sideways असताना count जबरदस्तीने पूर्ण करू नका. |

Leading diagonal साठी Visual Guide स्वतःच 5–3–5–3–5 आणि 3–3–3–3–3 दोन्ही देते (VG p.234/265, p.250/281); Trade च्या project notes मध्ये 5–3–5–3–5 आहे. अशा chart ला एकच निर्विवाद label देण्याऐवजी वापरलेली पद्धत आणि पर्यायी count नमूद करा. Wave 2 जवळ 61.8%, wave 4 जवळ 38.2% आणि zigzag C=A किंवा 1.618×A ही मार्गदर्शक प्रमाणे आहेत. Pivot किंवा pattern चा invalidation Fibonacci ने बदलू नये. एकच swing वेगवेगळ्या मोजपट्ट्यांनी मोजून कृत्रिम confluence तयार करू नका.

[Visual Guide टिपणे](https://github.com/abhishekwasu-hue/trade-data/blob/main/research/books/notes/notes_VisualGuideEW.md) · [Trade चे Elliott नियम](https://github.com/abhishekwasu-hue/Trade/blob/main/docs/research/elliott_rules.md)

### 2. Demand–Supply ने स्थान आणि पुढील अडथळा ठरवा

- Demand म्हणजे DBR किंवा RBR. Supply म्हणजे RBD किंवा DBD. प्रत्येक zone साठी leg-in, त्या वेळचा base आणि किंमत स्पष्टपणे दूर नेणारा leg-out तपासा. Zone बनल्याचा वेळ आणि तो chart वर पडताळता आला तो वेळ नोंदवा.
- Demand मध्ये वरची सीमा proximal व खालची distal. Supply मध्ये खालची सीमा proximal व वरची distal. Base चे full range आणि wick/body ही दोन भिन्न plotting पद्धती आहेत. निवड नोंदवा आणि नंतर निकाल पाहून सीमा बदलू नका.
- MK च्या पद्धतीत leg body/range सुमारे किमान 75%, base body/range सुमारे कमाल 50% आणि base सहापेक्षा कमी candles ही उदाहरणार्थ निकष आहेत. AceGazette departure व base अधिक गुणात्मक पद्धतीने पाहते. हे ATP चे default thresholds म्हणून लागू करू नयेत.
- Fresh zone म्हणजे departure नंतर revisit नाही. Tested zone मध्ये revisit झाला आहे. Touch, wick penetration आणि distal पलीकडचा बंद भाव वेगळे नोंदवा. MK मध्ये distal पलीकडचा close म्हणजे zone violation. जुना zone तुटल्यावर उलट भूमिका स्वीकारण्याआधी दुसऱ्या बाजूकडून पहिला retest आणि reaction तपासा.
- जोरदार departure, कमी revisits, zone ची रुंदी, arrival, compression आणि HTF context नोंदवा. OHLC मधून संस्थात्मक pending orders प्रत्यक्ष सिद्ध होत नाहीत.
- Long साठी वरची जवळची active supply आणि short साठी खालची जवळची active demand आधी शोधा. त्या zone पर्यंतच्या जागेतच setup ची व्यवहार्यता तपासा. Zone coverage अपुरी असेल तर ‘clear’ असे दाखवू नका.

[MK टिपणे](https://github.com/abhishekwasu-hue/trade-data/blob/main/research/books/notes/MK_Supply_Demand_NOTES.md) · [AceGazette टिपणे](https://github.com/abhishekwasu-hue/trade-data/blob/main/research/books/notes/notes_Supply_and_Demand_2024.md)

### 3. AMW A1 साठी सुचवलेली चार्ट-विश्लेषण प्रक्रिया

हा भाग आपल्या pullback/retest पद्धतीसाठी synthesis आहे. MK मधील first-touch entry आणि पुस्तकातील spread उदाहरणे वेगळी ठेवा. ATP private मधील स्वतंत्र book view चे attribution टिकवा.

1. **इनपुट** — Instrument, spot की futures, exchange, वेळ व timezone, timeframe, closed candles आणि chart coverage लिहा. Intraday साठी 1H/30m context, 15m structure आणि RSI, 5m trigger ही सुचवलेली मांडणी आहे. यापैकी एखादा chart दिसत नसेल तर त्या पुराव्याची मर्यादा नोंदवा.
2. **दिशा** — Higher timeframe वर confirmed high/low वरून trend किंवा range ठरवा. Primary आणि प्रत्यक्षात संभवणारा alternate count द्या. दोन्हींची price invalidation स्पष्ट करा. दोन्ही विरुद्ध दिशा सुचवत असतील तर WAIT.
3. **स्थान** — Pullback कोणत्या active zone मध्ये येतो ते पहा. Valid demand/supply, Fibonacci cluster आणि पूर्वीची structure यांना स्वतंत्र evidence माना. Nearest opposing zone पर्यंतची मोकळी जागा दाखवा.
4. **ट्रिगर** — Bullish: demand कडे pullback, नंतर 5m वर स्थानिक lower-high वर बंद भाव, मग retest वर स्तर टिकून दिशात्मक close. Bearish: supply कडे pullback, स्थानिक higher-low खाली बंद भाव, मग retest वर स्तराच्या खाली दिशात्मक close. Break किंवा wick एकटाच पुरेसा नाही. 15m confirmed RSI divergence उपलब्ध असल्यास पूरक evidence म्हणून नोंदवा. त्याची अनिवार्यता strategy setting वर अवलंबून राहील.
5. **निर्णय** — `SETUP_CONFIRMED`, `WAIT`, `INVALIDATED` किंवा `NO_SETUP` यापैकी एक. A1 label साठी स्पष्ट दिशा, पात्र zone, प्रत्यक्ष retest confirmation, वाचता येणारे invalidation आणि पुढील अडथळ्यापर्यंत पुरेशी जागा आवश्यक. स्पष्ट किंमत दिसत नसेल तर भाव अंदाजाने देऊ नका. Spot index वरील setup वरून option spread ची premium, fill किंवा profitability काढू नका.
6. **पुनरुत्पादन** — Chart timestamp, pivots माहीत झाल्याची candle, zone boundaries, opposing zone, trigger close आणि मग निर्णय नोंदवा. Replay करताना पुढील candles लपवा. नंतर आलेल्या माहितीने मूळ निर्णय बदलू नका. परिणाम स्वतंत्रपणे मोजा.

| चार्टवरील परिस्थिती | अपेक्षित निकाल |
|---|---|
| Demand ला touch, पण structure break/retest नाही | WAIT |
| Bullish आणि bearish counts दोन्ही संभवतात आणि दिशा जुळत नाही | WAIT |
| Fine timeframe वर trigger दिसतो, पण जवळच active HTF opposing zone | WAIT किंवा NO_SETUP, कारण आणि clearance दाखवा |
| Frozen invalidation पातळी विद्यमान नियमांनुसार भेदली | INVALIDATED |
| HTF chart, OHLC किंवा price axis अपुरा | आवश्यक पुरावा दिसेपर्यंत WAIT |
| बंद bar वर पुष्टी झालेला pullback आणि retest, दोन्ही दिशांसाठी समान तपासणी | SETUP_CONFIRMED, सर्व पुरावे जोडून |

**Skill चा अपेक्षित आउटपुट** — Instrument आणि as-of → HTF structure → primary/alternate count → active zone boundaries आणि freshness → next opposing zone → retest/RSI evidence → invalidation → निर्णय आणि तो बदलण्यासाठी आवश्यक पुढील closed-bar पुरावा.

**पडताळणी** — Expanded flat विरुद्ध Zigzag, leading विरुद्ध ending diagonal, zone wick विरुद्ध close violation, failed retest, missing HTF, आणि bullish/bearish mirrored charts वापरा. Chronological replay मध्ये confirmed, rejected आणि missed setups वेगळे नोंदवा. या अभ्यासातून कोणतीही win rate किंवा validated edge मोजलेली नाही.

[ATP private book-view सूचना](https://github.com/abhishekwasu-hue/atp-private/blob/main/atp_private/chart_reader/prompts/system_book_v1.md)

## v0.5.0 — पुस्तकांशी पडताळलेले Elliott नियम (PDF मजकुरावरून)

- **Rule vs guideline:** पुस्तकात "never / cannot / always" = rule (count FAIL). "usually / almost always" = guideline: तो count कधीच FAIL करत नाही, फक्त MET / DEVIATES / NOT_YET म्हणून दाखवतो.
- **Diagonal मधील wave 4 overlap:** wave 4 "almost always" wave 1 च्या territory मध्ये येतो (VG p.265) → guideline.
- **Flat B:** B "usually" A च्या किमान 90% परततो (VG p.267) → guideline. Flat मध्ये A आणि B कधीच triangle नसतात (VG p.267) → rule (subwave forms दिल्यास).
- **Zigzag B:** B कधीच A च्या start पलीकडे जात नाही (VG p.267) → rule. C "almost always" A च्या end पलीकडे जातो; नाही गेला तर truncated C (VG p.267) → guideline.
- **Barrier triangle:** B-D line horizontal (D ≈ B) असते (VG p.270). A-C line horizontal असलेला converging triangle हा contracting triangle आहे.
- **Double zigzag:** X, W च्या start पलीकडे जाऊ शकत नाही (VG p.73) → rule.
- **Wave 5 चा cap:** wave 3 < wave 1 असेल तर wave 5, wave 3 पेक्षा मोठी होऊ शकत नाही (VG p.32 + rule 2). Wave 5 ने तो ओलांडताच count FAIL होतो, count पूर्ण झालेला नसला तरी.
- **Wave 5 projection, स्रोतानुसार वेगळे (एकत्र कधीच नाही):**
  - VG p.272: wave 4 च्या end पासून .618 / .382 × net 1–3 अंतर.
  - Sanden p31: wave 4 च्या end पासून = wave 1.
  - Plugin चे जुने "r × wave 3" कोणत्याही पुस्तकात नाही, म्हणून काढले.
- **Wave 4 projection invalidation:** wave 1 चा end (rule 3, VG p.262).
- **Zigzag मधील B चा band, B च्या form प्रमाणे (VG Fig. A.21, p.272):**
  - zigzag 50–79%;
  - triangle 38–50%;
  - running triangle 10–40%;
  - flat 38–79%;
  - combination 38–50%.
- **अतिरिक्त conditional पातळ्या (VG p.273-274):**
  - C = .618 × A, A च्या पलीकडे;
  - expanded flat मध्ये B = 1.236 / 1.382 × A.
- **RSI at anchors (EW-12):** impulse मध्ये P3 विरुद्ध P5 आणि zigzag/flat मध्ये A विरुद्ध C च्या end वरचा RSI. हा फक्त पुरावा आहे; तो count किंवा gate बदलत नाही.
- **"Wave 4 should not enter wave 2 territory" (VG p.262 strong guideline):** याच degree वर wave 2 चा range wave 1 च्या territory मध्येच असतो, म्हणून rule 3 तो आधीच तपासतो. Lower-degree अर्थासाठी subwave count लागतो; म्हणून वेगळी तपासणी जोडलेली नाही.
- **पुस्तकांमधील मतभेद** (Wave 2/4 ची खोली, wave 5 target, C ने A ओलांडणे "must" की "almost always"): दोन्ही बाजू trade-data `research/amw_a1/2026-12-01_books_backtest/PLAN.md` §5 मध्ये. Plugin यापैकी कोणतीही बाजू निवडत नाही.


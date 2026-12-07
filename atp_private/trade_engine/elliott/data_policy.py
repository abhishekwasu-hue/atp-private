"""
elliott/data_policy.py
----------------------
🎓 कोणता काळ कशासाठी वापरता येतो — एकाच ठिकाणी, म्हणजे कुठलंही script चुकून sealed holdout उघडत नाही.

  Abhi (owner order, holdout 2022-2024): sealed HOLDOUT फक्त 2022-01-01 → 2024-12-31. उर्वरित सगळ्या डेटावरून lock काढला —
  holdout बाहेरचा प्रत्येक काळ प्रत्येक purpose साठी खुला. खालची नावं (IS / VAL / CONTAMINATED / ILLUSTRATION) आता फक्त माहिती
  (कुठला काळ कसा ओळखायचा) — कुठलाही नकार फक्त HOLDOUT साठी.

  PRE_IS        → 2014-12-31
  IS            2015-01-01 → 2021-12-31
  HOLDOUT       2022-01-01 → 2024-12-31   sealed — फक्त अंतिम holdout चाचणीसाठी
  VAL           2025-01-01 → 2026-06-30   (holdout नंतरचा खुला काळ)
  CONTAMINATED  2026-07-01 → 2026-10-08   golden-file काळ (Abhi चे screenshots) — आता खुला, नाव फक्त ओळखीसाठी
  ILLUSTRATION  2026-10-09 → पुढे         annotation सराव काळ — आता खुला, नाव फक्त ओळखीसाठी
"""
import datetime as dt

import pandas as pd

IS_START = pd.Timestamp("2015-01-01")
IS_END = pd.Timestamp("2021-12-31 23:59:59")
VAL_START = pd.Timestamp("2025-01-01")
VAL_END = pd.Timestamp("2026-06-30 23:59:59")
HOLDOUT_START = pd.Timestamp("2022-01-01")
HOLDOUT_END = pd.Timestamp("2024-12-31 23:59:59")
CONTAMINATED_START = pd.Timestamp("2026-07-01")
CONTAMINATED_END = pd.Timestamp("2026-10-08 23:59:59")
# सीमा नेहमी exclusive (`< पुढचा दिवस`) — sub-second/तास कुठलाही असला तरी period() आणि check_range() एकच उत्तर देतात
_VAL_END_X = pd.Timestamp("2026-07-01")
_HOLDOUT_END_X = pd.Timestamp("2025-01-01")
HOLDOUT_END_EXCL = _HOLDOUT_END_X                       # holdout चा शेवट (exclusive) — बाहेरच्या modules साठी
_IS_END_X = pd.Timestamp("2022-01-01")
_CONT_END_X = pd.Timestamp("2026-10-09")

PURPOSES = ("research", "golden", "annotation")
ILLUSTRATION_START = _CONT_END_X                          # CONTAMINATED नंतरचा पहिला दिवस ⇒ open-ended
GOLDEN_LIKE = ("golden", "annotation")                    # (जुनं नाव; आता CONTAMINATED सगळ्यांना खुला)
ILLUSTRATION_ONLY = ("annotation",)                       # (जुनं नाव; आता ILLUSTRATION सगळ्यांना खुला)


class HoldoutError(RuntimeError):
    """Sealed holdout (किंवा चुकीच्या कारणासाठी contaminated काळ) वापरण्याचा प्रयत्न."""


def period(ts):
    """एका वेळेचा काळ: "PRE_IS" / "IS" / "HOLDOUT" / "VAL" / "CONTAMINATED" / "ILLUSTRATION"."""
    t = pd.Timestamp(ts)
    if t < IS_START:
        return "PRE_IS"
    if t < _IS_END_X:
        return "IS"
    if t < _HOLDOUT_END_X:
        return "HOLDOUT"
    if t < CONTAMINATED_START:
        return "VAL"
    if t < _CONT_END_X:
        return "CONTAMINATED"
    return "ILLUSTRATION"


def allowed(ts, purpose="research"):
    """HOLDOUT (2022-01-01 → 2024-12-31) ⇒ कधीच नाही; बाकी प्रत्येक काळ प्रत्येक purpose साठी खुला (Abhi)."""
    if purpose not in PURPOSES:
        raise ValueError(f"purpose {purpose!r} — {PURPOSES} पैकी हवा")
    return period(ts) != "HOLDOUT"


def check_range(start, end, purpose="research"):
    """[start, end] पूर्ण श्रेणी परवानगीत आहे का; नसेल तर HoldoutError (कुठला भाग का नाकारला ते सांगून)."""
    s, e = pd.Timestamp(start), pd.Timestamp(end)
    if e < s:
        raise ValueError("end < start")
    if purpose not in PURPOSES:
        raise ValueError(f"purpose {purpose!r} — {PURPOSES} पैकी हवा")
    if s < _HOLDOUT_END_X and e >= HOLDOUT_START:
        raise HoldoutError(f"{s.date()}→{e.date()} sealed HOLDOUT ला छेदतो ({HOLDOUT_START.date()} → "
                           f"{HOLDOUT_END.date()}) — परवानगी नाही")
    return True


def filter_allowed(df, purpose="research", col="timestamp"):
    """DataFrame मधून परवानगी नसलेल्या ओळी काढतो (वापरापूर्वी शेवटचा पहारा)."""
    ts = pd.to_datetime(df[col])
    if purpose not in PURPOSES:
        raise ValueError(f"purpose {purpose!r} — {PURPOSES} पैकी हवा")
    keep = (ts < HOLDOUT_START) | (ts >= _HOLDOUT_END_X)
    return df[keep.to_numpy()].reset_index(drop=True)


HOLDOUT_FILES = set()
# Abhi (holdout 2022-2024): no file is holdout-only any more. `nifty50_daily_extension.parquet` (2024-03-28 → 2026-08-20) is read
# like any file: load_parquet / filter_allowed drop only its 2024 (HOLDOUT) rows. Before: M56 O2 (D4) refused the whole file.
# Q33 (unchanged): the live NIFTY Daily is NOT filtered — owner decision Q33 (docs/archive/OPEN_QUESTIONS_CLOSED.md: "engine पूर्ण
#   history वर (warm-up); NIFTY holdout तारखांचा output नाही"; Q39 / Q40): holdout Daily candles are warm-up input only (trend /
#   protected state); no holdout date reaches an output (history.sealed_fn). Live NIFTY 15M / 5M / 1m are filtered (engine3_live).


def load_parquet(path, purpose="research", col="timestamp"):
    """Elliott / research loader: holdout-only files वाचायलाच नकार (HoldoutError), बाकी वाचून filter_allowed (F11)."""
    import os
    if os.path.basename(str(path)) in HOLDOUT_FILES:
        raise HoldoutError(f"{os.path.basename(str(path))} हा sealed holdout काळ आहे — elliott/research मध्ये वाचायचा नाही")
    return filter_allowed(pd.read_parquet(path), purpose, col)


def final_holdout_mask(ts):
    """अंतिम holdout चाचणीसाठी वापरायच्या वेळा: फक्त HOLDOUT (2022-01-01 → 2024-12-31)."""
    t = pd.to_datetime(pd.Series(ts))
    return ((t >= HOLDOUT_START) & (t < _HOLDOUT_END_X)).to_numpy()


def default_download_ranges():
    """VPS वर डाउनलोड करायच्या श्रेणी: holdout बाहेरचा सगळा काळ (weekly options 2019 पासून, थोडा आधीचा भाग पडताळणीसाठी)."""
    return [(dt.date(2018, 12, 1), (HOLDOUT_START - pd.Timedelta(days=1)).date(), "research"),
            (_HOLDOUT_END_X.date(), CONTAMINATED_END.date(), "research")]

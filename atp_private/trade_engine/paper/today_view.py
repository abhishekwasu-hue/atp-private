"""paper/today_view.py — M53 MS-7: today's closed PAPER trades from the paper journal (read-only, all symbols). Plain data logic (no
streamlit) so it is testable; the pages only render the rows. Display only — no trading decision uses this."""
import pandas as pd

from . import journal as PJ

COLUMNS = ["वेळ", "Symbol", "Strategy", "निकाल ₹", "कारण", "Mode"]


def _strategy_words(r):
    from .watch import bot_label
    try:
        name = bot_label(r.get("bot"), r.get("signal_source"))
    except Exception:                                                    # noqa: BLE001
        name = str(r.get("bot") or "")
    strat = str(r.get("strategy") or "").replace("_", " ").title()
    return f"{name} · {strat}" if strat else name


def today_closed_rows(day, path=None):
    """Closed PAPER journal rows whose exit_time falls on `day` (YYYY-MM-DD or date), newest first. Dry-run rows are left out. Never raises
    (⇒ [])."""
    from .watch import reason_words
    d = str(day)[:10]
    try:
        raw = PJ.rows(path=path)
    except Exception:                                                    # noqa: BLE001
        return []
    out = []
    for r in raw:
        if not r.get("exit_time") or str(r["exit_time"])[:10] != d or r.get("dry_run"):
            continue
        net = r.get("net_pnl")
        if net is None:
            net = r.get("gross_pnl") or 0.0
        out.append({"वेळ": str(r["exit_time"])[11:16], "Symbol": r.get("symbol") or "", "Strategy": _strategy_words(r),
                    "निकाल ₹": f"{float(net):+,.0f}", "कारण": reason_words(r.get("exit_reason")), "Mode": "PAPER",
                    "_t": str(r["exit_time"])})
    out.sort(key=lambda x: x["_t"], reverse=True)
    for x in out:
        del x["_t"]
    return out


def today_closed_frame(day, path=None):
    return pd.DataFrame(today_closed_rows(day, path), columns=COLUMNS)


def render(st, day, now=None):
    """Streamlit block: today's PAPER closes + 'last refreshed HH:MM'. Never raises."""
    try:
        df = today_closed_frame(day)
        stamp = pd.Timestamp(now or pd.Timestamp.now()).strftime("%H:%M")
        st.markdown("**📁 आज बंद झालेले PAPER ट्रेड्स (सर्व symbols)**")
        st.caption(f"शेवटचं रिफ्रेश: {stamp}")
        if df.empty:
            st.info("आज अजून एकही PAPER ट्रेड बंद झालेला नाही.")
        else:
            st.dataframe(df, width="stretch", hide_index=True)
    except Exception:                                                    # noqa: BLE001
        pass

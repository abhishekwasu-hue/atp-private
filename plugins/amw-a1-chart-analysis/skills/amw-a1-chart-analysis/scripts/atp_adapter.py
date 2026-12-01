"""Bridge to an existing ATP checkout installed on PYTHONPATH."""
from market import Zone


def atp_zones(bars, values):
    import pandas as pd
    from app.price_action.sd_zones import sd_series, settings_from

    settings = settings_from(values)
    frame = pd.DataFrame(
        [(b.open,b.high,b.low,b.close) for b in bars],
        columns=["open","high","low","close"],
        index=pd.to_datetime([b.t for b in bars],unit="s",utc=True),
    )
    for z in sd_series(frame,settings).zones:
        base = tuple(b.t for b in bars[z.base_start:z.base_end+1])
        yield Zone(
            side=1 if z.side=="demand" else -1,
            low=min(z.distal,z.proximal),
            high=max(z.distal,z.proximal),
            formed=base[0] if base else bars[z.formed].t,
            confirmed=bars[z.formed].t,
            pattern=z.formation,plotting=f"ATP:{settings.edge}",
            leg_in=bars[z.leg_in].t if z.leg_in>=0 else None,base=base,
        )

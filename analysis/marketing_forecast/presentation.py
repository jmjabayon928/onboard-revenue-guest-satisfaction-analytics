"""Small notebook presentation helpers; no additional plotting dependency."""
from html import escape

from IPython.display import HTML, display


def bars(frame, label, value, heading):
    """Signed horizontal bars with a zero line, including negative margin."""
    values = frame[[label, value]].dropna().copy()
    if values.empty:
        display(HTML("<p>No supported estimates in this scope.</p>"))
        return
    scale = max(abs(float(x)) for x in values[value]) or 1
    chunks = [f"<h3>{escape(heading)}</h3>"]
    for name, amount in values.itertuples(index=False, name=None):
        n = float(amount)
        width = 48 * abs(n) / scale
        left = 50 if n >= 0 else 50 - width
        color = "#137b82" if n >= 0 else "#b34c45"
        chunks.append(
            f"<div>{escape(str(name))}: {n:,.2f}</div>"
            '<div style="position:relative;height:15px;background:#eef2f5">'
            '<span style="position:absolute;left:50%;height:15px;border-left:1px solid #444">'
            '</span>'
            f'<span style="position:absolute;left:{left}%;width:{width}%;'
            f'height:15px;background:{color}"></span></div>'
        )
    display(HTML("".join(chunks)))


def trend(frame, x, y, heading):
    data = frame[[x, y]].dropna()
    if data.empty:
        return
    values = data[y].astype(float).tolist()
    lo, hi = min(values), max(values)
    coordinates = " ".join(
        f"{30 + 600 * i / max(1, len(values) - 1):.1f},"
        f"{165 - 125 * (v - lo) / (hi - lo or 1):.1f}"
        for i, v in enumerate(values)
    )
    display(HTML(
        f"<h3>{escape(heading)}</h3>"
        '<svg viewBox="0 0 660 200" width="100%" role="img">'
        f'<polyline points="{coordinates}" fill="none" stroke="#137b82" stroke-width="3"/>'
        f'<text x="30" y="20">{hi:,.2f}</text><text x="30" y="185">{lo:,.2f}</text>'
        f'<text x="30" y="198">{escape(str(data[x].iloc[0]))}</text>'
        f'<text x="550" y="198">{escape(str(data[x].iloc[-1]))}</text></svg>'
    ))


def forecast_panel(history, outlook, heading):
    """Observed monthly revenue and conditional scenario with supported bands."""
    actual = history[["month", "net_revenue"]].dropna().tail(12)
    future = outlook[["month", "forecast_revenue", "lower", "upper"]].dropna(
        subset=["month", "forecast_revenue"]
    )
    if future.empty:
        display(HTML("<p>Forecast unavailable for this ship.</p>"))
        return
    past = actual.net_revenue.astype(float).tolist()
    points = future.forecast_revenue.astype(float).tolist()
    has_bounds = future[["lower", "upper"]].notna().all().all()
    low = future.lower.astype(float).tolist() if has_bounds else []
    high = future.upper.astype(float).tolist() if has_bounds else []
    values = past + points + low + high
    ymin, ymax = min(values), max(values)
    n = len(past) + len(points)

    def x(i):
        return 55 + 575 * i / max(n - 1, 1)

    def y(v):
        return 180 - 145 * (v - ymin) / (ymax - ymin or 1)

    def coords(sequence, start):
        return " ".join(f"{x(i + start):.1f},{y(v):.1f}" for i, v in enumerate(sequence))

    band = ""
    if has_bounds:
        vertices = coords(high, len(past)) + " " + " ".join(
            f"{x(len(past) + i):.1f},{y(low[i]):.1f}" for i in reversed(range(len(low)))
        )
        band = f'<polygon points="{vertices}" fill="#bfdee1" opacity=".8"/>'
    scenario = past[-1:] + points if past else points
    start = len(past) - 1 if past else 0
    first = actual.month.iloc[0] if len(actual) else future.month.iloc[0]
    display(HTML(
        f"<h3>{escape(heading)}</h3>"
        '<svg viewBox="0 0 680 230" width="100%" role="img">'
        f'<title>{escape(heading)}; solid actual, dashed forecast, shaded uncertainty</title>'
        f'{band}<polyline points="{coords(past, 0)}" stroke="#304861" stroke-width="3" fill="none"/>'
        f'<polyline points="{coords(scenario, start)}" stroke="#137b82" stroke-width="3" '
        'stroke-dasharray="6 4" fill="none"/>'
        f'<text x="5" y="18">{ymax:,.0f} USD</text>'
        f'<text x="5" y="199">{ymin:,.0f}</text>'
        f'<text x="55" y="220">{escape(str(first))}</text>'
        f'<text x="570" y="220">{escape(str(future.month.iloc[-1]))}</text></svg>'
        '<p>Solid: actual service revenue. Dashed: conditional forecast. '
        'Shading (when available): empirical error band; not guaranteed coverage.</p>'
    ))

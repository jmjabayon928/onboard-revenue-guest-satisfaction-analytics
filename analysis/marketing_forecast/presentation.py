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

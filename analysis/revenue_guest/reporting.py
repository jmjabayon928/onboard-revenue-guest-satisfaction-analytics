"""Presentation and export helpers shared by the two commercial notebooks."""

from html import escape
from statistics import median

import numpy as np
import pandas as pd
from IPython.display import HTML, Markdown, display

from analysis.common import write_results

SEGMENTS = ("embark_loyalty_tier_key", "cabin_category_key", "party_type_key", "channel_key")


def groups(frame, keys):
    if not keys:
        yield {}, frame
        return
    grouper = keys[0] if len(keys) == 1 else list(keys)
    for value, block in frame.groupby(grouper, dropna=False, sort=True, observed=True):
        values = (value,) if len(keys) == 1 else value
        yield dict(zip(keys, values)), block


def total(series):
    """Preserve exact Decimal money; return None if every input is missing."""
    values = series.dropna().tolist()
    return sum(values) if values else None


def middle(series):
    values = series.dropna().tolist()
    return median(values) if values else None


def publish(context, prefix, name, data, *, grain=None, scope=None, show=True):
    frame = data.copy() if isinstance(data, pd.DataFrame) else pd.DataFrame(data)
    if grain is not None:
        frame["grain"] = grain
    if scope is not None:
        frame["filter_scope"] = scope
    if "ship_key" not in frame:
        frame["ship_key"] = None  # Fleet-only results must be suppressed under ship RLS.
    write_results(frame, f"{prefix}_{name}", context=context)
    if show:
        display(frame.head(24))
    return frame


def bars(frame, label, value, *, title, unit="", limit=14):
    """Accessible, zero-baseline SVG/HTML bars without adding plotting dependencies."""
    data = frame[[label, value]].dropna().head(limit)
    if data.empty:
        display(HTML(f"<p><b>{escape(title)}</b>: unsupported or no observations.</p>"))
        return
    numbers = data[value].astype(float).to_numpy()
    finite = np.isfinite(numbers)
    data, numbers = data.loc[finite], numbers[finite]
    if not len(numbers):
        return
    low, high = min(0, numbers.min()), max(0, numbers.max())
    span = high - low or 1
    width, x0 = 400, 190
    zero = x0 + (0 - low) * width / span
    height = 52 + len(numbers) * 31
    parts = [f'<svg viewBox="0 0 720 {height}" role="img" '
             f'aria-label="{escape(title, quote=True)}" style="max-width:720px;width:100%">',
             '<rect width="100%" height="100%" fill="#ffffff"/>',
             f'<text x="8" y="21" font-size="16" font-weight="bold" fill="#18354a">'
             f'{escape(title)}</text>',
             f'<line x1="{zero}" x2="{zero}" y1="32" y2="{height - 12}" stroke="#8b98a5"/>']
    for i, (name, number) in enumerate(zip(data[label], numbers)):
        y = 36 + i * 31
        end = x0 + (number - low) * width / span
        parts.extend([
            f'<text x="8" y="{y + 14}" font-size="12" fill="#20374a">'
            f'{escape(str(name)[:25])}</text>',
            f'<rect x="{min(end, zero)}" y="{y}" width="{abs(end - zero)}" height="19" '
            f'fill="{"#1b7884" if number >= 0 else "#9d5945"}"/>',
            f'<text x="600" y="{y + 14}" font-size="12" fill="#20374a">'
            f'{number:,.2f} {escape(unit)}</text>',
        ])
    parts.append("</svg>")
    display(HTML("".join(parts) + "<small>Synthetic data — fictional company.</small>"))


def labels(context):
    """Lookup tables are separate, never joined to facts in a way that multiplies rows."""
    from analysis.common import read_frame

    tables = {
        "ship_key": ("dim_ship", "ship_id"),
        "revenue_center_key": ("dim_revenue_center", "revenue_center"),
        "embark_loyalty_tier_key": ("dim_loyalty_tier", "loyalty_tier"),
        "cabin_category_key": ("dim_cabin_category", "cabin_category"),
        "party_type_key": ("dim_party_type", "party_type"),
        "channel_key": ("dim_channel", "channel"),
        "venue_key": ("mart_venue_labels", "venue_name"),
        "product_key": ("mart_product_labels", "product_name"),
    }
    result = {}
    for key, (relation, column) in tables.items():
        original = "loyalty_tier_key" if key == "embark_loyalty_tier_key" else key
        frame = read_frame(f"select {original}, {column} from marts.{relation}", context=context)
        if frame[original].duplicated().any():
            raise ValueError(f"Nonunique presentation key: {relation}")
        result[key] = dict(zip(frame[original], frame[column]))
    return result

def trend(frame, x, y, series, *, title, unit=""):
    """Monthly small-multiple lines, retaining gaps rather than interpolating them."""
    data = frame[[x, y, series]].copy()
    data[y] = pd.to_numeric(data[y], errors="coerce")
    data = data[data[x].notna() & data[series].notna()]
    dates = sorted(data[x].unique())
    if not dates or data[y].notna().sum() == 0:
        display(HTML(f"<p><b>{escape(title)}</b>: unsupported or no observations.</p>"))
        return
    ymin, ymax = min(0.0, float(data[y].min())), max(0.0, float(data[y].max()))
    span = ymax - ymin or 1
    palette = ("#176c80", "#bb7346", "#705b9e", "#52744a")
    left, top, width, height = 115, 42, 570, 180
    position = {key: left + width * i / max(1, len(dates) - 1)
                for i, key in enumerate(dates)}
    parts = ['<svg viewBox="0 0 720 280" role="img" style="max-width:720px;width:100%" '
             f'aria-label="{escape(title, quote=True)}">',
             '<rect width="100%" height="100%" fill="white"/>',
             f'<text x="10" y="24" font-size="16" font-weight="bold" fill="#18354a">'
             f'{escape(title)}</text>']
    for tick in np.linspace(ymin, ymax, 5):
        py = top + height * (ymax - tick) / span
        parts.append(f'<line x1="{left}" x2="{left + width}" y1="{py}" y2="{py}" '
                     'stroke="#d9e0e6"/>')
        parts.append(f'<text x="4" y="{py + 4}" font-size="10" fill="#20374a">'
                     f'{tick:,.1f} {escape(unit)}</text>')
    for i, (label, block) in enumerate(data.groupby(series, sort=True)):
        color = palette[i % len(palette)]
        lookup = dict(zip(block[x], block[y]))
        points = []
        for key in dates:
            value = lookup.get(key, np.nan)
            if pd.isna(value):
                if points:
                    parts.append(f'<polyline points="{" ".join(points)}" fill="none" '
                                 f'stroke="{color}" stroke-width="2.5"/>')
                    points = []
                continue
            px, py = position[key], top + height * (ymax - float(value)) / span
            points.append(f"{px},{py}")
            parts.append(f'<circle cx="{px}" cy="{py}" r="2.2" fill="{color}"/>')
        if points:
            parts.append(f'<polyline points="{" ".join(points)}" fill="none" '
                         f'stroke="{color}" stroke-width="2.5"/>')
        parts.append(f'<text x="{left + 145 * (i % 4)}" y="{258 + 13 * (i // 4)}" '
                     f'font-size="11" fill="{color}">{escape(str(label))}</text>')
    for key in dates[::max(1, len(dates) // 6)]:
        parts.append(f'<text x="{position[key]}" y="241" font-size="10" text-anchor="middle" '
                     f'fill="#20374a">{escape(str(key))}</text>')
    parts.append("</svg>")
    display(HTML("".join(parts) + "<small>Synthetic data — fictional company.</small>"))


def named(frame, key, lookup, *, label="label"):
    result = frame.copy()
    result[label] = result[key].map(lookup).fillna(result[key])
    return result


def format_estimate(value, unit):
    if value is None or pd.isna(value):
        return "unsupported"
    if unit == "fraction":
        return f"{float(value):.1%}"
    if unit.startswith("USD"):
        return f"${float(value):,.2f}" + (unit[3:] if unit != "USD" else "")
    return f"{float(value):,.2f} {unit}"


def interpret_metric(frame, name, *, title, direction=False):
    """Render observed values, not a predetermined success claim."""
    selected = frame[frame.metric_id == name]
    if selected.empty or selected.iloc[0].status != "observed":
        display(Markdown(f"**{title}:** unsupported at the selected grain."))
        return
    row = selected.iloc[0]
    value = format_estimate(row.point_estimate, row.unit)
    message = f"**{title}:** {value}."
    if pd.notna(row.ci_lower) and pd.notna(row.ci_upper):
        lower = format_estimate(row.ci_lower, row.unit)
        upper = format_estimate(row.ci_upper, row.unit)
        message += f" 95% interval: {lower} to {upper}."
        if direction:
            message += (" The interval includes zero." if row.ci_lower <= 0 <= row.ci_upper
                        else " The interval excludes zero in this fitted comparison.")
    if row.limitations:
        message += f" {row.limitations}"
    display(Markdown(message))

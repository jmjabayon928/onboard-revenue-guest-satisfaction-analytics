"""Presentation and export helpers shared by the two commercial notebooks."""

from html import escape
from statistics import median

import numpy as np
import pandas as pd
from IPython.display import HTML, display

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

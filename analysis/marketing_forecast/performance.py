"""Compact analytical frames and bounded, whole-cluster resampling."""
from decimal import Decimal

import numpy as np
import pandas as pd

CATEGORY_COLUMNS = (
    "ship_key", "promotion_key", "campaign_key", "instance_id", "evaluation_unit_id",
    "sailing_key", "guest_key", "arm", "assignment_method", "assignment_unit",
    "itinerary_id", "season_group", "day_type", "component_id", "component_type", "effect_code",
)
COUNT_COLUMNS = ("eligible_guests", "weekday", "local_start_hour", "paid_receipts",
                 "paid_purchases", "paid_bookings", "discounted_sales", "off_rate_sales")
FLAG_COLUMNS = ("window_attribution_complete", "measurement_complete", "design_window_valid")
DECIMAL_COLUMNS = ("paid_units", "net_revenue", "observed_net_revenue", "observed_margin",
                   "declared_discount_rate")
BOOTSTRAP_CELLS = 1_000_000


def compact(frame):
    """Preserve exact Decimal amounts and nullable evidence; compress identity columns."""
    for name in CATEGORY_COLUMNS:
        if name in frame:
            frame[name] = frame[name].astype("category")
    # Sparse financial outcomes and declared rates often repeat exact values.
    # Compress only low-cardinality columns, without a float conversion.
    for name in DECIMAL_COLUMNS:
        if name in frame:
            encoded = pd.Categorical(frame[name])
            if len(encoded.categories) <= max(1, len(frame) // 4):
                frame[name] = encoded
    for name in COUNT_COLUMNS:
        if name in frame:
            frame[name] = frame[name].astype("Int64")
    for name in FLAG_COLUMNS:
        if name in frame:
            frame[name] = frame[name].eq(True).fillna(False).astype(bool)
    if "capacity_adequate" in frame:
        frame["capacity_adequate"] = frame.capacity_adequate.astype("boolean")
    # Detach remaining object columns from the original all-object backing block.
    return frame.copy(deep=True)


def concat_compact(parts):
    if len(parts) == 1:
        return parts[0]
    # Use shared categories before concatenation, including stable guest identity.
    for name in (*CATEGORY_COLUMNS, *DECIMAL_COLUMNS):
        if name not in parts[0]:
            continue
        encoded = [isinstance(p[name].dtype, pd.CategoricalDtype) for p in parts]
        if all(encoded):
            arrays = [p[name].array for p in parts if len(p[name].cat.categories)]
            if arrays and all(a.categories.dtype == arrays[0].categories.dtype for a in arrays):
                categories = pd.api.types.union_categoricals(arrays, sort_categories=True).categories
            elif not arrays:
                categories = parts[0][name].cat.categories
            else:
                for p in parts:
                    p[name] = p[name].astype(object)
                continue
            for p in parts:
                p[name] = p[name].cat.set_categories(categories)
        elif any(encoded):
            # A high-cardinality partition can remain object-backed.
            for p, is_encoded in zip(parts, encoded, strict=True):
                if is_encoded:
                    p[name] = p[name].astype(object)
    return pd.concat(parts, ignore_index=True)


def scope_groups(frame, columns):
    """Do not retain lists of materialized ship and fleet DataFrames."""
    keys_frame = frame[columns].drop_duplicates().sort_values(columns)
    for keys in keys_frame.itertuples(index=False, name=None):
        if len(keys_frame) == 1:
            yield keys, frame
            continue
        mask = np.ones(len(frame), dtype=bool)
        for name, value in zip(columns, keys, strict=True):
            mask &= (frame[name].isna() if pd.isna(value) else
                     frame[name].eq(value).fillna(False)).to_numpy(bool)
        yield keys, frame.loc[mask]


def stratum_codes(frame, strata):
    if "_stratum_code" in frame:
        return frame._stratum_code.to_numpy(dtype=np.int64)
    return frame.groupby(strata, dropna=False, observed=True).ngroup().to_numpy(np.int64)


def match(frame, strata):
    """Integer stratum membership replaces repeated wide-key merges."""
    frame = frame.copy(deep=False)
    frame["instance_scope"] = frame.instance_id.astype(object).where(
        frame.assignment_unit.eq("guest"), ""
    ).astype("category")
    if "_stratum_code" in frame:
        frame = frame.drop(columns="_stratum_code")
    codes = stratum_codes(frame, strata)
    treated = frame.arm.eq("treatment").to_numpy(dtype=bool)
    eligible_controls = (frame.arm.eq("control") & frame.assignment_method.eq("randomized")
                         & frame.window_attribution_complete.eq(True)).fillna(False).to_numpy(bool)
    has_treatment = np.bincount(codes[treated], minlength=int(codes.max()) + 1 if len(codes) else 0) > 0
    positions = np.concatenate((np.flatnonzero(treated), np.flatnonzero(
        eligible_controls & has_treatment[codes]
    )))
    matched = frame.iloc[positions].copy(deep=False)
    matched.index = pd.RangeIndex(len(matched))
    matched["_stratum_code"] = codes[positions]
    return matched


def cluster_scores(frame, residual):
    """Aggregate all shared-component scores before drawing any clusters."""
    score = pd.Series(np.asarray(residual, dtype=float))
    sailing = score.groupby(frame.sailing_key.reset_index(drop=True), observed=True).sum()
    guest = np.empty(0, dtype=float)
    if "guest_key" in frame:
        keys = frame.guest_key.where(frame.assignment_unit.eq("guest")).reset_index(drop=True)
        guest = score.groupby(keys, observed=True).sum().to_numpy(float)
    return sailing.to_numpy(float), guest


def bootstrap_draws(clusters, *, replicates, seed, minimum=0):
    """Same empirical whole-cluster law, without a replicate-by-population allocation."""
    rng = np.random.default_rng(seed)
    draws = np.zeros(replicates)
    for position, scores in enumerate(clusters):
        n = len(scores)
        if not n and (position or not minimum):
            continue
        if n < minimum:
            return None
        values = np.asarray(scores, dtype=float) - np.mean(scores)
        distinct, counts = np.unique(values, return_counts=True)
        # Equal-valued cluster scores can be sampled via their exact multinomial
        # multiplicities. The distribution is identical; the seeded realization
        # may differ from individual draws. Keep the original path for small sets.
        compressed = (n >= 10_000 and len(distinct) * 8 <= n
                      and len(distinct) <= BOOTSTRAP_CELLS)
        width = len(distinct) if compressed else n
        if width > BOOTSTRAP_CELLS:
            # Even one full replicate can exceed the cell cap. Tile its draws
            # in stream order; only floating-point summation order changes.
            for replicate in range(replicates):
                for offset in range(0, n, BOOTSTRAP_CELLS):
                    size = min(BOOTSTRAP_CELLS, n - offset)
                    draws[replicate] += rng.choice(values, (1, size), replace=True).sum()
            continue
        batch = max(1, min(100, BOOTSTRAP_CELLS // max(1, width)))
        for start in range(0, replicates, batch):
            size = min(batch, replicates - start)
            if compressed:
                counts_draw = rng.multinomial(n, counts / n, size=size)
                draws[start:start + size] += counts_draw @ distinct
            else:
                draws[start:start + size] += rng.choice(
                    values, (size, n), replace=True
                ).sum(axis=1)
    return draws


def exact_group_sums(values, codes):
    """Keep exact numeric sums; only normalize inputs that are not native decimals/ints."""
    if isinstance(values.dtype, pd.CategoricalDtype):
        values = values.astype(object)
    kind = pd.api.types.infer_dtype(values, skipna=False)
    if kind == "integer" and len(values):
        bound = max(abs(int(values.min())), abs(int(values.max()))) * len(values)
        if bound <= np.iinfo(np.int64).max:
            return values.astype(np.int64).groupby(codes, sort=True).sum()
    if kind not in ("decimal", "integer"):
        values = values.map(lambda x: x if isinstance(x, Decimal) else Decimal(str(x)))
    # Python integers avoid int64 overflow for unusual input populations.
    return values.astype(object).groupby(codes, sort=True).sum()


def promotion_scores(frame, strata, outcome):
    """Vectorized fixed-stratum residuals; return only aggregated cluster scores."""
    if frame.empty:
        return None, "insufficient_stratum_support", []
    codes = stratum_codes(frame, strata)
    size = int(codes.max()) + 1
    a = frame.arm.eq("treatment").to_numpy(bool)
    b = frame.arm.eq("control").to_numpy(bool)
    nt = np.bincount(codes[a], minlength=size)
    nc = np.bincount(codes[b], minlength=size)
    active = np.flatnonzero(nt)
    if not len(active):
        return None, "insufficient_stratum_support", []
    valid = (frame.assignment_method.eq("randomized")
             & frame.window_attribution_complete.eq(True)).fillna(False).to_numpy(bool)
    invalid = (nc < 2) | (np.bincount(codes[~valid], minlength=size) > 0)
    x = frame.eligible_guests.to_numpy(dtype=float)
    group_a = pd.Series(x[a]).groupby(codes[a])
    group_b = pd.Series(x[b]).groupby(codes[b])
    mean_a = group_a.mean().reindex(range(size)).to_numpy()
    mean_b = group_b.mean().reindex(range(size)).to_numpy()
    scale = np.sqrt((group_a.var(ddof=0).reindex(range(size)).to_numpy()
                     + group_b.var(ddof=0).reindex(range(size)).to_numpy()) / 2)
    diagnostics = []
    for k in active:
        if invalid[k]:
            return None, "insufficient_stratum_support", diagnostics
        gap = mean_a[k] - mean_b[k]
        smd = gap / scale[k] if scale[k] > 0 else (0.0 if gap == 0 else None)
        diagnostics.append((int(nt[k]), int(nc[k]), smd))
    values = frame[outcome].to_numpy(dtype=float)
    ma = pd.Series(values[a]).groupby(codes[a]).mean().reindex(range(size)).to_numpy()
    mb = pd.Series(values[b]).groupby(codes[b]).mean().reindex(range(size)).to_numpy()
    difference = ma - mb
    identities = frame[["component_id"]].assign(code=codes).drop_duplicates("code").set_index("code")
    components = identities.loc[active, "component_id"]
    pooled = pd.DataFrame({"weighted": nt[active] * difference[active],
                           "count": nt[active], "component": components.to_numpy()})
    totals = pooled.groupby("component", dropna=False)[["weighted", "count"]].sum()
    means = totals.weighted / totals["count"]
    offset = np.zeros(size)
    offset[active] = (difference[active] - components.map(means).to_numpy(float)) / 2
    residual = np.zeros(len(frame))
    ca, cb = codes[a], codes[b]
    residual[a] = values[a] - ma[ca] + offset[ca]
    residual[b] = -(nt[cb] / nc[cb]) * (values[b] - mb[cb] - offset[cb])
    return cluster_scores(frame, residual), "supported", diagnostics


def linearized_contrast(frame, strata, outcome, *, per_guest, as_ratio, money, bounds,
                        interval=True):
    """Exact stratum totals and vectorized residuals with pooled denominators."""
    if frame.empty:
        return None
    codes = stratum_codes(frame, strata)
    size = int(codes.max()) + 1
    a = frame.arm.eq("treatment").to_numpy(bool)
    b = frame.arm.eq("control").to_numpy(bool)
    nt = np.bincount(codes[a], minlength=size)
    nc = np.bincount(codes[b], minlength=size)
    active = np.flatnonzero(nt)
    if not len(active) or (nc[active] < 2).any():
        return None
    non_guest = frame.assignment_unit.ne("guest").to_numpy(bool)
    control_sailings = frame.loc[b, "sailing_key"].groupby(codes[b], observed=True).nunique()
    cluster_control = np.bincount(codes[b & non_guest], minlength=size) > 0
    if (cluster_control[active] & (control_sailings.reindex(active).to_numpy() < 2)).any():
        return None
    denominator = frame.eligible_guests.to_numpy(dtype=np.int64) if per_guest else np.ones(len(frame), np.int64)
    na = np.zeros(size, np.int64)
    nb = np.zeros(size, np.int64)
    np.add.at(na, codes[a], denominator[a])
    np.add.at(nb, codes[b], denominator[b])
    if (na[active] <= 0).any() or (nb[active] <= 0).any():
        return None
    sa = exact_group_sums(frame.loc[a, outcome], codes[a])
    sb = exact_group_sums(frame.loc[b, outcome], codes[b])
    observed, counter = Decimal(0), Decimal(0)
    rates = np.zeros(size)
    for k in active:
        ta, tb = Decimal(str(sa[k])), Decimal(str(sb[k]))
        n_a, n_b = int(na[k]), int(nb[k])
        observed += ta
        base = money(tb / n_b) * n_a if outcome == "net_revenue" and not per_guest else tb * n_a / n_b
        counter += base
        rates[k] = float(tb / n_b)
    if as_ratio and counter <= 0:
        return dict(observed=observed, counterfactual=counter, estimate=None,
                    lower=None, upper=None, status="zero_or_negative_counterfactual")
    estimate = observed / counter if as_ratio else observed - counter
    low, high = None, None
    if interval:
        values = frame[outcome].to_numpy(dtype=float)
        r = float(estimate) if as_ratio else 1.0
        scale = float(counter) if as_ratio else 1.0
        residual = np.zeros(len(frame))
        ca, cb = codes[a], codes[b]
        residual[a] = values[a] - r * rates[ca] * denominator[a]
        if not as_ratio:
            residual[a] -= float(estimate) / sum(map(int, na[active])) * denominator[a]
        residual[b] = -r * na[cb] / nb[cb] * (values[b] - rates[cb] * denominator[b])
        low, high = bounds(cluster_scores(frame, residual / scale), float(estimate))
    return dict(observed=observed, counterfactual=counter, estimate=estimate,
                lower=low, upper=high, status="supported")

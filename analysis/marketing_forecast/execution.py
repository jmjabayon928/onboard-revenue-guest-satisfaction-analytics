"""Sequential Notebook 02 analytical retrieval; no database writes."""
import gc

import pandas as pd

from analysis.marketing_forecast import queries
from analysis.marketing_forecast.measurement import evaluate_measurements
from analysis.marketing_forecast.performance import compact, concat_compact, scope_groups
from analysis.marketing_forecast.promotion import SCOPE, evaluate_promotions


def funnel_from_counts(counts):
    """Reconstruct the same descriptive rates from exact SQL population counts."""
    if not counts.eligible_assigned.eq(counts.distinct_opportunities).all():
        raise ValueError("Duplicate campaign opportunity")
    result = counts.drop(columns=["distinct_opportunities", "converted_reached"]).copy()
    for flag in ("exposed", "engaged", "redeemed", "converted"):
        result[f"{flag}_rate"] = counts[flag] / counts.eligible_assigned
    result["conversion_among_reached"] = [
        a / b if b > 0 else None
        for a, b in zip(counts.converted_reached, counts.exposed, strict=True)
    ]
    result["status"] = "descriptive"
    return result[SCOPE + ["campaign_channel", "arm", "eligible_assigned", "unique_guests",
                           "assignment_units", "independent_sailings", "unique_reached_guests",
                           "exposed", "exposed_rate", "engaged", "engaged_rate", "redeemed",
                           "redeemed_rate", "converted", "converted_rate",
                           "conversion_among_reached", "status"]]


def _read_partitions(reader, sql, inventory, *, twice=False):
    # A read_frame call materializes its result. Bound it to one ship/campaign,
    # immediately compact it and release its original object-backed frame.
    parts = []
    for _, ship in scope_groups(inventory, ["ship_key"]):
        ids = ship.instance_id.unique().tolist()
        params = (ids, ids) if twice else (ids,)
        parts.append(compact(reader(sql, params)))
    return concat_compact(parts)


def evaluate_campaigns(status, reader):
    """Process each promotion/campaign sequentially, retaining only export rows.

    Strata already include ship and promotion/campaign. The compact per-ship
    partitions are joined for fleet inference, retaining stable guest identity
    across ships. Full-scope uncertainty is not formed from ship-level intervals.
    """
    evaluation, diagnostics, effects = [], [], []
    if status.empty:
        a, b = evaluate_promotions(pd.DataFrame(), pd.DataFrame(), status)
        empty = pd.DataFrame(columns=[*SCOPE, "instance_id", "evaluation_unit_id",
                                      "component_id", "effect_code"])
        return a, b, evaluate_measurements(empty, status)
    for _, inventory in scope_groups(status, SCOPE[1:]):
        observations = _read_partitions(reader, queries.OBSERVATIONS_SCOPE, inventory, twice=True)
        ids = inventory.instance_id.unique().tolist()
        components = reader(queries.COMPONENTS_SCOPE, (ids,))
        a, b = evaluate_promotions(observations, components, inventory)
        evaluation.append(a)
        diagnostics.append(b)
        del observations, components
        gc.collect()
        measurements = _read_partitions(reader, queries.MEASUREMENT_SCOPE, inventory)
        evidence = None
        e5 = measurements.effect_code.eq("E5")
        if e5.any():
            ids = measurements.loc[e5, "instance_id"].unique().tolist()
            evidence = reader(queries.PREPERIOD_SCOPE, (ids,))
        effects.append(evaluate_measurements(measurements, inventory, preperiod_evidence=evidence))
        del measurements
        gc.collect()
    # Output populations are small; reconstruct their original ship/fleet ordering
    # and avoid pandas' empty/all-null concat dtype ambiguity.
    outputs = []
    for parts in (evaluation, diagnostics, effects):
        result = pd.DataFrame.from_records(
            (row for part in parts for row in part.to_dict("records")),
            columns=parts[0].columns,
        )
        outputs.append(result.sort_values(["scope_level", *SCOPE],
                                          ascending=[False, True, True, True],
                                          kind="stable").reset_index(drop=True))
    return tuple(outputs)

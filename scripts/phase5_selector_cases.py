"""Verify final analytical selector guards without reading DAX expressions as an oracle."""
import argparse
from decimal import Decimal
from pathlib import Path

from phase5_analytical_cases import load_import, row_query
from phase5_final_contract import ship_roles, accepted_supplementary, TABLE
from phase5_oracle import write_expected
from phase5_readout_cases import MAP, comparison_kind
from phase5_validate_import import parse, require
from phase5_validate_conversion import CONTRACT

# Independently non-grain columns selected from the accepted source schemas.
# Use valid non-null source values; no synthetic modification of a certified export.
# Two representatives per table; raw point and interval columns additionally.
INVALID = {
 'n01_inventory': ('row_count','status'), 'n01_date_roles': ('observed_count',),
 'n01_coverage': ('sailing_count','ship_count'), 'n01_missingness': ('row_count','missing_count'),
 'n01_reconciliation': ('observed','expected'), 'n01_quality': ('outcome','affected_count'),
 'n01_commercial': ('unit','numerator'), 'n01_budget': ('covered_days','invalid_days'),
 'n01_yoy': ('prior_month','unit'), 'n01_purchases': ('unit','numerator'),
 'n01_operations': ('unit','numerator'), 'n01_segments': ('unit','numerator'),
 'n01_segment_adjusted': ('sailing_clusters','unit'), 'n01_spend_distribution': ('unit','numerator'),
 'n01_cross_sell': ('first_only_guest_sailings','unit'), 'n01_spa': ('unit','numerator'),
 'n01_dining_revenue': ('unit','numerator'), 'n01_dining_budget': ('covered_days','invalid_days'),
 'n01_dining_ratings': ('unit','numerator'), 'n01_dining_comparison': ('sailing_clusters','unit'),
 'promotion_campaign_funnel': ('eligible_assigned','unique_guests'),
 'promotion_evaluation': ('status','treatment_sailings'), 'promotion_diagnostics': ('status','treatment_sailings'),
 'promotion_instance_support': ('comparison_supported','treatment_units'),
 'promotion_measurement': ('treatment_sailings','control_sailings'),
 'promotion_placebo': ('treatment_sailings','control_sailings'),
 'promotion_overlap': ('eligible_assignments','overlapping_treatment_assignments'),
 'promotion_commercial_context': ('sailings_with_events','observed_sale_receipts'),
 'promotion_spa_capacity': ('sailings','operation_records'),
 'n03_satisfaction_metrics': ('unit','numerator'), 'n03_response_diagnostics': ('unit','numerator'),
 'n03_score_spend': ('unit','numerator'), 'n03_spending_associations': ('sailing_clusters','unit'),
 'n03_venue_experience': ('unit','numerator'), 'n03_issue_associations': ('issue_n','no_issue_n'),
 'n03_issue_severity': ('unit','numerator'), 'n03_dining_ratings': ('unit','numerator'),
 'n03_dining_comparison': ('sailing_clusters','unit'), 'forecast_vintage_risk': ('final_revenue','reconstructed_revenue'),
 'forecast_history': ('pcd','apcd'), 'forecast_backtesting': ('vintage_status','status'),
 'forecast_errors': ('n','status'), 'forecast_next_quarter': ('forecast_yield','expected_pcd'),
 'promotion_incremental_conversion': ('eligible_treatment','incremental_conversion','pp_lower'),
}
POINT_COLUMNS = ('point_estimate','ci_lower','ci_upper','estimate','lower','upper','revenue_lower','revenue_upper',
                 'forecast_revenue','incremental_revenue','incremental_conversion','incremental_conversion_count',
                 'pp_lower','pp_upper','count_lower','count_upper')


def numeric_selector(col, val, specs):
    kinds = {s['kind'] for _, s in specs if s['column'] == col}
    if val is not None and kinds & {'number','money','count'}:
        return Decimal(str(val))
    return val


def generate(data, rows, out):
    roles = ship_roles(data)
    mapping = parse(MAP.read_bytes())['measures']
    grouped = {}
    for metric, spec in mapping.items():
        grouped.setdefault(spec['table'][2:], []).append((metric, spec))
    grouped[TABLE[2:]] = [('incremental_conversion', {'table': TABLE, 'column': 'incremental_conversion',
        'kind': 'number', 'grain_selector': ['ship_key','scope_level','row_kind','promotion_key','campaign_key']})]
    require(set(grouped) == set(INVALID) and len(grouped) == 44, 'selector inventory')
    result = {}
    for role, allowed in roles.items():
        folder = out/role
        folder.mkdir(parents=True, exist_ok=False)
        expected = []
        for name, specs in grouped.items():
            source = rows if name == TABLE[2:] else data[name]
            candidates = [r for r in source if (r['ship_key'] in (allowed or roles['director']) or
                          (role == 'director' and r['ship_key'] is None)) and
                          (name != TABLE[2:] or r['row_kind'] == 'aggregate')]
            # Fleet-only evidence is intentionally inaccessible to managers.
            candidates = candidates or source
            tested = set()
            cols = tuple(dict.fromkeys((*INVALID[name], *(c for c in POINT_COLUMNS if c in source[0]))))
            for col in cols:
                require(col in source[0], f'missing selector {name}.{col}')
                # Pick a readout with a defined value on the same exact source row.
                selected = next(((r,m,s) for r in candidates for m,s in specs
                                 if col not in s['grain_selector'] and r[col] is not None and r[s['column']] is not None), None)
                if selected is None:
                    # A blank raw output still must not become a permissible selector.
                    selected = next(((r,m,s) for r in candidates for m,s in specs
                                     if col not in s['grain_selector']), None)
                if selected is None:
                    continue
                r, metric, spec = selected
                filters = {k:[r[k]] for k in spec['grain_selector']}
                ships = roles['director'] if r['ship_key'] is None else [r['ship_key']]
                kind = comparison_kind(spec, r)
                raw = numeric_selector(col, r[col], specs)
                if name == TABLE[2:] and raw is not None and parse(CONTRACT.read_bytes())['columns'][col] in ('number','decimal_text','integer'):
                    raw = Decimal(str(raw))
                case = f'selector_{name}_{col}'
                q = row_query(case, metric, {**filters, col:[raw]}, spec['table'], kind, ships)
                (folder/(case+'.dax')).write_text(q, encoding='utf-8')
                expected.append({'case_id': case,'metric_id': metric,'kind':kind,'is_blank':'true','value':'','status':'expected'})
                tested.add(col)
            require(tested, f'no selector verification {name}')
        write_expected(folder, expected)
        result[role] = len(expected)
    return result


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('original',type=Path)
    p.add_argument('supplementary',type=Path)
    p.add_argument('output',type=Path)
    a=p.parse_args()
    print(generate(load_import(a.original), accepted_supplementary(a.supplementary), a.output))


if __name__=='__main__':
    main()

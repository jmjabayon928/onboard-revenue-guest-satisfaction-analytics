"""Final M01/M02 and supporting readout cases from the accepted supplementary artifact."""
import argparse
from decimal import Decimal
import json
from pathlib import Path

from phase5_analytical_cases import load_import, row_query
from phase5_final_contract import accepted_supplementary, ship_roles, TABLE, MANIFEST_SHA
from phase5_oracle import write_expected
from phase5_validate_conversion import CONTRACT
from phase5_validate_import import parse, require

GRAIN = ('row_kind', 'scope_level', 'ship_key', 'promotion_key', 'campaign_key')
POINTS = ('incremental_conversion', 'incremental_conversion_count')
SUPPORT = tuple('eligible_treatment eligible_control observed_treatment_conversions observed_control_conversions '
    'supported_treatment supported_control unsupported_treatment unsupported_control matched_treatment_conversions '
    'matched_control_conversions treatment_probability counterfactual_probability count_lower count_upper pp_lower '
    'pp_upper treatment_sailing_clusters control_sailing_clusters treatment_guest_clusters control_guest_clusters '
    'assignment_unit matched_strata exclusion_reasons status causal_interpretation_status accepted_evaluation_status '
    'diagnostic_status estimator_version accepted_unsupported_treatment_instances accepted_balance_smd'.split())


def generate_cases(rows, roles, out):
    ships = roles['director']
    columns = parse(CONTRACT.read_bytes())['columns']
    require(len(SUPPORT) == 30 and len(set(SUPPORT)) == 30, 'supporting readout inventory')
    aggregates = [r for r in rows if r['row_kind'] == 'aggregate']
    require(len(aggregates) == 9, 'aggregate inventory')
    results = {}
    for role, allowed in roles.items():
        folder = out/role
        folder.mkdir(parents=True, exist_ok=False)
        expected = []
        def add(col, case, filters, selection, value, extra=None):
            metric = col if col in POINTS else 'promotion_incremental_conversion__'+col
            kind = {'integer': 'count', 'number': 'number', 'decimal_text': 'number',
                    'string': 'text'}[columns[col]]
            expected.append({'case_id': case, 'metric_id': metric, 'kind': kind,
                'is_blank': str(value is None).lower(), 'value': '' if value is None else str(value),
                'status': 'expected'})
            query = row_query(case, metric, filters, TABLE, kind, selection, extra)
            (folder/(case+'__'+metric+'.dax')).write_text(query, encoding='utf-8')
        for i, row in enumerate(aggregates):
            filters = {k: [row[k]] for k in GRAIN}
            selected = ships if row['ship_key'] is None else [row['ship_key']]
            compatible = set(selected) <= set(allowed)
            dimensions = {'dim_promotion': {'promotion_key': [row['promotion_key']]},
                          'dim_campaign': {'campaign_key': [row['campaign_key']]}}
            for col in (*POINTS, *SUPPORT):
                add(col, f'conversion_{i}_exact', filters, selected, row[col] if compatible else None)
                dim_filters = {k: v for k, v in filters.items() if k not in ('promotion_key', 'campaign_key')}
                add(col, f'conversion_{i}_dimensions', dim_filters, selected,
                    row[col] if compatible else None, dimensions)
                # Preserve all original M01/M02 negative contexts; each supporting
                # readout gets the same invalid-scope behavior for one example below.
                if col in POINTS:
                    incompatible = ships[:1] if row['ship_key'] is None else [s for s in ships if s != row['ship_key']]
                    add(col, f'conversion_{i}_incompatible', filters, incompatible, None)
                    add(col, f'conversion_{i}_date', filters, selected, None,
                        {'dim_date': {'date_key': ['2025-01-01']}})
        for col in (*POINTS, *SUPPORT):
            # Exact supported ship case, if a restricted role exists choose its ship.
            row = next(r for r in aggregates if r['ship_key'] in (allowed or ships)
                       and r['status'] == 'supported_matched_population')
            filters = {k: [row[k]] for k in GRAIN}
            selected = [row['ship_key']]
            add(col, 'conversion_ambiguous', {'row_kind': ['aggregate']}, selected, None)
            add(col, 'conversion_stratum', {**filters, 'row_kind': ['stratum']}, selected, None)
            add(col, 'conversion_incompatible', filters, [s for s in ships if s not in selected], None)
            add(col, 'conversion_unsupported_date', filters, selected, None,
                {'dim_date': {'date_key': ['2025-01-01']}})
            add(col, 'conversion_unsupported_arm', filters, selected, None,
                {'dim_arm': {'arm': ['treatment']}})
            for invalid in ('incremental_conversion','incremental_conversion_count','pp_lower','count_upper'):
                add(col, 'conversion_raw_'+invalid, {**filters, invalid: [Decimal(str(row[invalid]))]},
                    selected, None)
        write_expected(folder, expected)
        results[role] = len(expected)
    (out/'status.json').write_text(json.dumps({'status': 'final_model_expected_only',
        'manifest_sha256': MANIFEST_SHA, 'cases': results, 'ships': ships}, indent=2)+'\n', encoding='utf-8')
    return results


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('supplementary', type=Path)
    p.add_argument('output', type=Path)
    p.add_argument('--original', required=True, type=Path, help='validated original import directory')
    p.add_argument('--accepted-manifest-sha256', required=True)
    a = p.parse_args()
    require(a.accepted_manifest_sha256 == MANIFEST_SHA, 'unaccepted manifest')
    print(generate_cases(accepted_supplementary(a.supplementary), ship_roles(load_import(a.original)), a.output))


if __name__ == '__main__':
    main()

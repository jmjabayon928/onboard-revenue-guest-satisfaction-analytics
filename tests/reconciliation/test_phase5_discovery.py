"""Fixture-only coverage for mandatory and optional native context discovery."""
from datetime import date
from decimal import Decimal
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'scripts'))
from phase5_oracle import BUDGET, Oracle, discover, discover_budget  # noqa: E402


APPROVED = ('approved-v1', 'approved', 3, date(2025, 1, 1), date(2026, 2, 1), 2)
REVISED = ('forecast-v2', 'revised_forecast', 3, date(2025, 1, 1), date(2026, 2, 1), 2)


def unavailable_cases(o):
    return {r['discovery_case'] for r in o.trace if r.get('status') == 'unavailable'}


def budget_inventory(rows):
    o = Oracle(None, '2026-01-30')

    def query(sql, args):
        assert 'FROM marts.dim_budget_version GROUP BY 1,2 ORDER BY 1,2' in sql
        assert 'issue_date<=%s::date' in sql and args == [o.cutoff]
        return rows

    o.query = query
    return o


def test_governed_revised_family_and_inventory():
    o = budget_inventory([APPROVED, REVISED])
    cases = {}
    discover_budget(o, cases)
    assert cases['revised_budget'] == {'budget': ['forecast-v2']}
    assert cases['mixed_budget'] == {'budget': ['approved-v1', 'forecast-v2']}
    assert cases['budget_type_mismatch']['budget_type'] == ['revised_forecast']
    assert unavailable_cases(o) == set()
    inventory = o.trace[0]
    assert inventory['discovery_inventory'] == 'budget_family_type'
    assert inventory['cutoff'] == o.cutoff
    assert inventory['rows'][1] == dict(budget_version='forecast-v2',
        version_type='revised_forecast', version_keys=3, first_issue_date=date(2025, 1, 1),
        last_issue_date=date(2026, 2, 1), cutoff_valid_keys=2)


def test_no_revised_or_second_family_is_explicit():
    o = budget_inventory([APPROVED])
    cases = {'fleet_budget': {'budget': ['approved-v1']}}
    discover_budget(o, cases)
    assert 'revised_budget' not in cases and 'mixed_budget' not in cases
    assert unavailable_cases(o) == {'revised_budget', 'mixed_budget'}
    assert cases['fleet_budget'] == {'budget': ['approved-v1']}
    assert cases['missing_budget'] == {'budget': ['not-a-budget-family']}


def test_other_real_family_and_future_only_revised():
    another = ('another-approved', *APPROVED[1:])
    o = budget_inventory([APPROVED, another])
    cases = {}
    discover_budget(o, cases)
    assert cases['mixed_budget'] == {'budget': ['approved-v1', 'another-approved']}
    assert unavailable_cases(o) == {'revised_budget'}
    o = budget_inventory([APPROVED, (*REVISED[:-1], 0)])
    cases = {}
    discover_budget(o, cases)
    assert cases['revised_budget'] == {'budget': ['forecast-v2']}
    assert unavailable_cases(o) == {'revised_budget_cutoff_coverage'}


@pytest.mark.parametrize('rows', [[], [REVISED], [(*APPROVED[:-1], 0)],
    [APPROVED, ('approved-v1', *REVISED[1:])]])
def test_missing_or_invalid_mandatory_approved_family_fails(rows):
    with pytest.raises(ValueError, match='mandatory approved-v1'):
        discover_budget(budget_inventory(rows), {})


def test_invalid_budget_type_is_not_silently_skipped():
    with pytest.raises(ValueError, match='invalid governed budget'):
        discover_budget(budget_inventory([APPROVED, ('forecast-v2', 'revised', *REVISED[2:])]), {})


class DiscoveryFixture(Oracle):
    """Dispatch actual discovery query shapes; never supply invented native evidence."""
    def __init__(self, populated=False, missing=None):
        super().__init__(None, '2026-01-30')
        self.populated = populated
        self.missing = missing

    def query(self, sql, args=()):
        if 'FROM marts.dim_budget_version GROUP BY' in sql:
            return [APPROVED, REVISED] if self.populated else [APPROVED]
        if sql.startswith('SELECT ship_id,ship_key'):
            return [('dawn', 's1'), ('horizon', 's2')]
        if sql.startswith('SELECT sailing_key FROM marts.dim_sailing ORDER BY'):
            return [('a',)] if self.missing == 'sailing' else [('a',), ('b',)]
        if 'left(embark_date_key,7)' in sql:
            assert args == [self.cutoff]
            return [] if self.missing == 'cross' else [('cross',)]
        if 'DISTINCT left(date_key,7)' in sql:
            return [('2025-07',)] if self.missing == 'cross_days' else [('2025-07',), ('2025-08',)]
        if 'FROM marts.dim_issue_type' in sql:
            if self.missing == 'sql_error':
                raise RuntimeError('SQL failure, not empty evidence')
            return [('issue',)] if self.populated else []
        if 'revenue_center_key<>%s' in sql:
            return [('r2',)]
        if ' IS NOT NULL ORDER BY ' in sql and 'FROM marts.dim_' in sql:
            if self.missing == 'center' and 'FROM marts.dim_revenue_center' in sql:
                return []
            return [('dimension-key',)]
        if 'AND NOT EXISTS(SELECT 1 FROM marts.fct_transaction_line' in sql:
            return [('a', 'p')] if self.populated else []
        if 'l.ship_key<>s.ship_key' in sql:
            return [] if self.missing == 'incompatible' else [('a', 'other-product')]
        if 'SELECT s.sailing_key,s.ship_key,t.venue_key' in sql:
            return [] if self.missing == 'pair' else [('a', 's1', 'v1', 'p1', 'r1')]
        if 'FROM marts.fct_survey_response r JOIN' in sql:
            return [('a', 'l', 'c', 'p', 'b')] if self.populated else []
        if 'HAVING count(*) FILTER (WHERE survey_responded)=0' in sql:
            return [('a', 'l', 'c', 'p', 'b')] if self.populated else []
        raise AssertionError(f'Unexpected discovery query: {sql}')


def test_complete_discovery_continues_when_optional_populations_absent():
    o = DiscoveryFixture()
    cases = discover(o)
    absent = {'revised_budget', 'mixed_budget', 'issue',
              'zero_product_activity', 'measured_zero_nps', 'zero_survey'}
    assert unavailable_cases(o) == absent and not absent & cases.keys()
    assert cases['fleet_budget'] == {'budget': ['approved-v1']}
    assert cases['ship_dawn']['budget'] == ['approved-v1']
    assert cases['single_sailing'] == {'sailing': ['a']}
    assert cases['multi_sailing'] == {'sailing': ['a', 'b']}
    assert cases['cross_month_sailing'] == {'sailing': ['cross']}
    assert 'cross_month_part_0' in cases and 'cross_month_part_1' in cases
    assert cases['incompatible_product_sailing'] == {'sailing': ['a'], 'product': ['other-product']}
    assert cases['compatible_commercial_keys']['ship'] == ['s1']
    assert cases['incompatible_ship_venue']['ship'] == ['s2']
    assert cases['empty_cohort'] == {'sailing': ['not-a-sailing']}


def test_complete_discovery_retains_all_present_examples():
    o = DiscoveryFixture(populated=True)
    cases = discover(o)
    assert unavailable_cases(o) == set()
    assert {'revised_budget', 'mixed_budget', 'cross_month_sailing', 'cross_month_part_0',
            'cross_month_part_1', 'issue', 'zero_product_activity', 'incompatible_product_sailing',
            'measured_zero_nps', 'zero_survey'} <= cases.keys()
    assert cases['revised_budget']['budget'] == ['forecast-v2']
    assert cases['zero_survey']['sailing'] == ['a']


@pytest.mark.parametrize('missing,message', [('sailing', 'mandatory two distinct sailing'),
    ('center', 'mandatory discovery center'), ('pair', 'no compatible commercial key example'),
    ('cross', 'mandatory discovery cross_month_sailing'), ('cross_days', 'mandatory cross-month'),
    ('incompatible', 'mandatory incompatible product/sailing')])
def test_mandatory_discovery_still_fails(missing, message):
    with pytest.raises(ValueError, match=message):
        discover(DiscoveryFixture(missing=missing))


def test_optional_sql_errors_not_swallowed():
    with pytest.raises(RuntimeError, match='SQL failure'):
        discover(DiscoveryFixture(missing='sql_error'))


@pytest.mark.parametrize('family,kind', [('approved-v1', 'approved'), ('forecast-v2', 'revised_forecast')])
def test_budget_oracle_uses_actual_version_type_and_cutoff(family, kind):
    o = Oracle(None, '2026-01-30')
    o.query = lambda sql, args: [(kind,)] if args == [family] else []

    def allocation(sql, args):
        assert args[-3:] == [family, kind, o.cutoff]
        assert 'v.issue_date<=%s::date' in sql
        return 2, 0, 0, 0, Decimal('80.00')

    o.one = allocation
    assert o.budget({'budget': [family], 'budget_type': [kind]}, Decimal('100')) == {
        'budget_amount': Decimal('80.00'), 'budget_variance_usd': Decimal('20.00'),
        'revenue_vs_budget_pct': Decimal('.25')}
    assert o.budget({'budget': ['approved-v1', 'forecast-v2']}, Decimal(100)) == dict.fromkeys(BUDGET)
    other = 'approved' if kind == 'revised_forecast' else 'revised_forecast'
    assert o.budget({'budget': [family], 'budget_type': [other]}, Decimal(100)) == dict.fromkeys(BUDGET)
    assert o.budget({'budget': ['not-a-budget-family']}, Decimal(100)) == dict.fromkeys(BUDGET)


@pytest.mark.parametrize('population', [(0, 0, 0, 0), (2, 1, 0, 0), (2, 0, 1, 0), (2, 0, 0, 1)])
def test_budget_incomplete_revised_family_stays_blank(population):
    o = Oracle(None, '2026-01-30')
    o.query = lambda *args: [('revised_forecast',)]
    o.one = lambda *args: (*population, Decimal('80.00'))
    assert o.budget({'budget': ['forecast-v2']}, Decimal(100)) == dict.fromkeys(BUDGET)


@pytest.mark.parametrize('survey_rows,expected_nps,expected_rate', [
    ((0, 0, 0, 0, 0, None, 0), None, Decimal(0)),
    ((2, 2, 1, 1, 2, 8, 2), Decimal(0), Decimal('.5')),
])
def test_optional_survey_context_numerical_behavior(survey_rows, expected_nps, expected_rate):
    o = Oracle(None, '2026-01-30')
    o.one = lambda *args: survey_rows
    result = o.survey({}, 4)
    assert result['nps'] == expected_nps
    assert result['survey_response_rate'] == expected_rate
    assert result['survey_responses'] == survey_rows[0]

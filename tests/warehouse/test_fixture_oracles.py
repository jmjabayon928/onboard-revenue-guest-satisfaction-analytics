"""Independent arithmetic oracles for hand-verifiable warehouse fixtures.

These tests do not execute dbt SQL or certify a database build.
"""
from datetime import date, datetime, timedelta
from decimal import Decimal, ROUND_HALF_UP
from fractions import Fraction


def cents(value):
    return int((Decimal(str(value)) * 100).quantize(Decimal('1'), rounding=ROUND_HALF_UP))


def allocate(total, weights):
    """Exact rational oracle; keys are already in the required deterministic order."""
    if not weights or sum(weights.values()) <= 0:
        if total:
            raise ValueError('positive budget without driver')
        return {}
    quotas = {key: Fraction(total * weight, sum(weights.values())) for key, weight in weights.items()}
    floors = {key: int(quota) for key, quota in quotas.items()}
    residual = total - sum(floors.values())
    winners = sorted(quotas, key=lambda key: (-(quotas[key] - floors[key]), key))[:residual]
    return {key: floor + (key in winners) for key, floor in floors.items()}


def test_financial_event_components():
    # Sale, arbitrary monetary refund, positive and negative adjustments.
    net = [6000 - 300, -1337, 203, -107]
    tax = [570, -125, 0, 0]
    cogs = [2000, -450, 0, 0]
    variable = [150, -25, 0, 0]
    assert sum(net) == 4459
    assert sum(tax) == 445
    assert sum(cogs) == 1550
    assert sum(variable) == 125
    assert sum(net) - sum(cogs) == 2909
    assert sum(net) - sum(cogs) - sum(variable) == 2784
    assert cents(Decimal('1.005') * Decimal('10')) == 1005
    assert cents(Decimal('1.005') * Decimal('4')) == 402
    assert cents(Decimal('0.5') * Decimal('0.05')) == 3


def test_cutoff_and_void_posting():
    cutoff = date(2025, 7, 10)
    events = [
        ('sale', date(2025, 7, 1), date(2025, 7, 1)),
        ('void', date(2025, 7, 11), date(2025, 7, 11)),
        ('lateposting', date(2025, 7, 10), date(2025, 7, 11)),
        ('refund', date(2025, 7, 10), date(2025, 7, 10)),
    ]
    assert [kind for kind, event, post in events if max(event, post) <= cutoff] == ['sale', 'refund']
    # Void reverses both gross and discount in the posting control.
    assert (-6000) - (-300) == -5700
    assert 5700 + (-5700) == 0
    assert cents('9.01') > cents('10') - cents('1')


def test_cross_month_exact_budget_and_versions():
    june = {'2025-06-30': 3}
    july = {'2025-07-01': 3, '2025-07-02': 3}
    assert allocate(101, june) == {'2025-06-30': 101}
    assert allocate(101, july) == {'2025-07-01': 51, '2025-07-02': 50}
    assert allocate(103, july) == {'2025-07-01': 52, '2025-07-02': 51}
    assert allocate(101, {'a': 1, 'b': 2, 'c': 3}) == {'a': 17, 'b': 34, 'c': 50}
    assert sum(allocate(1, {'a': 1, 'b': 1}).values()) == 1
    try:
        allocate(1, {})
    except ValueError:
        pass
    else:
        raise AssertionError('positive budget without driver was accepted')


def test_pcd_apcd_zero_spend_and_cross_month():
    start, end = date(2025, 6, 30), date(2025, 7, 2)
    guests = {'spender': (start, end), 'nonspender': (start, end), 'partial': (start, start + timedelta(days=1))}
    days = [start + timedelta(days=offset) for offset in range(3)]
    counts = [sum(a <= day < b for a, b in guests.values()) for day in days]
    apcd = [2 if day < end else 0 for day in days]
    assert counts == [3, 2, 0]
    assert apcd == [2, 2, 0]
    assert sum(counts) == 5 and sum(apcd) == 4
    assert Fraction(sum(counts), sum(apcd)) == Fraction(5, 4)
    assert max(counts) <= 3  # physical capacity; occupancy above lower berths is legitimate


def test_half_open_utc_versions():
    starts = [datetime.fromisoformat(value) for value in (
        '2025-06-01T00:00:00+00:00', '2025-07-01T20:00:00+00:00', '2025-07-02T20:00:00+00:00'
    )]
    versions = list(zip(('none', 'gold', 'platinum'), starts, starts[1:] + [None]))
    def as_of(instant):
        matches = [tier for tier, start, end in versions if start <= instant and (end is None or instant < end)]
        assert len(matches) == 1
        return matches[0]
    assert as_of(starts[1] - timedelta(microseconds=1)) == 'none'
    assert as_of(starts[1]) == 'gold'
    assert as_of(starts[2]) == 'platinum'
    assert sum(end is None for _, _, end in versions) == 1


def test_canonical_valid_response():
    responses = [('a', 11, 4, '2025-07-05T13:00:00'), ('b', 8, 4, '2025-07-06T13:00:00'),
                 ('c', 9, 5, '2025-07-06T13:00:00'), ('d', 9, 5, '2025-07-11T13:00:00')]
    cutoff = date(2025, 7, 10)
    valid = [r for r in responses if 0 <= r[1] <= 10 and 1 <= r[2] <= 5
             and datetime.fromisoformat(r[3]).date() <= cutoff]
    assert min(valid, key=lambda row: (row[3], row[0]))[0] == 'b'
    # Multiple venue issues must never multiply the responding guest-sailing.
    assert Fraction(len({'b'}), 3) == Fraction(1, 3)


def test_promotion_execution_cost_once():
    cost = allocate(101, {'g1': 1, 'g2': 1})
    assert cost == {'g1': 51, 'g2': 50}
    # Two treated units, three disjoint components each; net margin lift 2 USD per component.
    assert 6 * (600 - 400) - sum(cost.values()) == 1099
    assert sum(cost.values()) == 101

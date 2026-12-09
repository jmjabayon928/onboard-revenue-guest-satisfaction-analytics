"""Matched ITT conversion on eligible opportunities; no outcome-conditioned eligibility.

Two passes over the same repeatable-read snapshot. The first aggregates stratum
counts; the second computes cluster scores without persisting guest identities.
"""
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from decimal import Decimal
import json
import math


VERSION = 'matched-opportunity-itt-v1'
ARMS = ('treatment', 'control')


def stratum(row):
    return (row['ship_key'], row['itinerary_id'], row['season_group'], row['day_type'],
            row['local_start_hour'], row['weekday'], row['assignment_unit'],
            row['instance_id'] if row['assignment_unit'] == 'guest' else '')


@dataclass
class Arm:
    n: int = 0
    y: int = 0
    sailings: set = field(default_factory=set)
    units: set = field(default_factory=set)

    def add(self, row):
        self.n += 1
        self.y += int(row['converted'])
        self.sailings.add(row['sailing_key'])
        # Guest units are one opportunity; avoid a huge duplicate set.
        if row['assignment_unit'] != 'guest':
            self.units.add((row['instance_id'], row['assignment_unit_id']))


@dataclass
class Block:
    arms: dict = field(default_factory=lambda: {a: Arm() for a in ARMS})
    excluded: Counter = field(default_factory=Counter)
    raw: Counter = field(default_factory=Counter)
    reasons: Counter = field(default_factory=Counter)

    @property
    def supported(self):
        t, c = (self.arms[a] for a in ARMS)
        return bool(t.n and c.n and (c.n >= 2 if not c.units else len(c.sailings) >= 2))

    def effect(self):
        t, c = (self.arms[a] for a in ARMS)
        return Decimal(t.y) - Decimal(t.n) * Decimal(c.y) / Decimal(c.n)


def fit(row_factory, *, accepted_scope, minimum_guest=400, minimum_guest_sailings=12,
        minimum_cluster_sailings=24):
    """Return aggregate + stratum diagnostics; scope qualification is independent evidence.

    Guest-assignment strata include instance. Cluster-assignment strata match the
    published design. Cluster scores center treatment residuals at the global effect.
    For guest assignment, use conservative additive sailing + stable-guest score
    variances (not subtracting overlap); 1.96 normal approximation, not exact CI.
    """
    blocks = defaultdict(Block)
    raw = Counter()
    reasons = Counter()
    units_seen = set()
    for row in row_factory():
        arm = row['arm']
        if arm not in ARMS or type(row['converted']) is not bool:
            raise ValueError('invalid eligible opportunity arm or outcome')
        if row['evidence_status'] == 'invalid_identity_or_assignment':
            raise ValueError('invalid opportunity identity or assignment')
        raw[arm] += 1
        raw[arm + '_converted'] += int(row['converted'])
        b = blocks[stratum(row)]
        b.raw[arm + '_converted'] += int(row['converted'])
        if row['evidence_status'] != 'eligible':
            reasons[(arm, row['evidence_status'])] += 1
            b.excluded[arm] += 1
            b.reasons[(arm, row['evidence_status'])] += 1
        else:
            b.arms[arm].add(row)
            units_seen.add(row['assignment_unit'])
    matched = {k: b for k, b in blocks.items() if b.supported}
    for key, b in blocks.items():
        if key not in matched:
            for arm in ARMS:
                reasons[(arm, 'no_matched_stratum')] += b.arms[arm].n
                b.reasons[(arm, 'no_matched_stratum')] += b.arms[arm].n
    # A promotion cannot combine incompatible assignment designs.
    if len(units_seen) > 1:
        raise ValueError('mixed assignment units in promotion scope')
    guest = units_seen == {'guest'}
    totals = Counter()
    sailing = defaultdict(float)
    guests = defaultdict(float)
    guest_ids = {a: set() for a in ARMS}
    sailing_ids = {a: set() for a in ARMS}
    for key, b in matched.items():
        for arm in ARMS:
            a = b.arms[arm]
            totals[arm] += a.n
            totals[arm + '_converted'] += a.y
            sailing_ids[arm].update(a.sailings)
    # Preserve exact aggregate estimand arithmetic until uncertainty calculation.
    effect = sum((b.effect() for b in matched.values()), Decimal(0))
    counterfactual = sum((Decimal(b.arms['treatment'].n) * b.arms['control'].y
                          / b.arms['control'].n for b in matched.values()), Decimal(0))
    center = float(effect / totals['treatment']) if totals['treatment'] else 0.0
    for row in row_factory():
        key = stratum(row)
        if row['evidence_status'] != 'eligible' or key not in matched:
            continue
        arm = row['arm']
        b = matched[key]
        t, c = (b.arms[a] for a in ARMS)
        residual = int(row['converted']) - c.y / c.n
        score = residual - center if arm == 'treatment' else -t.n / c.n * residual
        sailing[row['sailing_key']] += score
        if guest:
            guest_ids[arm].add(row['guest_key'])
            guests[row['guest_key']] += score
    min_sail = minimum_guest_sailings if guest else minimum_cluster_sailings
    enough = (all(len(sailing_ids[a]) >= min_sail for a in ARMS)
              and (not guest or all(len(guest_ids[a]) >= minimum_guest for a in ARMS)))
    # Conservative: never certify a scope not supported by accepted Phase 4 evidence.
    supported = bool(matched and enough and accepted_scope['status'] == 'supported')
    status = ('supported_matched_population' if supported else
              'accepted_scope_unsupported' if accepted_scope['status'] != 'supported' else
              'insufficient_independent_clusters' if matched else 'no_matched_strata')
    def variance(scores):
        n = len(scores)
        return n / (n - 1) * math.fsum(v*v for v in scores.values()) if n > 1 else 0.0
    half = 1.96 * math.sqrt(variance(sailing) + variance(guests)) if supported else None
    n = totals['treatment']
    aggregate = {
        'row_kind': 'aggregate', 'stratum_id': None,
        'eligible_treatment': raw['treatment'], 'eligible_control': raw['control'],
        'observed_treatment_conversions': raw['treatment_converted'],
        'observed_control_conversions': raw['control_converted'],
        'supported_treatment': n, 'supported_control': totals['control'],
        'unsupported_treatment': raw['treatment'] - n,
        'unsupported_control': raw['control'] - totals['control'],
        'matched_treatment_conversions': totals['treatment_converted'],
        'matched_control_conversions': totals['control_converted'],
        'treatment_probability': str(Decimal(totals['treatment_converted']) / n) if supported else None,
        'counterfactual_probability': str(counterfactual / n) if supported else None,
        'incremental_conversion_count': str(effect) if supported else None,
        'incremental_conversion': str(100 * effect / n) if supported else None,
        'count_lower': float(effect) - half if supported else None,
        'count_upper': float(effect) + half if supported else None,
        'pp_lower': 100 * (float(effect) - half) / n if supported else None,
        'pp_upper': 100 * (float(effect) + half) / n if supported else None,
        'treatment_sailing_clusters': len(sailing_ids['treatment']),
        'control_sailing_clusters': len(sailing_ids['control']),
        'treatment_guest_clusters': len(guest_ids['treatment']) if guest else None,
        'control_guest_clusters': len(guest_ids['control']) if guest else None,
        'assignment_unit': next(iter(units_seen), None), 'matched_strata': len(matched),
        'exclusion_reasons': json.dumps({f'{a}:{r}': v for (a,r),v in sorted(reasons.items())},
                                        sort_keys=True),
        'status': status,
        'causal_interpretation_status': accepted_scope['causal_interpretation_status'],
        'accepted_evaluation_status': accepted_scope['status'],
        'diagnostic_status': 'conditional_on_matched_population; original qualifications retained',
    }
    diagnostics = []
    for key, b in sorted(blocks.items(), key=lambda pair: repr(pair[0])):
        t, c = (b.arms[a] for a in ARMS)
        valid = b.supported and supported
        # Strata are support diagnostics, not individually certified inference.
        diagnostics.append({**dict.fromkeys(aggregate), 'row_kind': 'stratum',
            'stratum_id': json.dumps(key, separators=(',', ':')),
            'eligible_treatment': t.n + b.excluded['treatment'],
            'eligible_control': c.n + b.excluded['control'],
            'observed_treatment_conversions': b.raw['treatment_converted'],
            'observed_control_conversions': b.raw['control_converted'],
            'exclusion_reasons': json.dumps({f'{a}:{r}': v for (a,r),v in sorted(b.reasons.items())}, sort_keys=True),
            'supported_treatment': t.n if b.supported else 0,
            'supported_control': c.n if b.supported else 0,
            'unsupported_treatment': b.excluded['treatment'] + (0 if b.supported else t.n),
            'unsupported_control': b.excluded['control'] + (0 if b.supported else c.n),
            'matched_treatment_conversions': t.y if b.supported else None,
            'matched_control_conversions': c.y if b.supported else None,
            'treatment_probability': str(Decimal(t.y)/t.n) if valid else None,
            'counterfactual_probability': str(Decimal(c.y)/c.n) if valid else None,
            'incremental_conversion_count': str(b.effect()) if valid else None,
            'incremental_conversion': str(100*b.effect()/t.n) if valid else None,
            'treatment_sailing_clusters': len(t.sailings),
            'control_sailing_clusters': len(c.sailings), 'assignment_unit': key[6],
            'status': 'matched_stratum_diagnostic' if valid else 'unsupported_stratum_diagnostic',
            'causal_interpretation_status': aggregate['causal_interpretation_status'],
            'accepted_evaluation_status': aggregate['accepted_evaluation_status'],
            'diagnostic_status': 'no stratum CI; aggregate inference only'})
    return aggregate, diagnostics

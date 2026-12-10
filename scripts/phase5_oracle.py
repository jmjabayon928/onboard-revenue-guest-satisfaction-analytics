"""Independent PostgreSQL oracle and DAX query generator; no model dependency.

Only approved marts are queried.  All filters are selected from the frozen
interface, all SQL values are bound parameters, and all SQL is read-only.
"""
import argparse
import calendar
import csv
from datetime import date, timedelta
from decimal import Decimal
import hashlib
import json
from pathlib import Path
import time

from phase5_validate_import import parse, require, SCHEMA

ROOT = Path(__file__).resolve().parents[1]
FINANCE = '''gross_sales discount_amount sales_after_discounts refund_amount net_adjustment
 net_revenue tax_collected cogs other_variable_cost gross_profit contribution_margin
 contribution_margin_pct completed_receipts atv spend_per_spender purchasing_guest_sailings'''.split()
YIELD = 'pcd apcd occupancy_pct revenue_per_pcd revenue_per_apcd'.split()
COHORT = 'eligible_guest_sailings penetration precruise_purchase_rate'.split()
BUDGET = 'budget_amount budget_variance_usd revenue_vs_budget_pct'.split()
CAMPAIGN = '''campaign_eligible campaign_reach campaign_engaged campaign_redeemed campaign_converted
 exposure_rate engagement_rate redemption_rate conversion_rate'''.split()
SURVEY = 'survey_responses nps csat_avg csat_top2_pct survey_response_rate'.split()
VENUE = 'venue_csat_avg venue_rating_count'.split()
OPERATIONS = '''reservations_requested reservations_fulfilled lost_reservations reservation_fulfillment_rate
 available_capacity planned_capacity capacity_availability_rate average_wait_minutes'''.split()
ANALYTICAL = '''incremental_conversion incremental_conversion_count cross_sell_rate promotion_window_uplift_pct
 cannibalisation incremental_net_revenue incremental_contribution_margin campaign_roi forecast_revenue
 forecast_lower forecast_upper analytical_point_estimate analytical_lower analytical_upper analytical_status'''.split()
MEASURES = FINANCE + YIELD + COHORT + BUDGET + CAMPAIGN + SURVEY + VENUE + OPERATIONS + [
    'posting_net_amount', 'revenue_yoy_pct', 'operational_day_coverage_status'] + ANALYTICAL
MONEY = set('''gross_sales discount_amount sales_after_discounts refund_amount net_adjustment net_revenue
 tax_collected cogs other_variable_cost gross_profit contribution_margin budget_amount budget_variance_usd
 posting_net_amount'''.split())
COUNTS = set('''completed_receipts purchasing_guest_sailings pcd apcd eligible_guest_sailings survey_responses
 campaign_eligible campaign_reach campaign_engaged campaign_redeemed campaign_converted venue_rating_count
 reservations_requested reservations_fulfilled lost_reservations available_capacity planned_capacity'''.split())
SEGMENTS = {'loyalty': 'embark_loyalty_tier_key', 'cabin': 'cabin_category_key', 'party': 'party_type_key',
            'booking': 'channel_key'}
DIM = {'ship': ('dim_ship', 'ship_key'), 'sailing': ('dim_sailing', 'sailing_key'),
       'itinerary': ('dim_itinerary', 'itinerary_key'), 'embark': ('dim_embark_date', 'date_key'),
       'service': ('dim_date', 'date_key'), 'purchase': ('dim_purchase_date', 'date_key'),
       'posting': ('dim_posting_date', 'date_key'), 'received': ('dim_received_date', 'date_key'),
       'rated': ('dim_rated_service_date', 'date_key'), 'day': ('dim_day_type', 'day_type'),
       'hour': ('dim_hour', 'hour_key'), 'venue': ('dim_venue', 'venue_key'),
       'product': ('dim_product', 'product_key'), 'center': ('dim_revenue_center', 'revenue_center_key'),
       'loyalty': ('dim_loyalty_tier', 'loyalty_tier_key'), 'cabin': ('dim_cabin_category', 'cabin_category_key'),
       'party': ('dim_party_type', 'party_type_key'), 'booking': ('dim_channel', 'channel_key'),
       'tx_channel': ('dim_transaction_channel', 'channel_key'),
       'tx_tier': ('dim_transaction_loyalty_tier', 'loyalty_tier_key'),
       'issue': ('dim_issue_type', 'issue_type_key'), 'campaign': ('dim_campaign', 'campaign_key'),
       'promotion': ('dim_promotion', 'promotion_key'), 'arm': ('dim_arm', 'arm'),
       'budget': ('dim_budget_version', 'budget_version'),
       'budget_type': ('dim_budget_version', 'version_type')}
BASE = {'ship', 'sailing', 'itinerary', 'embark'}
DAY = BASE | {'service', 'day'}
SEG = set(SEGMENTS)
FIN = DAY | SEG | {'center', 'venue', 'product', 'hour', 'tx_channel', 'tx_tier'}


def ratio(num, den):
    return Decimal(num) / Decimal(den) if num is not None and den is not None and den > 0 else None


def compatible(context, supported):
    # Budget selector is not an implicit filter of any unrelated fact.
    return set(context) - {'budget', 'budget_type'} <= supported


def where(context, mapping):
    parts, args = [], []
    for k, col in mapping.items():
        if k in context:
            parts.append(f'{col} = ANY(%s)')
            args.append(context[k])
    return ' AND '.join(parts) or 'true', args


def base(alias):
    return {'ship': f'{alias}.ship_key', 'sailing': f'{alias}.sailing_key',
            'itinerary': 's.itinerary_key', 'embark': 's.embark_date_key'}


def segments(alias, transaction=False):
    return {k: f'{alias}.' + ('booking_channel_key' if transaction and k == 'booking' else col)
            for k, col in SEGMENTS.items()}


class Oracle:
    def __init__(self, conn, cutoff):
        self.conn = conn
        self.cutoff = cutoff
        self.trace = []

    def query(self, sql, args=()):
        self.trace.append({'sql': sql, 'parameters': list(args),
                           'sha256': hashlib.sha256(sql.encode()).hexdigest()})
        with self.conn.cursor() as c:
            c.execute(sql, args)
            return c.fetchall()

    def one(self, sql, args=()):
        rows = self.query(sql, args)
        require(len(rows) == 1, 'expected single SQL result')
        return rows[0]

    def finance(self, ctx):
        w, a = where(ctx, base('t') | segments('t', True) | {
            'service': 't.service_date_key', 'day': 'd.day_type', 'center': 't.revenue_center_key',
            'venue': 't.venue_key', 'product': 't.product_key', 'hour': 't.hour_key',
            'tx_channel': 't.channel_key', 'tx_tier': 'v.loyalty_tier_key'})
        g, disc, ref, adj, tax, cost, var, receipts, purchasers, pre, published = self.one(f'''
            SELECT coalesce(sum(t.gross_sales),0), coalesce(sum(t.discount_amount),0),
              coalesce(sum(t.refund_amount),0), coalesce(sum(t.net_adjustment),0),
              coalesce(sum(t.tax_collected),0), coalesce(sum(t.recognized_cogs),0),
              coalesce(sum(t.other_variable_cost),0),
              count(DISTINCT t.receipt_id) FILTER (WHERE t.completed_sale_receipt),
              count(DISTINCT (t.guest_key,t.sailing_key)) FILTER
                (WHERE t.positive_completed_purchase AND q.eligible),
              count(DISTINCT (t.guest_key,t.sailing_key)) FILTER
                (WHERE t.positive_completed_purchase AND q.eligible AND t.purchase_at < s.embark_at),
              coalesce(sum(t.net_revenue),0)
            FROM marts.fct_transaction_line t
            JOIN marts.dim_sailing s ON s.sailing_key=t.sailing_key
            JOIN marts.fct_sailing_day d ON d.sailing_key=t.sailing_key AND d.date_key=t.service_date_key
            LEFT JOIN marts.fct_guest_sailing q ON q.guest_key=t.guest_key AND q.sailing_key=t.sailing_key
            LEFT JOIN marts.dim_guest_version v ON v.guest_version_key=t.transaction_guest_version_key
            WHERE {w}''', a)
        net = g - disc - ref + adj
        require(net == published, 'recognized financial component mismatch')
        cm = net - cost - var
        return dict(zip(FINANCE, [g, disc, g-disc, ref, adj, net, tax, cost, var, net-cost, cm,
                                  ratio(cm, net), receipts, ratio(net, receipts), ratio(net, purchasers),
                                  purchasers], strict=True)), pre

    def yields(self, ctx, net):
        w, a = where(ctx, base('g') | segments('g') | {'service': 'g.date_key', 'day': 'd.day_type'})
        pcd, = self.one(f'''SELECT count(*) FROM marts.fct_guest_cruise_day g
            JOIN marts.dim_sailing s USING(sailing_key)
            JOIN marts.fct_sailing_day d ON d.sailing_key=g.sailing_key AND d.date_key=g.date_key
            WHERE g.eligible_pcd AND {w}''', a)
        w, a = where(ctx, base('d') | {'service': 'd.date_key', 'day': 'd.day_type'})
        apcd, days, eligible_days = self.one(f'''SELECT coalesce(sum(d.apcd),0), count(*),
            count(*) FILTER (WHERE d.day_type<>'debark') FROM marts.fct_sailing_day d
            JOIN marts.dim_sailing s USING(sailing_key) WHERE {w}''', a)
        coverage_ok = compatible(ctx, DAY | SEG | {'venue', 'center'})
        pcd_ok = coverage_ok and not (days and not eligible_days)
        coverage = 'no_operational_rows' if not days else 'debark_only' if not eligible_days else 'operational_rows_present'
        apcd_ok = compatible(ctx, DAY)
        return {'pcd': pcd if pcd_ok else None, 'apcd': apcd if apcd_ok else None,
                'operational_day_coverage_status': coverage if coverage_ok else None,
                'occupancy_pct': ratio(pcd, apcd) if pcd_ok and apcd_ok else None,
                'revenue_per_pcd': ratio(net, pcd) if pcd_ok else None,
                'revenue_per_apcd': ratio(net, apcd) if apcd_ok else None}

    def cohort(self, ctx):
        w, a = where(ctx, base('g') | segments('g'))
        return self.one(f'''SELECT count(*) FROM marts.fct_guest_sailing g
            JOIN marts.dim_sailing s USING(sailing_key) WHERE g.eligible AND {w}''', a)[0]

    def survey(self, ctx, base_count):
        w, a = where(ctx, base('r') | segments('r'))
        n, valid_nps, promoters, detractors, csat_n, csat_sum, top = self.one(f'''
            SELECT count(DISTINCT (r.guest_key,r.sailing_key)), count(*) FILTER (WHERE r.recommendation_score BETWEEN 0 AND 10),
              count(*) FILTER (WHERE r.recommendation_score BETWEEN 9 AND 10),
              count(*) FILTER (WHERE r.recommendation_score BETWEEN 0 AND 6),
              count(r.overall_csat), sum(r.overall_csat),
              count(*) FILTER (WHERE r.overall_csat IN (4,5))
            FROM marts.fct_survey_response r JOIN marts.dim_sailing s USING(sailing_key)
            JOIN marts.fct_guest_sailing g ON g.guest_key=r.guest_key AND g.sailing_key=r.sailing_key
            WHERE g.eligible AND {w}''', a)
        return dict(zip(SURVEY, [n, ratio(100*(promoters-detractors),valid_nps),
                                ratio(csat_sum,csat_n), ratio(top,csat_n), ratio(n,base_count)], strict=True))

    def venue(self, ctx):
        w, a = where(ctx, base('r') | segments('r') | {'venue': 'r.venue_key',
            'center': 'v.revenue_center_key', 'issue': 'r.issue_type_key',
            'rated': "to_char(r.rated_service_date,'YYYY-MM-DD')"})
        n, amount = self.one(f'''SELECT count(r.csat),sum(r.csat) FROM marts.fct_venue_rating r
            JOIN marts.dim_sailing s USING(sailing_key) JOIN marts.dim_venue v USING(venue_key)
            WHERE {w}''', a)
        return {'venue_rating_count': n, 'venue_csat_avg': ratio(amount,n)}

    def operations(self, ctx):
        w, a = where(ctx, base('o') | {'center': 'v.revenue_center_key', 'venue': 'o.venue_key',
            'service': 'o.date_key', 'day': 'd.day_type'})
        req, full, lost, avail, planned, wait = self.one(f'''SELECT sum(o.reservations_requested),
            sum(o.reservations_fulfilled),sum(o.lost_reservations),sum(o.available_capacity),
            sum(o.planned_capacity),avg(o.wait_minutes) FROM marts.mart_venue_operations o
            JOIN marts.dim_sailing s USING(sailing_key) JOIN marts.dim_venue v USING(venue_key)
            JOIN marts.fct_sailing_day d ON d.sailing_key=o.sailing_key AND d.date_key=o.date_key
            WHERE {w}''', a)
        req,full,lost,avail,planned = (0 if v is None else v for v in (req,full,lost,avail,planned))
        return dict(zip(OPERATIONS, [req,full,lost,ratio(full,req),avail,planned,ratio(avail,planned),wait], strict=True))

    def campaign(self, ctx):
        w, a = where(ctx, base('e') | {k: f'e.{k}_key' for k in ('campaign','promotion')} | {'arm':'e.arm'})
        eligible, reached, engaged, redeemed, converted = self.one(f'''SELECT count(*),
            count(*) FILTER (WHERE exposed), count(*) FILTER (WHERE exposed AND engaged),
            count(*) FILTER (WHERE exposed AND redeemed),count(*) FILTER (WHERE converted)
            FROM (SELECT DISTINCT e.instance_id,e.guest_key,e.sailing_key,e.exposed,e.engaged,e.redeemed,e.converted
                  FROM marts.fct_campaign_exposure e JOIN marts.dim_sailing s USING(sailing_key)
                  WHERE {w}) x''', a)
        return dict(zip(CAMPAIGN, [eligible,reached,engaged,redeemed,converted,
                                  ratio(reached,eligible),ratio(engaged,reached),ratio(redeemed,reached),
                                  ratio(converted,eligible) if len(ctx.get('arm',[]))==1 else None], strict=True))

    def budget(self, ctx, net):
        if len(ctx.get('budget',[])) != 1:
            return dict.fromkeys(BUDGET)
        version = ctx['budget'][0]
        types = self.query('SELECT DISTINCT version_type FROM marts.dim_budget_version WHERE budget_version=%s', [version])
        if len(types)!=1 or ('budget_type' in ctx and ctx['budget_type'] != [types[0][0]]):
            return dict.fromkeys(BUDGET)
        w, a = where(ctx, base('d') | {'service':'d.date_key','day':'d.day_type','center':'c.revenue_center_key'})
        wa, aa = where(ctx, base('b') | {'service':'b.date_key','day':'x.day_type','center':'b.revenue_center_key'})
        # Calendar population is independent of allocated rows. FULL JOIN rejects
        # missing, duplicate and unexpected allocation keys (including debark).
        expected, missing, unexpected, duplicate, amount = self.one(f'''
          WITH scope AS (SELECT d.sailing_key,d.date_key,c.revenue_center_key,
              d.eligible_cruise_day AND d.day_type<>'debark' AND d.planned_guest_count>0 AS planned
            FROM marts.mart_sailing_day_context d JOIN marts.dim_sailing s USING(sailing_key)
            CROSS JOIN marts.dim_revenue_center c WHERE {w}),
          actual AS (SELECT b.sailing_key,b.date_key,b.revenue_center_key,count(*) AS n,sum(b.allocated_amount) AS amount
            FROM marts.fct_budget_allocated b JOIN marts.dim_budget_version v USING(budget_version_key)
            JOIN marts.dim_sailing s ON s.sailing_key=b.sailing_key
            LEFT JOIN marts.mart_sailing_day_context x ON x.sailing_key=b.sailing_key AND x.date_key=b.date_key
            WHERE {wa} AND v.budget_version=%s AND v.version_type=%s AND v.issue_date<=%s::date GROUP BY 1,2,3)
          SELECT count(*) FILTER (WHERE q.planned),count(*) FILTER (WHERE q.planned AND a.n IS NULL),
            count(*) FILTER (WHERE q.planned IS DISTINCT FROM true AND a.n IS NOT NULL),count(*) FILTER (WHERE a.n>1),
            sum(a.amount) FROM scope q FULL JOIN actual a USING(sailing_key,date_key,revenue_center_key)
          ''', a+aa+[version,types[0][0],self.cutoff])
        if not expected or missing or unexpected or duplicate:
            return dict.fromkeys(BUDGET)
        return {'budget_amount':amount,'budget_variance_usd':net-amount,
                'revenue_vs_budget_pct':ratio(net,amount)-1 if amount and amount>0 else None}

    def yoy(self, ctx, net):
        if 'service' not in ctx or 'sailing' in ctx or 'embark' in ctx or 'day' in ctx:
            return None
        current = sorted(date.fromisoformat(x) for x in ctx['service'])
        if not current or current != dates(current[0],current[-1]):
            return None
        # Full calendar months compare with full prior calendar months, including
        # leap-year differences; partial windows need equivalent contiguous dates.
        first,last=current[0],current[-1]
        if first.day==1 and last.day==calendar.monthrange(last.year,last.month)[1]:
            prior=dates(first.replace(year=first.year-1),date(last.year-1,last.month,calendar.monthrange(last.year-1,last.month)[1]))
        else:
            try:
                prior=[x.replace(year=x.year-1) for x in current]
            except ValueError:
                return None
            if prior!=dates(prior[0],prior[-1]):
                return None
        for days in (current,prior):
            if days[-1] > date.fromisoformat(self.cutoff):
                return None
            w,a = where(ctx | {'service':[x.isoformat() for x in days]},
                        base('d') | {'service':'d.date_key'})
            observed, = self.one(f'''SELECT count(DISTINCT d.date_key) FROM marts.fct_sailing_day d
                JOIN marts.dim_sailing s USING(sailing_key) WHERE {w}''',a)
            if observed != len(days):
                return None
        p,_ = self.finance(ctx | {'service':[x.isoformat() for x in prior]})
        val = ratio(net,p['net_revenue'])
        return val-1 if val is not None else None

    def posting(self,ctx):
        w,a = where(ctx,base('p')|{'service':'p.service_date_key','posting':'p.posting_date_key'})
        return self.one(f'''SELECT coalesce(sum(p.posting_net_amount),0)
            FROM marts.mart_financial_posting_daily p JOIN marts.dim_sailing s USING(sailing_key)
            WHERE {w}''',a)[0]

    def commercial_compatible(self, ctx):
        """Check conformed ship/venue/product membership, independently of sales.

        An empty eligible cohort is not itself an incompatible product. If an
        existing sailing is explicitly selected, its ship constrains compatibility.
        """
        if not ({'venue', 'product'} & set(ctx)):
            return True
        w, a = where(ctx, base('s'))
        # s is the governed sailing dimension; its ship membership is independent
        # of transactions and of whether a selected product has sales.
        selected = {r[0] for r in self.query(f'SELECT DISTINCT s.ship_key FROM marts.dim_sailing s WHERE {w}', a)}
        universe = {r[0] for r in self.query('SELECT ship_key FROM marts.dim_ship')}
        selected = selected or (set(ctx['ship']) if 'ship' in ctx else universe)
        if 'ship' in ctx:
            selected &= set(ctx['ship'])
        centers = set(ctx['center']) if 'center' in ctx else None
        venues = products = None
        if 'venue' in ctx:
            venues = [(ship, center) for ship, center in self.query('''SELECT ship_key, revenue_center_key
                FROM marts.dim_venue WHERE venue_key=ANY(%s)''', [ctx['venue']])
                if ship in selected and (centers is None or center in centers)]
            if not venues:
                return False
        if 'product' in ctx:
            products = [(ship, center) for ship, center in self.query('''SELECT l.ship_key, p.revenue_center_key
                FROM marts.dim_product p JOIN marts.mart_product_labels l USING(product_key)
                WHERE p.product_key=ANY(%s)''', [ctx['product']])
                if (ship is None or ship in selected) and (centers is None or center in centers)]
            if not products:
                return False
        if venues is not None and products is not None:
            return any(vc == pc and (ps is None or vs == ps) for vs, vc in venues for ps, pc in products)
        return True

    def measure_values(self,ctx):
        out = dict.fromkeys(MEASURES)
        if not self.commercial_compatible(ctx):
            return out
        net = None
        if compatible(ctx, FIN):
            f,pre = self.finance(ctx)
            out.update(f)
            net = f['net_revenue']
            out['revenue_yoy_pct'] = self.yoy(ctx,net)
        if compatible(ctx, DAY|SEG|{'center','venue'}):
            out.update(self.yields(ctx,net))
        if compatible(ctx,BASE|SEG|{'venue','product','center'}):
            eligible = self.cohort(ctx)
            out['eligible_guest_sailings'] = eligible
            if net is not None:
                out['penetration'] = ratio(out['purchasing_guest_sailings'],eligible)
                if compatible(ctx,BASE|SEG|{'product'}):
                    out['precruise_purchase_rate'] = ratio(pre,eligible)
            if compatible(ctx,BASE|SEG):
                out.update(self.survey(ctx,eligible))
        if compatible(ctx,BASE|SEG|{'venue','center','issue','rated'}):
            out.update(self.venue(ctx))
        if compatible(ctx,DAY|{'venue','center'}):
            out.update(self.operations(ctx))
        if compatible(ctx,BASE|{'promotion','campaign','arm'}):
            out.update(self.campaign(ctx))
        if compatible(ctx,DAY|{'center'}) and net is not None:
            out.update(self.budget(ctx,net))
        if compatible(ctx,BASE|{'service','posting'}):
            out['posting_net_amount']=self.posting(ctx)
        return out


def dates(start,end):
    return [start+timedelta(days=i) for i in range((end-start).days+1)]


def period(start,end):
    return [x.isoformat() for x in dates(date.fromisoformat(start),date.fromisoformat(end))]


def unavailable(o, case, reason):
    """Record an absent optional example in the persisted SQL discovery trace."""
    o.trace.append({'discovery_case': case, 'status': 'unavailable', 'limitation': reason})


def discover_budget(o, cases):
    """Discover genuine families from the governed dimension, not assumed examples."""
    inventory = o.query('''SELECT budget_version,version_type,count(*),min(issue_date),max(issue_date),
        count(*) FILTER (WHERE issue_date<=%s::date)
        FROM marts.dim_budget_version GROUP BY 1,2 ORDER BY 1,2''', [o.cutoff])
    o.trace.append({'discovery_inventory': 'budget_family_type', 'cutoff': o.cutoff,
        'rows': [dict(budget_version=family, version_type=kind, version_keys=n,
                      first_issue_date=first, last_issue_date=last, cutoff_valid_keys=valid)
                 for family,kind,n,first,last,valid in inventory]})
    families = {}
    for family, kind, n, _, _, valid in inventory:
        require(family and kind in ('approved', 'revised_forecast') and 0 <= valid <= n and n > 0,
                'invalid governed budget family/type inventory')
        types = families.setdefault(family, {})
        require(kind not in types, 'duplicate budget family/type inventory')
        types[kind] = valid
    # This is the mandatory accepted generator family, not an optional example.
    require(set(families.get('approved-v1', {})) == {'approved'}
            and families['approved-v1']['approved'] > 0,
            'mandatory approved-v1 family missing, mixed-type or unavailable at cutoff')
    revised = sorted(family for family, types in families.items()
                     if set(types) == {'revised_forecast'})
    if revised:
        family = next((f for f in revised if families[f]['revised_forecast'] > 0), revised[0])
        cases['revised_budget'] = {'budget': [family]}
        if not families[family]['revised_forecast']:
            unavailable(o, 'revised_budget_cutoff_coverage',
                        'Genuine revised family found, but no version keys valid at cutoff; blank check retained.')
    else:
        unavailable(o, 'revised_budget', 'No single-type revised_forecast budget family in governed inventory.')
    alternatives = sorted(set(families) - {'approved-v1'})
    if alternatives:
        other = cases.get('revised_budget', {}).get('budget', alternatives)[0]
        cases['mixed_budget'] = {'budget': ['approved-v1', other]}
    else:
        unavailable(o, 'mixed_budget', 'Only approved-v1 exists; no genuine second family for native mixed selection.')
    cases['missing_budget'] = {'budget': ['not-a-budget-family']}
    # Intentional incompatible filter, using the governed enum even if absent.
    cases['budget_type_mismatch'] = {'budget': ['approved-v1'], 'budget_type': ['revised_forecast']}


def discover(o):
    """Discover actual contexts; fail mandatory invariants and record absent optional examples."""
    def example(case, sql, reason, args=()):
        rows = o.query(sql, args)
        require(len(rows) <= 1, f'discovery {case}: expected at most one example')
        if not rows:
            unavailable(o, case, reason)
            return None
        return rows[0]

    def pick(case, sql, args=()):
        rows = o.query(sql, args)
        require(len(rows) == 1 and rows[0][0] is not None,
                f'mandatory discovery {case}: expected one non-null result')
        return rows[0][0]
    ships=o.query('SELECT ship_id,ship_key FROM marts.dim_ship ORDER BY ship_id')
    require(len(ships)==2 and len({key for _,key in ships})==2
            and all(label and key for label,key in ships),'expected two distinct governed ships')
    cases={'fleet':{},'fleet_budget':{'budget':['approved-v1']}}
    discover_budget(o, cases)
    for label,key in ships:
        cases[f'ship_{label}']={'ship':[key],'budget':['approved-v1']}
    sails=[x[0] for x in o.query('SELECT sailing_key FROM marts.dim_sailing ORDER BY embark_date_key,sailing_key LIMIT 2')]
    require(len(sails)==2 and len(set(sails))==2 and all(sails), 'mandatory two distinct sailing contexts unavailable')
    cases['single_sailing']={'sailing':sails[:1]}
    cases['multi_sailing']={'sailing':sails}
    # The accepted full calendar and sailing-day mart guarantee cross-month coverage.
    cross = pick('cross_month_sailing',
        "SELECT sailing_key FROM marts.dim_sailing WHERE left(embark_date_key,7)<>left(debark_date_key,7) AND debark_date_key<=%s ORDER BY embark_date_key,sailing_key LIMIT 1",
        [o.cutoff])
    cases['cross_month_sailing']={'sailing':[cross]}
    months = o.query("SELECT DISTINCT left(date_key,7) FROM marts.fct_sailing_day WHERE sailing_key=%s ORDER BY 1",[cross])
    require(len(months) >= 2, 'mandatory cross-month sailing-day coverage missing')
    for i,(month,) in enumerate(months):
        year,mon=map(int,month.split('-'))
        cases[f'cross_month_part_{i}']={'sailing':[cross],'service':period(month+'-01',f'{month}-{calendar.monthrange(year,mon)[1]:02d}')}
    cases['weighted_both_ships']={'ship':[key for _,key in ships]}
    for label,start,end in [('month','2025-08-01','2025-08-31'),('quarter','2025-07-01','2025-09-30'),
                            ('year','2025-01-01','2025-12-31'),('no_prior','2023-01-01','2023-01-31'),
                            ('future','2026-04-01','2026-04-30')]:
        cases[label]={'service':period(start,end),'budget':['approved-v1']}
    for key in ('center','venue','product','loyalty','cabin','party','booking','hour','issue','tx_channel','tx_tier','promotion','campaign'):
        tab,col=DIM[key]
        tab={'dim_transaction_channel':'dim_channel','dim_transaction_loyalty_tier':'dim_loyalty_tier'}.get(tab,tab)
        sql = f'SELECT {col} FROM marts.{tab} WHERE {col} IS NOT NULL ORDER BY {col} LIMIT 1'
        if key == 'issue':
            row = example(key, sql, 'No observed issue category in governed dimension.')
            if row is not None:
                cases[key] = {key: [row[0]]}
        else:
            cases[key] = {key: [pick(key, sql)]}
    for role in ('purchase','posting','received','rated','embark'):
        cases[role]={role:period('2025-08-01','2025-08-31')}
    cases['debark_only']={'day':['debark']}
    cases['sea_days']={'day':['sea']}
    cases['arm_treatment']={'arm':['treatment']}
    cases['arm_control']={'arm':['control']}
    cases['mixed_arms']={'arm':['treatment','control']}
    cases['unsupported_budget_venue']=cases['venue']|{'budget':['approved-v1']}
    cases['unsupported_budget_segment']=cases['loyalty']|{'budget':['approved-v1']}
    cases['unsupported_segment_hour']=cases['loyalty']|cases['hour']
    cases['unsupported_campaign_date']=cases['campaign']|cases['month']
    # Actual populated cohort with no sales in a selected product (if available).
    zero=o.query('''SELECT s.sailing_key,p.product_key FROM marts.dim_sailing s
        CROSS JOIN marts.dim_product p JOIN marts.mart_product_labels l ON l.product_key=p.product_key
        WHERE EXISTS(SELECT 1 FROM marts.fct_guest_sailing g WHERE g.sailing_key=s.sailing_key AND g.eligible)
        AND (l.ship_key=s.ship_key OR (l.ship_key IS NULL AND
            (SELECT count(DISTINCT t.ship_key) FROM marts.fct_transaction_line t WHERE t.product_key=p.product_key)
              =(SELECT count(*) FROM marts.dim_ship)))
        AND p.effective_from<=s.debark_date_key::date
        AND (p.effective_to IS NULL OR p.effective_to>=s.embark_date_key::date)
        AND EXISTS(SELECT 1 FROM marts.dim_venue v WHERE v.ship_key=s.ship_key
            AND v.revenue_center_key=p.revenue_center_key
            AND v.effective_from<=s.debark_date_key::date
            AND (v.effective_to IS NULL OR v.effective_to>=s.embark_date_key::date))
        AND NOT EXISTS(SELECT 1 FROM marts.fct_transaction_line t WHERE t.sailing_key=s.sailing_key AND t.product_key=p.product_key)
        ORDER BY s.sailing_key,p.product_key LIMIT 1''')
    if zero:
        cases['zero_product_activity']={'sailing':[zero[0][0]],'product':[zero[0][1]]}
    else:
        unavailable(o, 'zero_product_activity', 'No governed compatible eligible zero-product context found; not fabricated.')
    incompatible=o.query('''SELECT s.sailing_key,p.product_key FROM marts.dim_sailing s
        CROSS JOIN marts.dim_product p JOIN marts.mart_product_labels l ON l.product_key=p.product_key
        WHERE l.ship_key IS NOT NULL AND l.ship_key<>s.ship_key
        AND EXISTS(SELECT 1 FROM marts.fct_guest_sailing g WHERE g.sailing_key=s.sailing_key AND g.eligible)
        ORDER BY s.sailing_key,p.product_key LIMIT 1''')
    # The accepted two-ship catalog includes ship-specific products. Keep this mandatory.
    require(len(incompatible)==1, 'mandatory incompatible product/sailing example missing')
    cases['incompatible_product_sailing']={'sailing':[incompatible[0][0]],'product':[incompatible[0][1]]}
    pair=o.query('''SELECT s.sailing_key,s.ship_key,t.venue_key,t.product_key,t.revenue_center_key
        FROM marts.fct_transaction_line t JOIN marts.dim_sailing s USING(sailing_key)
        JOIN marts.dim_venue v ON v.venue_key=t.venue_key AND v.ship_key=s.ship_key
        JOIN marts.dim_product p ON p.product_key=t.product_key
        JOIN marts.mart_product_labels l ON l.product_key=p.product_key
        WHERE t.revenue_center_key=v.revenue_center_key AND p.revenue_center_key=v.revenue_center_key
        AND (l.ship_key IS NULL OR l.ship_key=s.ship_key)
        AND EXISTS(SELECT 1 FROM marts.fct_guest_sailing g WHERE g.sailing_key=s.sailing_key AND g.eligible)
        ORDER BY s.sailing_key,t.venue_key,t.product_key LIMIT 1''')
    require(bool(pair),'no compatible commercial key example')
    sail,ship,venue,product,center=pair[0]
    cases['compatible_commercial_keys']={k:[v] for k,v in zip(('sailing','ship','venue','product','center'),pair[0],strict=True)}
    cases['incompatible_ship_venue']={'ship':[next(k for _,k in ships if k!=ship)],'venue':[venue]}
    cases['incompatible_center_product']={'ship':[ship],'product':[product],
        'center':[pick('alternate_revenue_center', "SELECT revenue_center_key FROM marts.dim_revenue_center WHERE revenue_center_key<>%s ORDER BY 1 LIMIT 1",[center])]}
    # Final interpretation cases: full leap-February mapping, contiguous partial,
    # impossible Feb 29 partial mapping, missing days and future coverage.
    for label,start,end in [('leap_full','2024-02-01','2024-02-29'),
                            ('partial_contiguous','2025-08-03','2025-08-16'),
                            ('invalid_leap_partial','2024-02-20','2024-02-29')]:
        cases[label]={'service':period(start,end)}
    cases['noncontiguous_calendar']={'service':['2025-08-01','2025-08-03']}
    # Positive response count and equal promoter/detractor counts; do not fake zero.
    equal=o.query('''SELECT r.sailing_key,r.embark_loyalty_tier_key,r.cabin_category_key,r.party_type_key,r.channel_key
        FROM marts.fct_survey_response r JOIN marts.fct_guest_sailing g
        ON r.guest_key=g.guest_key AND r.sailing_key=g.sailing_key WHERE g.eligible
        GROUP BY 1,2,3,4,5 HAVING count(*) FILTER (WHERE recommendation_score BETWEEN 0 AND 10)>0
        AND count(*) FILTER (WHERE recommendation_score BETWEEN 9 AND 10)=
            count(*) FILTER (WHERE recommendation_score BETWEEN 0 AND 6)
        ORDER BY 1,2,3,4,5 LIMIT 1''')
    if equal:
        cases['measured_zero_nps']={k:[v] for k,v in zip(['sailing','loyalty','cabin','party','booking'],equal[0],strict=True)}
    else:
        unavailable(o, 'measured_zero_nps', 'No measured zero NPS segment cell found.')
    # Search whole-sailing segment cells, retaining a positive eligible denominator.
    z=o.query('''SELECT sailing_key,embark_loyalty_tier_key,cabin_category_key,party_type_key,channel_key
        FROM marts.fct_guest_sailing WHERE eligible GROUP BY 1,2,3,4,5
        HAVING count(*) FILTER (WHERE survey_responded)=0 ORDER BY 1,2,3,4,5 LIMIT 1''')
    if z:
        cases['zero_survey']={k:[v] for k,v in zip(['sailing','loyalty','cabin','party','booking'],z[0],strict=True)}
    else:
        unavailable(o, 'zero_survey', 'No actual positive-eligible/no-survey segment cell found.')
    # An empty recognized cohort tests no denominator, not a fabricated sale.
    cases['empty_cohort']={'sailing':['not-a-sailing']}
    return cases


def dax_string(x):
    return '"'+str(x).replace('"','""')+'"'


def dax_query(case,ctx,measures):
    filters=[]
    for key,values in ctx.items():
        table,col=DIM[key]
        filters.append('TREATAS({'+','.join(map(dax_string,values))+'},\''+table+'\'['+col+'])')
    args=', '.join(filters)
    rows=[]
    for name in measures:
        value=f"'_Measures'[{name}]"
        if args:
            value=f'CALCULATE({value}, {args})'
        fmt = "0.0000" if name in MONEY else "0.################" if name in COUNTS else "0.000000000000000E+00"
        output = value if kind(name) == 'text' else f'FORMAT({value}, "{fmt}", "en-US")'
        rows.append(f'ROW("case_id", {dax_string(case)}, "metric_id", "{name}", '
                    f'"is_blank", ISBLANK({value}), "value", IF(ISBLANK({value}), "", {output}))')
    return 'EVALUATE\nUNION(\n'+',\n'.join(rows)+'\n)\nORDER BY [metric_id]\n'


def kind(name):
    return 'money' if name in MONEY else 'count' if name in COUNTS else 'text' if name in ('analytical_status','operational_day_coverage_status') else 'number'


def write_expected(out,records):
    with (out/'expected.csv').open('w',newline='',encoding='utf-8') as f:
        w=csv.DictWriter(f,fieldnames=['case_id','metric_id','kind','is_blank','value','status'])
        w.writeheader()
        w.writerows(records)


def run_sql(dsn,output):
    import psycopg
    schema=parse(SCHEMA.read_bytes())
    cutoff=schema['identity']['cutoff']
    output.mkdir(parents=True,exist_ok=False)
    start=time.monotonic()
    with psycopg.connect(dsn) as conn:
        conn.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY')
        db,role=conn.execute('SELECT current_database(),current_user').fetchone()
        require((db,role)==('aurelia_release_full','aurelia_bi'),'wrong read-only environment')
        oracle=Oracle(conn,cutoff)
        cases=discover(oracle)
        records=[]
        for name,ctx in cases.items():
            values=oracle.measure_values(ctx)
            for metric,value in values.items():
                if metric in ANALYTICAL:
                    continue
                records.append({'case_id':name,'metric_id':metric,'kind':kind(metric),
                    'is_blank':str(value is None).lower(),'value':'' if value is None else str(value),'status':'expected'})
            (output/f'{name}.dax').write_text(dax_query(name,ctx,[m for m in MEASURES if m not in ANALYTICAL]),encoding='utf-8')
        write_expected(output,records)
        (output/'matrix.json').write_text(json.dumps({'identity':schema['identity'],'contexts':cases,
            'sql_trace':oracle.trace,'seconds':time.monotonic()-start},indent=2,default=str),encoding='utf-8')
    print(f'Generated {len(records)} SQL expected values across {len(cases)} contexts; no DAX executed.')


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output',type=Path)
    args=parser.parse_args()
    # libpq reads credentials from environment / passfile, not command arguments or Git.
    run_sql('host=localhost port=55433 dbname=aurelia_release_full user=aurelia_bi',args.output)


if __name__=='__main__':
    main()

"""Statistical contract checks independent of the production simulation."""
import math

from generator.validation.effects import (
    IDS, _classify, _summary, arm_bootstrap, cluster_bootstrap, read_truth, summarize_runs,
)


def test_public_answer_key_preserves_accepted_bounds_and_seed_set():
    truth = read_truth()
    assert set(truth["bounds"]) == set(IDS)
    assert truth["seed_set"] == [42, 104729, 130363]
    assert truth["bootstrap"] == {"replicates": 2000, "seed": 7301, "level": .95}
    assert truth["bounds"]["E4"]["two_window_net_uplift"] == [.08, .22]
    assert truth["bounds"]["E9"]["revenue_budget_variance"] == [-.24, -.12]
    assert truth["bounds"]["E11"]["issue_csat_difference"] == [-1.50, -.90]


def test_cluster_intervals_are_reproducible():
    rows = [[i, 10] for i in range(1, 13)]
    def statistic(a):
        return {"share": a[0] / a[1]}

    a = cluster_bootstrap(rows, statistic, label="test", replicates=100)
    b = cluster_bootstrap(rows, statistic, label="test", replicates=100)
    assert a == b
    assert math.isclose(a[0]["share"], .65)
    assert a[1]["share"][0] < .65 < a[1]["share"][1]


def test_arm_bootstrap_uses_observed_control():
    rows = [{"arm": "treatment", "values": [130]}, {"arm": "treatment", "values": [140]},
            {"arm": "control", "values": [95]}, {"arm": "control", "values": [105]}]
    point, interval = arm_bootstrap(
        rows, lambda t, c: {"ratio": t[0] / c[0]}, label="test", replicates=100
    )
    assert math.isclose(point["ratio"], 1.35)
    assert interval["ratio"][0] < 1.35 < interval["ratio"][1]


def test_no_false_pass_underpowered_missing_interval_or_diagnostic_failure():
    for enough, interval, failures, expected in (
        (False, [.1, .3], [], "underpowered"),
        (True, None, [], "failed"),
        (True, [.1, .3], ["placebo failed"], "failed"),
        (True, [.1, .3], [], "passed"),
    ):
        report = _summary({"value": .2}, {"value": interval}, enough, {}, failures=failures)
        _classify(report, {"value": [.1, .3]})
        assert report["status"] == expected


def test_independent_seeds_and_null_joint_gate():
    def run(seed, positive=False):
        effects = {
            e: {"status": "passed", "diagnostics": {"positive_ci_excludes_zero": positive}}
            for e in IDS
        }
        return {"seed": seed, "scale": "full", "scenario": "controlled",
                "variant": "null_effect", "effects": effects,
                "quality_audit": {"invalid_financial_fixture_cases": 0}}
    runs = [run(42), run(104729, True), run(130363)]
    assert summarize_runs(runs)["status"] == "passed"
    assert summarize_runs(runs[:2])["status"] == "not_certified"
    assert summarize_runs([run(42, True), run(104729, True), run(130363)])["status"] == "not_certified"

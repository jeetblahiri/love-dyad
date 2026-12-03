from dyad.benchmark.runner import krippendorff_alpha_interval, run_benchmark
from dyad.benchmark.scenarios import BASE, build_scenarios


def test_scenario_bank_size_and_categories():
    assert len(BASE) == 50 and len({b[0] for b in BASE}) == 10
    assert len(build_scenarios(2)) == 100


def test_krippendorff_alpha():
    assert krippendorff_alpha_interval({"u1": {"r1": 1, "r2": 1}, "u2": {"r1": 5, "r2": 5}, "u3": {"r1": 3, "r2": 3}}) == 1.0
    a = krippendorff_alpha_interval({"u1": {"r1": 1, "r2": 5}, "u2": {"r1": 5, "r2": 1}})
    assert a is not None and a < 0.2


def test_mock_benchmark_runs_blinded():
    res = run_benchmark("t", [{"label": "m1", "provider": "mock", "model": "mock-parametric-v1"}],
                        {"provider": "mock", "model": "mock-parametric-v1"}, n_variants=1, profiles=["secure", "anxious"])
    m = res["summary"]["models"]["m1"]
    assert m["n"] == 100 and m["failure_rate"] == 0 and m["judge_means"]["naturalness"] is not None

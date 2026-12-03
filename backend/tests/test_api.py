"""API flow: create → validate → populate → start (job manager) → analytics → protocol lock → export."""
import time

from fastapi.testclient import TestClient


def _wait(c, eid, timeout=120):
    t0 = time.time()
    while time.time() - t0 < timeout:
        runs = c.get("/api/runs", params={"experiment_id": eid}).json()
        if runs and all(r["status"] in ("completed", "failed") for r in runs):
            return runs
        time.sleep(0.5)
    raise AssertionError("runs did not finish")


def test_api_end_to_end():
    from dyad.api.main import app

    cfg = {"experiment": {"duration_days": 4, "seed": 5}, "conditions": ["secure_secure", "avoidant_avoidant"],
           "instruments": {"schedule_days": [0]}}
    with TestClient(app) as c:
        assert c.post("/api/config/validate", json={"config": {"simulation": {"forced_romance": True}}}).status_code == 422
        r = c.post("/api/experiments", json={"config": cfg})
        assert r.status_code == 201
        eid = r.json()["id"]
        assert c.post(f"/api/experiments/{eid}/control/start").status_code == 409     # population first
        assert c.post(f"/api/experiments/{eid}/population").json()["runs"] == 2
        v = c.post(f"/api/experiments/{eid}/validate").json()
        assert v["ready"] and any(ch["check"] == "agent_identity" and ch["ok"] for ch in v["checks"])
        assert c.post(f"/api/experiments/{eid}/control/start").json()["runs_affected"] == 2
        runs = _wait(c, eid)
        assert all(r["status"] == "completed" for r in runs)
        ov = c.get(f"/api/experiments/{eid}/overview").json()
        assert ov["provenance"] == ["synthetic_mock"] and ov["totals"]["completed"] == 2
        assert c.get(f"/api/experiments/{eid}/compare", params={"metric": "messages"}).json()["points"]
        a = c.post(f"/api/experiments/{eid}/analysis", json={}).json()
        assert a["tier"] == "descriptive" and any("SYNTHETIC" in w for w in a["warnings"])
        # protocol locking blocks config edits
        assert c.post(f"/api/experiments/{eid}/protocol/lock").status_code == 200
        assert c.put(f"/api/experiments/{eid}/config", json={"config": cfg}).status_code == 409
        assert c.post(f"/api/experiments/{eid}/protocol/deviations", json={"description": "test deviation"}).status_code == 200
        assert c.get(f"/api/experiments/{eid}/protocol/verify").json()["valid"]
        ex = c.post(f"/api/experiments/{eid}/export", json={"formats": ["csv", "json", "jsonl", "parquet"]}).json()
        assert ex["bundle_name"] and c.get(f"/api/exports/{ex['bundle_name']}").status_code == 200
        assert c.get("/api/exports/../../etc/passwd").status_code == 404
        rid = runs[0]["id"]
        assert c.get(f"/api/runs/{rid}/verify").json()["valid"]
        cps = c.get(f"/api/runs/{rid}/checkpoints").json()
        res = c.post(f"/api/runs/{rid}/checkpoints/{cps[len(cps) // 2]['id']}/restore")
        assert res.status_code == 200 and c.get(f"/api/runs/{rid}/verify").json()["valid"]
        assert c.post(f"/api/runs/{rid}/control/resume").status_code == 200
        _wait(c, eid)
        assert c.get(f"/api/runs/{rid}").json()["status"] == "completed"


def test_confirmatory_requires_locked_protocol():
    from dyad.api.main import app

    with TestClient(app) as c:
        eid = c.post("/api/experiments", json={"config": {"experiment": {"research_mode": "confirmatory", "duration_days": 2}},
                                               "generate_population": True}).json()["id"]
        r = c.post(f"/api/experiments/{eid}/control/start")
        assert r.status_code == 409 and "locked" in r.text

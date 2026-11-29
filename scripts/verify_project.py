"""Local integration smoke test for SolarGuard. Run from project root after pip install."""
from __future__ import annotations
import sys
from pathlib import Path
from datetime import datetime

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from backend.app import app, initialize_database, bootstrap_demo_data  # noqa: E402


def check(condition, message):
    if not condition:
        raise AssertionError(message)
    print(f"PASS  {message}")


def main():
    initialize_database()
    bootstrap_demo_data()
    client = app.test_client()

    health = client.get("/api/health")
    check(health.status_code == 200 and health.json["database"] == "connected", "health and SQL database")

    results = client.get("/api/results")
    check(results.status_code == 200 and results.json["summary"]["rows"] > 0, "analysis results and summary metrics")
    check(len(results.json["records"]) == results.json["summary"]["rows"], "complete aligned records returned")

    records = client.get("/api/records?status=flagged&limit=50")
    check(records.status_code == 200 and records.json["storage"] == "SQL", "Data Explorer reads filtered records from SQL")
    check(records.json["total"] >= len(records.json["records"]), "SQL record pagination metadata")

    events = client.get("/api/events")
    check(events.status_code == 200 and all(k in events.json for k in ("alarms", "maintenance", "cleaning")), "supporting event records")
    check(client.get("/api/source-files").status_code == 200, "source-file inventory")
    check(client.get("/api/history").status_code == 200, "investigation history")
    check(client.get("/api/dvl-map").status_code == 200, "DVL experiment mapping")
    check(client.get("/api/report").status_code == 200, "downloadable investigation report")
    check(client.get("/api/export/records").status_code == 200, "processed CSV export")

    analysis = client.post("/api/analyze", json={"capacity_kw": 500, "baseline_factor": 0.82, "threshold_pct": 15})
    check(analysis.status_code == 200, "rerun ETL and analysis")

    # Exercise SQL CRUD and clean up the uniquely named test record.
    test_ticket = "SMOKE-TEST-" + datetime.now().strftime("%Y%m%d%H%M%S")
    created = client.post("/api/work-orders", json={
        "ticket_id": test_ticket, "inverter_id": "INV-01", "description": "Automated smoke-test record"
    })
    check(created.status_code == 201, "create maintenance work order")
    rows = client.get("/api/work-orders")
    item = next(x for x in rows.json if x["ticket_id"] == test_ticket)
    updated = client.put(f"/api/work-orders/{item['id']}", json={"status": "IN_PROGRESS"})
    check(updated.status_code == 200, "update maintenance work order")
    deleted = client.delete(f"/api/work-orders/{item['id']}")
    check(deleted.status_code == 200, "delete maintenance work order")

    print("\nAll SolarGuard integration smoke tests passed.")


if __name__ == "__main__":
    main()

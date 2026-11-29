from pathlib import Path
import numpy as np
import pandas as pd
from datetime import datetime, timedelta

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"

def create_demo_data(days=7):
    """Create clearly labelled simulated plant telemetry for offline demonstration."""
    RAW.mkdir(parents=True, exist_ok=True)
    now = pd.Timestamp.now().floor("15min")
    start = now - pd.Timedelta(days=days)
    times = pd.date_range(start, now, freq="15min")
    weather_times = pd.date_range(start.floor("h"), now.ceil("h"), freq="h")

    # Simulated irradiance profile: bell-shaped daylight curve with cloudy variation.
    rng = np.random.default_rng(42)
    h = weather_times.hour.to_numpy()
    daylight = np.maximum(0, np.sin(np.pi * (h - 6) / 12))
    cloud = rng.uniform(0.68, 1.0, len(weather_times))
    irradiance = 900 * daylight * cloud
    weather = pd.DataFrame({
        "timestamp": weather_times,
        "irradiance_wm2": np.round(irradiance, 1),
        "ambient_temp_c": np.round(25 + 7 * daylight + rng.normal(0, 1.5, len(h)), 1),
        "cloud_cover_pct": np.round((1-cloud)*100, 1),
        "data_source": "SIMULATED DEMO — replace with plant sensor/API data"
    })
    weather.to_csv(RAW / "weather_irradiance.csv", index=False)

    inverter_rows = []
    for inverter_num in range(1, 4):
        inverter_id = f"INV-{inverter_num:02d}"
        inv_cap = 500 / 3
        weather_idx = np.searchsorted(weather_times.values, times.floor("h").values, side="right") - 1
        irradiance_15 = irradiance[np.clip(weather_idx, 0, len(irradiance)-1)]
        baseline = inv_cap * irradiance_15 / 1000 * 0.82
        noise = rng.normal(0, 2.5, len(times))
        actual = np.maximum(0, baseline + noise)
        # Insert illustrative output dips on selected windows; not a real fault diagnosis.
        if inverter_num == 2:
            dip_start = now.normalize() - pd.Timedelta(days=2) + pd.Timedelta(hours=11)
            dip_end = now.normalize() - pd.Timedelta(days=2) + pd.Timedelta(hours=13)
            dip = (times >= dip_start) & (times <= dip_end)
            actual[dip] *= 0.55
        if inverter_num == 3:
            dip_start = now.normalize() - pd.Timedelta(days=1) + pd.Timedelta(hours=11)
            dip_end = now.normalize() - pd.Timedelta(days=1) + pd.Timedelta(hours=13)
            dip = (times >= dip_start) & (times <= dip_end)
            actual[dip] *= 0.62
        for t, p in zip(times, actual):
            inverter_rows.append({"timestamp": t, "inverter_id": inverter_id, "actual_power_kw": round(float(p), 2),
                                  "status": "RUNNING", "data_source": "SIMULATED DEMO"})
    inv = pd.DataFrame(inverter_rows)
    # Introduce a few missing intervals and one duplicate to demonstrate quality checks.
    if len(inv) > 100:
        inv = inv.drop(inv.index[[87, 88, 340]], errors="ignore")
        inv = pd.concat([inv, inv.iloc[[25]]], ignore_index=True)
    inv.to_csv(RAW / "inverter_readings.csv", index=False)

    alarms = pd.DataFrame([
        {"timestamp": now.normalize() - pd.Timedelta(days=2) + pd.Timedelta(hours=12), "inverter_id": "INV-02", "alarm_code": "DC_CURRENT_LOW", "severity": "MEDIUM", "description": "Illustrative low DC current alarm", "data_source": "SIMULATED DEMO"},
        {"timestamp": now.normalize() - pd.Timedelta(days=1) + pd.Timedelta(hours=12), "inverter_id": "INV-03", "alarm_code": "TEMP_WARNING", "severity": "LOW", "description": "Illustrative temperature warning", "data_source": "SIMULATED DEMO"},
        {"timestamp": now.normalize() - pd.Timedelta(days=4) + pd.Timedelta(hours=9), "inverter_id": "INV-01", "alarm_code": "GRID_EVENT", "severity": "LOW", "description": "Illustrative grid event", "data_source": "SIMULATED DEMO"},
    ])
    alarms.to_csv(RAW / "equipment_alarms.csv", index=False)

    cleaning = pd.DataFrame([
        {"timestamp": now - pd.Timedelta(days=3), "site_area": "Array A", "activity": "Panel cleaning", "crew": "Team 1", "data_source": "SIMULATED DEMO"},
        {"timestamp": now - pd.Timedelta(days=1, hours=4), "site_area": "Array B", "activity": "Panel cleaning", "crew": "Team 2", "data_source": "SIMULATED DEMO"},
    ])
    cleaning.to_csv(RAW / "cleaning_records.csv", index=False)

    maintenance = pd.DataFrame([
        {"timestamp": now.normalize() - pd.Timedelta(days=2) + pd.Timedelta(hours=12), "ticket_id": "MT-1002", "inverter_id": "INV-02", "status": "OPEN", "description": "Inspect inverter DC input", "data_source": "SIMULATED DEMO"},
        {"timestamp": now.normalize() - pd.Timedelta(days=1) + pd.Timedelta(hours=12), "ticket_id": "MT-1003", "inverter_id": "INV-03", "status": "CLOSED", "description": "Check cooling fan and temperature", "data_source": "SIMULATED DEMO"},
    ])
    maintenance.to_csv(RAW / "maintenance_tickets.csv", index=False)
    return {"start": str(start), "end": str(now), "inverter_rows": len(inv), "weather_rows": len(weather)}

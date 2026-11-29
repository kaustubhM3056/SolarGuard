from __future__ import annotations
from pathlib import Path
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
PROCESSED = ROOT / "data" / "processed"
FILES = {
    "inverter": RAW / "inverter_readings.csv",
    "weather": RAW / "weather_irradiance.csv",
    "alarms": RAW / "equipment_alarms.csv",
    "cleaning": RAW / "cleaning_records.csv",
    "maintenance": RAW / "maintenance_tickets.csv",
}


def _read_csv(name: str, required: set[str], date_columns: tuple[str, ...] = ("timestamp",)) -> pd.DataFrame:
    path = FILES[name]
    if not path.exists():
        raise FileNotFoundError(f"Required source file is missing: {path.name}")
    frame = pd.read_csv(path)
    missing = required - set(frame.columns)
    if missing:
        raise ValueError(f"{path.name} is missing required columns: {', '.join(sorted(missing))}")
    for col in date_columns:
        if col in frame.columns:
            frame[col] = pd.to_datetime(frame[col], errors="coerce")
    return frame


def load_sources():
    return {name: pd.read_csv(path) for name, path in FILES.items() if path.exists()}


def run_analysis(capacity_kw=500.0, baseline_factor=0.82, threshold_pct=15.0):
    """ETL: validate CSV sources, align 15-minute inverter records, join weather/events and calculate a screening baseline."""
    if float(capacity_kw) <= 0 or not 0 < float(baseline_factor) <= 1.5 or not 0 < float(threshold_pct) < 100:
        raise ValueError("Invalid analysis settings")

    inv = _read_csv("inverter", {"timestamp", "inverter_id", "actual_power_kw"})
    weather = _read_csv("weather", {"timestamp", "irradiance_wm2"})
    alarms = _read_csv("alarms", {"timestamp", "inverter_id"})
    cleaning = _read_csv("cleaning", {"timestamp"})
    maintenance = _read_csv("maintenance", {"timestamp", "inverter_id"})

    # Source-level validation: retain counts so data problems are visible rather than silently discarded.
    raw_rows = len(inv)
    invalid_timestamp_rows = int(inv["timestamp"].isna().sum())
    invalid_inverter_rows = int(inv["inverter_id"].isna().sum())
    inv = inv.dropna(subset=["timestamp", "inverter_id"]).copy()
    inv["inverter_id"] = inv["inverter_id"].astype(str).str.strip()
    inv = inv[inv["inverter_id"].ne("")]

    numeric_power = pd.to_numeric(inv["actual_power_kw"], errors="coerce")
    non_numeric_power = int((numeric_power.isna() & inv["actual_power_kw"].notna()).sum())
    negative_power = int((numeric_power < 0).sum())
    invalid_power = non_numeric_power + negative_power
    inv["actual_power_kw"] = numeric_power.mask(numeric_power < 0)

    # Normalize timestamps to the requested 15-minute interval before duplicate resolution.
    inv["timestamp"] = inv["timestamp"].dt.floor("15min")
    duplicate_count = int(inv.duplicated(subset=["timestamp", "inverter_id"], keep="last").sum())
    inv = inv.drop_duplicates(subset=["timestamp", "inverter_id"], keep="last")
    if inv.empty:
        raise ValueError("No valid inverter rows remain after timestamp and inverter validation")

    # Build a complete 15-minute time grid independently for each inverter.
    full_parts = []
    # Use one plant-wide grid so late-starting or early-ending inverter feeds are also flagged.
    global_start = inv["timestamp"].min().floor("15min")
    global_end = inv["timestamp"].max().floor("15min")
    common_grid = pd.date_range(global_start, global_end, freq="15min")
    for inverter_id, group in inv.groupby("inverter_id"):
        group = group.sort_values("timestamp").set_index("timestamp")
        grid = common_grid
        group = group.reindex(grid)
        group.index.name = "timestamp"
        group["inverter_id"] = inverter_id
        group["reading_missing"] = group["actual_power_kw"].isna()
        full_parts.append(group.reset_index())
    aligned = pd.concat(full_parts, ignore_index=True)

    # Weather is hourly. Use the latest prior observation with a 90-minute tolerance.
    weather_invalid_timestamp = int(weather["timestamp"].isna().sum())
    weather = weather.dropna(subset=["timestamp"]).copy()
    weather["timestamp"] = weather["timestamp"].dt.floor("h")
    weather["irradiance_wm2"] = pd.to_numeric(weather["irradiance_wm2"], errors="coerce")
    weather_invalid_irradiance = int(weather["irradiance_wm2"].isna().sum())
    weather.loc[weather["irradiance_wm2"] < 0, "irradiance_wm2"] = np.nan
    for col in ("ambient_temp_c", "cloud_cover_pct"):
        if col not in weather.columns:
            weather[col] = np.nan
        weather[col] = pd.to_numeric(weather[col], errors="coerce")
    if "data_source" not in weather.columns:
        weather["data_source"] = "Source file"
    weather = weather.sort_values("timestamp").drop_duplicates("timestamp", keep="last")

    aligned = aligned.sort_values("timestamp")
    aligned = pd.merge_asof(
        aligned,
        weather[["timestamp", "irradiance_wm2", "ambient_temp_c", "cloud_cover_pct", "data_source"]]
            .rename(columns={"data_source": "weather_data_source"}).sort_values("timestamp"),
        on="timestamp", direction="backward", tolerance=pd.Timedelta("90min")
    )
    aligned["weather_context_missing"] = aligned["irradiance_wm2"].isna()
    aligned["irradiance_wm2"] = pd.to_numeric(aligned["irradiance_wm2"], errors="coerce").clip(lower=0)
    aligned["actual_power_kw"] = pd.to_numeric(aligned["actual_power_kw"], errors="coerce")

    # Documented screening baseline. Missing weather stays null; no synthetic irradiance is imputed.
    inverter_count = max(1, int(aligned["inverter_id"].nunique()))
    inverter_capacity_kw = float(capacity_kw) / inverter_count
    aligned["expected_power_kw"] = (
        inverter_capacity_kw * (aligned["irradiance_wm2"] / 1000.0) * float(baseline_factor)
    ).clip(lower=0)
    aligned["performance_gap_pct"] = np.where(
        (aligned["expected_power_kw"] > 5) & aligned["actual_power_kw"].notna(),
        (aligned["expected_power_kw"] - aligned["actual_power_kw"]) / aligned["expected_power_kw"] * 100,
        np.nan,
    )
    aligned["underperformance_flag"] = (
        aligned["performance_gap_pct"].ge(float(threshold_pct))
        & aligned["expected_power_kw"].gt(5)
        & ~aligned["reading_missing"]
        & ~aligned["weather_context_missing"]
    )

    # Clean and align events. Alarm and maintenance matches must share inverter AND 15-minute interval.
    for frame in (alarms, cleaning, maintenance):
        frame.drop(frame[frame["timestamp"].isna()].index, inplace=True)
        frame["timestamp"] = frame["timestamp"].dt.floor("15min")
    for frame in (alarms, maintenance):
        frame["inverter_id"] = frame["inverter_id"].astype(str).str.strip()
    alarm_counts = alarms.groupby(["timestamp", "inverter_id"]).size().rename("alarm_count").reset_index()
    maintenance_counts = maintenance.groupby(["timestamp", "inverter_id"]).size().rename("maintenance_ticket_count").reset_index()
    cleaning_counts = cleaning.groupby("timestamp").size().rename("cleaning_event_count").reset_index()
    aligned = aligned.merge(alarm_counts, on=["timestamp", "inverter_id"], how="left")
    aligned = aligned.merge(maintenance_counts, on=["timestamp", "inverter_id"], how="left")
    aligned = aligned.merge(cleaning_counts, on="timestamp", how="left")
    for col in ("alarm_count", "maintenance_ticket_count", "cleaning_event_count"):
        aligned[col] = aligned[col].fillna(0).astype(int)

    # Explicit event evidence text; site-wide cleaning is not attributed to an individual inverter fault.
    aligned["evidence_note"] = np.select(
        [
            aligned["reading_missing"],
            aligned["underperformance_flag"] & aligned["alarm_count"].gt(0),
            aligned["underperformance_flag"] & aligned["maintenance_ticket_count"].gt(0),
            aligned["underperformance_flag"] & aligned["cleaning_event_count"].gt(0),
            aligned["underperformance_flag"],
            aligned["weather_context_missing"],
        ],
        [
            "Missing inverter reading; investigate telemetry",
            "Underperformance overlaps an alarm for this inverter and interval",
            "Underperformance overlaps a maintenance ticket for this inverter and interval",
            "Underperformance coincides with a site cleaning record; no causal claim",
            "Underperformance flagged; no matching event in this interval",
            "Weather context unavailable; baseline comparison not made",
        ],
        default="No underperformance flag",
    )
    aligned = aligned.sort_values(["timestamp", "inverter_id"]).reset_index(drop=True)

    # Summary measures use valid data only. Energy is estimated as average kW × 0.25 hour.
    valid = aligned[~aligned["reading_missing"] & aligned["actual_power_kw"].notna()]
    comparable = valid[~valid["weather_context_missing"] & aligned.loc[valid.index, "expected_power_kw"].notna()]
    daylight = comparable[comparable["expected_power_kw"] > 5]
    flagged = daylight[daylight["underperformance_flag"]]
    missing_pct = float(aligned["reading_missing"].mean() * 100) if len(aligned) else 0.0
    weather_missing_pct = float(aligned["weather_context_missing"].mean() * 100) if len(aligned) else 0.0
    avg_gap = float(flagged["performance_gap_pct"].mean()) if len(flagged) else 0.0
    actual_energy = float((valid["actual_power_kw"] * 0.25).sum())
    actual_energy_comparable = float((comparable["actual_power_kw"] * 0.25).sum())
    baseline_energy = float((comparable["expected_power_kw"] * 0.25).sum())
    underperformance_rate = float(len(flagged) / len(daylight) * 100) if len(daylight) else 0.0
    alarm_overlap = int((flagged["alarm_count"] > 0).sum())
    maintenance_overlap = int((flagged["maintenance_ticket_count"] > 0).sum())
    cleaning_overlap = int((flagged["cleaning_event_count"] > 0).sum())

    summary = {
        "rows": int(len(aligned)), "raw_inverter_rows": int(raw_rows),
        "duplicates_removed": int(duplicate_count), "invalid_power_values": int(invalid_power),
        "non_numeric_power_values": int(non_numeric_power), "negative_power_values": int(negative_power),
        "invalid_timestamp_rows": int(invalid_timestamp_rows), "invalid_inverter_rows": int(invalid_inverter_rows),
        "invalid_weather_timestamps": int(weather_invalid_timestamp),
        "invalid_weather_irradiance": int(weather_invalid_irradiance),
        "missing_readings": int(aligned["reading_missing"].sum()), "missing_reading_pct": round(missing_pct, 2),
        "weather_context_missing": int(aligned["weather_context_missing"].sum()),
        "weather_context_missing_pct": round(weather_missing_pct, 2),
        "underperformance_intervals": int(len(flagged)),
        "underperformance_rate_pct": round(underperformance_rate, 2),
        "average_gap_when_flagged_pct": round(avg_gap, 2),
        "actual_energy_kwh": round(actual_energy, 2),
        "actual_energy_comparable_kwh": round(actual_energy_comparable, 2),
        "baseline_energy_kwh": round(baseline_energy, 2),
        "alarm_overlap_intervals": alarm_overlap,
        "maintenance_overlap_intervals": maintenance_overlap,
        "cleaning_overlap_intervals": cleaning_overlap,
        "alarm_count": int(len(alarms)), "maintenance_ticket_count": int(len(maintenance)),
        "cleaning_record_count": int(len(cleaning)), "baseline_factor": float(baseline_factor),
        "threshold_pct": float(threshold_pct), "capacity_kw": float(capacity_kw),
        "inverter_count": inverter_count, "capacity_per_inverter_kw": round(inverter_capacity_kw, 3),
        "daylight_comparable_intervals": int(len(daylight)),
    }

    if len(flagged):
        interpretation = (
            f"{len(flagged)} valid daylight inverter intervals ({underperformance_rate:.1f}% of comparable daylight intervals) "
            f"were at least {threshold_pct:.0f}% below the documented screening baseline. "
            f"The mean gap among flagged intervals was {avg_gap:.1f}%. "
            f"{alarm_overlap} flagged intervals overlap an alarm for the same inverter and interval; "
            f"{maintenance_overlap} overlap a maintenance ticket. These are review leads, not proof of causation."
        )
    else:
        interpretation = (
            "No comparable daylight interval crossed the configured underperformance threshold. "
            "This does not establish that the plant is fault-free; review missing readings, weather coverage and baseline assumptions."
        )

    by_inv = []
    for inverter_id, g in aligned.groupby("inverter_id"):
        valid_g = g[~g["reading_missing"] & g["actual_power_kw"].notna()]
        daylight_g = valid_g[~valid_g["weather_context_missing"] & valid_g["expected_power_kw"].gt(5)]
        flagged_g = daylight_g[daylight_g["underperformance_flag"]]
        by_inv.append({
            "inverter_id": str(inverter_id), "valid_intervals": int(len(valid_g)),
            "missing_intervals": int(g["reading_missing"].sum()), "flagged_intervals": int(len(flagged_g)),
            "mean_actual_kw": round(float(valid_g["actual_power_kw"].mean()), 2) if len(valid_g) else None,
            "mean_gap_pct": round(float(flagged_g["performance_gap_pct"].mean()), 2) if len(flagged_g) else 0,
        })

    chart_frame = aligned.copy()
    chart_frame["hour"] = chart_frame["timestamp"].dt.floor("h")
    hourly = chart_frame.groupby("hour", as_index=False).agg(
        actual_power_kw=("actual_power_kw", "mean"), expected_power_kw=("expected_power_kw", "mean"),
        irradiance_wm2=("irradiance_wm2", "mean"), flagged_intervals=("underperformance_flag", "sum"),
    )
    hourly["timestamp"] = hourly["hour"].dt.strftime("%Y-%m-%d %H:%M")
    hourly = hourly.drop(columns=["hour"])

    # Persist a readable processed CSV and return JSON-safe records.
    PROCESSED.mkdir(parents=True, exist_ok=True)
    aligned.to_csv(PROCESSED / "aligned_investigation.csv", index=False)
    records = aligned.copy()
    records["timestamp"] = records["timestamp"].dt.strftime("%Y-%m-%d %H:%M:%S")
    records = records.replace({np.nan: None})
    for frame in (alarms, maintenance, cleaning):
        frame["timestamp"] = frame["timestamp"].dt.strftime("%Y-%m-%d %H:%M:%S")
    quality = {
        "duplicate_rows_removed": duplicate_count, "invalid_negative_power": negative_power,
        "invalid_non_numeric_power": non_numeric_power, "invalid_power_values": invalid_power,
        "invalid_timestamp_rows": invalid_timestamp_rows, "invalid_inverter_rows": invalid_inverter_rows,
        "invalid_weather_irradiance": weather_invalid_irradiance,
        "missing_readings": int(aligned["reading_missing"].sum()),
        "weather_context_missing": int(aligned["weather_context_missing"].sum()),
    }
    return {
        "summary": summary, "interpretation": interpretation, "by_inverter": by_inv,
        "hourly": hourly.replace({np.nan: None}).to_dict(orient="records"),
        "records": records.replace({np.nan: None}).to_dict(orient="records"),
        "alarms": alarms.replace({np.nan: None}).to_dict(orient="records"),
        "maintenance": maintenance.replace({np.nan: None}).to_dict(orient="records"),
        "cleaning": cleaning.replace({np.nan: None}).to_dict(orient="records"),
        "quality": quality,
    }

from __future__ import annotations
import os, json, logging
from pathlib import Path
from datetime import datetime, timezone
import pandas as pd
import requests
from dotenv import load_dotenv
from flask import Flask, jsonify, request, send_file
from flask_cors import CORS
from sqlalchemy import create_engine, text
from backend.analysis import run_analysis, ROOT
from backend.data_factory import create_demo_data

load_dotenv(ROOT / ".env")
app = Flask(__name__, static_folder="../frontend", static_url_path="")
CORS(app)
DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///solarguard.db")
PLANT_NAME = os.getenv("PLANT_NAME", "Demo Solar Plant")
CAPACITY = float(os.getenv("PLANT_CAPACITY_KW", "500"))
LAT = float(os.getenv("PLANT_LATITUDE", "18.5204"))
LON = float(os.getenv("PLANT_LONGITUDE", "73.8567"))
TIMEZONE = os.getenv("PLANT_TIMEZONE", "Asia/Kolkata")
BASELINE = float(os.getenv("BASELINE_PERFORMANCE_FACTOR", "0.82"))
THRESHOLD = float(os.getenv("UNDERPERFORMANCE_THRESHOLD_PCT", "15"))
engine = create_engine(DATABASE_URL, future=True, pool_pre_ping=True)
(ROOT/"logs").mkdir(exist_ok=True)
logging.basicConfig(filename=ROOT/"logs"/"solarguard.log", level=logging.INFO,
                    format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("solarguard")
LATEST = None

def initialize_database():
    id_type = "INTEGER PRIMARY KEY AUTOINCREMENT" if engine.dialect.name == "sqlite" else "BIGSERIAL PRIMARY KEY"
    with engine.begin() as conn:
        conn.execute(text(f"""CREATE TABLE IF NOT EXISTS investigation_runs (
            id {id_type}, run_at TEXT, plant_name TEXT, total_intervals INTEGER,
            flagged_intervals INTEGER, missing_readings INTEGER, actual_energy_kwh FLOAT,
            baseline_energy_kwh FLOAT, interpretation TEXT)"""))
        conn.execute(text(f"""CREATE TABLE IF NOT EXISTS audit_events (
            id {id_type}, event TEXT, detail TEXT, created_at TEXT)"""))
        conn.execute(text(f"""CREATE TABLE IF NOT EXISTS maintenance_work_orders (
            id {id_type}, ticket_id TEXT UNIQUE, inverter_id TEXT, status TEXT,
            description TEXT, created_at TEXT)"""))
        conn.execute(text("""CREATE TABLE IF NOT EXISTS aligned_records (
            record_key TEXT PRIMARY KEY, timestamp TEXT NOT NULL, inverter_id TEXT NOT NULL,
            underperformance_flag INTEGER NOT NULL, reading_missing INTEGER NOT NULL,
            payload TEXT NOT NULL)"""))
        conn.execute(text("""CREATE TABLE IF NOT EXISTS source_event_records (
            event_key TEXT PRIMARY KEY, event_type TEXT NOT NULL, timestamp TEXT NOT NULL,
            inverter_id TEXT, payload TEXT NOT NULL)"""))
        conn.execute(text("CREATE INDEX IF NOT EXISTS ix_aligned_timestamp ON aligned_records(timestamp)"))
        conn.execute(text("CREATE INDEX IF NOT EXISTS ix_aligned_inverter ON aligned_records(inverter_id)"))
        conn.execute(text("CREATE INDEX IF NOT EXISTS ix_events_timestamp ON source_event_records(timestamp)"))

def audit(event, detail=""):
    with engine.begin() as conn:
        conn.execute(text("INSERT INTO audit_events(event,detail,created_at) VALUES(:e,:d,:t)"),
                     {"e":event,"d":detail,"t":datetime.now(timezone.utc).isoformat()})
    log.info("%s: %s", event, detail)

def bootstrap_demo_data():
    path = ROOT/"data"/"raw"/"inverter_readings.csv"
    if not path.exists():
        create_demo_data()

def persist_processed_data(result):
    """Load the full aligned dataset and source event evidence into SQL tables."""
    records = result.get("records", [])
    events = []
    for event_type in ("alarms", "maintenance", "cleaning"):
        for index, item in enumerate(result.get(event_type, [])):
            ts = str(item.get("timestamp", ""))
            inverter = item.get("inverter_id")
            key = f"{event_type}|{ts}|{inverter or 'SITE'}|{index}"
            events.append({"event_key": key, "event_type": event_type, "timestamp": ts,
                           "inverter_id": inverter, "payload": json.dumps(item, default=str)})
    with engine.begin() as conn:
        conn.execute(text("DELETE FROM aligned_records"))
        conn.execute(text("DELETE FROM source_event_records"))
        if records:
            rows = []
            for item in records:
                ts = str(item.get("timestamp", ""))
                inverter = str(item.get("inverter_id", ""))
                rows.append({
                    "record_key": f"{ts}|{inverter}", "timestamp": ts, "inverter_id": inverter,
                    "underperformance_flag": int(bool(item.get("underperformance_flag"))),
                    "reading_missing": int(bool(item.get("reading_missing"))),
                    "payload": json.dumps(item, default=str, allow_nan=False),
                })
            conn.execute(text("""INSERT INTO aligned_records
                (record_key,timestamp,inverter_id,underperformance_flag,reading_missing,payload)
                VALUES(:record_key,:timestamp,:inverter_id,:underperformance_flag,:reading_missing,:payload)"""), rows)
        if events:
            conn.execute(text("""INSERT INTO source_event_records
                (event_key,event_type,timestamp,inverter_id,payload)
                VALUES(:event_key,:event_type,:timestamp,:inverter_id,:payload)"""), events)


def ensure_latest():
    global LATEST
    if LATEST is None:
        LATEST = run_analysis(CAPACITY, BASELINE, THRESHOLD)
        persist_processed_data(LATEST)
        save_result(LATEST)
    return LATEST


def save_result(result):
    s=result["summary"]
    with engine.begin() as conn:
        conn.execute(text("""INSERT INTO investigation_runs
            (run_at,plant_name,total_intervals,flagged_intervals,missing_readings,
             actual_energy_kwh,baseline_energy_kwh,interpretation)
            VALUES(:run,:plant,:total,:flagged,:missing,:actual,:baseline,:interp)"""),
            {"run":datetime.now(timezone.utc).isoformat(),"plant":PLANT_NAME,
             "total":s["rows"],"flagged":s["underperformance_intervals"],
             "missing":s["missing_readings"],"actual":s["actual_energy_kwh"],
             "baseline":s["baseline_energy_kwh"],"interp":result["interpretation"]})

@app.get("/")
def index():
    return app.send_static_file("index.html")

@app.get("/api/health")
def health():
    try:
        with engine.connect() as c:
            c.execute(text("SELECT 1"))
            aligned_count = c.execute(text("SELECT COUNT(*) FROM aligned_records")).scalar_one()
            event_count = c.execute(text("SELECT COUNT(*) FROM source_event_records")).scalar_one()
        return jsonify({"status":"ok","database":"connected","plant":PLANT_NAME,
                        "aligned_records_stored":int(aligned_count),"supporting_events_stored":int(event_count)})
    except Exception as e:
        return jsonify({"status":"error","database":str(e)}),503

@app.get("/api/config")
def config():
    return jsonify({"plant_name":PLANT_NAME,"capacity_kw":CAPACITY,"latitude":LAT,"longitude":LON,
                    "timezone":TIMEZONE,"baseline_factor":BASELINE,"threshold_pct":THRESHOLD,
                    "dataset_type":"SIMULATED DEMO DATA unless source metadata says otherwise"})

@app.post("/api/analyze")
def analyze():
    global LATEST
    try:
        body=request.get_json(silent=True) or {}
        cap=float(body.get("capacity_kw",CAPACITY))
        factor=float(body.get("baseline_factor",BASELINE))
        threshold=float(body.get("threshold_pct",THRESHOLD))
        if cap<=0 or not 0<factor<=1.5 or not 0<threshold<100:
            return jsonify({"error":"Capacity must be positive; baseline factor and threshold must be within valid ranges."}),400
        LATEST=run_analysis(cap,factor,threshold)
        persist_processed_data(LATEST)
        save_result(LATEST)
        audit("ANALYSIS_RUN",f"capacity={cap}, factor={factor}, threshold={threshold}")
        return jsonify(LATEST)
    except Exception as e:
        log.exception("Analysis failed")
        return jsonify({"error":str(e)}),500

@app.get("/api/results")
def results():
    return jsonify(ensure_latest())

@app.get("/api/history")
def history():
    with engine.connect() as c:
        rows=c.execute(text("SELECT * FROM investigation_runs ORDER BY id DESC LIMIT 30")).mappings().all()
    return jsonify([dict(x) for x in rows])

@app.get("/api/source-files")
def source_files():
    info=[]
    for p in sorted((ROOT/"data"/"raw").glob("*.csv")):
        df=pd.read_csv(p)
        is_simulated = "data_source" in df.columns and df["data_source"].astype(str).str.contains("SIMULATED", case=False, na=False).any()
        info.append({"file":p.name,"rows":len(df),"columns":list(df.columns),
                     "source_label":"SIMULATED DEMO" if is_simulated else ("OPEN-METEO API" if p.name == "open_meteo_weather.csv" else "SOURCE FILE")})
    return jsonify(info)

@app.get("/api/records")
def records():
    ensure_latest()
    status=request.args.get("status", "all")
    inverter=request.args.get("inverter", "all")
    limit=max(1, min(int(request.args.get("limit", "500")), 5000))
    offset=max(0, int(request.args.get("offset", "0")))
    clauses=[]; params={"limit":limit,"offset":offset}
    if status == "flagged": clauses.append("underperformance_flag=1")
    elif status == "missing": clauses.append("reading_missing=1")
    elif status != "all": return jsonify({"error":"status must be all, flagged or missing"}),400
    if inverter != "all": clauses.append("inverter_id=:inverter"); params["inverter"]=inverter
    where=(" WHERE " + " AND ".join(clauses)) if clauses else ""
    with engine.connect() as conn:
        total=conn.execute(text("SELECT COUNT(*) FROM aligned_records"+where), params).scalar_one()
        rows=conn.execute(text("SELECT payload FROM aligned_records"+where+" ORDER BY timestamp DESC,inverter_id LIMIT :limit OFFSET :offset"),params).scalars().all()
    return jsonify({"records":[json.loads(x) for x in rows],"total":int(total),"limit":limit,"offset":offset,"storage":"SQL"})

@app.get("/api/events")
def events():
    ensure_latest()
    result={"alarms":[],"maintenance":[],"cleaning":[]}
    with engine.connect() as conn:
        rows=conn.execute(text("SELECT event_type,payload FROM source_event_records ORDER BY timestamp DESC")).all()
    for event_type,payload in rows:
        result[event_type].append(json.loads(payload))
    return jsonify(result)

@app.get("/api/weather/forecast")
def get_weather_forecast():
    """Return the separately stored Open-Meteo forecast for dashboard visualization."""
    path = ROOT / "data" / "raw" / "open_meteo_weather.csv"
    if not path.exists():
        return jsonify({"status": "not_fetched", "source": "Open-Meteo Forecast API",
                        "rows": 0, "records": [],
                        "note": "Select Refresh API to fetch forecast context."})
    try:
        frame = pd.read_csv(path)
        expected = ["timestamp", "irradiance_wm2", "ambient_temp_c",
                    "cloud_cover_pct", "precipitation_mm"]
        for column in expected:
            if column not in frame.columns:
                frame[column] = None
        frame = frame[expected].copy()
        frame["timestamp"] = pd.to_datetime(frame["timestamp"], errors="coerce").astype("string")
        for column in expected[1:]:
            frame[column] = pd.to_numeric(frame[column], errors="coerce")
        frame = frame.dropna(subset=["timestamp"])
        records = frame.astype(object).where(pd.notna(frame), None).to_dict(orient="records")
        return jsonify({"status": "success", "source": "Open-Meteo Forecast API",
                        "rows": len(records), "records": records,
                        "updated_at": datetime.fromtimestamp(path.stat().st_mtime, timezone.utc).isoformat(),
                        "note": "External forecast context, not on-site sensor measurements."})
    except Exception as e:
        log.exception("Could not read Open-Meteo forecast file")
        return jsonify({"error": str(e)}), 500


@app.post("/api/weather/refresh")
def refresh_weather():
    """Fetch real forecast irradiance/weather context from Open-Meteo for plant coordinates."""
    try:
        url="https://api.open-meteo.com/v1/forecast"
        params={"latitude":LAT,"longitude":LON,"hourly":"shortwave_radiation,temperature_2m,cloud_cover,precipitation",
                "forecast_days":7,"past_days":1,"timezone":TIMEZONE}
        r=requests.get(url,params=params,timeout=25); r.raise_for_status()
        payload=r.json(); hourly=payload.get("hourly",{})
        frame=pd.DataFrame({
            "timestamp":pd.to_datetime(hourly["time"]),
            "irradiance_wm2":hourly.get("shortwave_radiation",[]),
            "ambient_temp_c":hourly.get("temperature_2m",[]),
            "cloud_cover_pct":hourly.get("cloud_cover",[]),
            "precipitation_mm":hourly.get("precipitation",[]),
            "data_source":"Open-Meteo forecast API"
        })
        path=ROOT/"data"/"raw"/"open_meteo_weather.csv"
        frame.to_csv(path,index=False)
        audit("WEATHER_API_REFRESH",f"Open-Meteo rows={len(frame)}")
        return jsonify({"status":"success","source":"Open-Meteo Forecast API","rows":len(frame),
                        "note":"Forecast/reanalysis context, not a plant pyranometer measurement. It is saved separately and does not silently replace the demo investigation dataset."})
    except Exception as e:
        return jsonify({"error":str(e)}),502

@app.get("/api/export/<kind>")
def export(kind):
    ensure_latest()
    if kind=="records":
        path=ROOT/"data"/"processed"/"aligned_investigation.csv"
    elif kind=="summary":
        path=ROOT/"reports"/"investigation_summary.json"
        path.parent.mkdir(exist_ok=True)
        path.write_text(json.dumps({"summary":LATEST["summary"],"interpretation":LATEST["interpretation"],"by_inverter":LATEST["by_inverter"]},indent=2),encoding="utf-8")
    else: return jsonify({"error":"Use records or summary"}),400
    return send_file(path,as_attachment=True)

@app.get("/api/report")
def report():
    ensure_latest()
    s=LATEST["summary"]
    report_text=f"""SOLARGUARD — SOLAR PLANT UNDERPERFORMANCE REVIEW
Plant: {PLANT_NAME}
Generated: {datetime.now().isoformat(timespec='minutes')}

DOCUMENTED SCREENING BASELINE
Expected inverter power (kW) = (plant capacity (kW) / inverter count) × (irradiance (W/m²) / 1000) × baseline performance factor. Equal capacity per inverter is assumed unless the source is adapted with inverter-specific ratings.
Capacity: {s['capacity_kw']} kW
Baseline factor: {s['baseline_factor']}
Underperformance threshold: {s['threshold_pct']}%

SUMMARY MEASURES
Aligned intervals: {s['rows']}
Duplicate source rows removed: {s['duplicates_removed']}
Invalid power values (negative or non-numeric): {s['invalid_power_values']}
Invalid timestamp rows: {s['invalid_timestamp_rows']}
Missing inverter readings: {s['missing_readings']} ({s['missing_reading_pct']}%)
Flagged underperformance intervals: {s['underperformance_intervals']}
Underperformance rate among daylight intervals: {s['underperformance_rate_pct']}%
Mean gap in flagged intervals: {s['average_gap_when_flagged_pct']}%
Actual energy (screening estimate): {s['actual_energy_kwh']} kWh
Baseline energy (screening estimate): {s['baseline_energy_kwh']} kWh
Flagged intervals overlapping same-inverter alarms: {s['alarm_overlap_intervals']}
Flagged intervals overlapping same-inverter maintenance tickets: {s['maintenance_overlap_intervals']}
Flagged intervals coinciding with site cleaning records: {s['cleaning_overlap_intervals']}
Weather-context-missing intervals: {s['weather_context_missing']} ({s['weather_context_missing_pct']}%)
Comparable actual energy: {s['actual_energy_comparable_kwh']} kWh

INTERPRETATION
{LATEST['interpretation']}

LIMITATIONS
This report is a screening analysis of the available dataset. The demonstration inverter, alarm, cleaning and maintenance data are simulated unless explicitly marked otherwise. Open-Meteo forecast data is a gridded weather estimate and is not a substitute for on-site irradiance sensors. The baseline assumes equal capacity allocation across inverters and affects flags. Event overlap does not prove root cause. A qualified engineer should validate findings against SCADA, inverter logs, meter data, plant design and operating records.
"""
    path=ROOT/"reports"/"SolarGuard_Investigation_Report.txt"
    path.parent.mkdir(exist_ok=True)
    path.write_text(report_text,encoding="utf-8")
    return send_file(path,as_attachment=True)


@app.get("/api/work-orders")
def list_work_orders():
    with engine.connect() as conn:
        rows=conn.execute(text("SELECT * FROM maintenance_work_orders ORDER BY id DESC")).mappings().all()
    return jsonify([dict(x) for x in rows])

@app.post("/api/work-orders")
def create_work_order():
    body=request.get_json(silent=True) or {}
    ticket=str(body.get("ticket_id","")).strip()
    inverter=str(body.get("inverter_id","")).strip()
    description=str(body.get("description","")).strip()
    status=str(body.get("status","OPEN")).strip().upper()
    if not ticket or not inverter or not description:
        return jsonify({"error":"ticket_id, inverter_id and description are required"}),400
    if status not in {"OPEN","IN_PROGRESS","CLOSED"}:
        return jsonify({"error":"status must be OPEN, IN_PROGRESS or CLOSED"}),400
    try:
        with engine.begin() as conn:
            conn.execute(text("""INSERT INTO maintenance_work_orders
                (ticket_id,inverter_id,status,description,created_at)
                VALUES(:ticket,:inverter,:status,:description,:created)"""),
                {"ticket":ticket,"inverter":inverter,"status":status,"description":description,
                 "created":datetime.now(timezone.utc).isoformat()})
        audit("WORK_ORDER_CREATED",ticket)
        return jsonify({"status":"created","ticket_id":ticket}),201
    except Exception as e:
        return jsonify({"error":str(e)}),400

@app.put("/api/work-orders/<int:work_id>")
def update_work_order(work_id):
    body=request.get_json(silent=True) or {}
    status=str(body.get("status","")).upper()
    description=body.get("description")
    if status and status not in {"OPEN","IN_PROGRESS","CLOSED"}:
        return jsonify({"error":"Invalid status"}),400
    with engine.begin() as conn:
        result=conn.execute(text("""UPDATE maintenance_work_orders
            SET status=COALESCE(:status,status), description=COALESCE(:description,description)
            WHERE id=:id"""),{"status":status or None,"description":description,"id":work_id})
    if result.rowcount==0: return jsonify({"error":"Work order not found"}),404
    audit("WORK_ORDER_UPDATED",str(work_id))
    return jsonify({"status":"updated","id":work_id})

@app.delete("/api/work-orders/<int:work_id>")
def delete_work_order(work_id):
    with engine.begin() as conn:
        result=conn.execute(text("DELETE FROM maintenance_work_orders WHERE id=:id"),{"id":work_id})
    if result.rowcount==0: return jsonify({"error":"Work order not found"}),404
    audit("WORK_ORDER_DELETED",str(work_id))
    return jsonify({"status":"deleted","id":work_id})

@app.get("/api/dvl-map")
def dvl_map():
    return jsonify([
      {"n":1,"title":"Data ingestion","detail":"Read structured CSV source files and export aligned data."},
      {"n":2,"title":"Data quality assessment","detail":"Detect duplicates, missing intervals, invalid power values and weather gaps."},
      {"n":3,"title":"REST API integration","detail":"Fetch public Open-Meteo weather and irradiance forecast JSON."},
      {"n":4,"title":"ETL pipeline","detail":"Extract source CSV/API records, validate and align 15-minute intervals, calculate measures, then load aligned records and event evidence into SQL and CSV."},
      {"n":5,"title":"PostgreSQL setup and loading","detail":"SQLAlchemy supports SQLite by default and PostgreSQL/Neon through DATABASE_URL; the processed dataset and event evidence are persisted in SQL."},
      {"n":6,"title":"CRUD system","detail":"Create, read, update and delete investigation work orders stored in SQL; source maintenance tickets remain separately inspectable."},
      {"n":7,"title":"SQL data pipeline","detail":"Store and query aligned interval records, supporting event records, investigation run summaries and audit events."},
      {"n":8,"title":"MongoDB / PyMongo","detail":"NoSQL extension point documented; not enabled in the core demo."},
      {"n":9,"title":"MongoDB application development","detail":"Raw JSON/document storage extension documented; requires MongoDB configuration."},
      {"n":10,"title":"PySpark DataFrame","detail":"Pandas performs the current ETL; PySpark scale-out extension is documented separately."},
      {"n":11,"title":"SQL insights and BI visualization","detail":"KPI cards, time-series charts, inverter comparisons and event evidence."},
      {"n":12,"title":"Cloud tools study","detail":"Deployment architecture and managed database guidance in documentation."}
    ])

# Flask already serves files from the configured frontend static folder
# because static_url_path="" above. Do not register a second catch-all
# route named "static": it conflicts with Flask's built-in static endpoint.

@app.errorhandler(404)
def handle_not_found(error):
    if request.path.startswith("/api/"):
        return jsonify({"error": f"API endpoint not found: {request.path}"}), 404
    return error


if __name__=="__main__":
    initialize_database(); bootstrap_demo_data()
    app.run(host="127.0.0.1",port=5000,debug=True)

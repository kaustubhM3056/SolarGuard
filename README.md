# SolarGuard — Solar Plant Underperformance Investigation

A full-stack academic demonstration application for investigating solar plant underperformance using aligned inverter telemetry, irradiance/weather context, alarms, cleaning records and maintenance tickets.

## Important data-provenance note
The included inverter, alarm, cleaning and maintenance CSV files are **simulated demonstration data**, not measured data from a real solar plant. They contain deliberately inserted missing/duplicate readings and illustrative low-output intervals so the workflow can be demonstrated offline. The application labels these files as simulated.

The optional Open-Meteo integration retrieves real gridded forecast weather and shortwave-radiation context for the configured coordinates. It is **not** an on-site pyranometer or SCADA measurement, and the fetched forecast is stored separately rather than silently replacing historical demo readings.

## Features
- Multi-source CSV ingestion: inverter readings, weather/irradiance, alarms, cleaning, maintenance tickets.
- 15-minute time-grid alignment per inverter.
- Duplicate detection/removal, invalid timestamp/inverter checks, negative and non-numeric power validation, missing interval flags and weather-context gap flags.
- Documented expected-power screening baseline:
  `Expected inverter power (kW) = (plant capacity (kW) / inverter count) × irradiance (W/m²) / 1000 × baseline performance factor`. The current demo assumes equal capacity per inverter; replace this assumption with inverter-specific rated capacities when available.
- Underperformance flag based on configurable percentage gap threshold.
- Inverter-specific alarm and maintenance correlation by timestamp and inverter ID; site-wide cleaning overlap is identified separately as contextual evidence only.
- Dashboard KPIs, output/baseline charts, inverter comparison, record explorer and event tables.
- Open-Meteo forecast panel with solar radiation, temperature, cloud-cover and precipitation cards and hourly charts.
- SQL persistence of investigation run history, audit events, the complete aligned interval dataset, and supporting alarm/cleaning/maintenance event records.
- Data Explorer filters and queries the persisted SQL interval records (not only in-memory Python data).
- Event correlation matches alarm and maintenance evidence on both inverter ID and 15-minute interval; cleaning remains site-wide evidence.
- CSV exports and a downloadable text investigation report.
- SQLite by default; PostgreSQL/Neon supported via `DATABASE_URL`.
- DVL experiment mapping.

## Stack
Python, Flask, Pandas, NumPy, SQLAlchemy, SQLite/PostgreSQL, Open-Meteo Forecast API, HTML/CSS/JavaScript, Chart.js.

## Windows setup
Open PowerShell in the project root:
```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
python run.py
```
Open http://127.0.0.1:5000

To run the local integration smoke test (API endpoints, SQL persistence, filters, report/export and work-order CRUD), use `python scripts/verify_project.py`.

If PowerShell blocks activation, run:
```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\.venv\Scripts\Activate.ps1
```

## macOS/Linux
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
python run.py
```

## Open-Meteo API
The API requires no API key:
- Forecast endpoint: `https://api.open-meteo.com/v1/forecast`
- Used hourly fields: `shortwave_radiation`, `temperature_2m`, `cloud_cover`, `precipitation`
- Coordinates/timezone are configurable in `.env`.
Use the dashboard's Refresh API action to fetch and save a separate forecast CSV at `data/raw/open_meteo_weather.csv`.

## Database
The ETL load creates and refreshes these SQL tables on each analysis run: `aligned_records` (one row per inverter and aligned 15-minute interval, with a JSON payload for all calculated fields), `source_event_records` (alarm, maintenance and cleaning source evidence), `investigation_runs`, `audit_events`, and `maintenance_work_orders`. The Data Explorer queries `aligned_records` with SQL filters.

Default:
```env
DATABASE_URL=sqlite:///solarguard.db
```
Optional Neon PostgreSQL:
```env
DATABASE_URL=postgresql+psycopg://USERNAME:PASSWORD@HOST/DBNAME?sslmode=require
```
Use your actual Neon connection string in local `.env` only. Never commit `.env` or passwords to GitHub.

## Replace demo source files
Replace files in `data/raw/` with your actual data, preserving or adapting these column names:
- `inverter_readings.csv`: `timestamp,inverter_id,actual_power_kw`
- `weather_irradiance.csv`: `timestamp,irradiance_wm2,ambient_temp_c,cloud_cover_pct`
- `equipment_alarms.csv`: `timestamp,inverter_id,alarm_code,severity,description`
- `cleaning_records.csv`: `timestamp,site_area,activity,crew`
- `maintenance_tickets.csv`: `timestamp,ticket_id,inverter_id,status,description`

Use local plant timezone consistently. In this teaching prototype, interval readings are floored to 15-minute intervals and hourly weather is joined to the latest available hour with a 90-minute tolerance. Review these choices for actual plant data.

## Baseline and limitations
The baseline is intentionally simple and transparent. It currently allocates plant capacity equally across inverters. It does not model inverter-specific rated capacities, clipping, DC/AC ratio, tilt/azimuth, shading, soiling, degradation, temperature coefficients, curtailment, downtime, export limits or plant-specific loss factors. The default 0.82 factor is a demo assumption, not an engineering-certified expected-yield model. Calibrate it against the plant design and historical clean/healthy operation before using it for operational decisions.

Alarm/maintenance overlap is temporal correlation, not causation. A flagged period is a screening lead, not a fault diagnosis. Actual operational use requires validation by qualified solar engineers and measured SCADA/POA sensor data.

## API endpoints
- `GET /api/health`
- `GET /api/config`
- `POST /api/analyze`
- `GET /api/results`
- `GET /api/records?status=all|flagged|missing&inverter=all|INV-01&limit=500&offset=0` (returns `{records,total,limit,offset,storage}`)
- `GET /api/events`
- `GET /api/source-files`
- `GET /api/history`
- `POST /api/weather/refresh`
- `GET /api/weather/forecast`
- `GET /api/export/records`
- `GET /api/report`
- `GET /api/dvl-map`

## Project structure
```text
SolarGuard_Solar_Intelligence/
├── backend/
│   ├── app.py
│   ├── analysis.py
│   └── data_factory.py
├── frontend/
│   └── index.html
├── data/
│   ├── raw/
│   └── processed/
├── reports/
├── logs/
├── docs/
├── scripts/
├── .env.example
├── .gitignore
├── requirements.txt
└── run.py
```

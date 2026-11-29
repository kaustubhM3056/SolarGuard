# DVL — Mapping the 12 lab experiment concepts to SolarGuard

| No. | Experiment concept | SolarGuard connection | Status |
|---:|---|---|---|
| 1 | Data ingestion / CSV operations | Ingests five structured source CSV files and exports aligned records | Implemented |
| 2 | Data quality assessment | Duplicate detection, missing intervals, invalid power values, weather gaps | Implemented |
| 3 | REST API integration / JSON processing / visualization | Open-Meteo forecast JSON is fetched, parsed into a DataFrame/CSV and kept as a separately labelled forecast source | Implemented |
| 4 | ETL pipeline | Extract source CSVs and optional API context, transform/align/validate/flag, load aligned records and event evidence into SQL and CSV | Implemented |
| 5 | PostgreSQL setup and loading | SQLAlchemy uses SQLite by default and accepts PostgreSQL/Neon URL | Configurable; local default SQLite |
| 6 | CRUD application | SQL-backed maintenance work-order create/read/update/delete API and dashboard controls | Implemented |
| 7 | SQL data pipeline | SQL database persists aligned records, supporting events, investigation run history, work orders and audit events | Implemented |
| 8 | MongoDB / PyMongo | Optional `backend/mongo_adapter.py` supports document insert/read when configured | Optional extension |
| 9 | MongoDB application development | Reusable MongoDB document adapter for raw telemetry/event JSON | Optional extension |
| 10 | PySpark DataFrame | `scripts/pyspark_transform.py` reads, cleans, deduplicates and writes inverter data | Optional extension; requires PySpark |
| 11 | SQL insights & BI visualization | SQL-backed run history plus dashboard KPIs and Chart.js analytics | Implemented |
| 12 | Cloud tools study | Neon and deployment architecture documented | Study/configuration; cloud resources not provisioned |

The core dashboard works locally without MongoDB, PySpark or cloud deployment. Do not claim those optional services are running unless separately configured and executed.

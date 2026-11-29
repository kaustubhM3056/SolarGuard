# SolarGuard completion updates

This update preserves the existing light purple/orange/yellow dashboard UI and the existing application structure.

## Changes made
- Added SQL tables for the complete aligned 15-minute inverter dataset and supporting alarm, maintenance and cleaning event records.
- Changed the Data Explorer API to query SQL with status/inverter filters and pagination metadata.
- Corrected event matching: alarms and maintenance tickets are correlated only when both inverter ID and 15-minute timestamp match. Cleaning records remain site-wide context.
- Changed time alignment to use one common plant-wide 15-minute grid, so missing readings at inverter feed boundaries can also be detected.
- Added explicit counts for non-numeric and negative power values, invalid timestamps/inverter identifiers, invalid weather irradiance, missing telemetry and missing weather context.
- Kept missing weather as missing; no artificial irradiance is filled in to create a baseline comparison.
- Improved report measures and interpretation guardrails.
- Added `scripts/verify_project.py` for local API, SQL, report/export and work-order CRUD smoke tests.
- Updated README and data dictionary to describe the implemented SQL storage and event matching.

## Validation performed in this build environment
- Python syntax compilation passed for backend, runner and scripts.
- Frontend JavaScript syntax check passed.
- Pandas analysis executed against the supplied demonstration dataset.
- Strict JSON serialization of all aligned records passed.
- SQLAlchemy/SQLite insert and query exercise passed for 2,019 aligned rows and 7 source event rows.
- Synthetic invalid-value test confirmed negative and non-numeric power values are counted and invalidated.

The full Flask integration smoke test is included but must be run on the target computer after installing `requirements.txt`. Flask was not available in the build environment, and package installation could not access the network, so a live browser-to-Flask end-to-end run could not be certified here.

## Data provenance
The included inverter telemetry, weather/irradiance history, alarms, cleaning records and maintenance tickets are simulated demonstration records. Open-Meteo is an optional public weather/shortwave-radiation source and does not provide actual plant SCADA or on-site pyranometer readings. Do not present simulated telemetry as actual operational measurements.


## Open-Meteo weather dashboard enhancement
- Added `GET /api/weather/forecast` to read the separately saved forecast CSV.
- Added forecast KPI cards and hourly charts for shortwave radiation, temperature, cloud cover and precipitation to Performance Analysis.
- Refresh API now reloads the forecast visualizations after a successful fetch.
- Kept forecast data clearly separated from simulated plant telemetry and existing screening analysis.

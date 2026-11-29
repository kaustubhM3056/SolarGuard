# SolarGuard data dictionary

## inverter_readings.csv
- timestamp: local plant timestamp, 15-minute sampling interval.
- inverter_id: unique inverter identifier.
- actual_power_kw: measured/demo AC output power.
- status: source status label.
- data_source: provenance label.

## weather_irradiance.csv
- timestamp: hourly timestamp.
- irradiance_wm2: irradiance context in W/m².
- ambient_temp_c: ambient temperature in °C.
- cloud_cover_pct: cloud cover percentage.
- data_source: provenance label.

## equipment_alarms.csv
- timestamp, inverter_id, alarm_code, severity, description, data_source.

## cleaning_records.csv
- timestamp, site_area, activity, crew, data_source.

## maintenance_tickets.csv
- timestamp, ticket_id, inverter_id, status, description, data_source.

## Derived fields
- expected_power_kw: (plant capacity ÷ inverter count) × irradiance / 1000 × baseline factor; the demonstration assumes equal inverter capacity shares.
- performance_gap_pct: (expected − actual) / expected × 100 when expected power > 5 kW.
- underperformance_flag: gap at least threshold, valid actual reading present, and matching weather context available.
- reading_missing: no inverter power at that timestamp after grid alignment.
- weather_context_missing: no hourly weather context within the merge tolerance.
- alarm_count / maintenance_ticket_count: records matching both inverter ID and that 15-minute interval.
- cleaning_event_count: site-wide cleaning records whose timestamp falls in that 15-minute interval.


## Processed SQL storage
- `aligned_records`: `record_key` (timestamp + inverter ID primary key), `timestamp`, `inverter_id`, `underperformance_flag`, `reading_missing`, `payload` (JSON containing the complete processed interval record).
- `source_event_records`: `event_key`, `event_type` (`alarms`, `maintenance`, `cleaning`), `timestamp`, optional `inverter_id`, `payload` (source event fields).
- `investigation_runs`: summary and interpretation for each completed analysis.
- `audit_events`: analysis, API refresh and work-order activity.
- `maintenance_work_orders`: user-managed investigation work orders.

Alarm and maintenance context is matched using both inverter ID and the 15-minute interval. Cleaning records are site-level events and are not assigned to an individual inverter.

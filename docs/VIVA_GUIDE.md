# SolarGuard — short viva guide

**What does the project do?**  
It analyzes solar plant inverter output against a simple documented irradiance-based baseline and flags time intervals that may need investigation.

**What data do you use?**  
Five structured CSV sources: inverter readings, weather/irradiance, equipment alarms, cleaning records and maintenance tickets. The included plant/event data is simulated demo data. A public Open-Meteo API fetches forecast irradiance and weather context.

**How do you align data?**  
Inverter readings are placed on a common 15-minute grid. Hourly weather context is merged using the latest available hourly record within a 90-minute tolerance. Missing measurements are flagged, not invented.

**How is expected output calculated?**  
Expected kW = plant capacity × irradiance/1000 × baseline performance factor. This is a screening baseline and requires calibration for real plant use.

**How do you flag underperformance?**  
If expected output is above 5 kW and the actual reading is at least the configured percentage below expected, the interval is flagged.

**Does an alarm prove the cause?**  
No. Timestamp overlap is supporting evidence only. It does not establish causality.

**What database is used?**  
SQLite by default. The project can connect to PostgreSQL/Neon through the DATABASE_URL environment setting.

**What are the main measures?**  
Missing-reading percentage, flagged interval count/rate, mean gap among flagged intervals, actual energy estimate, baseline energy estimate, and alarm-overlap intervals.

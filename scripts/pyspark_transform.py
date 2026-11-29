"""
Optional PySpark demonstration for DVL Experiment 10.
Install pyspark separately: pip install pyspark
Run from the project root: python scripts/pyspark_transform.py
"""
from pathlib import Path
from pyspark.sql import SparkSession
from pyspark.sql.functions import col, to_timestamp, when

ROOT=Path(__file__).resolve().parents[1]
source=ROOT/"data"/"raw"/"inverter_readings.csv"
output=ROOT/"data"/"processed"/"pyspark_cleaned_inverter"

spark=(SparkSession.builder.appName("SolarGuard-DVL-PySpark").master("local[*]").getOrCreate())
df=spark.read.option("header",True).csv(str(source),inferSchema=True)
clean=(df.withColumn("timestamp",to_timestamp(col("timestamp")))
       .withColumn("actual_power_kw",col("actual_power_kw").cast("double"))
       .filter(col("inverter_id").isNotNull())
       .dropDuplicates(["timestamp","inverter_id"])
       .withColumn("quality_status",when(col("actual_power_kw").isNull(),"MISSING")
                   .when(col("actual_power_kw")<0,"INVALID_NEGATIVE").otherwise("VALID")))
clean.write.mode("overwrite").option("header",True).csv(str(output))
print("PySpark cleaned rows:",clean.count())
clean.groupBy("inverter_id","quality_status").count().show()
spark.stop()

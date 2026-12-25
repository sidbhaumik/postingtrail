"""One small local Spark session with Delta. Uses JAVA_HOME, or the jdk4py package if it is unset."""
import os
from pathlib import Path
import shutil
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / 'corrections'), str(ROOT / 'prototype')]


def session():
    if 'JAVA_HOME' not in os.environ:
        import jdk4py
        os.environ['JAVA_HOME'] = str(jdk4py.JAVA_HOME)
    os.environ['PYSPARK_PYTHON'] = sys.executable
    from delta import configure_spark_with_delta_pip
    from pyspark.sql import SparkSession
    home = tempfile.mkdtemp(prefix='reconiq-')
    settings = {
        'spark.sql.extensions': 'io.delta.sql.DeltaSparkSessionExtension',
        'spark.sql.catalog.spark_catalog': 'org.apache.spark.sql.delta.catalog.DeltaCatalog',
        'spark.sql.warehouse.dir': home + '/warehouse', 'spark.sql.shuffle.partitions': '1',
        'spark.databricks.delta.snapshotPartitions': '1', 'spark.ui.enabled': 'false',
        'spark.sql.ansi.enabled': 'true', 'spark.sql.session.timeZone': 'UTC',
        'spark.driver.bindAddress': '127.0.0.1', 'spark.driver.host': '127.0.0.1',
        'spark.driver.memory': '1g'}
    builder = SparkSession.builder.master('local[2]')
    for key, value in settings.items():
        builder = builder.config(key, value)
    spark = configure_spark_with_delta_pip(builder).getOrCreate()
    spark.sparkContext.setLogLevel('OFF')
    return spark, home


def close(spark, home):
    spark.stop()
    shutil.rmtree(home, ignore_errors=True)

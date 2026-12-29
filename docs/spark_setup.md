# PySpark-Setup für die Skalierungsstudie (A3)

Kompakte Anleitung, wie die PySpark-Seite des `pandas`-vs-`PySpark`-Benchmarks
(`src/scaling/benchmark.py`) auf diesem Rechner läuft. Ziel: reproduzierbar,
ohne das System-Java anzufassen.

## Warum diese Konstellation

| Komponente | Wahl | Grund |
|---|---|---|
| PySpark | **4.0.2** (`pip`) | Spark 4.0 unterstützt offiziell Java 17/21. Spark 3.5 deckt nur bis Java 17 ab. |
| JDK für Spark | **Java 21 (LTS)** | Bereits installiert (`openjdk-21.0.2`). Kein Zusatz-Install, kein `sudo`. |
| System-Java | **bleibt Java 25** | Unangetastet. Spark würde auf Java 25 an gesperrten JVM-Internals scheitern. |

Der Benchmark-Kernel ist ein simpler `groupBy(...).agg(...)` — die Unterschiede
zwischen Spark 3.5 und 4.0 sind dafür irrelevant.

## Installation

PySpark steckt in `requirements.txt` (`pyspark>=4.0,<4.1`). Frisch ins venv:

```bash
source venv/bin/activate
pip install "pyspark>=4.0,<4.1"
```

Das Wheel ist groß (~435 MB) — Spark wird mitgeliefert, kein separater
Spark-Download nötig.

## JAVA_HOME — nur für den Spark-Prozess

Wir setzen `JAVA_HOME` **nicht global**, sondern nur im Python-Prozess, der die
Spark-Session startet. `src/scaling/benchmark.py` macht das selbst:

```python
import os, subprocess
java21 = subprocess.check_output(
    ["/usr/libexec/java_home", "-v", "21"], text=True
).strip()
os.environ["JAVA_HOME"] = java21  # vor dem SparkSession-Build
```

`/usr/libexec/java_home -v 21` liefert die höchste installierte 21er-JVM
(aktuell `openjdk-21.0.2`). Damit ist der Pfad nicht hartkodiert.

## Smoke-Test

```bash
source venv/bin/activate
export JAVA_HOME=$(/usr/libexec/java_home -v 21)
python -c "
from pyspark.sql import SparkSession
spark = SparkSession.builder.master('local[*]').appName('smoke') \
    .config('spark.ui.enabled','false').getOrCreate()
print('spark', spark.version)
spark.stop()
"
```

Erwartung: `spark 4.0.2`, Session-Startup ~4 s. Dieser Startup ist die fixe
Overhead-Größe, die die Skalierungsstudie separat ausweist
(„Spark inkl. Session-Startup" vs. „Spark nur Compute").

## Bekannte Log-Warnungen (harmlos)

- `WARN NativeCodeLoader: Unable to load native-hadoop library` — kein Hadoop
  nativ installiert, lokaler Modus braucht es nicht.
- `WARN Utils: Your hostname ... resolves to a loopback address` — lokaler
  Modus, irrelevant.

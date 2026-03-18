"""
Ad Analytics Pipeline DAG
==========================
End-to-end orchestration for the ad performance analytics pipeline.

Schedule:  Daily at 03:00 UTC (data for the previous day is fully settled)
Workflow:
  1. data_quality_check   — validate source files / BigQuery tables
  2. ingest_raw_data      — load CSVs into BigQuery raw dataset
  3. dbt_staging          — run & test staging models
  4. dbt_intermediate     — run & test intermediate models
  5. dbt_marts            — run & test mart models
  6. export_tableau       — materialise Tableau-ready extracts
  7. pipeline_summary     — log a run summary and send Slack alert
"""

from __future__ import annotations

import json
import logging
import os
from datetime import datetime, timedelta
from typing import Any

from airflow import DAG
from airflow.exceptions import AirflowSkipException
from airflow.models import Variable
from airflow.operators.empty import EmptyOperator
from airflow.operators.python import BranchPythonOperator, PythonOperator
from airflow.utils.trigger_rule import TriggerRule

log = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Default arguments
# ---------------------------------------------------------------------------

DEFAULT_ARGS: dict[str, Any] = {
    "owner": "analytics-team",
    "depends_on_past": False,
    "email_on_failure": False,
    "email_on_retry": False,
    "retries": 2,
    "retry_delay": timedelta(minutes=5),
    "retry_exponential_backoff": True,
    "max_retry_delay": timedelta(minutes=30),
}

# ---------------------------------------------------------------------------
# Configuration helpers  (read from Airflow Variables / env vars)
# ---------------------------------------------------------------------------


def _cfg(key: str, fallback: str = "") -> str:
    """Read an Airflow Variable, fall back to an env var, then to *fallback*."""
    try:
        return Variable.get(key)
    except Exception:
        return os.environ.get(key.upper(), fallback)


GCP_PROJECT_ID = _cfg("GCP_PROJECT_ID", "your-gcp-project")
DATASET_RAW = _cfg("BIGQUERY_DATASET_RAW", "ad_analytics_raw")
DATASET_STAGING = _cfg("BIGQUERY_DATASET_STAGING", "ad_analytics_staging")
DATASET_MARTS = _cfg("BIGQUERY_DATASET_MARTS", "ad_analytics_marts")
DBT_PROJECT_DIR = _cfg("DBT_PROJECT_DIR", "/opt/airflow/dbt_project")
DBT_PROFILES_DIR = _cfg("DBT_PROFILES_DIR", "/opt/airflow/dbt_project")
DBT_TARGET = _cfg("DBT_TARGET", "prod")
DATA_DIR = _cfg("DATA_DIR", "/opt/airflow/data/raw")
SLACK_WEBHOOK_URL = _cfg("SLACK_WEBHOOK_URL", "")

# Table names in the raw dataset
RAW_TABLES = ["campaigns", "adgroups", "ads", "performance"]

# ---------------------------------------------------------------------------
# Task callables
# ---------------------------------------------------------------------------


def check_data_quality(**context: Any) -> None:
    """
    Validate that every expected raw CSV exists on disk and that the
    corresponding BigQuery raw tables are reachable and non-empty.
    Raises on hard failures; logs warnings for soft issues.
    """
    import glob

    run_date: str = context["ds"]  # "YYYY-MM-DD"
    log.info("Running data quality checks for run_date=%s", run_date)

    issues: list[str] = []

    # 1. Check CSV files exist
    for table in RAW_TABLES:
        pattern = os.path.join(DATA_DIR, f"{table}*.csv")
        files = glob.glob(pattern)
        if not files:
            issues.append(f"No CSV file found for table '{table}' at {pattern}")
        else:
            log.info("  ✓ Found %d file(s) for '%s'", len(files), table)

    # 2. Try to connect to BigQuery and check row counts
    try:
        from google.cloud import bigquery  # type: ignore

        client = bigquery.Client(project=GCP_PROJECT_ID)
        for table in RAW_TABLES:
            full_ref = f"{GCP_PROJECT_ID}.{DATASET_RAW}.{table}"
            try:
                result = client.query(
                    f"SELECT COUNT(*) AS n FROM `{full_ref}`"
                ).result()
                row_count = next(iter(result))["n"]
                if row_count == 0:
                    issues.append(f"Table {full_ref} exists but is empty.")
                else:
                    log.info("  ✓ %s has %d rows", full_ref, row_count)
            except Exception as exc:
                log.warning("  ⚠ Could not query %s: %s", full_ref, exc)
    except ImportError:
        log.warning("google-cloud-bigquery not installed — skipping BQ checks.")
    except Exception as exc:
        log.warning("BigQuery connectivity check failed: %s", exc)

    if issues:
        for issue in issues:
            log.error("DATA QUALITY ISSUE: %s", issue)
        raise ValueError(
            f"Data quality check failed with {len(issues)} issue(s).\n"
            + "\n".join(issues)
        )

    log.info("All data quality checks passed.")
    context["ti"].xcom_push(key="dq_passed", value=True)


def ingest_raw_data(**context: Any) -> dict[str, int]:
    """
    Load raw CSV files from DATA_DIR into BigQuery raw dataset using the
    BigQuery Storage Write API (via pandas + pandas-gbq fallback).
    Returns a dict of {table_name: rows_loaded}.
    """
    import glob

    run_date: str = context["ds"]
    log.info("Ingesting raw data for run_date=%s", run_date)

    rows_loaded: dict[str, int] = {}

    try:
        import pandas as pd
        from google.cloud import bigquery  # type: ignore

        client = bigquery.Client(project=GCP_PROJECT_ID)

        for table in RAW_TABLES:
            pattern = os.path.join(DATA_DIR, f"{table}*.csv")
            files = sorted(glob.glob(pattern))
            if not files:
                log.warning("No files for table '%s' — skipping.", table)
                continue

            dfs = [pd.read_csv(f) for f in files]
            df = pd.concat(dfs, ignore_index=True)

            # Add pipeline metadata columns
            df["_ingested_at"] = datetime.utcnow().isoformat()
            df["_pipeline_run_date"] = run_date

            destination = f"{GCP_PROJECT_ID}.{DATASET_RAW}.{table}"
            job_config = bigquery.LoadJobConfig(
                write_disposition=bigquery.WriteDisposition.WRITE_TRUNCATE,
                autodetect=True,
            )
            job = client.load_table_from_dataframe(
                df, destination, job_config=job_config
            )
            job.result()  # Wait for the job

            rows_loaded[table] = len(df)
            log.info("  ✓ Loaded %d rows into %s", len(df), destination)

    except ImportError as exc:
        log.warning("Dependency missing (%s). Using dry-run mode.", exc)
        for table in RAW_TABLES:
            rows_loaded[table] = 0

    context["ti"].xcom_push(key="rows_loaded", value=rows_loaded)
    log.info("Ingestion summary: %s", json.dumps(rows_loaded, indent=2))
    return rows_loaded


def _run_dbt(
    command: str,
    select: str | None = None,
    exclude: str | None = None,
    extra_flags: str = "",
    **context: Any,
) -> None:
    """
    Execute an arbitrary dbt CLI command inside the container.
    Raises CalledProcessError on non-zero exit.
    """
    import subprocess

    cmd_parts = [
        "dbt",
        command,
        "--project-dir",
        DBT_PROJECT_DIR,
        "--profiles-dir",
        DBT_PROFILES_DIR,
        "--target",
        DBT_TARGET,
        "--no-use-colors",
    ]
    if select:
        cmd_parts += ["--select", select]
    if exclude:
        cmd_parts += ["--exclude", exclude]
    if extra_flags:
        cmd_parts += extra_flags.split()

    full_cmd = " ".join(cmd_parts)
    log.info("Running: %s", full_cmd)

    result = subprocess.run(
        cmd_parts,
        capture_output=True,
        text=True,
        cwd=DBT_PROJECT_DIR,
    )

    # Always log stdout / stderr so failures are easy to debug
    if result.stdout:
        log.info("[dbt stdout]\n%s", result.stdout[-4000:])  # last 4k chars
    if result.stderr:
        log.warning("[dbt stderr]\n%s", result.stderr[-2000:])

    if result.returncode != 0:
        raise RuntimeError(
            f"dbt {command} failed (exit {result.returncode}). "
            "See logs above for details."
        )

    log.info("dbt %s completed successfully.", command)


def run_dbt_staging(**context: Any) -> None:
    _run_dbt("run", select="tag:staging", **context)
    _run_dbt("test", select="tag:staging", **context)


def run_dbt_intermediate(**context: Any) -> None:
    _run_dbt("run", select="tag:intermediate", **context)
    _run_dbt("test", select="tag:intermediate", **context)


def run_dbt_marts(**context: Any) -> None:
    _run_dbt("run", select="tag:marts", **context)
    _run_dbt("test", select="tag:marts", **context)


def export_tableau_extracts(**context: Any) -> None:
    """
    Execute a BigQuery query that materialises a Tableau-optimised flat table
    (mart_tableau_extract) in the marts dataset, ready for Tableau to connect
    to directly via the BigQuery connector.
    """
    run_date: str = context["ds"]
    log.info("Exporting Tableau extracts for run_date=%s", run_date)

    extract_query = f"""
    CREATE OR REPLACE TABLE `{GCP_PROJECT_ID}.{DATASET_MARTS}.mart_tableau_extract`
    CLUSTER BY platform, industry, creative_format
    AS
    SELECT
        -- Date & time
        fdp.performance_date,
        fdp.year,
        fdp.month,
        fdp.week_of_year,
        fdp.day_type,
        fdp.season,

        -- Campaign hierarchy
        fdp.campaign_id,
        fdp.campaign_name,
        fdp.platform,
        fdp.platform_tier,
        fdp.industry,
        fdp.objective,
        fdp.budget_tier,
        fdp.target_region,

        -- Ad group
        fdp.adgroup_id,
        fdp.audience_type,
        fdp.audience_size_segment,
        fdp.targeting_strategy,
        fdp.bid_strategy,

        -- Creative
        fdp.ad_id,
        fdp.creative_format,
        fdp.creative_type,
        fdp.creative_category,
        fdp.creative_strategy,
        fdp.call_to_action,

        -- Device
        fdp.device,

        -- Core metrics
        fdp.impressions,
        fdp.clicks,
        fdp.conversions,
        fdp.spend_usd,
        fdp.revenue_usd,

        -- Performance rates
        fdp.ctr,
        fdp.cvr,
        fdp.cpm,
        fdp.cpa,
        fdp.roas,

        -- Grading
        fdp.roas_grade,
        fdp.ctr_performance,
        fdp.performance_tier,
        fdp.ad_quality_score,

        -- Fatigue
        fdp.ad_age_days,
        fdp.fatigue_score,
        fdp.fatigue_category,
        fdp.ad_lifecycle_stage,

        -- Trends
        fdp.roas_7d_avg,
        fdp.ctr_7d_avg,
        fdp.spend_7d_avg,

        -- Cumulative MTD
        fdp.spend_mtd,
        fdp.revenue_mtd,
        fdp.conversions_mtd,

        -- Creative performance context
        rcp.performance_tier        AS creative_perf_tier,
        rcp.optimization_recommendation,
        rcp.performance_insight,
        rcp.mobile_ctr_lift,
        rcp.weekend_ctr_lift,
        rcp.roas_vs_platform_avg,
        rcp.overall_roas_rank,

        -- Metadata
        CURRENT_TIMESTAMP()         AS _extract_created_at

    FROM `{GCP_PROJECT_ID}.{DATASET_MARTS}.fact_daily_performance` fdp
    LEFT JOIN `{GCP_PROJECT_ID}.{DATASET_MARTS}.rpt_creative_performance` rcp
        ON  fdp.platform         = rcp.platform
        AND fdp.creative_format  = rcp.creative_format
        AND fdp.creative_type    = rcp.creative_type
        AND fdp.creative_strategy = rcp.creative_strategy
    WHERE fdp.performance_date IS NOT NULL
    """

    try:
        from google.cloud import bigquery  # type: ignore

        client = bigquery.Client(project=GCP_PROJECT_ID)

        # Drop first so CREATE OR REPLACE never hits a partition-spec mismatch
        drop_query = (
            f"DROP TABLE IF EXISTS "
            f"`{GCP_PROJECT_ID}.{DATASET_MARTS}.mart_tableau_extract`"
        )
        client.query(drop_query).result()
        log.info("Dropped existing mart_tableau_extract (if any).")

        job = client.query(extract_query)
        job.result()
        log.info("Tableau extract created/refreshed successfully.")
    except ImportError:
        log.warning("google-cloud-bigquery not installed — skipping Tableau export.")
    except Exception as exc:
        log.error("Tableau extract failed: %s", exc)
        raise


def should_send_slack_alert(**context: Any) -> str:
    """Branch: only send Slack alert if webhook URL is configured."""
    return "send_slack_alert" if SLACK_WEBHOOK_URL else "skip_slack_alert"


def send_slack_alert(**context: Any) -> None:
    """Post a pipeline-success summary to a Slack channel."""
    import urllib.request

    dag_run = context["dag_run"]
    run_date = context["ds"]
    ti = context["ti"]

    rows_loaded = ti.xcom_pull(task_ids="ingest_raw_data", key="rows_loaded") or {}
    total_rows = sum(rows_loaded.values())

    message = {
        "text": (
            f":white_check_mark: *Ad Analytics Pipeline* completed successfully!\n"
            f"*Run date:* {run_date}\n"
            f"*DAG run ID:* {dag_run.run_id}\n"
            f"*Rows ingested:* {total_rows:,}\n"
            f"*Tables:* {', '.join(RAW_TABLES)}\n"
            f"*dbt layers:* staging → intermediate → marts\n"
            f"*Tableau extract:* refreshed :chart_with_upwards_trend:"
        )
    }

    payload = json.dumps(message).encode("utf-8")
    req = urllib.request.Request(
        SLACK_WEBHOOK_URL,
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=10) as resp:
        log.info("Slack response: %s", resp.read().decode())


def skip_slack_alert(**context: Any) -> None:
    """No-op: Slack webhook not configured."""
    raise AirflowSkipException("SLACK_WEBHOOK_URL not configured — skipping alert.")


def pipeline_summary(**context: Any) -> None:
    """Log a human-readable summary of the completed pipeline run."""
    ti = context["ti"]
    run_date = context["ds"]
    rows_loaded = ti.xcom_pull(task_ids="ingest_raw_data", key="rows_loaded") or {}

    log.info("=" * 60)
    log.info("AD ANALYTICS PIPELINE — RUN SUMMARY")
    log.info("=" * 60)
    log.info("Run date         : %s", run_date)
    log.info("DAG run ID       : %s", context["dag_run"].run_id)
    log.info("Rows ingested:")
    for table, count in rows_loaded.items():
        log.info("  %-20s %8d rows", table, count)
    log.info("dbt run          : staging → intermediate → marts ✓")
    log.info("Tableau extract  : refreshed ✓")
    log.info("=" * 60)


# ---------------------------------------------------------------------------
# DAG definition
# ---------------------------------------------------------------------------

with DAG(
    dag_id="ad_analytics_pipeline",
    description="End-to-end ad performance analytics pipeline (BigQuery + dbt + Tableau)",
    default_args=DEFAULT_ARGS,
    start_date=datetime(2024, 1, 1),
    schedule_interval="0 3 * * *",  # 03:00 UTC daily
    catchup=False,
    max_active_runs=1,
    tags=["analytics", "advertising", "dbt", "bigquery"],
    doc_md=__doc__,
) as dag:
    # ── 0. Pipeline start marker ──────────────────────────────────────────
    start = EmptyOperator(task_id="start")

    # ── 1. Data quality checks ────────────────────────────────────────────
    data_quality_check = PythonOperator(
        task_id="data_quality_check",
        python_callable=check_data_quality,
        doc_md=(
            "Validates that source CSV files exist and BigQuery raw tables "
            "are reachable and non-empty before any transformations run."
        ),
    )

    # ── 2. Ingest raw data into BigQuery ──────────────────────────────────
    ingest_raw_data = PythonOperator(
        task_id="ingest_raw_data",
        python_callable=ingest_raw_data,
        doc_md=(
            "Loads CSV files from DATA_DIR into the BigQuery raw dataset. "
            "Uses WRITE_TRUNCATE to ensure idempotency on reruns."
        ),
    )

    # ── 3. dbt: staging layer ─────────────────────────────────────────────
    dbt_staging = PythonOperator(
        task_id="dbt_staging",
        python_callable=run_dbt_staging,
        doc_md=(
            "Runs and tests all dbt models tagged 'staging'. "
            "Cleans and standardises raw source data."
        ),
    )

    # ── 4. dbt: intermediate layer ────────────────────────────────────────
    dbt_intermediate = PythonOperator(
        task_id="dbt_intermediate",
        python_callable=run_dbt_intermediate,
        doc_md=(
            "Runs and tests all dbt models tagged 'intermediate'. "
            "Applies business logic: ad-hierarchy joins, fatigue scoring, etc."
        ),
    )

    # ── 5. dbt: mart layer ────────────────────────────────────────────────
    dbt_marts = PythonOperator(
        task_id="dbt_marts",
        python_callable=run_dbt_marts,
        doc_md=(
            "Runs and tests all dbt models tagged 'marts'. "
            "Produces analysis-ready fact and reporting tables."
        ),
    )

    # ── 6. Export Tableau extract ─────────────────────────────────────────
    export_tableau = PythonOperator(
        task_id="export_tableau_extracts",
        python_callable=export_tableau_extracts,
        doc_md=(
            "Materialises mart_tableau_extract in BigQuery — a single "
            "denormalised table partitioned and clustered for fast Tableau queries."
        ),
    )

    # ── 7. Branch: send Slack alert? ──────────────────────────────────────
    slack_branch = BranchPythonOperator(
        task_id="slack_branch",
        python_callable=should_send_slack_alert,
    )

    send_slack = PythonOperator(
        task_id="send_slack_alert",
        python_callable=send_slack_alert,
    )

    skip_slack = PythonOperator(
        task_id="skip_slack_alert",
        python_callable=skip_slack_alert,
    )

    # ── 8. Summary + end marker ───────────────────────────────────────────
    summary = PythonOperator(
        task_id="pipeline_summary",
        python_callable=pipeline_summary,
        trigger_rule=TriggerRule.NONE_FAILED_MIN_ONE_SUCCESS,
        doc_md="Logs a human-readable run summary regardless of the Slack branch taken.",
    )

    end = EmptyOperator(
        task_id="end",
        trigger_rule=TriggerRule.NONE_FAILED_MIN_ONE_SUCCESS,
    )

    # ── Dependency graph ──────────────────────────────────────────────────
    (
        start
        >> data_quality_check
        >> ingest_raw_data
        >> dbt_staging
        >> dbt_intermediate
        >> dbt_marts
        >> export_tableau
        >> slack_branch
        >> [send_slack, skip_slack]
        >> summary
        >> end
    )

#!/usr/bin/env python3
"""
Ad Analytics Pipeline — Project Setup Script
============================================
Run this once to bootstrap the full project:
  1. Install Python dependencies
  2. Generate realistic sample advertising data (CSV files)
  3. (Optionally) upload CSVs to BigQuery
  4. Write a dbt profiles.yml configured for BigQuery
  5. Print next-step instructions

Usage:
    python setup.py                          # generate data only
    python setup.py --upload-bq              # generate + upload to BigQuery
    python setup.py --project-id my-project  # specify GCP project
    python setup.py --help
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------
ROOT = Path(__file__).parent.resolve()
DATA_DIR = ROOT / "data" / "raw"
DBT_DIR = ROOT / "dbt_project"
SCHEMAS_DIR = ROOT / "data" / "schemas"


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _banner(text: str) -> None:
    width = 60
    print("\n" + "=" * width)
    print(f"  {text}")
    print("=" * width)


def _step(text: str) -> None:
    print(f"\n  ➜  {text}")


def _ok(text: str) -> None:
    print(f"  ✓  {text}")


def _warn(text: str) -> None:
    print(f"  ⚠  {text}", file=sys.stderr)


def _die(text: str) -> None:
    print(f"\n  ✗  ERROR: {text}", file=sys.stderr)
    sys.exit(1)


def _run(cmd: list[str], cwd: Path | None = None, check: bool = True) -> int:
    """Run a subprocess, streaming its output. Return exit code."""
    result = subprocess.run(cmd, cwd=str(cwd or ROOT))
    if check and result.returncode != 0:
        _die(f"Command failed: {' '.join(cmd)}")
    return result.returncode


# ---------------------------------------------------------------------------
# Step 1 — Install dependencies
# ---------------------------------------------------------------------------

REQUIREMENTS = [
    "pandas>=2.0.0",
    "numpy>=1.24.0",
    "google-cloud-bigquery>=3.10.0",
    "google-cloud-bigquery-storage>=2.22.0",
    "db-dtypes>=1.1.0",
    "pyarrow>=12.0.0",
    "dbt-bigquery>=1.7.0",
    "dbt-core>=1.7.0",
]


def install_dependencies(skip: bool = False) -> None:
    _banner("Step 1 — Installing Python dependencies")
    if skip:
        _warn("Skipping dependency installation (--skip-install flag set).")
        return

    _step("Installing via pip …")
    _run(
        [sys.executable, "-m", "pip", "install", "--quiet", "--upgrade", *REQUIREMENTS]
    )
    _ok("Dependencies installed.")


# ---------------------------------------------------------------------------
# Step 2 — Generate sample data
# ---------------------------------------------------------------------------


def generate_sample_data(start: str, end: str) -> None:
    _banner("Step 2 — Generating sample advertising data")

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    SCHEMAS_DIR.mkdir(parents=True, exist_ok=True)

    _step(f"Generating data from {start} to {end} …")

    # We inline a trimmed version of the generator here so setup.py is
    # self-contained and can be run before the full repo is wired together.
    try:
        import numpy as np  # type: ignore
        import pandas as pd  # type: ignore
    except ImportError:
        _die("pandas / numpy not found. Run without --skip-install first.")

    import random
    from datetime import datetime, timedelta

    np.random.seed(42)
    random.seed(42)

    start_dt = datetime.strptime(start, "%Y-%m-%d")
    end_dt = datetime.strptime(end, "%Y-%m-%d")
    date_range = pd.date_range(start=start_dt, end=end_dt, freq="D")

    platforms = ["Meta", "Google Ads", "TikTok", "LinkedIn", "Twitter"]
    p_weights = [0.40, 0.35, 0.15, 0.06, 0.04]
    industries = {
        "E-commerce": {"base_ctr": 2.1, "base_cvr": 3.2, "avg_order": 75},
        "SaaS": {"base_ctr": 1.8, "base_cvr": 4.1, "avg_order": 150},
        "Finance": {"base_ctr": 1.2, "base_cvr": 2.8, "avg_order": 250},
        "Healthcare": {"base_ctr": 1.5, "base_cvr": 3.5, "avg_order": 120},
        "Education": {"base_ctr": 2.3, "base_cvr": 5.2, "avg_order": 85},
        "Gaming": {"base_ctr": 3.1, "base_cvr": 8.1, "avg_order": 25},
        "Travel": {"base_ctr": 2.8, "base_cvr": 2.1, "avg_order": 180},
    }
    creative_formats = {
        "Meta": [
            "Single Image",
            "Carousel",
            "Video",
            "Collection",
            "Instant Experience",
        ],
        "Google Ads": [
            "Text Ad",
            "Display Banner",
            "Video Ad",
            "Shopping Ad",
            "App Install",
        ],
        "TikTok": ["In-Feed Video", "Brand Takeover", "TopView", "Branded Effect"],
        "LinkedIn": [
            "Single Image",
            "Carousel",
            "Video",
            "Text Ad",
            "Sponsored Content",
        ],
        "Twitter": ["Single Image", "Video", "Carousel", "Text Ad", "Promoted Tweet"],
    }
    audience_types = [
        "Custom Audience",
        "Lookalike 1%",
        "Lookalike 2-3%",
        "Interest Targeting",
        "Behavioral",
        "Broad",
    ]
    objectives = [
        "Conversions",
        "Traffic",
        "Brand Awareness",
        "Lead Generation",
        "App Installs",
        "Video Views",
    ]
    regions = [
        "North America",
        "Europe",
        "Asia Pacific",
        "Latin America",
        "Middle East & Africa",
    ]
    r_weights = [0.35, 0.30, 0.20, 0.10, 0.05]
    bid_strategies = ["Lowest Cost", "Cost Cap", "Bid Cap", "Target Cost"]
    creative_types = [
        "Product Focus",
        "Lifestyle",
        "User Generated",
        "Promotional",
        "Educational",
    ]
    ctas = ["Shop Now", "Learn More", "Sign Up", "Download", "Get Quote", "Book Now"]
    statuses = ["Active", "Paused", "Ended"]
    s_weights = [0.70, 0.20, 0.10]

    # ---- Campaigns --------------------------------------------------------
    _step("Building campaigns …")
    campaigns = []
    for i in range(60):
        platform = np.random.choice(platforms, p=p_weights)
        industry = random.choice(list(industries.keys()))
        campaigns.append(
            {
                "campaign_id": f"camp_{platform.lower().replace(' ', '_')}_{i:04d}",
                "campaign_name": f"{industry} {random.choice(['Spring', 'Q1', 'Winter', 'Holiday', 'Launch'])} Campaign {i + 1}",
                "platform": platform,
                "industry": industry,
                "objective": random.choice(objectives),
                "status": np.random.choice(statuses, p=s_weights),
                "daily_budget": round(np.random.lognormal(5.5, 0.8) * 10, 2),
                "created_date": (
                    start_dt + timedelta(days=random.randint(0, 30))
                ).date(),
                "target_region": np.random.choice(regions, p=r_weights),
            }
        )
    campaigns_df = pd.DataFrame(campaigns)
    _ok(f"Generated {len(campaigns_df)} campaigns.")

    # ---- Ad groups --------------------------------------------------------
    _step("Building ad groups …")
    adgroups = []
    for _, c in campaigns_df.iterrows():
        n = max(1, int(np.random.poisson(4)))
        for j in range(n):
            adgroups.append(
                {
                    "adgroup_id": f"ag_{c['campaign_id']}_{j:02d}",
                    "adgroup_name": f"AdGroup {j + 1}",
                    "campaign_id": c["campaign_id"],
                    "audience_type": random.choice(audience_types),
                    "audience_size": int(np.random.lognormal(14, 1.5)),
                    "bid_strategy": random.choice(bid_strategies),
                    "created_date": (
                        datetime.combine(c["created_date"], datetime.min.time())
                        + timedelta(days=random.randint(0, 5))
                    ).date(),
                }
            )
    adgroups_df = pd.DataFrame(adgroups)
    _ok(f"Generated {len(adgroups_df)} ad groups.")

    # ---- Ads --------------------------------------------------------------
    _step("Building ads …")
    adgroups_merged = adgroups_df.merge(
        campaigns_df[["campaign_id", "platform"]], on="campaign_id"
    )
    ads = []
    for _, ag in adgroups_merged.iterrows():
        n = max(1, int(np.random.poisson(3)))
        for k in range(n):
            ads.append(
                {
                    "ad_id": f"ad_{ag['adgroup_id']}_{k:02d}",
                    "ad_name": f"Creative {k + 1} - Variant {chr(65 + k)}",
                    "adgroup_id": ag["adgroup_id"],
                    "creative_format": random.choice(
                        creative_formats.get(ag["platform"], ["Single Image"])
                    ),
                    "creative_type": random.choice(creative_types),
                    "headline": f"Get Amazing {random.choice(['Deals', 'Results', 'Savings'])} Today!",
                    "call_to_action": random.choice(ctas),
                    "created_date": (
                        datetime.combine(ag["created_date"], datetime.min.time())
                        + timedelta(days=random.randint(0, 3))
                    ).date(),
                }
            )
    ads_df = pd.DataFrame(ads)
    _ok(f"Generated {len(ads_df)} ads.")

    # ---- Daily performance ------------------------------------------------
    _step("Building daily performance records (this may take a moment) …")

    full = ads_df.merge(adgroups_df, on="adgroup_id").merge(
        campaigns_df, on="campaign_id"
    )

    platform_mult = {
        "Meta": {"ctr": 1.0, "cvr": 1.0, "cpm": 1.0},
        "Google Ads": {"ctr": 0.8, "cvr": 1.2, "cpm": 1.1},
        "TikTok": {"ctr": 1.8, "cvr": 0.7, "cpm": 0.9},
        "LinkedIn": {"ctr": 0.6, "cvr": 1.5, "cpm": 2.0},
        "Twitter": {"ctr": 0.9, "cvr": 0.8, "cpm": 0.8},
    }
    format_mult = {
        "Video": {"ctr": 1.4, "cvr": 1.3},
        "In-Feed Video": {"ctr": 1.5, "cvr": 1.1},
        "Carousel": {"ctr": 1.2, "cvr": 1.1},
        "Collection": {"ctr": 1.1, "cvr": 1.2},
    }

    perf_rows = []
    devices = ["Mobile", "Desktop", "Tablet"]

    for date in date_range:
        for _, ad in full.iterrows():
            ad_created = datetime.combine(ad["created_date"], datetime.min.time())
            if date < ad_created:
                continue
            if ad["status"] in ["Paused", "Ended"] and random.random() < 0.8:
                continue

            ind = industries[ad["industry"]]
            pm = platform_mult.get(ad["platform"], {"ctr": 1.0, "cvr": 1.0, "cpm": 1.0})
            fm = format_mult.get(ad["creative_format"], {"ctr": 1.0, "cvr": 1.0})

            days_running = (date - ad_created).days
            fatigue = max(0.3, 1.0 - days_running * 0.05)
            weekend_boost = (
                1.2 if date.weekday() >= 5 and ad["industry"] == "E-commerce" else 1.0
            )
            season_boost = (
                ind.get("seasonality_factor", 1.0) if date.month in [11, 12, 1] else 1.0
            )

            base_imp = max(
                100, int(np.random.lognormal(8, 1.5) * weekend_boost * season_boost)
            )
            base_ctr = max(
                0.1,
                min(
                    15.0,
                    ind["base_ctr"]
                    * pm["ctr"]
                    * fm["ctr"]
                    * fatigue
                    * np.random.normal(1.0, 0.3),
                ),
            )
            base_cvr = max(
                0.1,
                min(
                    25.0,
                    ind["base_cvr"]
                    * pm["cvr"]
                    * fm["cvr"]
                    * np.random.normal(1.0, 0.4),
                ),
            )

            impressions = base_imp
            clicks = max(
                0, int(impressions * (base_ctr / 100) * np.random.normal(1.0, 0.2))
            )
            conversions = max(
                0, int(clicks * (base_cvr / 100) * np.random.normal(1.0, 0.3))
            )
            cpm_val = max(1.0, np.random.normal(8.0, 3.0) * pm["cpm"])
            spend = round((impressions / 1000) * cpm_val, 2)
            revenue = max(
                0.0,
                round(conversions * ind["avg_order"] * np.random.normal(1.0, 0.4), 2),
            )

            splits = np.random.dirichlet([6.5, 2.8, 0.7])
            for i, dev in enumerate(devices):
                d_imp = int(impressions * splits[i])
                if d_imp == 0:
                    continue
                d_clk = int(clicks * splits[i])
                d_conv = int(conversions * splits[i])
                d_sp = round(spend * splits[i], 2)
                d_rev = round(revenue * splits[i], 2)

                perf_rows.append(
                    {
                        "date": date.date(),
                        "ad_id": ad["ad_id"],
                        "device": dev,
                        "impressions": d_imp,
                        "clicks": d_clk,
                        "conversions": d_conv,
                        "spend": d_sp,
                        "revenue": d_rev,
                        "ctr": round(d_clk / d_imp * 100, 3) if d_imp > 0 else 0,
                        "cvr": round(d_conv / d_clk * 100, 3) if d_clk > 0 else 0,
                        "cpm": round(d_sp / d_imp * 1000, 2) if d_imp > 0 else 0,
                        "cpa": round(d_sp / d_conv, 2) if d_conv > 0 else 0,
                        "roas": round(d_rev / d_sp, 2) if d_sp > 0 else 0,
                    }
                )

    perf_df = pd.DataFrame(perf_rows)
    _ok(f"Generated {len(perf_df):,} daily performance records.")

    # ---- Save CSVs --------------------------------------------------------
    _step("Saving CSV files …")
    campaigns_df.to_csv(DATA_DIR / "campaigns.csv", index=False)
    adgroups_df.to_csv(DATA_DIR / "adgroups.csv", index=False)
    ads_df.to_csv(DATA_DIR / "ads.csv", index=False)
    perf_df.to_csv(DATA_DIR / "performance.csv", index=False)

    # ---- BigQuery schemas -------------------------------------------------
    schemas = {
        "campaigns": [
            {"name": "campaign_id", "type": "STRING"},
            {"name": "campaign_name", "type": "STRING"},
            {"name": "platform", "type": "STRING"},
            {"name": "industry", "type": "STRING"},
            {"name": "objective", "type": "STRING"},
            {"name": "status", "type": "STRING"},
            {"name": "daily_budget", "type": "FLOAT64"},
            {"name": "created_date", "type": "DATE"},
            {"name": "target_region", "type": "STRING"},
        ],
        "adgroups": [
            {"name": "adgroup_id", "type": "STRING"},
            {"name": "adgroup_name", "type": "STRING"},
            {"name": "campaign_id", "type": "STRING"},
            {"name": "audience_type", "type": "STRING"},
            {"name": "audience_size", "type": "INT64"},
            {"name": "bid_strategy", "type": "STRING"},
            {"name": "created_date", "type": "DATE"},
        ],
        "ads": [
            {"name": "ad_id", "type": "STRING"},
            {"name": "ad_name", "type": "STRING"},
            {"name": "adgroup_id", "type": "STRING"},
            {"name": "creative_format", "type": "STRING"},
            {"name": "creative_type", "type": "STRING"},
            {"name": "headline", "type": "STRING"},
            {"name": "call_to_action", "type": "STRING"},
            {"name": "created_date", "type": "DATE"},
        ],
        "performance": [
            {"name": "date", "type": "DATE"},
            {"name": "ad_id", "type": "STRING"},
            {"name": "device", "type": "STRING"},
            {"name": "impressions", "type": "INT64"},
            {"name": "clicks", "type": "INT64"},
            {"name": "conversions", "type": "INT64"},
            {"name": "spend", "type": "FLOAT64"},
            {"name": "revenue", "type": "FLOAT64"},
            {"name": "ctr", "type": "FLOAT64"},
            {"name": "cvr", "type": "FLOAT64"},
            {"name": "cpm", "type": "FLOAT64"},
            {"name": "cpa", "type": "FLOAT64"},
            {"name": "roas", "type": "FLOAT64"},
        ],
    }
    for table, schema in schemas.items():
        with open(SCHEMAS_DIR / f"{table}.json", "w") as f:
            json.dump(schema, f, indent=2)

    # ---- Summary ----------------------------------------------------------
    total_spend = perf_df["spend"].sum()
    total_revenue = perf_df["revenue"].sum()
    total_conv = perf_df["conversions"].sum()
    avg_roas = total_revenue / total_spend if total_spend > 0 else 0

    print()
    print("  ┌─────────────────────────────────────────────┐")
    print("  │            Data Generation Summary          │")
    print("  ├─────────────────────────────────────────────┤")
    print(f"  │  Date range   : {start}  →  {end}     │")
    print(f"  │  Campaigns    : {len(campaigns_df):>6,}                       │")
    print(f"  │  Ad groups    : {len(adgroups_df):>6,}                       │")
    print(f"  │  Ads          : {len(ads_df):>6,}                       │")
    print(f"  │  Perf rows    : {len(perf_df):>6,}                       │")
    print(f"  │  Total spend  : ${total_spend:>10,.2f}                 │")
    print(f"  │  Total revenue: ${total_revenue:>10,.2f}                 │")
    print(f"  │  Conversions  : {total_conv:>6,}                       │")
    print(f"  │  Avg ROAS     : {avg_roas:>9.2f}x                    │")
    print("  └─────────────────────────────────────────────┘")


# ---------------------------------------------------------------------------
# Step 3 — Upload to BigQuery (optional)
# ---------------------------------------------------------------------------


def upload_to_bigquery(project_id: str, dataset: str = "ad_analytics_raw") -> None:
    _banner(f"Step 3 — Uploading data to BigQuery ({project_id}.{dataset})")

    try:
        import pandas as pd
        from google.cloud import bigquery  # type: ignore
    except ImportError:
        _die(
            "google-cloud-bigquery or pandas not installed. Run without --upload-bq first."
        )

    client = bigquery.Client(project=project_id)

    # Create dataset if it doesn't exist
    dataset_ref = bigquery.Dataset(f"{project_id}.{dataset}")
    dataset_ref.location = "US"
    try:
        client.create_dataset(dataset_ref, exists_ok=True)
        _ok(f"Dataset `{project_id}.{dataset}` ready.")
    except Exception as exc:
        _die(f"Could not create dataset: {exc}")

    tables = ["campaigns", "adgroups", "ads", "performance"]
    for table in tables:
        csv_path = DATA_DIR / f"{table}.csv"
        if not csv_path.exists():
            _warn(f"CSV not found for {table} — skipping.")
            continue

        _step(f"Loading {table} …")
        df = pd.read_csv(csv_path)

        # Cast date columns properly
        for col in df.columns:
            if "date" in col.lower():
                df[col] = pd.to_datetime(df[col]).dt.date

        destination = f"{project_id}.{dataset}.{table}"
        job_config = bigquery.LoadJobConfig(
            write_disposition=bigquery.WriteDisposition.WRITE_TRUNCATE,
            autodetect=True,
        )
        job = client.load_table_from_dataframe(df, destination, job_config=job_config)
        job.result()
        _ok(f"Loaded {len(df):,} rows → `{destination}`")


# ---------------------------------------------------------------------------
# Step 4 — Write dbt profiles.yml
# ---------------------------------------------------------------------------

DBT_PROFILES_TEMPLATE = """\
ad_analytics:
  outputs:
    dev:
      type: bigquery
      method: service-account           # change to 'oauth' for personal dev
      project: "{project_id}"
      dataset: ad_analytics_staging
      keyfile: "{keyfile}"              # path to your GCP service-account JSON
      location: US
      threads: 4
      timeout_seconds: 300
      priority: interactive

    prod:
      type: bigquery
      method: service-account
      project: "{project_id}"
      dataset: ad_analytics_staging
      keyfile: "{keyfile}"
      location: US
      threads: 8
      timeout_seconds: 600
      priority: batch

  target: dev
"""


def write_dbt_profiles(project_id: str, keyfile: str) -> None:
    _banner("Step 4 — Writing dbt profiles.yml")

    profiles_path = DBT_DIR / "profiles.yml"
    content = DBT_PROFILES_TEMPLATE.format(project_id=project_id, keyfile=keyfile)

    profiles_path.write_text(content)
    _ok(f"Wrote {profiles_path}")
    _warn(
        "Remember to update 'keyfile' in profiles.yml to your actual "
        "service-account JSON path before running dbt."
    )


# ---------------------------------------------------------------------------
# Step 5 — Print next steps
# ---------------------------------------------------------------------------


def print_next_steps(upload_bq: bool, project_id: str) -> None:
    _banner("Setup Complete — Next Steps")

    bq_dataset = (
        f"{project_id}.ad_analytics_raw"
        if project_id != "your-gcp-project"
        else "<project>.ad_analytics_raw"
    )

    steps = [
        ("1", "Verify generated CSV files", f"ls {DATA_DIR}"),
    ]

    if not upload_bq:
        steps.append(
            (
                "2",
                "Upload data to BigQuery",
                f"python setup.py --upload-bq --project-id {project_id}",
            )
        )
    else:
        steps.append(
            ("2", "Data already uploaded to BigQuery", f"Dataset: {bq_dataset}")
        )

    steps += [
        (
            "3",
            "Update sources.yml with your project ID",
            f"  edit dbt_project/models/staging/sources.yml\n"
            f"       set  database: {project_id}",
        ),
        (
            "4",
            "Run dbt transformations",
            "  cd dbt_project\n"
            "  dbt deps\n"
            "  dbt run --target dev\n"
            "  dbt test --target dev",
        ),
        (
            "5",
            "Start Airflow (optional)",
            "  cd orchestration\n"
            "  docker-compose up -d\n"
            "  open http://localhost:8080  (admin / admin)",
        ),
        (
            "6",
            "Connect Tableau to BigQuery",
            f"  Connect to: {bq_dataset.split('.')[0]} project\n"
            "  Table: ad_analytics_marts.mart_tableau_extract\n"
            "  Import the Tableau workbook from docs/tableau/",
        ),
        ("7", "Read the docs", "  docs/data_dictionary.md\n  docs/business_logic.md"),
    ]

    for num, title, detail in steps:
        print(f"\n  [{num}] {title}")
        for line in detail.split("\n"):
            print(f"       {line}")

    print()
    print("  Happy analysing! 🚀")
    print()


# ---------------------------------------------------------------------------
# CLI entry point
# ---------------------------------------------------------------------------


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Bootstrap the Ad Analytics Pipeline project.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    parser.add_argument(
        "--project-id",
        default="your-gcp-project",
        metavar="GCP_PROJECT_ID",
        help="Google Cloud project ID (default: your-gcp-project)",
    )
    parser.add_argument(
        "--dataset",
        default="ad_analytics_raw",
        help="BigQuery raw dataset name (default: ad_analytics_raw)",
    )
    parser.add_argument(
        "--keyfile",
        default="/path/to/service-account.json",
        help="Path to GCP service-account JSON key file",
    )
    parser.add_argument(
        "--start-date",
        default="2024-01-01",
        help="Data generation start date YYYY-MM-DD (default: 2024-01-01)",
    )
    parser.add_argument(
        "--end-date",
        default="2024-03-15",
        help="Data generation end date YYYY-MM-DD (default: 2024-03-15)",
    )
    parser.add_argument(
        "--upload-bq",
        action="store_true",
        help="Upload generated CSVs to BigQuery after generation",
    )
    parser.add_argument(
        "--skip-install",
        action="store_true",
        help="Skip pip install step (dependencies already installed)",
    )
    parser.add_argument(
        "--data-only",
        action="store_true",
        help="Only generate data; skip dbt profiles and instructions",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()

    print()
    print("  ╔══════════════════════════════════════════════════════╗")
    print("  ║      Ad Performance Analytics Pipeline — Setup      ║")
    print("  ╚══════════════════════════════════════════════════════╝")

    install_dependencies(skip=args.skip_install)
    generate_sample_data(start=args.start_date, end=args.end_date)

    if args.upload_bq:
        if args.project_id == "your-gcp-project":
            _die(
                "Please provide a real GCP project ID with --project-id "
                "when using --upload-bq."
            )
        upload_to_bigquery(project_id=args.project_id, dataset=args.dataset)

    if not args.data_only:
        write_dbt_profiles(project_id=args.project_id, keyfile=args.keyfile)
        print_next_steps(upload_bq=args.upload_bq, project_id=args.project_id)


if __name__ == "__main__":
    main()

# Ad Performance Analytics Pipeline

> End-to-end advertising analytics pipeline built with BigQuery · dbt · Airflow · Tableau
> Demonstrates a production-style analytics stack on realistic multi-platform ad data.

---

## Table of Contents

1. [Project Overview](#project-overview)
2. [Architecture](#architecture)
3. [Quick Start](#quick-start)
4. [Project Structure](#project-structure)
5. [Data Layer](#data-layer)
6. [dbt Transformation Layer](#dbt-transformation-layer)
7. [Orchestration (Airflow)](#orchestration-airflow)
8. [Analysis & Business Questions](#analysis--business-questions)
9. [Tableau Dashboard](#tableau-dashboard)
10. [Key Metrics & Definitions](#key-metrics--definitions)
11. [What I Found Interesting](#what-i-found-interesting)
12. [What I Would Do Next](#what-i-would-do-next)

---

## Project Overview

This pipeline processes advertising campaign data from five platforms — **Meta, Google Ads, TikTok, LinkedIn, and Twitter** — through a production-style analytics stack.

The goal is not just to move data around. Every design decision — from how metrics are calculated, to how dbt models are layered, to what questions the Tableau dashboard answers — reflects the kind of analytical thinking a product analytics team at an ad-tech company actually needs.

### What the pipeline does

| Stage | Tool | What happens |
|-------|------|-------------|
| Data generation | Python (stdlib only) | Produces 91K+ realistic performance records across 693 ads, 226 ad groups, 60 campaigns |
| Data warehouse | **BigQuery** | Stores raw, staging, and mart datasets in separate schemas |
| Transformation | **dbt** | Three-layer medallion architecture: staging → intermediate → marts |
| Orchestration | **Airflow** | Daily DAG: quality checks → ingest → dbt run → Tableau export → Slack alert |
| Analysis | SQL | Five business questions answered with production-quality queries |
| Visualisation | **Tableau** | Five-tab dashboard designed for product managers, not just analysts |

### The data

- **Date range:** 2024-01-01 → 2024-03-15 (75 days)
- **Platforms:** Meta (40%), Google Ads (35%), TikTok (15%), LinkedIn (6%), Twitter (4%)
- **Industries:** E-commerce, SaaS, Finance, Healthcare, Education, Gaming, Travel
- **Total simulated spend:** ~$2.5M across ~91K daily ad-device records
- **Overall ROAS:** ~4.24x (varies significantly by platform, creative format, and audience)

The data generator (`generate_sample_data.py`) uses only Python's standard library — no numpy or pandas required. Performance is modelled with platform multipliers, creative format boosts, ad fatigue decay (~5% CTR drop per day), weekend uplift for e-commerce, and industry seasonality. This makes the data analytically meaningful rather than random noise.

---

## Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                     AIRFLOW (Orchestration)                     │
│  daily 03:00 UTC                                                │
│                                                                 │
│  data_quality_check → ingest_raw_data → dbt_staging →          │
│  dbt_intermediate → dbt_marts → export_tableau → slack_alert   │
└────────────────────────────┬────────────────────────────────────┘
                             │
          ┌──────────────────▼──────────────────┐
          │         GOOGLE BIGQUERY              │
          │                                      │
          │  ad_analytics_raw                    │
          │    campaigns / adgroups / ads /       │
          │    performance   (CSV → BQ load)      │
          │                                      │
          │  ad_analytics_staging  (dbt views)   │
          │    stg_campaigns                     │
          │    stg_adgroups                      │
          │    stg_ads                           │
          │    stg_performance                   │
          │    int_ad_hierarchy                  │
          │    int_ad_fatigue                    │
          │                                      │
          │  ad_analytics_marts  (dbt tables)    │
          │    fact_daily_performance            │
          │    rpt_creative_performance          │
          │    mart_tableau_extract              │
          └──────────────────┬──────────────────┘
                             │
          ┌──────────────────▼──────────────────┐
          │           TABLEAU PUBLIC             │
          │                                      │
          │  Tab 1: Executive Summary            │
          │  Tab 2: Creative Performance         │
          │  Tab 3: Ad Fatigue Tracker           │
          │  Tab 4: Audience Optimization        │
          │  Tab 5: Platform Comparison          │
          └─────────────────────────────────────┘
```

---

## Quick Start

### Prerequisites

- Python 3.8+ (standard library only for data generation)
- Google Cloud Platform account (free tier is sufficient)
- Docker + Docker Compose (for Airflow)
- dbt CLI (`pip install dbt-bigquery`)
- Tableau Public (free)

### 1. Generate sample data

```bash
git clone <repo-url>
cd pipeline

# No pip installs needed — uses Python stdlib only
python3 generate_sample_data.py

# Custom date range:
python3 generate_sample_data.py --start 2024-01-01 --end 2024-03-15
```

This writes four CSV files to `data/raw/`:
- `campaigns.csv` — 60 campaigns
- `adgroups.csv` — 226 ad groups
- `ads.csv` — 693 ads
- `performance.csv` — 91,107 daily performance records

### 2. Set up BigQuery

```bash
# Create the three datasets
bq mk --dataset your-project:ad_analytics_raw
bq mk --dataset your-project:ad_analytics_staging
bq mk --dataset your-project:ad_analytics_marts

# Upload CSVs (requires google-cloud-bigquery)
python3 setup.py --upload-bq --project-id your-project
```

### 3. Run dbt

```bash
cd dbt_project

# Install dependencies (dbt-utils)
dbt deps

# Run and test all layers
dbt run --target dev
dbt test --target dev

# Or run layer by layer:
dbt run --select tag:staging && dbt test --select tag:staging
dbt run --select tag:intermediate && dbt test --select tag:intermediate
dbt run --select tag:marts && dbt test --select tag:marts
```

### 4. Start Airflow (optional)

```bash
cd orchestration

# Set your GCP project ID
echo "GCP_PROJECT_ID=your-project" > .env

# Spin up
docker-compose up -d

# Access at http://localhost:8080  (admin / admin)
# Trigger the ad_analytics_pipeline DAG manually or wait for 03:00 UTC
```

### 5. Connect Tableau

1. Open Tableau → Connect → Google BigQuery
2. Select your project → `ad_analytics_marts` → `mart_tableau_extract`
3. See `docs/tableau_dashboard_guide.md` for the full build guide

---

## Project Structure

```
pipeline/
│
├── generate_sample_data.py        # Stdlib-only data generator (run this first)
├── setup.py                       # Full setup script with BQ upload + dbt profiles
│
├── data/
│   ├── raw/                       # Generated CSV files (git-ignored in production)
│   │   ├── campaigns.csv
│   │   ├── adgroups.csv
│   │   ├── ads.csv
│   │   └── performance.csv
│   ├── schemas/                   # BigQuery table schema JSON files
│   └── sample_data_generator.py  # numpy/pandas version (richer, needs pip install)
│
├── dbt_project/
│   ├── dbt_project.yml            # Project config, materialisation settings, vars
│   ├── profiles.yml               # BigQuery connection (generated by setup.py)
│   ├── models/
│   │   ├── staging/
│   │   │   ├── sources.yml        # Source definitions + freshness SLAs + tests
│   │   │   ├── stg_campaigns.sql  # Clean + standardise raw campaigns
│   │   │   ├── stg_adgroups.sql   # Clean + standardise raw ad groups
│   │   │   ├── stg_ads.sql        # Clean + standardise raw ads + creative taxonomy
│   │   │   └── stg_performance.sql# Recalculate all rates; add date dimensions
│   │   ├── intermediate/
│   │   │   ├── int_ad_hierarchy.sql  # Full campaign→adgroup→ad join + derived dims
│   │   │   └── int_ad_fatigue.sql    # Time-series fatigue scoring (0–10 scale)
│   │   └── marts/
│   │       ├── core/
│   │       │   └── fact_daily_performance.sql  # Partitioned fact table + rolling windows
│   │       └── reporting/
│   │           └── rpt_creative_performance.sql # Pre-aggregated creative analysis
│   └── macros/
│       └── ad_metrics.sql         # Reusable SQL macros (calculate_performance_metrics, etc.)
│
├── orchestration/
│   ├── docker-compose.yml         # Airflow 2.8 + Postgres setup
│   └── dags/
│       └── ad_analytics_pipeline.py  # Main DAG (quality check → ingest → dbt → Tableau)
│
├── analysis/
│   └── business_questions/
│       ├── creative_roas_analysis.sql   # Which creatives drive the best ROAS?
│       └── audience_cpa_analysis.sql    # Audience size vs. CPA optimisation
│
└── docs/
    ├── data_dictionary.md          # Every table, column, metric, and business rule
    ├── business_logic.md           # Why these metrics? What surprised us? What's next?
    └── tableau_dashboard_guide.md  # Step-by-step dashboard build + interpretation guide
```

---

## Data Layer

### Raw schema (`ad_analytics_raw`)

Four tables reflecting a typical ad platform export structure:

| Table | Grain | Key fields |
|-------|-------|-----------|
| `campaigns` | One row per campaign | platform, industry, objective, daily_budget |
| `adgroups` | One row per ad group | audience_type, audience_size, bid_strategy |
| `ads` | One row per creative | creative_format, creative_type, call_to_action |
| `performance` | One row per (date, ad, device) | impressions, clicks, conversions, spend, revenue |

The `performance` table is the fact table. All other tables are dimensions.

### Why separate raw, staging, and mart schemas?

**Raw** is immutable — it is the source of truth and is never modified by transformations. If a dbt model introduces a bug, raw data is always available to re-run from.

**Staging** is where cleaning happens: type casting, string normalisation, rate recalculation from raw counts (more on this below), and data quality flagging. Everything here is a view — no storage cost, always reflects the latest raw data.

**Marts** are permanent tables, partitioned and clustered for query performance. These are what Tableau and ad-hoc analysts query.

---

## dbt Transformation Layer

### Layer-by-layer design

#### Staging

The staging models do three things:

1. **Standardise** — platform names are canonical (`Facebook` → `META`, `AdWords` → `GOOGLE ADS`), creative formats are mapped to a 15-value taxonomy, audience types are grouped into six standard buckets.

2. **Recalculate rates from raw counts** — this is important. Each platform reports CTR, CVR, CPM etc. using its own definitions and attribution windows. By recalculating all rates from raw `clicks / impressions`, `conversions / clicks` etc., every metric is apples-to-apples across platforms. Source values are preserved as `source_ctr`, `source_cvr` etc. for auditing.

3. **Flag data quality** — every row gets a `data_quality_issue` field. NULL means clean. A non-null value (e.g. `"Clicks exceed impressions"`, `"Negative spend"`) means the row failed a validation rule and should be excluded from analysis.

#### Intermediate

**`int_ad_hierarchy`** — the full denormalised campaign → ad group → ad join. Rather than joining three tables in every downstream model, this intermediate model does the join once and adds all the derived dimensions (platform tier, industry category, targeting strategy, creative strategy, budget tier, audience key). Everything downstream joins to this one model.

**`int_ad_fatigue`** — the most analytically interesting model. For every (ad_id, date) pair, it:
- Calculates `days_since_creation` since the ad was first served
- Establishes a 3-day performance baseline (first three days of CTR and ROAS)
- Computes 7-day rolling averages using window functions
- Measures % decline from baseline for CTR, CVR, and ROAS
- Counts consecutive days of declining CTR
- Assigns a composite fatigue score (0–10) and a recommendation (CONTINUE / CONSIDER_REFRESH / REFRESH_CREATIVE / PAUSE_IMMEDIATELY)

The 3-day baseline avoids the learning phase noise (day 1 platform exploration) while still being responsive enough to detect real fatigue early.

#### Marts

**`fact_daily_performance`** — the central fact table. Partitioned by `performance_date`, clustered by `(platform, industry, device)`. Includes all dimensions from `int_ad_hierarchy`, all metrics from `stg_performance`, fatigue metrics from `int_ad_fatigue`, plus 7-day rolling averages and month-to-date cumulative sums computed via window functions.

**`rpt_creative_performance`** — pre-aggregated creative analysis. One row per (platform, creative_format, creative_type, creative_strategy, call_to_action). Includes performance rankings, benchmark deltas, fatigue rates, mobile and weekend performance lifts, data confidence levels, and budget optimization recommendations. This is what powers Tab 2 of the Tableau dashboard.

**`mart_tableau_extract`** — a single denormalised flat table generated by the Airflow DAG. Tableau connects only to this table. All five dashboard tabs query it. Pre-joining everything here (rather than joining in Tableau's live BigQuery queries) reduces dashboard load time from 30+ seconds to 2–3 seconds.

### dbt macros

`macros/ad_metrics.sql` contains reusable SQL macros for common calculations:
- `calculate_performance_metrics()` — generates CTR, CVR, CPM, CPA, ROAS columns from raw counts
- `fatigue_recommendation()` — returns the action label based on decline metrics and age
- `platform_ctr_benchmark()` — compares CTR to platform-specific benchmarks
- `calculate_moving_average()` — parameterised rolling window
- And several others for standardisation and bucketing

---

## Orchestration (Airflow)

The DAG `ad_analytics_pipeline` runs daily at 03:00 UTC (after the previous day's data is fully settled in source systems) with the following task sequence:

```
start
  └─► data_quality_check     Validates CSV files exist; BQ tables non-empty
        └─► ingest_raw_data   Loads CSVs → BigQuery (WRITE_TRUNCATE for idempotency)
              └─► dbt_staging         dbt run + test: tag:staging
                    └─► dbt_intermediate    dbt run + test: tag:intermediate
                          └─► dbt_marts          dbt run + test: tag:marts
                                └─► export_tableau   CREATE OR REPLACE mart_tableau_extract
                                      └─► slack_branch ──► send_slack_alert (if webhook configured)
                                                       └─► skip_slack_alert
                                            └─► pipeline_summary
                                                  └─► end
```

**Design decisions:**
- `max_active_runs=1` prevents concurrent runs that could corrupt the warehouse state
- `retries=2` with exponential backoff handles transient BigQuery errors
- `WRITE_TRUNCATE` on the BQ load makes every run fully idempotent — safe to rerun
- dbt tags (`tag:staging`, `tag:intermediate`, `tag:marts`) allow the DAG to run each layer independently and fail fast if staging tests catch data quality issues before wasted intermediate/mart computation
- The Slack branch uses `BranchPythonOperator` with a `NONE_FAILED_MIN_ONE_SUCCESS` trigger on the summary task, so the pipeline always logs a summary regardless of whether Slack is configured

---

## Analysis & Business Questions

All analysis queries are in `analysis/business_questions/`. Each query is self-contained with a header explaining the business question, analytical approach, and tables used.

### Q1: Which creative formats drive the best ROAS?

**File:** `creative_roas_analysis.sql`

Five sub-queries:
1. ROAS by creative format, ranked within each platform — surfaces the headline answer
2. Video creative type deep dive — within video (typically the top format), which creative type (UGC, Product Focus, Lifestyle) wins, and does device or day-of-week affect it?
3. Call-to-action impact on CVR — does the CTA button choice meaningfully change conversion rates?
4. ROAS over the ad lifecycle — maps performance from day 0 to day 30+ indexed to the peak period (days 7–9), to find the optimal creative refresh window by format
5. Budget reallocation opportunity — if bottom-quartile spend were shifted to top-quartile creatives at their observed ROAS, what is the incremental revenue gain?

### Q2: What is the relationship between audience size and CPA?

**File:** `audience_cpa_analysis.sql`

Five sub-queries:
1. CPA by audience size segment — maps the U-shaped CPA curve (very small and very large audiences both have elevated CPA; the MEDIUM–LARGE range is typically most efficient)
2. Lookalike audience tier comparison — 1% vs. 2–3% lookalikes: quantifying the CPA saving vs. the volume sacrifice
3. Targeting strategy funnel — full-funnel view of CPM → CTR → CVR → CPA for retargeting vs. prospecting (similar / interest / broad)
4. Optimal audience size curve by industry — finds the inflection point where CPA starts rising significantly, which varies by industry and platform
5. Cross-platform audience efficiency scorecard — composite score (ROAS 40% + CPA 30% + CVR 20% + quality 10%) ranking all platform × targeting combinations

---

## Tableau Dashboard

The dashboard is built on top of `mart_tableau_extract` in BigQuery. Full build instructions and interpretation guide are in `docs/tableau_dashboard_guide.md`.

### Tab overview

| Tab | Business question | Key chart |
|-----|-------------------|-----------|
| 1. Executive Summary | Is the portfolio healthy overall? | Dual-axis spend/revenue trend + ROAS by platform |
| 2. Creative Performance | Which creatives should we scale or pause? | ROAS vs. spend scatter (quadrant analysis) + creative type heatmap |
| 3. Ad Fatigue Tracker | When do creatives need refreshing? | ROAS lifecycle curve by format + fatigue action table |
| 4. Audience Optimization | Which audiences deliver the best CPA? | CPA vs. audience size scatter + lookalike tier comparison |
| 5. Platform Comparison | Where should budget be allocated? | Platform × industry ROAS heatmap + budget allocation waffle |

### Design principles

- **Chart titles are insights, not labels.** "Video ads deliver 40% higher ROAS than static images on Meta" is more useful than "ROAS by Format."
- **Every mark has a rich tooltip** showing the full context: impressions, CTR, CVR, ROAS, CPA, fatigue score, and recommendation.
- **Semantic colour palette** is consistent across all tabs: dark green = excellent, amber = acceptable, red = action required. Platform colours (Meta blue, Google blue, TikTok black) are used wherever platform is a dimension.
- **Always show spend context alongside ROAS.** A high-ROAS ad spending $5 is not a meaningful signal. Bubble size = spend volume prevents this misleading pattern.
- **Dashboard-wide filters** (date range, platform, industry, device) apply to all five tabs via Actions → Filter.

---

## Key Metrics & Definitions

| Metric | Formula | Notes |
|--------|---------|-------|
| **ROAS** | `revenue / spend` | Primary optimisation metric. 1.0x = break-even |
| **CPA** | `spend / conversions` | Always calculated from aggregated sums, not averaged row-level values |
| **CTR** | `clicks / impressions × 100` | Used as a leading fatigue indicator |
| **CVR** | `conversions / clicks × 100` | Reflects both audience quality and landing page effectiveness |
| **CPM** | `spend / impressions × 1,000` | Platform cost benchmark; higher CPM is justified by higher CVR |
| **Ad Quality Score** | CTR(25%) + CVR(25%) + ROAS(30%) + fatigue(20%) | Composite 0–100 score for ranking ads |
| **Fatigue Score** | CTR decline + ROAS decline + streak + age | 0–10 scale; >7 triggers REFRESH_CREATIVE or PAUSE_IMMEDIATELY |
| **ROAS Index** | `current ROAS / peak ROAS × 100` | 100 = peak performance (days 7–9); <70 = refresh recommended |

### Platform CTR benchmarks used

| Platform | Below benchmark | At benchmark | Above benchmark |
|----------|----------------|--------------|-----------------|
| Meta | < 1.0% | 1.0–2.0% | > 2.0% |
| Google Ads | < 0.8% | 0.8–1.5% | > 1.5% |
| TikTok | < 1.8% | 1.8–3.0% | > 3.0% |
| LinkedIn | < 0.6% | 0.6–1.0% | > 1.0% |
| Twitter | < 0.7% | 0.7–0.9% | > 0.9% |

---

## What I Found Interesting

### 1. The weekend effect is more nuanced than expected

The hypothesis was that e-commerce ads would uniformly outperform on weekends (more browsing time, higher purchase intent). CTR is indeed higher on weekends, but revenue per conversion is slightly lower — weekend browsers appear to be in "discovery mode" rather than "purchase mode." The net ROAS impact is roughly neutral, which challenges the conventional wisdom of automatically increasing e-commerce budgets on weekends.

### 2. Creative type is a stronger fatigue predictor than platform

I expected TikTok's fast-moving feed to be the dominant factor driving ad fatigue. But the data shows creative *type* is an equally strong predictor: product-focused creatives fatigue faster than lifestyle creatives across all platforms. UGC (user-generated content) style creatives have the longest effective lifespan, likely because they are harder for users to pattern-match as ads. This has a direct implication for creative rotation strategy.

### 3. Broad audience targeting is not uniformly bad

Tight targeting = better CPA is conventional wisdom. It is wrong for Gaming and Education verticals, where the potential audience is genuinely broad. For these industries, broad targeting with high-quality creative actually outperforms narrow interest targeting — the algorithm has more room to find high-intent users when you do not over-constrain it.

### 4. The CTA effect on CVR is smaller than expected

"Shop Now" vs. "Learn More" vs. "Sign Up" — the CTA choice affects CVR by 5–10%. Creative format and audience targeting quality are 3–5× more impactful than CTA copy alone. Teams spending significant time A/B testing CTA text would get more value from testing creative formats or audience structures instead.

### 5. TikTok's "high CTR, low CVR" pattern is consistent

TikTok shows ~80% higher CTR than Meta but ~30% lower CVR across all industries. This is the TikTok paradox: the immersive format drives engagement, but that engagement does not translate to purchase intent at the same rate as intent-driven platforms. TikTok is a top-of-funnel awareness platform; treating it like a bottom-of-funnel conversion platform produces disappointing ROAS and misallocated budget.

---

## What I Would Do Next

**Multi-touch attribution** — the current pipeline uses platform-reported attribution (last-click by default). A user's path often includes a TikTok awareness video, a Meta retargeting ad, and a Google search click. Last-click gives Google all the credit. Building a Shapley-value or Markov-chain attribution model would require user-level impression-to-conversion joins but would produce significantly more accurate ROAS estimates.

**Holdout testing for incrementality** — ROAS from platform attribution always overstates true incrementality because it includes organic conversions that would have happened anyway. Measuring true lift requires holdout groups. The pipeline's audience segmentation models would support this analysis directly if holdout flags were available.

**BigQuery ML for anomaly detection** — replace the manual fatigue thresholds in `int_ad_fatigue` with an ARIMA+ time-series model trained on each ad's historical CTR and ROAS. This would automatically adapt to seasonal patterns and catch anomalies that the static threshold approach misses.

**LTV integration** — the current ROAS calculation uses conversion-time attributed revenue. A customer acquired through a 20%-off promotional creative may have a lower lifetime value than one acquired through a brand storytelling video, even if their initial ROAS looks identical. Joining ad data to CRM or product behavioural data would surface whether different creative strategies produce customers of different quality.

**Creative sequence optimisation** — showing a brand awareness video before a product conversion ad likely improves funnel efficiency. Analysing whether users who saw top-of-funnel creative before bottom-of-funnel creative convert at a higher rate would require impression-sequencing data at the user level.

---

## Tech Stack

| Component | Technology | Version |
|-----------|-----------|---------|
| Data warehouse | Google BigQuery | Free tier |
| Transformation | dbt-bigquery | 1.7+ |
| Orchestration | Apache Airflow | 2.8 |
| Containerisation | Docker + Compose | Latest |
| Visualisation | Tableau Public | 2024.1 |
| Languages | SQL, Python 3.8+ | — |

---

## Documentation

- [`docs/data_dictionary.md`](docs/data_dictionary.md) — every table, column, type, and business rule
- [`docs/business_logic.md`](docs/business_logic.md) — why these metrics, design decisions, and analytical reasoning
- [`docs/tableau_dashboard_guide.md`](docs/tableau_dashboard_guide.md) — step-by-step dashboard build guide with chart specs

---

*Built as a personal portfolio project demonstrating end-to-end analytics engineering.*
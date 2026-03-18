# Data Dictionary

## Overview

This document describes all tables, fields, and business logic used in the Ad Performance Analytics Pipeline. The pipeline processes advertising data from multiple platforms (Meta, Google Ads, TikTok, LinkedIn, Twitter) through three transformation layers before surfacing in Tableau dashboards.

---

## Layer Architecture

```
Raw (ad_analytics_raw) → Staging (ad_analytics_staging) → Marts (ad_analytics_marts)
```

| Layer | Schema | Materialization | Purpose |
|-------|--------|-----------------|---------|
| Raw | `ad_analytics_raw` | External tables / loaded CSVs | Source of truth — never modified |
| Staging | `ad_analytics_staging` | Views | Cleaning, standardisation, type casting |
| Intermediate | `ad_analytics_staging` | Views | Business logic, joins, derived fields |
| Marts (Core) | `ad_analytics_marts` | Partitioned tables | Analysis-ready fact tables |
| Marts (Reporting) | `ad_analytics_marts` | Tables | Pre-aggregated reporting layers |

---

## Raw Tables (`ad_analytics_raw`)

### `campaigns`

Campaign-level configuration loaded from platform exports or the data generator.

| Column | Type | Description | Example |
|--------|------|-------------|---------|
| `campaign_id` | STRING | Unique campaign identifier | `camp_meta_0001` |
| `campaign_name` | STRING | Human-readable name | `E-commerce Q1 Campaign 1` |
| `platform` | STRING | Source ad platform | `Meta`, `Google Ads`, `TikTok` |
| `industry` | STRING | Advertiser industry vertical | `E-commerce`, `SaaS`, `Finance` |
| `objective` | STRING | Campaign marketing objective | `Conversions`, `Traffic`, `Brand Awareness` |
| `status` | STRING | Current campaign status | `Active`, `Paused`, `Ended` |
| `daily_budget` | FLOAT | Daily budget in USD | `250.00` |
| `created_date` | DATE | Date campaign was created | `2024-01-05` |
| `target_region` | STRING | Geographic targeting region | `North America`, `Europe` |

---

### `adgroups`

Ad group (audience + bidding) configuration, one level below campaigns.

| Column | Type | Description | Example |
|--------|------|-------------|---------|
| `adgroup_id` | STRING | Unique ad group identifier | `ag_camp_meta_0001_00` |
| `adgroup_name` | STRING | Human-readable name | `AdGroup 1 - 25-34 Female` |
| `campaign_id` | STRING | FK → `campaigns.campaign_id` | `camp_meta_0001` |
| `audience_type` | STRING | Targeting method | `Lookalike 1%`, `Custom Audience`, `Interest Targeting` |
| `audience_size` | INTEGER | Estimated targetable audience size | `1500000` |
| `bid_strategy` | STRING | Bidding approach | `Lowest Cost`, `Cost Cap`, `Target Cost` |
| `created_date` | DATE | Date ad group was created | `2024-01-06` |

---

### `ads`

Individual ad creatives within ad groups.

| Column | Type | Description | Example |
|--------|------|-------------|---------|
| `ad_id` | STRING | Unique ad identifier | `ad_ag_camp_meta_0001_00_00` |
| `ad_name` | STRING | Human-readable name | `Creative 1 - Variant A` |
| `adgroup_id` | STRING | FK → `adgroups.adgroup_id` | `ag_camp_meta_0001_00` |
| `creative_format` | STRING | Ad format / asset type | `Video`, `Carousel`, `Single Image` |
| `creative_type` | STRING | Content categorisation | `Product Focus`, `Lifestyle`, `User Generated` |
| `headline` | STRING | Primary headline text | `Get Amazing Deals Today!` |
| `call_to_action` | STRING | CTA button text | `Shop Now`, `Learn More`, `Sign Up` |
| `created_date` | DATE | Date ad was created | `2024-01-07` |

---

### `performance`

Daily performance metrics broken out by ad and device. This is the highest-volume table.

| Column | Type | Description | Example |
|--------|------|-------------|---------|
| `date` | DATE | Performance date | `2024-01-15` |
| `ad_id` | STRING | FK → `ads.ad_id` | `ad_ag_camp_meta_0001_00_00` |
| `device` | STRING | Device type | `Mobile`, `Desktop`, `Tablet` |
| `impressions` | INTEGER | Times ad was shown | `12500` |
| `clicks` | INTEGER | Times ad was clicked | `187` |
| `conversions` | INTEGER | Purchase / sign-up / install events | `14` |
| `spend` | FLOAT | Amount spent in USD | `95.40` |
| `revenue` | FLOAT | Attributed revenue in USD | `1050.00` |
| `ctr` | FLOAT | Click-through rate (%) | `1.496` |
| `cvr` | FLOAT | Conversion rate (%) | `7.487` |
| `cpm` | FLOAT | Cost per 1,000 impressions (USD) | `7.63` |
| `cpa` | FLOAT | Cost per acquisition (USD) | `6.81` |
| `roas` | FLOAT | Return on ad spend (revenue / spend) | `11.0` |

---

## Staging Models (`ad_analytics_staging`)

### `stg_campaigns`

Cleaned and standardised version of `raw.campaigns`.

**Key transformations:**
- All string fields trimmed and upper-cased
- Platform names normalised (e.g. `Facebook` → `META`, `AdWords` → `GOOGLE ADS`)
- `daily_budget` cast to `FLOAT64`
- `created_date` cast to `DATE`
- `is_active` boolean flag derived from `status`
- `data_quality_issue` field flags any rows that fail validation rules

**Added columns:**

| Column | Type | Description |
|--------|------|-------------|
| `platform_standardized` | STRING | Canonical platform name |
| `is_active` | BOOLEAN | `TRUE` if status = `ACTIVE` |
| `daily_budget_usd` | FLOAT64 | Typed budget field |
| `data_quality_issue` | STRING | NULL if clean; error description if not |
| `_loaded_at` | TIMESTAMP | When the staging view was last queried |

---

### `stg_adgroups`

Cleaned version of `raw.adgroups`.

**Key transformations:**
- Audience type and bid strategy normalised to standard categories
- `audience_size_segment` bucket assigned (VERY_SMALL → MASSIVE)
- FK relationship to `stg_campaigns` validated via dbt test

**Added columns:**

| Column | Type | Description |
|--------|------|-------------|
| `audience_type_standardized` | STRING | Canonical audience type |
| `bid_strategy_standardized` | STRING | Canonical bid strategy |
| `audience_size_segment` | STRING | Size bucket: `VERY_SMALL` / `SMALL` / `MEDIUM` / `LARGE` / `VERY_LARGE` / `MASSIVE` |
| `data_quality_issue` | STRING | NULL if clean |

---

### `stg_ads`

Cleaned version of `raw.ads`.

**Key transformations:**
- Creative format mapped to a canonical 15-value taxonomy
- `creative_category` derived (VIDEO_BASED, MULTI_ASSET, STATIC_IMAGE, TEXT_BASED)
- `creative_type` and `call_to_action` standardised

**Added columns:**

| Column | Type | Description |
|--------|------|-------------|
| `creative_format_standardized` | STRING | Canonical format (e.g. `VIDEO`, `CAROUSEL`, `SINGLE_IMAGE`) |
| `creative_type_standardized` | STRING | Canonical type (e.g. `PRODUCT_FOCUS`, `LIFESTYLE`, `USER_GENERATED`) |
| `call_to_action_standardized` | STRING | Canonical CTA (e.g. `SHOP_NOW`, `LEARN_MORE`) |
| `creative_category` | STRING | High-level grouping: `VIDEO_BASED`, `MULTI_ASSET`, `STATIC_IMAGE`, `TEXT_BASED` |
| `data_quality_issue` | STRING | NULL if clean |

---

### `stg_performance`

Cleaned and enriched version of `raw.performance`.

**Key transformations:**
- All metrics recalculated from raw counts (impressions, clicks, conversions, spend, revenue) for consistency — source values preserved as `source_*` columns for audit
- Date components extracted (year, month, day, week, day_of_week)
- `day_type` (WEEKDAY / WEEKEND) and `season` derived
- `performance_tier` (HIGH_PERFORMER → UNDERPERFORMER) assigned
- Threshold flags for minimum impressions (`>= 1,000`) and spend (`>= $10`)
- Data quality checks including logical validation (clicks ≤ impressions, no future dates)

**Added columns:**

| Column | Type | Description |
|--------|------|-------------|
| `calculated_ctr` | FLOAT64 | CTR recalculated from raw counts (%) |
| `calculated_cvr` | FLOAT64 | CVR recalculated from raw counts (%) |
| `calculated_cpm` | FLOAT64 | CPM recalculated from raw counts (USD) |
| `calculated_cpa` | FLOAT64 | CPA recalculated from raw counts (USD) |
| `calculated_roas` | FLOAT64 | ROAS recalculated from raw counts |
| `day_type` | STRING | `WEEKDAY` or `WEEKEND` |
| `season` | STRING | Approximate season bucket |
| `performance_tier` | STRING | `HIGH_PERFORMER`, `GOOD_PERFORMER`, `BREAK_EVEN`, `UNDERPERFORMER`, `NO_CONVERSIONS` |
| `meets_impression_threshold` | BOOLEAN | `TRUE` if impressions ≥ 1,000 |
| `meets_spend_threshold` | BOOLEAN | `TRUE` if spend ≥ $10 |
| `data_quality_issue` | STRING | NULL if clean |
| `calculation_validation_flag` | STRING | Flags metric mismatches between source and recalculated values |

---

## Intermediate Models (`ad_analytics_staging`)

### `int_ad_hierarchy`

Full denormalised join of campaigns → ad groups → ads. Provides a single lookup table for all hierarchy attributes used by downstream fact tables.

**Key derived fields:**

| Column | Type | Description |
|--------|------|-------------|
| `platform_tier` | STRING | `TIER_1_PLATFORM` (Meta, Google) or `TIER_2_PLATFORM` (TikTok, LinkedIn, Twitter) |
| `industry_category` | STRING | `HIGH_VOLUME`, `HIGH_VALUE`, or `SEASONAL` |
| `budget_tier` | STRING | `LOW_BUDGET` / `MEDIUM_BUDGET` / `HIGH_BUDGET` / `PREMIUM_BUDGET` |
| `targeting_strategy` | STRING | `RETARGETING`, `PROSPECTING_SIMILAR`, `PROSPECTING_INTEREST`, `PROSPECTING_BROAD` |
| `creative_strategy` | STRING | e.g. `UGC_VIDEO`, `PRODUCT_VIDEO`, `CATALOG_SHOWCASE`, `LIFESTYLE_IMAGE` |
| `platform_industry_key` | STRING | Composite key for platform × industry aggregations |
| `audience_key` | STRING | Composite key for audience type × size segment |
| `creative_key` | STRING | Composite key for creative format × type |
| `campaign_age_days` | INTEGER | Days since campaign creation |
| `ad_age_days` | INTEGER | Days since ad creation |

---

### `int_ad_fatigue`

Daily time-series model that tracks performance degradation for every ad from its creation date. Powers the Ad Fatigue section of the Tableau dashboard.

**Analytical logic:**

1. Performance is compared against the ad's own first-3-day baseline
2. A rolling 7-day average smooths short-term noise
3. Consecutive days of CTR decline are counted
4. A composite `fatigue_score` (0–10) is calculated from decline magnitude + age + streak
5. A `fatigue_recommendation` action is assigned

**Key fields:**

| Column | Type | Description |
|--------|------|-------------|
| `days_since_creation` | INTEGER | How old the ad was on this performance date |
| `day_sequence` | INTEGER | Rank order of performance days for this ad |
| `initial_3day_ctr` | FLOAT64 | CTR baseline: average of first 3 days |
| `initial_3day_roas` | FLOAT64 | ROAS baseline: average of first 3 days |
| `ctr_decline_pct` | FLOAT64 | % change in CTR vs baseline (negative = worse) |
| `roas_decline_pct` | FLOAT64 | % change in ROAS vs baseline |
| `ctr_7d_trend_pct` | FLOAT64 | 7-day rolling CTR trend vs baseline |
| `consecutive_declining_days` | INTEGER | Streak of days with falling CTR |
| `ad_lifecycle_stage` | STRING | `LEARNING_PHASE`, `OPTIMAL_PHASE`, `MATURE_PHASE`, `DECLINING_PHASE`, `FATIGUE_PHASE` |
| `fatigue_score` | INTEGER | Composite fatigue score 0–10 (10 = most fatigued) |
| `fatigue_category` | STRING | `FRESH`, `LOW_FATIGUE`, `MODERATE_FATIGUE`, `HIGH_FATIGUE` |
| `fatigue_recommendation` | STRING | `CONTINUE_RUNNING`, `CONSIDER_REFRESH`, `REFRESH_CREATIVE`, `PAUSE_IMMEDIATELY` |
| `is_ctr_significantly_declined` | BOOLEAN | `TRUE` if CTR has fallen >30% from baseline |
| `is_roas_significantly_declined` | BOOLEAN | `TRUE` if ROAS has fallen >25% from baseline |

---

## Mart Tables (`ad_analytics_marts`)

### `fact_daily_performance`

The central fact table. One row per (date, ad, device). Partitioned by `performance_date` and clustered by `(platform, industry, device)` for fast BigQuery queries.

**Grain:** One row = one ad × one device × one day

**Partition:** `performance_date` (DATE)
**Cluster:** `platform`, `industry`, `device`

**Key columns beyond staging:**

| Column | Type | Description |
|--------|------|-------------|
| `roas_grade` | STRING | `EXCELLENT` (≥4.0), `GOOD` (≥3.0), `FAIR` (≥2.0), `BREAK_EVEN` (≥1.0), `POOR` (<1.0) |
| `ctr_performance` | STRING | `HIGH` (≥3%), `MEDIUM` (≥1.5%), `LOW` (≥0.5%), `VERY_LOW` |
| `cvr_performance` | STRING | `HIGH` (≥5%), `MEDIUM` (≥2%), `LOW` (≥0.5%), `VERY_LOW` |
| `ctr_vs_benchmark` | STRING | Performance vs platform-specific CTR benchmark |
| `ad_quality_score` | INTEGER | Composite score 0–100 blending CTR, CVR, ROAS, and fatigue |
| `campaign_maturity` | STRING | `NEW` (≤7 days), `ACTIVE` (≤30), `MATURE` (≤90), `OLD` |
| `spend_7d_avg` | FLOAT64 | 7-day rolling average spend |
| `roas_7d_avg` | FLOAT64 | 7-day rolling average ROAS |
| `ctr_7d_avg` | FLOAT64 | 7-day rolling average CTR |
| `spend_mtd` | FLOAT64 | Month-to-date cumulative spend |
| `revenue_mtd` | FLOAT64 | Month-to-date cumulative revenue |
| `conversions_mtd` | INTEGER | Month-to-date cumulative conversions |
| `spend_wtd` | FLOAT64 | Week-to-date cumulative spend |
| `ad_rank_by_roas_in_campaign` | INTEGER | Ad's ROAS rank within its campaign on that date |
| `is_top_roas_in_campaign` | BOOLEAN | `TRUE` if highest-ROAS ad in campaign that day |
| `is_top_10_quality_by_platform` | BOOLEAN | `TRUE` if in top 10 quality score ads by platform |

---

### `rpt_creative_performance`

Pre-aggregated creative performance table. One row per (platform, creative_format, creative_type, creative_strategy, call_to_action). Used directly by Tableau for the Creative Performance dashboard sheet.

**Grain:** One row = one creative dimension combination × platform

**Key columns:**

| Column | Type | Description |
|--------|------|-------------|
| `total_ads` | INTEGER | Number of unique ads using this creative combination |
| `avg_ctr` | FLOAT64 | Aggregate CTR across all activity |
| `avg_cvr` | FLOAT64 | Aggregate CVR across all activity |
| `avg_roas` | FLOAT64 | Aggregate ROAS across all activity |
| `avg_cpa` | FLOAT64 | Aggregate CPA across all activity |
| `roas_volatility` | FLOAT64 | Standard deviation of daily ROAS (lower = more consistent) |
| `avg_fatigue_score` | FLOAT64 | Average fatigue score across all days |
| `high_fatigue_rate` | FLOAT64 | % of activity days classified as HIGH_FATIGUE |
| `mobile_ctr_lift` | FLOAT64 | Mobile CTR relative to non-mobile (1.0 = 100% lift) |
| `weekend_ctr_lift` | FLOAT64 | Weekend CTR relative to weekdays |
| `roas_rank_by_platform` | INTEGER | ROAS rank within the platform |
| `overall_roas_rank` | INTEGER | ROAS rank across all platforms |
| `performance_tier` | STRING | `TIER_1_EXCELLENT` through `TIER_5_UNDERPERFORMING` |
| `data_confidence_level` | STRING | `STATISTICALLY_SIGNIFICANT`, `MODERATELY_SIGNIFICANT`, `INSUFFICIENT_DATA` |
| `ctr_vs_platform_avg` | FLOAT64 | CTR delta vs platform average |
| `roas_vs_platform_avg` | FLOAT64 | ROAS delta vs platform average |
| `roas_efficiency_score` | FLOAT64 | Normalised ROAS efficiency 0–100 |
| `optimization_recommendation` | STRING | Action recommendation (e.g. `SCALE_UP`, `PAUSE_AND_OPTIMIZE`) |
| `performance_insight` | STRING | Notable label (e.g. `HIGH_ENGAGEMENT_VIDEO`, `CONSISTENT_PERFORMER`) |

---

### `mart_tableau_extract`

A single denormalised flat table materialized by the Airflow pipeline specifically for Tableau consumption. Joins `fact_daily_performance` with `rpt_creative_performance` to provide all dimensions and metrics in one place.

Partitioned by `performance_date`, clustered by `(platform, industry, creative_format)`.

This is the **only table Tableau connects to directly**. All dashboard sheets, filters, and calculated fields reference this table.

---

## Metric Definitions

### Core Advertising Metrics

| Metric | Formula | Units | Notes |
|--------|---------|-------|-------|
| **Impressions** | Raw count | Count | Each time the ad is displayed |
| **Clicks** | Raw count | Count | User clicks on the ad |
| **Conversions** | Raw count | Count | Purchase, sign-up, install, or other goal completion |
| **Spend** | Raw sum | USD | Total amount billed by the platform |
| **Revenue** | Raw sum | USD | Platform-attributed revenue from conversions |
| **CTR** | `clicks / impressions × 100` | % | Click-Through Rate |
| **CVR** | `conversions / clicks × 100` | % | Conversion Rate |
| **CPM** | `spend / impressions × 1,000` | USD | Cost Per Mille (per 1,000 impressions) |
| **CPA** | `spend / conversions` | USD | Cost Per Acquisition |
| **ROAS** | `revenue / spend` | Ratio | Return on Ad Spend; 3.0 = $3 revenue per $1 spent |

### Derived & Composite Metrics

| Metric | Description | Interpretation |
|--------|-------------|----------------|
| **Ad Quality Score** | Blended 0–100 score from CTR (25%), CVR (25%), ROAS (30%), Fatigue (20%) | Higher = healthier ad |
| **Fatigue Score** | 0–10 scale; penalises CTR decline, ROAS decline, consecutive losing days, and age | >7 = action required |
| **ROAS Index** | ROAS relative to peak period (07–09 days); 100 = peak | <70 = refresh recommended |
| **Efficiency-Volume Score** | Balances low CPA rank (50%) and high conversion volume rank (50%) | Identifies the precision–scale sweet spot |
| **Composite Efficiency Score** | ROAS (40%) + CPA inversion (30%) + CVR (20%) + Quality score (10%) | Used for audience scorecard |
| **Mobile CTR Lift** | Mobile CTR ÷ non-mobile CTR − 1 | >0.2 = strong mobile signal |
| **Weekend CTR Lift** | Weekend CTR ÷ weekday CTR − 1 | >0.3 = weekend budget worth increasing |

---

## Business Rules & Thresholds

| Rule | Value | Rationale |
|------|-------|-----------|
| Minimum impressions threshold | 1,000 | Below this, CTR is statistically unreliable |
| Minimum spend threshold | $10.00 | Filters near-zero rows that can distort averages |
| Ad fatigue refresh trigger | Fatigue score ≥ 7 **or** CTR decline ≥ 30% | Industry rule-of-thumb backed by observed data |
| Statistical significance (high) | ≥ 100k impressions, ≥ 500 conversions | Safe for budget decisions |
| Statistical significance (medium) | ≥ 10k impressions, ≥ 100 conversions | Directional guidance only |
| Lookalike audience sweet spot | 1–2% similarity | Typically optimal CPA without volume constraint |
| ROAS break-even | 1.0 | Revenue equals spend; below this is loss-making |
| Platform CTR benchmarks | Meta 1–2%, Google 0.8–1.5%, TikTok 1.8–3% | Sourced from industry benchmarks |

---

## Platform-Specific Notes

### Meta (Facebook / Instagram)
- Strongest for e-commerce retargeting and lookalike audiences
- Video and Carousel formats typically outperform Single Image
- Weekend ROAS uplift common for e-commerce verticals
- Attribution: 7-day click, 1-day view (default)

### Google Ads
- Higher CVR than Meta due to intent-based targeting
- Shopping Ads are benchmarked separately from Search/Display
- Text Ads in search have different CPM dynamics than display
- Attribution: Last-click by default in this pipeline

### TikTok
- Highest CTR due to immersive full-screen format
- Lower CVR than Meta/Google — top-of-funnel strength
- In-Feed Video and TopView are primary formats
- Audience fatigue tends to set in faster than other platforms

### LinkedIn
- Highest CPM (~2× Meta average) but highest CVR for B2B
- Sponsored Content and Single Image dominate
- Conversion events are typically longer-cycle (lead forms)

### Twitter / X
- Smallest spend share in this dataset (~4%)
- Promoted Tweets and Video are primary formats
- Performance more volatile than other platforms

---

## dbt Tags Reference

| Tag | Applied To | Description |
|-----|-----------|-------------|
| `staging` | All `stg_*` models | Raw cleaning layer; materialised as views |
| `intermediate` | All `int_*` models | Business logic layer; materialised as views |
| `marts` | All `fact_*` and `rpt_*` models | Analysis-ready tables; materialised as BigQuery tables |
| `core` | `fact_daily_performance` | Primary grain fact table |
| `reporting` | `rpt_*` models | Pre-aggregated for specific reporting use cases |

---

## Freshness SLA

| Table | Expected Update Frequency | Warning Threshold | Error Threshold |
|-------|--------------------------|-------------------|-----------------|
| `raw.performance` | Daily (03:00 UTC) | 24 hours | 48 hours |
| `fact_daily_performance` | Daily (after raw load) | 24 hours | 48 hours |
| `rpt_creative_performance` | Daily | 24 hours | 48 hours |
| `mart_tableau_extract` | Daily | 24 hours | 48 hours |

---

*Last updated: 2024-03-15 — Ad Performance Analytics Pipeline v1.0*
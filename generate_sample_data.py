#!/usr/bin/env python3
"""
Ad Analytics Pipeline — Sample Data Generator
==============================================
Generates realistic advertising campaign data using only Python's
standard library (no numpy / pandas required).

Outputs four CSV files into data/raw/:
  campaigns.csv
  adgroups.csv
  ads.csv
  performance.csv

Usage:
    python3 generate_sample_data.py
    python3 generate_sample_data.py --start 2024-01-01 --end 2024-03-15
"""

from __future__ import annotations

import argparse
import csv
import math
import os
import random
from datetime import date, datetime, timedelta
from typing import Any

# ---------------------------------------------------------------------------
# Reproducibility
# ---------------------------------------------------------------------------
random.seed(42)

# ---------------------------------------------------------------------------
# Reference data
# ---------------------------------------------------------------------------

PLATFORMS = ["Meta", "Google Ads", "TikTok", "LinkedIn", "Twitter"]
PLATFORM_WEIGHTS = [0.40, 0.35, 0.15, 0.06, 0.04]

CREATIVE_FORMATS: dict[str, list[str]] = {
    "Meta": ["Single Image", "Carousel", "Video", "Collection", "Instant Experience"],
    "Google Ads": [
        "Text Ad",
        "Display Banner",
        "Video Ad",
        "Shopping Ad",
        "App Install",
    ],
    "TikTok": ["In-Feed Video", "Brand Takeover", "TopView", "Branded Effect"],
    "LinkedIn": ["Single Image", "Carousel", "Video", "Text Ad", "Sponsored Content"],
    "Twitter": ["Single Image", "Video", "Carousel", "Text Ad", "Promoted Tweet"],
}

# base_ctr (%), base_cvr (%), avg_order_value ($)
INDUSTRIES: dict[str, dict[str, float]] = {
    "E-commerce": {
        "base_ctr": 2.1,
        "base_cvr": 3.2,
        "avg_order": 75.0,
        "seasonality": 1.4,
    },
    "SaaS": {"base_ctr": 1.8, "base_cvr": 4.1, "avg_order": 150.0, "seasonality": 0.9},
    "Finance": {
        "base_ctr": 1.2,
        "base_cvr": 2.8,
        "avg_order": 250.0,
        "seasonality": 1.0,
    },
    "Healthcare": {
        "base_ctr": 1.5,
        "base_cvr": 3.5,
        "avg_order": 120.0,
        "seasonality": 1.0,
    },
    "Education": {
        "base_ctr": 2.3,
        "base_cvr": 5.2,
        "avg_order": 85.0,
        "seasonality": 1.2,
    },
    "Gaming": {"base_ctr": 3.1, "base_cvr": 8.1, "avg_order": 25.0, "seasonality": 1.1},
    "Travel": {
        "base_ctr": 2.8,
        "base_cvr": 2.1,
        "avg_order": 180.0,
        "seasonality": 1.6,
    },
}

OBJECTIVES = [
    "Conversions",
    "Traffic",
    "Brand Awareness",
    "Lead Generation",
    "App Installs",
    "Video Views",
]
AUDIENCE_TYPES = [
    "Custom Audience",
    "Lookalike 1%",
    "Lookalike 2-3%",
    "Interest Targeting",
    "Behavioral",
    "Broad",
]
BID_STRATEGIES = ["Lowest Cost", "Cost Cap", "Bid Cap", "Target Cost"]
CREATIVE_TYPES = [
    "Product Focus",
    "Lifestyle",
    "User Generated",
    "Promotional",
    "Educational",
]
CTAS = ["Shop Now", "Learn More", "Sign Up", "Download", "Get Quote", "Book Now"]
REGIONS = [
    "North America",
    "Europe",
    "Asia Pacific",
    "Latin America",
    "Middle East & Africa",
]
REGION_WEIGHTS = [0.35, 0.30, 0.20, 0.10, 0.05]
STATUSES = ["Active", "Paused", "Ended"]
STATUS_WEIGHTS = [0.70, 0.20, 0.10]
DEVICES = ["Mobile", "Desktop", "Tablet"]
SEASONS = ["Spring", "Q1", "Winter", "Holiday", "Launch"]

# ---------------------------------------------------------------------------
# Weighted random choice
# ---------------------------------------------------------------------------


def wchoice(population: list[str], weights: list[float]) -> str:
    total = sum(weights)
    r = random.random() * total
    running = 0.0
    for item, w in zip(population, weights):
        running += w
        if r <= running:
            return item
    return population[-1]


# ---------------------------------------------------------------------------
# Approximate log-normal without numpy
# ---------------------------------------------------------------------------


def lognormal(mu: float, sigma: float) -> float:
    """Box-Muller log-normal approximation using random.gauss."""
    return math.exp(random.gauss(mu, sigma))


# ---------------------------------------------------------------------------
# Date helpers
# ---------------------------------------------------------------------------


def date_range(start: date, end: date) -> list[date]:
    days = (end - start).days + 1
    return [start + timedelta(days=i) for i in range(days)]


def add_days(d: date, n: int) -> date:
    return d + timedelta(days=n)


# ---------------------------------------------------------------------------
# Data generators
# ---------------------------------------------------------------------------


def generate_campaigns(start: date, num: int = 60) -> list[dict[str, Any]]:
    rows = []
    for i in range(num):
        platform = wchoice(PLATFORMS, PLATFORM_WEIGHTS)
        industry = random.choice(list(INDUSTRIES.keys()))
        rows.append(
            {
                "campaign_id": f"camp_{platform.lower().replace(' ', '_')}_{i:04d}",
                "campaign_name": f"{industry} {random.choice(SEASONS)} Campaign {i + 1}",
                "platform": platform,
                "industry": industry,
                "objective": random.choice(OBJECTIVES),
                "status": wchoice(STATUSES, STATUS_WEIGHTS),
                "daily_budget": round(max(10.0, lognormal(5.5, 0.8) * 10), 2),
                "created_date": add_days(start, random.randint(0, 30)).isoformat(),
                "target_region": wchoice(REGIONS, REGION_WEIGHTS),
            }
        )
    return rows


def generate_adgroups(
    campaigns: list[dict[str, Any]], start: date
) -> list[dict[str, Any]]:
    rows = []
    age_labels = ["25-34", "35-44", "18-24", "45-54"]
    gender_labels = ["Male", "Female", "All"]
    for c in campaigns:
        n = max(1, round(random.gauss(4, 1.2)))
        c_date = date.fromisoformat(c["created_date"])
        for j in range(n):
            rows.append(
                {
                    "adgroup_id": f"ag_{c['campaign_id']}_{j:02d}",
                    "adgroup_name": f"AdGroup {j + 1} - {random.choice(age_labels)} {random.choice(gender_labels)}",
                    "campaign_id": c["campaign_id"],
                    "audience_type": random.choice(AUDIENCE_TYPES),
                    "audience_size": max(1000, int(lognormal(14.0, 1.5))),
                    "bid_strategy": random.choice(BID_STRATEGIES),
                    "created_date": add_days(c_date, random.randint(0, 5)).isoformat(),
                }
            )
    return rows


def generate_ads(
    adgroups: list[dict[str, Any]],
    campaign_map: dict[str, dict[str, Any]],
) -> list[dict[str, Any]]:
    rows = []
    for ag in adgroups:
        platform = campaign_map[ag["campaign_id"]]["platform"]
        formats = CREATIVE_FORMATS.get(platform, ["Single Image"])
        n = max(1, round(random.gauss(3, 0.8)))
        ag_date = date.fromisoformat(ag["created_date"])
        for k in range(n):
            rows.append(
                {
                    "ad_id": f"ad_{ag['adgroup_id']}_{k:02d}",
                    "ad_name": f"Creative {k + 1} - Variant {chr(65 + k)}",
                    "adgroup_id": ag["adgroup_id"],
                    "creative_format": random.choice(formats),
                    "creative_type": random.choice(CREATIVE_TYPES),
                    "headline": f"Get Amazing {random.choice(['Deals', 'Results', 'Savings', 'Experience', 'Solutions'])} Today!",
                    "call_to_action": random.choice(CTAS),
                    "created_date": add_days(ag_date, random.randint(0, 3)).isoformat(),
                }
            )
    return rows


def generate_performance(
    ads: list[dict[str, Any]],
    adgroup_map: dict[str, dict[str, Any]],
    campaign_map: dict[str, dict[str, Any]],
    dates: list[date],
) -> list[dict[str, Any]]:
    """
    Generate one row per (date, ad_id, device).
    Performance is modelled with:
      - Platform multipliers   (CTR / CVR / CPM)
      - Creative format boost  (Video and Carousel get a CTR lift)
      - Ad fatigue decay       (CTR falls ~5 % per day past creation)
      - Weekend boost          (E-commerce gets +20 % impressions on weekends)
      - Seasonality factor     (industry-specific November-January boost)
    """

    platform_mult: dict[str, dict[str, float]] = {
        "Meta": {"ctr": 1.0, "cvr": 1.0, "cpm": 1.0},
        "Google Ads": {"ctr": 0.8, "cvr": 1.2, "cpm": 1.1},
        "TikTok": {"ctr": 1.8, "cvr": 0.7, "cpm": 0.9},
        "LinkedIn": {"ctr": 0.6, "cvr": 1.5, "cpm": 2.0},
        "Twitter": {"ctr": 0.9, "cvr": 0.8, "cpm": 0.8},
    }

    format_mult: dict[str, dict[str, float]] = {
        "Video": {"ctr": 1.4, "cvr": 1.3},
        "In-Feed Video": {"ctr": 1.5, "cvr": 1.1},
        "TopView": {"ctr": 1.6, "cvr": 1.0},
        "Carousel": {"ctr": 1.2, "cvr": 1.1},
        "Collection": {"ctr": 1.1, "cvr": 1.2},
        "Shopping Ad": {"ctr": 1.0, "cvr": 1.4},
    }

    # Dirichlet-like device splits (Mobile ~65 %, Desktop ~28 %, Tablet ~7 %)
    def device_splits() -> tuple[float, float, float]:
        a, b = random.betavariate(6.5, 3.5), random.betavariate(2.8, 7.2)
        mobile = min(0.85, max(0.45, a))
        desktop = min(0.45, max(0.10, b * (1 - mobile)))
        tablet = max(0.0, 1.0 - mobile - desktop)
        return mobile, desktop, tablet

    rows: list[dict[str, Any]] = []

    for ad in ads:
        ag = adgroup_map[ad["adgroup_id"]]
        camp = campaign_map[ag["campaign_id"]]
        platform = camp["platform"]
        industry = camp["industry"]
        ind = INDUSTRIES[industry]
        pm = platform_mult.get(platform, {"ctr": 1.0, "cvr": 1.0, "cpm": 1.0})
        fm = format_mult.get(ad["creative_format"], {"ctr": 1.0, "cvr": 1.0})
        ad_created = date.fromisoformat(ad["created_date"])

        for perf_date in dates:
            # Skip days before the ad was created
            if perf_date < ad_created:
                continue
            # Skip paused / ended campaigns most of the time
            if camp["status"] in ("Paused", "Ended") and random.random() < 0.80:
                continue

            days_running = (perf_date - ad_created).days

            # --- Fatigue decay (performance degrades ~5 % per day, floor at 30 %) ---
            fatigue = max(0.30, 1.0 - days_running * 0.05)

            # --- Weekend boost for e-commerce ---
            weekend_boost = (
                1.2 if (perf_date.weekday() >= 5 and industry == "E-commerce") else 1.0
            )

            # --- Seasonality ---
            season_boost = ind["seasonality"] if perf_date.month in (11, 12, 1) else 1.0

            # --- Base impression count (log-normal, then apply boosts) ---
            base_imp = max(50, int(lognormal(8.0, 1.5) * weekend_boost * season_boost))

            # --- CTR ---
            raw_ctr = (
                ind["base_ctr"]
                * pm["ctr"]
                * fm["ctr"]
                * fatigue
                * max(0.3, random.gauss(1.0, 0.25))
            )
            ctr_pct = min(15.0, max(0.05, raw_ctr))  # clamp to realistic range

            # --- CVR ---
            raw_cvr = (
                ind["base_cvr"]
                * pm["cvr"]
                * fm["cvr"]
                * max(0.3, random.gauss(1.0, 0.35))
            )
            cvr_pct = min(25.0, max(0.05, raw_cvr))

            # --- Derived counts ---
            impressions = base_imp
            clicks = max(
                0, int(impressions * (ctr_pct / 100) * max(0.4, random.gauss(1.0, 0.2)))
            )
            conversions = max(
                0, int(clicks * (cvr_pct / 100) * max(0.2, random.gauss(1.0, 0.3)))
            )

            # --- Spend (CPM-based) ---
            cpm_val = max(0.5, random.gauss(8.0, 3.0) * pm["cpm"])
            spend = round((impressions / 1000.0) * cpm_val, 2)

            # --- Revenue ---
            revenue = max(
                0.0,
                round(
                    conversions * ind["avg_order"] * max(0.1, random.gauss(1.0, 0.40)),
                    2,
                ),
            )

            # --- Device split ---
            mobile_share, desktop_share, tablet_share = device_splits()
            splits = [mobile_share, desktop_share, tablet_share]

            for dev, share in zip(DEVICES, splits):
                d_imp = max(0, int(impressions * share))
                if d_imp == 0:
                    continue
                d_clk = max(0, int(clicks * share))
                d_conv = max(0, int(conversions * share))
                d_sp = max(0.0, round(spend * share, 2))
                d_rev = max(0.0, round(revenue * share, 2))

                d_ctr = round(d_clk / d_imp * 100, 4) if d_imp > 0 else 0.0
                d_cvr = round(d_conv / d_clk * 100, 4) if d_clk > 0 else 0.0
                d_cpm = round(d_sp / d_imp * 1000, 4) if d_imp > 0 else 0.0
                d_cpa = round(d_sp / d_conv, 4) if d_conv > 0 else 0.0
                d_roas = round(d_rev / d_sp, 4) if d_sp > 0 else 0.0

                rows.append(
                    {
                        "date": perf_date.isoformat(),
                        "ad_id": ad["ad_id"],
                        "device": dev,
                        "impressions": d_imp,
                        "clicks": d_clk,
                        "conversions": d_conv,
                        "spend": d_sp,
                        "revenue": d_rev,
                        "ctr": d_ctr,
                        "cvr": d_cvr,
                        "cpm": d_cpm,
                        "cpa": d_cpa,
                        "roas": d_roas,
                    }
                )

    return rows


# ---------------------------------------------------------------------------
# CSV helpers
# ---------------------------------------------------------------------------


def write_csv(path: str, rows: list[dict[str, Any]]) -> None:
    if not rows:
        print(f"  ⚠  No rows to write for {path}")
        return
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------


def main(start_str: str = "2024-01-01", end_str: str = "2024-03-15") -> None:
    out_dir = os.path.join(os.path.dirname(__file__), "data", "raw")
    os.makedirs(out_dir, exist_ok=True)

    start = date.fromisoformat(start_str)
    end = date.fromisoformat(end_str)
    dates = date_range(start, end)

    print(f"\n  Ad Performance Analytics — Data Generator")
    print(f"  Date range : {start_str}  →  {end_str}  ({len(dates)} days)")
    print()

    # ── Campaigns ──────────────────────────────────────────────────────────
    print("  [1/4] Generating campaigns …")
    campaigns = generate_campaigns(start, num=60)
    write_csv(os.path.join(out_dir, "campaigns.csv"), campaigns)
    camp_map = {c["campaign_id"]: c for c in campaigns}
    print(f"        ✓  {len(campaigns)} campaigns")

    # ── Ad groups ──────────────────────────────────────────────────────────
    print("  [2/4] Generating ad groups …")
    adgroups = generate_adgroups(campaigns, start)
    write_csv(os.path.join(out_dir, "adgroups.csv"), adgroups)
    ag_map = {ag["adgroup_id"]: ag for ag in adgroups}
    print(f"        ✓  {len(adgroups)} ad groups")

    # ── Ads ────────────────────────────────────────────────────────────────
    print("  [3/4] Generating ads …")
    ads = generate_ads(adgroups, camp_map)
    write_csv(os.path.join(out_dir, "ads.csv"), ads)
    print(f"        ✓  {len(ads)} ads")

    # ── Performance ────────────────────────────────────────────────────────
    print("  [4/4] Generating daily performance records (may take a moment) …")
    perf = generate_performance(ads, ag_map, camp_map, dates)
    write_csv(os.path.join(out_dir, "performance.csv"), perf)

    # ── Summary ────────────────────────────────────────────────────────────
    total_spend = sum(r["spend"] for r in perf)
    total_revenue = sum(r["revenue"] for r in perf)
    total_conv = sum(r["conversions"] for r in perf)
    avg_roas = (total_revenue / total_spend) if total_spend > 0 else 0.0

    print(f"        ✓  {len(perf):,} performance records\n")
    print("  ┌─────────────────────────────────────────────┐")
    print("  │          Data Generation Summary            │")
    print("  ├─────────────────────────────────────────────┤")
    print(f"  │  Campaigns      : {len(campaigns):>6,}                    │")
    print(f"  │  Ad groups      : {len(adgroups):>6,}                    │")
    print(f"  │  Ads            : {len(ads):>6,}                    │")
    print(f"  │  Perf rows      : {len(perf):>9,}                 │")
    print(f"  │  Total spend    : ${total_spend:>12,.2f}               │")
    print(f"  │  Total revenue  : ${total_revenue:>12,.2f}               │")
    print(f"  │  Conversions    : {total_conv:>9,}                 │")
    print(f"  │  Overall ROAS   : {avg_roas:>12.2f}x                │")
    print("  └─────────────────────────────────────────────┘")
    print(f"\n  Files saved to: {out_dir}/\n")
    print("  Next steps:")
    print("    1.  Upload CSVs to BigQuery  (see setup.py --upload-bq)")
    print("    2.  Run dbt  →  cd dbt_project && dbt run")
    print("    3.  Start Airflow  →  cd orchestration && docker-compose up -d")
    print("    4.  Connect Tableau to ad_analytics_marts.mart_tableau_extract\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Generate sample ad analytics data.")
    parser.add_argument("--start", default="2024-01-01", help="Start date YYYY-MM-DD")
    parser.add_argument("--end", default="2024-03-15", help="End date   YYYY-MM-DD")
    args = parser.parse_args()
    main(start_str=args.start, end_str=args.end)

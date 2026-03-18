#!/usr/bin/env python3
"""
Sample Advertising Data Generator
Generates realistic advertising campaign data for analytics pipeline testing.
Simulates data from Meta Ads, Google Ads, TikTok Ads, and other platforms.
"""

import json
import os
import random
from datetime import datetime, timedelta
from typing import Dict, List, Tuple

import numpy as np
import pandas as pd


class AdDataGenerator:
    def __init__(self, start_date: str = "2024-01-01", end_date: str = "2024-03-15"):
        self.start_date = datetime.strptime(start_date, "%Y-%m-%d")
        self.end_date = datetime.strptime(end_date, "%Y-%m-%d")
        self.date_range = pd.date_range(
            start=self.start_date, end=self.end_date, freq="D"
        )

        # Platform configurations
        self.platforms = ["Meta", "Google Ads", "TikTok", "LinkedIn", "Twitter"]
        self.platform_weights = [
            0.4,
            0.35,
            0.15,
            0.06,
            0.04,
        ]  # Meta and Google dominate

        # Creative formats by platform
        self.creative_formats = {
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
            "Twitter": [
                "Single Image",
                "Video",
                "Carousel",
                "Text Ad",
                "Promoted Tweet",
            ],
        }

        # Industries and their typical performance characteristics
        self.industries = {
            "E-commerce": {"base_ctr": 2.1, "base_cvr": 3.2, "seasonality_factor": 1.4},
            "SaaS": {"base_ctr": 1.8, "base_cvr": 4.1, "seasonality_factor": 0.9},
            "Finance": {"base_ctr": 1.2, "base_cvr": 2.8, "seasonality_factor": 1.0},
            "Healthcare": {"base_ctr": 1.5, "base_cvr": 3.5, "seasonality_factor": 1.0},
            "Education": {"base_ctr": 2.3, "base_cvr": 5.2, "seasonality_factor": 1.2},
            "Gaming": {"base_ctr": 3.1, "base_cvr": 8.1, "seasonality_factor": 1.1},
            "Travel": {"base_ctr": 2.8, "base_cvr": 2.1, "seasonality_factor": 1.6},
        }

        # Campaign objectives
        self.objectives = [
            "Conversions",
            "Traffic",
            "Brand Awareness",
            "Lead Generation",
            "App Installs",
            "Video Views",
        ]

        # Audience types
        self.audience_types = [
            "Custom Audience",
            "Lookalike 1%",
            "Lookalike 2-3%",
            "Interest Targeting",
            "Behavioral",
            "Broad",
        ]

        # Device types
        self.devices = ["Mobile", "Desktop", "Tablet"]
        self.device_weights = [0.65, 0.28, 0.07]

        # Geographic regions
        self.regions = [
            "North America",
            "Europe",
            "Asia Pacific",
            "Latin America",
            "Middle East & Africa",
        ]
        self.region_weights = [0.35, 0.30, 0.20, 0.10, 0.05]

        random.seed(42)
        np.random.seed(42)

    def generate_campaigns(self, num_campaigns: int = 50) -> pd.DataFrame:
        """Generate campaign-level data"""
        campaigns = []

        for i in range(num_campaigns):
            platform = np.random.choice(self.platforms, p=self.platform_weights)
            industry = random.choice(list(self.industries.keys()))

            campaign = {
                "campaign_id": f"camp_{platform.lower().replace(' ', '_')}_{i:04d}",
                "campaign_name": f"{industry} {random.choice(['Spring', 'Q1', 'Winter', 'Holiday', 'Launch'])} Campaign {i + 1}",
                "platform": platform,
                "industry": industry,
                "objective": random.choice(self.objectives),
                "status": np.random.choice(
                    ["Active", "Paused", "Ended"], p=[0.7, 0.2, 0.1]
                ),
                "daily_budget": round(
                    np.random.lognormal(6, 1) * 10, 2
                ),  # $200-2000 typical range
                "created_date": self.start_date + timedelta(days=random.randint(0, 30)),
                "target_region": np.random.choice(self.regions, p=self.region_weights),
            }
            campaigns.append(campaign)

        return pd.DataFrame(campaigns)

    def generate_ad_groups(
        self, campaigns_df: pd.DataFrame, avg_adgroups_per_campaign: int = 3
    ) -> pd.DataFrame:
        """Generate ad group level data"""
        ad_groups = []

        for _, campaign in campaigns_df.iterrows():
            num_adgroups = max(1, int(np.random.poisson(avg_adgroups_per_campaign)))

            for j in range(num_adgroups):
                ad_group = {
                    "adgroup_id": f"ag_{campaign['campaign_id']}_{j:02d}",
                    "adgroup_name": f"AdGroup {j + 1} - {random.choice(['25-34', '35-44', '18-24', '45-54'])} {random.choice(['Male', 'Female', 'All'])}",
                    "campaign_id": campaign["campaign_id"],
                    "audience_type": random.choice(self.audience_types),
                    "audience_size": int(
                        np.random.lognormal(15, 1.5)
                    ),  # 100K - 10M range
                    "bid_strategy": random.choice(
                        ["Lowest Cost", "Cost Cap", "Bid Cap", "Target Cost"]
                    ),
                    "created_date": campaign["created_date"]
                    + timedelta(days=random.randint(0, 5)),
                }
                ad_groups.append(ad_group)

        return pd.DataFrame(ad_groups)

    def generate_ads(
        self,
        adgroups_df: pd.DataFrame,
        campaigns_df: pd.DataFrame,
        avg_ads_per_adgroup: int = 2,
    ) -> pd.DataFrame:
        """Generate individual ad creative data"""
        ads = []

        # Merge to get platform info
        adgroups_with_platform = adgroups_df.merge(
            campaigns_df[["campaign_id", "platform"]], on="campaign_id"
        )

        for _, adgroup in adgroups_with_platform.iterrows():
            num_ads = max(1, int(np.random.poisson(avg_ads_per_adgroup)))
            available_formats = self.creative_formats.get(
                adgroup["platform"], ["Single Image"]
            )

            for k in range(num_ads):
                ad = {
                    "ad_id": f"ad_{adgroup['adgroup_id']}_{k:02d}",
                    "ad_name": f"Creative {k + 1} - {random.choice(['Variant A', 'Variant B', 'Test', 'Control'])}",
                    "adgroup_id": adgroup["adgroup_id"],
                    "creative_format": random.choice(available_formats),
                    "creative_type": random.choice(
                        [
                            "Product Focus",
                            "Lifestyle",
                            "User Generated",
                            "Promotional",
                            "Educational",
                        ]
                    ),
                    "headline": f"Get Amazing {random.choice(['Deals', 'Results', 'Savings', 'Experience', 'Solutions'])} Today!",
                    "call_to_action": random.choice(
                        [
                            "Shop Now",
                            "Learn More",
                            "Sign Up",
                            "Download",
                            "Get Quote",
                            "Book Now",
                        ]
                    ),
                    "created_date": adgroup["created_date"]
                    + timedelta(days=random.randint(0, 3)),
                }
                ads.append(ad)

        return pd.DataFrame(ads)

    def generate_daily_performance(
        self,
        ads_df: pd.DataFrame,
        campaigns_df: pd.DataFrame,
        adgroups_df: pd.DataFrame,
    ) -> pd.DataFrame:
        """Generate daily performance metrics for each ad"""
        performance_data = []

        # Merge all data
        full_ad_data = ads_df.merge(adgroups_df, on="adgroup_id").merge(
            campaigns_df, on="campaign_id"
        )

        for date in self.date_range:
            for _, ad in full_ad_data.iterrows():
                # Skip if ad wasn't created yet
                if date < ad["created_date"].date():
                    continue

                # Skip if campaign is ended or paused (with some probability)
                if ad["status"] in ["Paused", "Ended"] and random.random() < 0.8:
                    continue

                # Industry performance characteristics
                industry_stats = self.industries[ad["industry"]]

                # Platform multipliers
                platform_multipliers = {
                    "Meta": {"ctr": 1.0, "cvr": 1.0, "cpm": 1.0},
                    "Google Ads": {"ctr": 0.8, "cvr": 1.2, "cpm": 1.1},
                    "TikTok": {"ctr": 1.8, "cvr": 0.7, "cpm": 0.9},
                    "LinkedIn": {"ctr": 0.6, "cvr": 1.5, "cpm": 2.0},
                    "Twitter": {"ctr": 0.9, "cvr": 0.8, "cpm": 0.8},
                }

                platform_mult = platform_multipliers.get(
                    ad["platform"], {"ctr": 1.0, "cvr": 1.0, "cpm": 1.0}
                )

                # Creative format performance
                format_multipliers = {
                    "Video": {"ctr": 1.4, "cvr": 1.3},
                    "Carousel": {"ctr": 1.2, "cvr": 1.1},
                    "Single Image": {"ctr": 1.0, "cvr": 1.0},
                    "Collection": {"ctr": 1.1, "cvr": 1.2},
                }
                format_mult = format_multipliers.get(
                    ad["creative_format"], {"ctr": 1.0, "cvr": 1.0}
                )

                # Time-based effects
                days_running = (date - ad["created_date"].date()).days
                fatigue_factor = max(
                    0.3, 1.0 - (days_running * 0.05)
                )  # Performance degrades over time

                # Weekend effect (varies by industry)
                weekend_boost = (
                    1.2
                    if date.weekday() >= 5 and ad["industry"] == "E-commerce"
                    else 1.0
                )

                # Seasonality (simplified - could be more complex)
                month_factor = (
                    industry_stats["seasonality_factor"]
                    if date.month in [11, 12, 1]
                    else 1.0
                )

                # Base metrics calculation
                base_impressions = max(
                    100, int(np.random.lognormal(8, 1.5) * weekend_boost * month_factor)
                )

                base_ctr = (
                    industry_stats["base_ctr"]
                    * platform_mult["ctr"]
                    * format_mult["ctr"]
                    * fatigue_factor
                    * np.random.normal(1.0, 0.3)
                )  # Add variance
                base_ctr = max(0.1, min(15.0, base_ctr))  # Realistic bounds

                base_cvr = (
                    industry_stats["base_cvr"]
                    * platform_mult["cvr"]
                    * format_mult["cvr"]
                    * np.random.normal(1.0, 0.4)
                )
                base_cvr = max(0.1, min(25.0, base_cvr))

                # Calculate derived metrics
                impressions = base_impressions
                clicks = max(
                    0, int(impressions * (base_ctr / 100) * np.random.normal(1.0, 0.2))
                )
                conversions = max(
                    0, int(clicks * (base_cvr / 100) * np.random.normal(1.0, 0.3))
                )

                # Cost calculation
                cpm = (
                    np.random.normal(8.0, 3.0) * platform_mult["cpm"]
                )  # Base CPM around $8
                cpm = max(1.0, cpm)
                spend = round((impressions / 1000) * cpm, 2)

                # Revenue (varies significantly by conversion value)
                conversion_values = {
                    "E-commerce": 75,
                    "SaaS": 150,
                    "Finance": 250,
                    "Healthcare": 120,
                    "Education": 85,
                    "Gaming": 25,
                    "Travel": 180,
                }
                avg_conversion_value = conversion_values.get(ad["industry"], 100)
                revenue = round(
                    conversions * avg_conversion_value * np.random.normal(1.0, 0.4), 2
                )
                revenue = max(0, revenue)

                # Device breakdown
                device_split = np.random.dirichlet(
                    [6.5, 2.8, 0.7]
                )  # Mobile, Desktop, Tablet

                # Generate records for each device
                for i, device in enumerate(["Mobile", "Desktop", "Tablet"]):
                    device_impressions = int(impressions * device_split[i])
                    if device_impressions == 0:
                        continue

                    device_clicks = int(clicks * device_split[i])
                    device_conversions = int(conversions * device_split[i])
                    device_spend = round(spend * device_split[i], 2)
                    device_revenue = round(revenue * device_split[i], 2)

                    performance = {
                        "date": date,
                        "ad_id": ad["ad_id"],
                        "device": device,
                        "impressions": device_impressions,
                        "clicks": device_clicks,
                        "conversions": device_conversions,
                        "spend": device_spend,
                        "revenue": device_revenue,
                        # Calculated metrics
                        "ctr": round(
                            (device_clicks / device_impressions * 100)
                            if device_impressions > 0
                            else 0,
                            3,
                        ),
                        "cvr": round(
                            (device_conversions / device_clicks * 100)
                            if device_clicks > 0
                            else 0,
                            3,
                        ),
                        "cpm": round(
                            (device_spend / device_impressions * 1000)
                            if device_impressions > 0
                            else 0,
                            2,
                        ),
                        "cpa": round(
                            (device_spend / device_conversions)
                            if device_conversions > 0
                            else 0,
                            2,
                        ),
                        "roas": round(
                            (device_revenue / device_spend) if device_spend > 0 else 0,
                            2,
                        ),
                    }
                    performance_data.append(performance)

        return pd.DataFrame(performance_data)

    def save_data(self, output_dir: str = "raw"):
        """Generate all data and save to CSV files"""
        os.makedirs(f"data/{output_dir}", exist_ok=True)

        print("Generating campaigns...")
        campaigns_df = self.generate_campaigns(60)
        campaigns_df.to_csv(f"data/{output_dir}/campaigns.csv", index=False)
        print(f"✓ Generated {len(campaigns_df)} campaigns")

        print("Generating ad groups...")
        adgroups_df = self.generate_ad_groups(campaigns_df, 4)
        adgroups_df.to_csv(f"data/{output_dir}/adgroups.csv", index=False)
        print(f"✓ Generated {len(adgroups_df)} ad groups")

        print("Generating ads...")
        ads_df = self.generate_ads(adgroups_df, campaigns_df, 3)
        ads_df.to_csv(f"data/{output_dir}/ads.csv", index=False)
        print(f"✓ Generated {len(ads_df)} ads")

        print("Generating daily performance data...")
        performance_df = self.generate_daily_performance(
            ads_df, campaigns_df, adgroups_df
        )
        performance_df.to_csv(f"data/{output_dir}/performance.csv", index=False)
        print(f"✓ Generated {len(performance_df)} performance records")

        # Generate summary stats
        total_spend = performance_df["spend"].sum()
        total_revenue = performance_df["revenue"].sum()
        total_conversions = performance_df["conversions"].sum()
        avg_roas = total_revenue / total_spend if total_spend > 0 else 0

        print(f"\n📊 Data Summary:")
        print(f"   Date Range: {self.start_date.date()} to {self.end_date.date()}")
        print(f"   Total Spend: ${total_spend:,.2f}")
        print(f"   Total Revenue: ${total_revenue:,.2f}")
        print(f"   Total Conversions: {total_conversions:,}")
        print(f"   Average ROAS: {avg_roas:.2f}")
        print(f"   Data files saved to: data/{output_dir}/")


if __name__ == "__main__":
    generator = AdDataGenerator(start_date="2024-01-01", end_date="2024-03-15")
    generator.save_data()

    print("\n🎉 Sample data generation complete!")
    print("\nNext steps:")
    print("1. Upload CSV files to BigQuery")
    print("2. Run dbt transformations")
    print("3. Build Tableau dashboard")

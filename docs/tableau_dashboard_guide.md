# Tableau Dashboard Guide

## Ad Performance Analytics — Dashboard Design & Interpretation

---

## Overview

This guide explains how to build, navigate, and interpret the Ad Performance Analytics Tableau dashboard. The dashboard is designed so that a product manager can open it and immediately understand what is working, what is not, and what to do next — without needing to dig through raw data.

The dashboard connects directly to BigQuery via the `mart_tableau_extract` table, which is refreshed daily by the Airflow pipeline.

---

## Connecting Tableau to BigQuery

### Prerequisites

- Tableau Desktop or Tableau Public (free)
- Google Cloud service account with `BigQuery Data Viewer` role
- BigQuery dataset: `ad_analytics_marts`
- Table: `mart_tableau_extract`

### Connection Steps

1. Open Tableau Desktop → **Connect** → **Google BigQuery**
2. Sign in with your Google account or service account JSON key
3. Select your GCP project → `ad_analytics_marts` dataset
4. Drag `mart_tableau_extract` to the canvas
5. Click **Update Now** to preview the data
6. Click **Sheet 1** to begin building

### Performance Tips

- Set **Connection** to **Live** during development (so filters immediately reflect BigQuery)
- Switch to **Extract** for the published Tableau Public version (faster load, no live BQ charges)
- Use the `performance_date` filter on every sheet — this activates BigQuery partition pruning and keeps queries fast

---

## Dashboard Structure

The dashboard is organised into five tabs, each answering a distinct business question.

```
Tab 1: Executive Summary        — Is the overall portfolio healthy?
Tab 2: Creative Performance     — Which creatives drive the best ROAS?
Tab 3: Ad Fatigue Tracker       — When should creatives be refreshed?
Tab 4: Audience Optimization    — Which audiences deliver the best CPA?
Tab 5: Platform Comparison      — Where should budget be allocated?
```

---

## Tab 1: Executive Summary

### Purpose

Give any stakeholder a 30-second read on the health of the entire ad portfolio. This is the tab that should be open during a weekly business review.

### Sheets to Build

#### 1.1 KPI Scorecard (BANs — Big Ass Numbers)

**Chart type:** Text / KPI tiles (4 cards side by side)

| KPI | Calculation | Format |
|-----|-------------|--------|
| Total Spend | `SUM([spend_usd])` | `$#,##0` |
| Total Revenue | `SUM([revenue_usd])` | `$#,##0` |
| Overall ROAS | `SUM([revenue_usd]) / SUM([spend_usd])` | `#,##0.00x` |
| Total Conversions | `SUM([conversions])` | `#,##0` |

**Design notes:**
- Use conditional colour: ROAS ≥ 3.0 = green, 1.5–3.0 = amber, < 1.5 = red
- Add a small sparkline beneath each KPI showing the 30-day trend
- Include a date range filter (default: last 30 days) that controls all four cards

#### 1.2 Revenue & Spend Trend (Dual-Axis Line)

**Chart type:** Dual-axis line chart

- **Primary axis (left):** `SUM([revenue_usd])` — solid blue line
- **Secondary axis (right):** `SUM([spend_usd])` — dashed grey line
- **X-axis:** `[performance_date]` (continuous, weekly grain)
- **Colour band:** Shade the area between the two lines green when revenue > spend×2 (ROAS > 2), amber otherwise

**Why this works:** The gap between revenue and spend is immediately visible. Narrowing gaps signal deteriorating ROAS before it becomes a problem.

#### 1.3 ROAS by Platform (Horizontal Bar)

**Chart type:** Horizontal bar chart, sorted descending by ROAS

- **Rows:** `[platform]`
- **Columns:** `SUM([revenue_usd]) / SUM([spend_usd])` (table calculation)
- **Colour:** `[roas_grade]` (Excellent = dark green → Poor = red)
- **Reference line:** Add a constant line at ROAS = 2.0 labelled "Break-even target"

#### 1.4 Spend Distribution (Treemap)

**Chart type:** Treemap

- **Size:** `SUM([spend_usd])`
- **Colour:** `SUM([revenue_usd]) / SUM([spend_usd])` (ROAS, diverging colour palette)
- **Label:** `[platform]` + `[industry]`
- **Tooltip:** Spend, Revenue, ROAS, Conversions, CPA

**Insight this surfaces:** You can immediately see if a large spend block is dark red (poor ROAS) — it shows where budget reallocation will have the most impact.

#### 1.5 Daily Conversion Volume (Area Chart)

**Chart type:** Stacked area chart

- **X-axis:** `[performance_date]`
- **Y-axis:** `SUM([conversions])`
- **Colour:** `[platform]`
- **Tooltip:** Date, Platform, Conversions, Spend, ROAS

---

## Tab 2: Creative Performance

### Purpose

Answer the question: *which creative formats, types, and strategies are delivering the highest ROAS, and how should we shift spend to reflect that?*

### Sheets to Build

#### 2.1 Creative Format ROAS Ranking (Dot Plot)

**Chart type:** Dot plot (circle marks)

- **Rows:** `[creative_format]`
- **Columns:** `SUM([revenue_usd]) / SUM([spend_usd])` (ROAS)
- **Size:** `SUM([spend_usd])` — larger dots = more spend
- **Colour:** `[creative_category]` (VIDEO_BASED, MULTI_ASSET, STATIC_IMAGE, TEXT_BASED)
- **Filter:** `[platform]` (show one platform at a time, or use a platform selector)

**Design notes:**
- Add a reference line at ROAS = 2.0 (break-even)
- Add error bars showing the standard deviation of daily ROAS (`[roas_volatility]`) — this communicates consistency, not just average performance
- Annotate the top-performing format with a callout label

#### 2.2 Creative Type Heatmap

**Chart type:** Highlight table (heatmap)

- **Rows:** `[creative_type]`
- **Columns:** `[creative_format]`
- **Colour:** `AVG([roas])` — diverging green-to-red
- **Text label:** `AVG([roas])` formatted as `#,##0.00x`
- **Filter:** Minimum spend threshold `SUM([spend_usd]) > 100`

**Why this works:** Lets you instantly see which format × type combination is the sweet spot (e.g. Video + User Generated vs. Video + Promotional).

#### 2.3 ROAS vs. Spend Scatter (Bubble Chart)

**Chart type:** Scatter plot

- **X-axis:** `SUM([spend_usd])` (log scale)
- **Y-axis:** `SUM([revenue_usd]) / SUM([spend_usd])` (ROAS)
- **Size:** `SUM([conversions])`
- **Colour:** `[performance_tier]`
- **Detail:** `[ad_id]`
- **Reference lines:** ROAS = 1.0 (break-even), ROAS = 3.0 (good performance target)

**Quadrant labels to add as annotations:**
- Top-right: "Scale Up" (high spend, high ROAS)
- Top-left: "Potential Stars" (low spend, high ROAS — increase budget)
- Bottom-right: "Drain" (high spend, low ROAS — pause immediately)
- Bottom-left: "Test Zone" (low spend, low ROAS — inconclusive)

#### 2.4 Call-to-Action CVR Comparison (Bar Chart)

**Chart type:** Bar chart

- **Rows:** `[call_to_action]`
- **Columns:** `SUM([conversions]) / SUM([clicks])` × 100 (CVR%)
- **Colour:** `[creative_format]`
- **Sorted:** Descending by CVR
- **Reference line:** `WINDOW_AVG(SUM([conversions])/SUM([clicks])) × 100` — platform average CVR

#### 2.5 Top 10 Creatives Table

**Chart type:** Text table

Columns: Ad ID | Creative Format | Creative Type | Platform | Impressions | CTR | CVR | ROAS | Spend | Revenue | Ad Quality Score | Recommendation

- **Filter:** Top 10 by `[ad_quality_score]`
- **Conditional formatting:** Colour `[roas_grade]` column cells
- **Tooltip:** Full creative details including headline and CTA

---

## Tab 3: Ad Fatigue Tracker

### Purpose

Show how ad performance degrades over time and identify which ads need to be paused or refreshed before spend is wasted on a fatigued audience.

This tab directly informs the creative rotation strategy.

### Sheets to Build

#### 3.1 Fatigue Score Distribution (Box Plot)

**Chart type:** Box plot

- **Rows:** `[platform]`
- **Columns:** `AVG([fatigue_score])`
- **Detail:** `[ad_id]`
- **Colour:** `[fatigue_category]` (FRESH=green, LOW=yellow, MODERATE=orange, HIGH=red)

**Design notes:**
- Show median, IQR, and outliers
- A wide box with many red dots at the high end is a signal that the creative portfolio is overdue for a refresh cycle

#### 3.2 ROAS Lifecycle Curve (Line Chart)

**Chart type:** Line chart with reference bands

- **X-axis:** `[ad_age_days]` (0 to 30)
- **Y-axis:** `AVG([roas])` (rolling average)
- **Colour / detail:** `[creative_format]` (one line per format)
- **Reference bands:**
  - 0–3 days: light grey band labelled "Learning Phase"
  - 7–9 days: light green band labelled "Peak Performance"
  - 14+ days: light red band labelled "Fatigue Zone"

**The story this tells:** The curve drops from peak performance as ad age increases. The steepness of the drop varies by creative format — this tells you which formats have longer "shelf lives" and should inform your creative rotation cadence.

#### 3.3 CTR Decline Over Time (Heatmap)

**Chart type:** Highlight table

- **Rows:** `[ad_id]` (filtered to top 20 by spend)
- **Columns:** `[ad_age_days]` bucketed: 0-3, 4-7, 8-14, 15-21, 21+
- **Colour:** `AVG([ctr])` — diverging palette (green = high CTR, red = low)
- **Text label:** `AVG([ctr])` formatted as `#,##0.00%`

**Design notes:**
- Sort rows by the ad's peak CTR so the best performers are at the top
- This makes the "CTR fade" pattern immediately visible as you read left to right

#### 3.4 Ads Requiring Immediate Action (Filtered Table)

**Chart type:** Text table with alert icons

- **Filter:** `[fatigue_recommendation]` IN ('PAUSE_IMMEDIATELY', 'REFRESH_CREATIVE')
- **Sorted by:** `[fatigue_score]` descending

Columns: Ad ID | Platform | Creative Format | Age (Days) | Fatigue Score | CTR Decline % | ROAS Decline % | Recommendation

- **Conditional formatting:** Red background for PAUSE_IMMEDIATELY rows
- Add a count annotation at the top: "**X ads need immediate attention**"

#### 3.5 Weekly Fatigue Trend (Area Chart)

**Chart type:** Stacked area chart

- **X-axis:** `[performance_date]` (weekly grain)
- **Y-axis:** `COUNT([ad_id])` (count of active ads)
- **Colour:** `[fatigue_category]` (FRESH / LOW / MODERATE / HIGH)

**The story this tells:** The proportion of HIGH_FATIGUE (red) growing over time is a leading indicator that the creative library needs refreshing.

---

## Tab 4: Audience Optimization

### Purpose

Answer the precision-vs-scale trade-off question: which audience targeting strategies deliver the best CPA, and how do audience size and targeting type interact with performance?

### Sheets to Build

#### 4.1 CPA by Audience Type (Bar Chart)

**Chart type:** Grouped bar chart

- **Rows:** `[audience_type]`
- **Columns:** `SUM([spend_usd]) / SUM([conversions])` (CPA)
- **Colour:** `[platform]`
- **Sorted:** Ascending by CPA (cheapest first)
- **Reference line:** `WINDOW_AVG(SUM([spend_usd])/SUM([conversions]))` — portfolio average CPA

**Design note:** Bar length = CPA (shorter = better). This is intentionally inverted from most bar charts — add a caption explaining that shorter bars are better.

#### 4.2 Audience Size vs. CPA Scatter

**Chart type:** Scatter plot

- **X-axis:** `[audience_size_segment]` (ordered: VERY_SMALL → MASSIVE)
- **Y-axis:** `SUM([spend_usd]) / SUM([conversions])` (CPA)
- **Size:** `SUM([conversions])` (conversion volume)
- **Colour:** `[targeting_strategy]`
- **Reference curve:** Add a trend line to show the CPA vs. size relationship

**The key insight:** CPA typically forms a U-shape — very small audiences have high CPA (limited reach, high CPM), the sweet spot is in the MEDIUM-LARGE range, and very broad audiences have high CPA (low relevance). The optimal point shifts by industry.

#### 4.3 Lookalike Audience Tier Comparison (Side-by-Side Bars)

**Chart type:** Side-by-side bar chart

- **Rows:** `[industry]`
- **Columns:** CPA for each lookalike tier (1% vs. 2-3%)
- **Colour:** `[audience_type]`
- **Dual metric:** Add a secondary axis showing conversion volume

**The story this tells:** 1% lookalikes almost always have lower CPA but also lower volume. This chart shows by how much — letting the team decide whether the CPA saving is worth the volume sacrifice.

#### 4.4 Targeting Strategy Funnel (Funnel / Bar)

**Chart type:** Horizontal bar chart (funnel-style)

Show CPM → CTR → CVR → CPA for each targeting strategy as a sequential funnel.

- **Rows:** `[targeting_strategy]`
- **Columns:** One bar per funnel stage metric
- **Colour:** `[targeting_strategy]`

**Design note:** Use matching colours for each strategy across all four bars so the eye can trace a strategy's performance through the funnel.

#### 4.5 Audience Efficiency Scorecard (Table)

**Chart type:** Highlight table

- **Rows:** `[targeting_strategy]`
- **Columns:** `[audience_size_segment]`
- **Colour:** `[composite_efficiency_score]` (0–100, green = high)
- **Text label:** The score formatted as a whole number

This gives a single-glance view of which combination of targeting strategy + audience size is most efficient across the portfolio.

---

## Tab 5: Platform Comparison

### Purpose

Compare performance across Meta, Google Ads, TikTok, LinkedIn, and Twitter to inform budget allocation decisions.

### Sheets to Build

#### 5.1 Platform Performance Summary (Bar Chart)

**Chart type:** Multi-metric bar chart (side-by-side)

Four bar clusters, one per platform, each showing:
- ROAS (primary metric)
- CTR
- CVR
- CPA (secondary axis, inverted)

**Filter:** Industry selector (show one industry at a time, or All)

#### 5.2 Spend vs. ROAS Over Time by Platform (Dual-Axis Area + Line)

**Chart type:** Dual-axis chart

- **Area (primary):** `SUM([spend_usd])` stacked by `[platform]`
- **Line (secondary):** `AVG([roas_7d_avg])` one line per platform
- **X-axis:** `[performance_date]` (weekly grain)

**Design notes:**
- This shows both *how much* we spent on each platform and *how well* it performed simultaneously
- Divergence between a platform's spend share and its ROAS line is the key story

#### 5.3 Device Performance by Platform (Heatmap)

**Chart type:** Highlight table

- **Rows:** `[platform]`
- **Columns:** `[device]` (Mobile, Desktop, Tablet)
- **Colour:** `AVG([roas])` — diverging
- **Text label:** `AVG([roas])` + `SUM([conversions])` formatted as `ROAS: X.Xx | Conv: X,XXX`

#### 5.4 Platform × Industry Matrix (Heatmap)

**Chart type:** Highlight table

- **Rows:** `[platform]`
- **Columns:** `[industry]`
- **Colour:** `SUM([revenue_usd]) / SUM([spend_usd])` (ROAS) — diverging green/red
- **Text label:** ROAS value

**The story this tells:** Some platforms dramatically outperform others for specific industries (e.g. LinkedIn for SaaS, TikTok for Gaming). This should drive platform budget allocation by advertiser vertical.

#### 5.5 Budget Allocation Recommendation (Pie / Waffle)

**Chart type:** Waffle chart (or pie if Tableau Public version)

Show current spend allocation vs. a recommended allocation based on ROAS performance:

- **Current allocation:** `SUM([spend_usd])` per platform as % of total
- **Recommended allocation:** Derived field: platforms with ROAS ≥ 3.0 get proportionally more weight

Add a text annotation explaining the recommended reallocation and the projected revenue uplift.

---

## Dashboard-Wide Design Principles

### Colour Palette

Use a consistent semantic colour system throughout all tabs:

| Meaning | Hex | Usage |
|---------|-----|-------|
| Excellent / Positive | `#2E7D32` | ROAS ≥ 4.0, top performers |
| Good | `#66BB6A` | ROAS ≥ 3.0, above benchmark |
| Neutral / Acceptable | `#FFA726` | ROAS ≥ 2.0, average |
| Warning | `#EF6C00` | ROAS ≥ 1.0, below benchmark |
| Critical / Negative | `#C62828` | ROAS < 1.0, fatigue, pause needed |
| Meta | `#1877F2` | Platform colour |
| Google | `#4285F4` | Platform colour |
| TikTok | `#010101` | Platform colour |
| LinkedIn | `#0A66C2` | Platform colour |
| Twitter / X | `#1DA1F2` | Platform colour |

### Typography

- **Dashboard title:** Bold, 18pt
- **Tab headings:** Semi-bold, 14pt
- **Chart titles:** Regular, 12pt — always a complete sentence describing the insight, not just the metric (e.g. "Video ads deliver 40% higher ROAS than static images on Meta" rather than "ROAS by Format")
- **Annotations:** Italic, 10pt

### Filters (Apply to All Tabs)

Place these in the top filter bar, visible on every tab:

| Filter | Type | Default |
|--------|------|---------|
| Date Range | Date range picker | Last 30 days |
| Platform | Multi-select | All |
| Industry | Multi-select | All |
| Device | Multi-select | All |

**Important:** Right-click each filter → **Apply to Worksheets** → **All Using This Data Source** so they control every sheet.

### Tooltips

Every mark should have a rich tooltip. Template:

```
Platform: [platform]
Creative: [creative_format] — [creative_type]
Date: [performance_date]
─────────────────────────
Impressions:  [impressions]
Clicks:       [clicks]  ([ctr]% CTR)
Conversions:  [conversions]  ([cvr]% CVR)
Spend:        $[spend_usd]
Revenue:      $[revenue_usd]
─────────────────────────
ROAS:         [roas]x  ([roas_grade])
CPA:          $[cpa]
Fatigue:      [fatigue_category] (score: [fatigue_score]/10)
─────────────────────────
Recommendation: [optimization_recommendation]
```

---

## Dashboard Navigation

### Home Button

Add a navigation button on every tab that returns to Tab 1 (Executive Summary). Use a small house icon or a "← Overview" text button.

### Cross-Tab Filtering

Enable cross-filtering so that clicking a platform bar on Tab 1 automatically filters Tab 2, 3, 4, and 5 to show only that platform. This makes the dashboard feel like a cohesive analytical tool, not a collection of charts.

To enable: Dashboard → Actions → Add Action → Filter → Source: all sheets → Target: all sheets → Run action on: Select.

### Annotations

Add three types of annotations to call out important findings:

1. **Static annotations** — text boxes pointing to noteworthy data points that are always true (e.g. "TikTok's CTR is 80% above Meta average but CVR is 30% lower — top-of-funnel platform")

2. **Dynamic annotations** — calculated fields that generate insight text from the data (e.g. "Top platform this period: [highest ROAS platform] at [max ROAS]x")

3. **Alert annotations** — red callout boxes that appear conditionally when a threshold is breached (e.g. if overall ROAS < 1.5, show "⚠ Portfolio ROAS below target — see Fatigue Tracker")

---

## Publishing to Tableau Public

1. File → Save to Tableau Public As
2. Sign in to your Tableau Public account
3. Name: `Ad Performance Analytics Pipeline — [Your Name]`
4. Visibility: **Public**
5. Copy the share URL and add it to your GitHub README

**Important:** Before publishing, replace any real API keys or project IDs in the data connection with placeholder values, or switch to an extract (which embeds the data and removes the live connection credentials).

---

## Reading the Dashboard: A Guided Walkthrough

### For a Product Manager

1. Open **Tab 1** and check the four KPI tiles. If ROAS is below 2.0, there is a problem worth investigating.
2. Look at the Revenue & Spend Trend. Is the gap between the lines growing (improving) or shrinking (declining)?
3. Check the Treemap. Is any large block red? That is where budget is being wasted.
4. Open **Tab 3** (Fatigue Tracker). Look at the "Ads Requiring Immediate Action" table. Act on any PAUSE_IMMEDIATELY rows before the next day's budget is spent.

### For a Data Analyst

1. Start with **Tab 2** (Creative Performance). The ROAS vs. Spend scatter tells you where the hidden stars are (top-left quadrant) — ads with great ROAS but low spend that could be scaled.
2. Use the Creative Type Heatmap to identify the best format × type combination for each platform.
3. Move to **Tab 4** (Audience) to validate whether the creative insights hold across different audience types, or whether the performance is audience-dependent.

### For a Campaign Manager

1. Check **Tab 3** daily for fatigue alerts.
2. Use **Tab 5** (Platform Comparison) to inform weekly budget reallocation decisions.
3. Use the Audience tab's lookalike tier comparison to decide whether to tighten or broaden targeting.

---

## Common Pitfalls to Avoid

| Pitfall | Symptom | Fix |
|---------|---------|-----|
| Averaging rates | Showing `AVG(ctr)` instead of `SUM(clicks)/SUM(impressions)` — skews results for high-impression rows | Always calculate rates from raw sums |
| Small sample noise | A single high-ROAS ad with 10 clicks dominating rankings | Always filter by `[meets_impression_threshold] = TRUE` |
| Missing the spend context | A chart showing high ROAS on $5 total spend | Always show spend size (bubble size or a secondary bar) alongside ROAS |
| Date filter not applied | Showing all-time data when the question is about "last 30 days" | Always set and lock the default date filter |
| Overcrowding | Too many dimensions on one chart | One question per chart; use tooltips for detail |

---

*Dashboard version: 1.0 — Ad Performance Analytics Pipeline*
*Data source: BigQuery — `ad_analytics_marts.mart_tableau_extract`*
*Refreshed daily at 03:00 UTC via Airflow*
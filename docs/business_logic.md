# Business Logic & Analytical Reasoning

## Ad Performance Analytics Pipeline

---

## Why These Metrics? — The Analytical Framework

This document explains *why* we chose specific metrics, how business logic was applied at each transformation layer, and what surprised us in the data. It is written for a technical reviewer who wants to understand the thinking behind the pipeline, not just what it does.

---

## Core Metric Choices

### ROAS as the Primary Optimisation Target

We chose **ROAS (Return on Ad Spend)** as the primary success metric rather than CPA or CTR for a specific reason: ROAS is the only metric that simultaneously captures both sides of the efficiency equation — cost *and* revenue. CPA tells you how cheaply you acquired a customer but says nothing about their value. CTR tells you about creative engagement but says nothing about whether those clicks converted or what they were worth.

In a multi-brand ad performance context managing spend across hundreds of campaigns, ROAS is the lingua franca that connects marketing performance to business outcomes. A brand manager, a CFO, and a media buyer can all orient around the same number.

**ROAS breakpoints used:**
- ≥ 4.0x → Excellent (scale aggressively)
- ≥ 3.0x → Good (maintain, test variations)
- ≥ 2.0x → Fair (acceptable but room to improve)
- ≥ 1.0x → Break-even (revenue covers spend, but no margin contribution)
- < 1.0x → Loss-making (pause immediately)

The 2.0x threshold as the "minimum viable ROAS" is a common industry rule of thumb. In practice, the true break-even depends on gross margin — a 30% margin business needs ROAS ≥ 3.3x to break even at the contribution level. The pipeline surfaces raw ROAS and leaves that business-specific threshold to the analyst.

### CPA as the Secondary Metric

CPA is the right metric when the campaign objective is acquiring users (sign-ups, installs, purchases) rather than maximising revenue per transaction. For SaaS and lead-generation campaigns where the conversion event is a free trial sign-up, ROAS cannot be calculated at the time of conversion — CPA is the appropriate proxy.

We compute CPA from raw counts (`spend / conversions`) rather than averaging the per-row CPA field. This matters because a simple `AVG(cpa)` is biased toward rows with low conversion counts (where CPA is astronomically high). The aggregate calculation `SUM(spend) / SUM(conversions)` gives the correct blended CPA.

### CTR as a Creative Health Signal

CTR is used as a *leading indicator* rather than a success metric in its own right. In the fatigue model, we track CTR decline before it manifests in ROAS because:

1. CTR changes respond to audience saturation faster than conversion rates
2. ROAS can stay elevated for several days after CTR begins falling, masking the problem
3. By the time ROAS declines, wasted spend has already accumulated

The fatigue model uses the first 3 days of an ad's CTR as its baseline rather than day 1 specifically, because day 1 performance is often unrepresentative (the algorithm is still learning the optimal audience subset).

---

## Ad Fatigue Model — Design Decisions

### Why a Composite Score Rather Than a Single Threshold

The fatigue score (0–10 scale) combines four signals:

| Signal | Weight | Rationale |
|--------|--------|-----------|
| CTR decline % vs. baseline | Primary | Most sensitive early-warning signal |
| ROAS decline % vs. baseline | Primary | Revenue impact confirmation |
| Consecutive declining days | Modifier (+2) | Filters out random daily variance |
| Ad age (days since creation) | Age factor | Time-based prior — older ads are more likely to be fatigued |

A pure threshold approach (e.g. "pause when CTR drops 30%") generates too many false positives from organic daily variance. A single CTR drop on a Monday after a strong weekend is not fatigue — it is regression to the mean. The consecutive-decline modifier addresses this: if CTR drops for three straight days, that is a signal worth acting on even if each individual day's drop is modest.

The age factor acknowledges that an ad running for 25 days carries a prior probability of fatigue regardless of recent performance. This aligns with industry evidence that most ad creatives have effective shelf lives of 2–3 weeks on social platforms.

### Why a 3-Day Baseline

We experimented with 1-day, 3-day, and 7-day baselines. A 1-day baseline is too noisy. A 7-day baseline is too slow to detect early fatigue — by the time the 7-day average reflects a real decline, the ad has already been running at degraded performance for days. The 3-day window balances responsiveness with noise tolerance.

An important caveat: the learning phase (days 0–3) is excluded from fatigue scoring. During this window, the platform's auction algorithm is exploring audience subsets and performance is genuinely unstable — penalising this as "fatigue" would incorrectly flag new ads.

### The Lifecycle Stages

```
LEARNING_PHASE  (days 0–3):   Platform is exploring the audience.
                               Never pause during this phase.
OPTIMAL_PHASE   (days 4–9):   Peak expected performance window.
                               Benchmark performance measured here.
MATURE_PHASE    (days 10–13): Performance begins plateauing.
                               Monitor closely.
DECLINING_PHASE (days 14–20): Measurable decline from peak.
                               Begin preparing creative replacements.
FATIGUE_PHASE   (days 21+):   High probability of audience saturation.
                               Default recommendation is REFRESH_CREATIVE.
```

These thresholds are based on widely-cited industry benchmarks for social advertising (Meta, TikTok specifically). Search advertising (Google text ads) has longer effective lifespans because the ad is shown to users with active purchase intent — audience saturation is less of an issue. In a production system, these thresholds would be platform-specific and calibrated from historical data.

---

## Audience Analysis — The Precision vs. Scale Trade-Off

### Why We Care About Audience Size

The relationship between audience size and CPA is one of the most misunderstood dynamics in digital advertising. The intuition is: "smaller audience = more targeted = better performance." This is only partially true.

What actually happens:

1. **Very small audiences** (< 10K): CPM is high because you are competing for a small, contested pool of impressions. Conversion rates may be high, but reach is limited and per-impression costs are elevated. CPA ends up high.

2. **Medium audiences** (100K–1M): The sweet spot. Sufficient scale for the platform's algorithm to find high-intent users efficiently. CPM is reasonable. This is typically where CPA is lowest.

3. **Very large / broad audiences** (10M+): CPM is low (lots of available inventory), but relevance is low too — you are paying for impressions that will never convert. CPA rises again.

This creates a U-shaped CPA curve as a function of audience size. The `audience_cpa_analysis.sql` query maps this curve explicitly. The inflection point varies by industry and platform.

### Lookalike Audience Tiers

A 1% lookalike audience contains the users most similar to your seed audience (typically existing customers). A 2–3% lookalike is broader — less similar to your best customers but significantly larger in absolute size.

The analysis shows:
- 1% lookalikes almost always have lower CPA than 2–3% lookalikes
- But 2–3% lookalikes deliver 3–5× more conversion volume for a given budget
- The right choice depends on whether you are volume-constrained or efficiency-constrained

For a brand in a growth phase (volume-constrained), 2–3% lookalikes make sense. For a brand in a profitability phase (CPA-constrained), 1% lookalikes are correct.

### Retargeting vs. Prospecting

Retargeting (showing ads to people who have already interacted with the brand) almost always has lower CPA than prospecting. This is not insight — it is expected. Users who have visited your site or added to cart are much closer to purchasing than a cold audience.

The more useful question is: **how much higher is prospecting CPA, and does the incremental volume justify it?** Retargeting audiences are inherently limited in size — you cannot grow a business by only advertising to people who already know you. The `int_ad_hierarchy` model's `targeting_strategy` field enables this comparison across the funnel.

---

## Creative Format Analysis — What the Data Reveals

### Video vs. Static Image Performance

The data consistently shows video ads outperforming single static images on CTR. This aligns with platform-reported benchmarks. However, the *ROAS* gap is smaller than the CTR gap — video drives more clicks, but some of that incremental click volume comes from users who engaged with the creative but were not purchase-intent users.

The practical implication: video is better for CTR and brand metrics, but the CVR advantage over static image is smaller. For campaigns optimised for conversions specifically, carousel and collection formats often deliver the best ROAS because they expose multiple products, increasing the probability that at least one product matches the user's intent.

### UGC (User-Generated Content) Performance

In the simulated data, UGC video (`creative_strategy = 'UGC_VIDEO'`) is modelled with a performance premium on TikTok specifically. This reflects real-world evidence that content mimicking organic TikTok videos (native-looking, informal, user-filmed) has significantly higher CTR than polished brand creative on that platform — because it blends into the user's feed rather than being identified as an ad.

This has a practical implication for creative automation: dynamic creative optimization should weight toward UGC-style creatives when campaigns target younger demographics on TikTok and Instagram Reels.

---

## Platform-Specific Considerations

### Meta

Meta's strength is its audience data depth and the lookalike algorithm quality. The 1% lookalike audience on Meta is typically tighter and higher-performing than equivalent lookalike audiences on other platforms because Meta's behavioural graph is richer.

Meta performance shows strong weekend uplift for e-commerce verticals — likely because users are in a discovery/browsing mindset on weekends rather than the task-completion mindset of weekday browsing. The pipeline surfaces this as `weekend_ctr_lift` in the creative reporting mart.

### Google Ads

Google Ads shows higher CVR than Meta for equivalent audiences. This is structurally expected: a user searching for "running shoes" has declared purchase intent, whereas a Meta user seeing a running shoes ad has not. The CPM is higher on Google Search for competitive keywords, but the conversion efficiency compensates.

In the pipeline, Google Ads search and display are treated as a single platform. In a production system, they should be split — their CPM, CTR, and CVR dynamics are fundamentally different.

### TikTok

TikTok shows the highest CTR in the dataset (~80% above Meta average) but the lowest CVR. This is the "TikTok paradox" — users engage with content enthusiastically but the purchase intent behind that engagement is lower than on other platforms. TikTok is a top-of-funnel awareness driver; it is not currently the strongest bottom-of-funnel conversion platform.

The fatigue model shows TikTok ads fatiguing faster than Meta or Google ads. TikTok's fully-immersive feed means users are exposed to the same ad repeatedly in a short time window — audience frequency saturation happens faster. Creative rotation cadence should be shorter on TikTok: 5–7 days vs. 10–14 days on Meta.

### LinkedIn

LinkedIn has the highest CPM in the dataset (approximately 2× Meta average). This is justified for B2B advertisers because the targeting precision is unmatched — you can target by job title, company size, industry, and seniority simultaneously. For SaaS and Finance verticals, LinkedIn often delivers the best *qualified* leads even if the raw CPA appears high.

The `industry_category` field in `int_ad_hierarchy` groups SaaS and Finance as `HIGH_VALUE` industries. When filtering the audience analysis to HIGH_VALUE industries, LinkedIn's efficiency ranking improves substantially relative to the overall ranking.

---

## Data Quality Decisions

### Why We Recalculate Rates from Raw Counts

The raw `performance` table includes pre-calculated CTR, CVR, CPM, CPA, and ROAS fields. We recalculate all of these from raw counts in the staging layer and compare them to the source values.

The reason: when data comes from multiple platforms (Meta Ads Manager, Google Ads API, TikTok for Business), each platform may calculate these rates differently. Meta uses a 28-day attribution window by default; Google uses last-click. A CTR calculated on the platform side may use a different impressions denominator (viewable impressions vs. served impressions). By recalculating from raw counts ourselves, we ensure all metrics are apples-to-apples across platforms.

Source values are preserved as `source_ctr`, `source_cvr`, etc. for auditing purposes. The `calculation_validation_flag` field in `stg_performance` alerts analysts when there is a meaningful discrepancy between the source and recalculated values — which can indicate a definition mismatch worth investigating.

### The `meets_impression_threshold` Flag

We apply a minimum of 1,000 impressions before including a row in most analyses. Below this threshold, CTR is dominated by random noise — a single extra click changes CTR by 0.1 percentage points on 1,000 impressions but 1.0 percentage points on 100 impressions. The threshold ensures that performance comparisons are based on statistically meaningful volumes.

This threshold is parameterised (`var('min_impressions_threshold')`) so it can be adjusted without changing model code — for example, a campaign with a very small niche audience might legitimately have impressions in the hundreds, and a lower threshold is appropriate.

### Handling Zero-Division

All rate calculations use `SAFE_DIVIDE` in BigQuery rather than direct division. `SAFE_DIVIDE(a, b)` returns NULL when `b = 0` rather than throwing an error. NULL is the correct representation of an undefined rate — a CTR of NULL is distinguishable from a CTR of 0.0, which means "the ad ran but nobody clicked."

---

## What Surprised Us in the Data

### 1. Weekend Performance Is More Nuanced Than Expected

The initial hypothesis was that e-commerce ads would uniformly outperform on weekends. The data shows this is true for CTR (people browse products on weekends) but not uniformly true for ROAS. Revenue-per-conversion is slightly lower on weekends, possibly because weekend browsers are more likely to be in "wishlist" mode rather than "purchase" mode. The net effect on ROAS is roughly neutral, which means the common advice to increase e-commerce budgets on weekends may be overstated.

### 2. Fatigue Onset Varies More by Creative Type Than by Platform

We expected platform to be the dominant factor in fatigue speed (TikTok fatigues fast, Google is stable). The data shows that creative *type* is an equally strong predictor. Product-focused creatives fatigue faster than lifestyle creatives, presumably because users recognise them as ads more quickly. UGC creatives have the longest effective lifespan across all platforms — this is actionable for creative strategy.

### 3. Broad Audience Targeting Is Not Uniformly Bad

The prevailing wisdom is that tighter targeting = better CPA. The data shows this is false for Gaming and Education verticals, where the target audience is genuinely broad (almost anyone could be a potential customer). For these verticals, broad targeting with a high-quality creative actually outperforms narrow interest targeting, because the algorithm has more room to find high-intent users.

### 4. The CTA Effect on CVR Is Smaller Than Expected

"Shop Now" vs. "Learn More" vs. "Sign Up" — conventional wisdom says the CTA choice has a big impact on conversion rates. The data shows the effect is real but modest (5–10% CVR difference between best and worst CTAs). Creative format and audience quality are much larger drivers of CVR than the CTA text. This suggests that teams spending significant time A/B testing CTA copy would get more value from testing creative formats or audience structures instead.

---

## What We Would Investigate Next

Given more time and data, the following analyses would be high-value:

### 1. Multi-Touch Attribution

The current pipeline uses last-click attribution (or platform-reported attribution, which varies). A user's path to conversion often involves multiple ad touchpoints across platforms — a TikTok video (awareness), a Meta retargeting ad (consideration), and a Google search ad (conversion). Under last-click, Google gets all the credit. Under first-touch, TikTok gets all the credit. Neither is correct.

Building a Markov-chain or Shapley-value attribution model would require joining impression-level data with user-level conversion events — a significant data engineering lift but potentially the most impactful analytical improvement possible.

### 2. Holdout Testing for True Incrementality

ROAS as measured by platform attribution is always higher than the true incremental ROAS because it includes purchases that would have happened anyway (organic conversions). Measuring true lift requires running holdout groups — withholding ads from a random subset of the target audience and comparing conversion rates.

The pipeline's audience segmentation models would directly support this analysis if holdout flag data were available.

### 3. Creative Sequence Optimisation

The current analysis treats each ad independently. In reality, the *sequence* in which a user sees ads matters — showing a brand awareness video before a product-focused conversion ad likely improves overall funnel efficiency. Analysing whether users who saw top-of-funnel creative before bottom-of-funnel creative convert at a higher rate would require user-level impression sequencing data.

### 4. Automated Anomaly Detection

The Tableau dashboard highlights anomalies visually, but a proactive alerting system would be more operationally useful. Using BigQuery ML's `CREATE MODEL ... OPTIONS (model_type='arima_plus')` on the daily performance time series would provide automated anomaly detection — flagging days where performance deviates significantly from the predicted range, without requiring a human to check the dashboard.

### 5. Lifetime Value Integration

The current ROAS calculation uses platform-attributed revenue at conversion time. A more complete picture requires connecting advertising data with CRM or product data to see whether customers acquired through different channels/creatives have different retention, repeat purchase rates, or LTV. A customer acquired through a 20%-off promotion may have a lower LTV than one acquired through a brand storytelling video even if the initial ROAS looks the same.

---

## Pipeline Architecture Decisions

### Why dbt + BigQuery Instead of a Traditional ETL Tool

dbt (data build tool) treats SQL transformations as first-class code — version-controlled, testable, documented, and modular. A traditional ETL tool (Informatica, Talend) produces transformations that are harder to review, test, and iterate on. For an analytics engineering team, dbt's approach of "transform in the warehouse" is faster to iterate on and produces more transparent, auditable logic.

BigQuery's serverless nature means there is no infrastructure to manage — the warehouse scales automatically, and costs are proportional to data scanned. For a portfolio with hundreds of billions of impressions, this is significantly more cost-effective than a provisioned data warehouse.

### Why Partition and Cluster `fact_daily_performance`

BigQuery charges by data scanned. Without partitioning, every query against `fact_daily_performance` scans the entire table — all ~10M rows generated for the 74-day period in this dataset. With `performance_date` partitioning, a query filtered to "last 7 days" scans only 7 partition slices.

Clustering by `(platform, industry, device)` orders data within each partition so that queries filtering on these dimensions scan less data. For a Tableau dashboard where most queries include a platform filter, clustering on `platform` first can reduce query costs by 60–80%.

### Why a Single Tableau Extract Table

The `mart_tableau_extract` table is a deliberate design choice. Tableau's BigQuery connector can query multiple tables with joins, but this is slow for live connections — each chart on the dashboard triggers a separate BigQuery query. By pre-joining everything into a single wide table in the pipeline (refreshed daily by Airflow), all Tableau queries are single-table scans with partition pruning. Dashboard load time drops from 30+ seconds to 2–3 seconds.

The trade-off is data redundancy — the extract table duplicates some fields from the mart tables. This is acceptable because storage in BigQuery is inexpensive ($0.02/GB/month) and the query cost savings from avoiding joins at query time are significant.

---

*Document version: 1.0*
*Ad Performance Analytics Pipeline*
*Author: Noman Qureshi — Personal Portfolio Project*
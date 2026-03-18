{{ config(
    materialized='view',
    tags=['intermediate']
) }}

with campaigns as (
    select * from {{ ref('stg_campaigns') }}
    where data_quality_issue is null
),

adgroups as (
    select * from {{ ref('stg_adgroups') }}
    where data_quality_issue is null
),

ads as (
    select * from {{ ref('stg_ads') }}
    where data_quality_issue is null
),

hierarchy as (
    select
        -- Campaign level
        c.campaign_id,
        c.campaign_name,
        c.platform_standardized as platform,
        c.industry,
        c.objective,
        c.status,
        c.daily_budget_usd,
        c.created_date as campaign_created_date,
        c.target_region,
        c.is_active as campaign_is_active,

        -- Ad Group level
        ag.adgroup_id,
        ag.adgroup_name,
        ag.audience_type_standardized as audience_type,
        ag.audience_size,
        ag.audience_size_segment,
        ag.bid_strategy_standardized as bid_strategy,
        ag.created_date as adgroup_created_date,

        -- Ad level
        a.ad_id,
        a.ad_name,
        a.creative_format_standardized as creative_format,
        a.creative_type_standardized as creative_type,
        a.creative_category,
        a.headline,
        a.call_to_action_standardized as call_to_action,
        a.created_date as ad_created_date,

        -- Derived fields
        date_diff(current_date(), c.created_date, day) as campaign_age_days,
        date_diff(current_date(), ag.created_date, day) as adgroup_age_days,
        date_diff(current_date(), a.created_date, day) as ad_age_days,

        -- Platform categorization
        case
            when c.platform_standardized in ('META', 'GOOGLE ADS') then 'TIER_1_PLATFORM'
            when c.platform_standardized in ('TIKTOK', 'LINKEDIN', 'TWITTER') then 'TIER_2_PLATFORM'
            else 'OTHER_PLATFORM'
        end as platform_tier,

        -- Industry categorization for analysis
        case
            when c.industry in ('E-COMMERCE', 'GAMING') then 'HIGH_VOLUME'
            when c.industry in ('SAAS', 'FINANCE', 'HEALTHCARE') then 'HIGH_VALUE'
            when c.industry in ('EDUCATION', 'TRAVEL') then 'SEASONAL'
            else 'OTHER'
        end as industry_category,

        -- Budget categorization
        case
            when c.daily_budget_usd < 50 then 'LOW_BUDGET'
            when c.daily_budget_usd < 200 then 'MEDIUM_BUDGET'
            when c.daily_budget_usd < 500 then 'HIGH_BUDGET'
            else 'PREMIUM_BUDGET'
        end as budget_tier,

        -- Audience analysis
        case
            when ag.audience_type_standardized = 'CUSTOM AUDIENCE' then 'RETARGETING'
            when ag.audience_type_standardized like 'LOOKALIKE%' then 'PROSPECTING_SIMILAR'
            when ag.audience_type_standardized in ('INTEREST TARGETING', 'BEHAVIORAL') then 'PROSPECTING_INTEREST'
            when ag.audience_type_standardized = 'BROAD' then 'PROSPECTING_BROAD'
            else 'OTHER_TARGETING'
        end as targeting_strategy,

        -- Creative strategy categorization
        case
            when a.creative_category = 'VIDEO_BASED' and a.creative_type_standardized = 'USER_GENERATED' then 'UGC_VIDEO'
            when a.creative_category = 'VIDEO_BASED' and a.creative_type_standardized = 'PRODUCT_FOCUS' then 'PRODUCT_VIDEO'
            when a.creative_category = 'MULTI_ASSET' then 'CATALOG_SHOWCASE'
            when a.creative_category = 'STATIC_IMAGE' and a.creative_type_standardized = 'LIFESTYLE' then 'LIFESTYLE_IMAGE'
            when a.creative_category = 'STATIC_IMAGE' and a.creative_type_standardized = 'PRODUCT_FOCUS' then 'PRODUCT_IMAGE'
            else 'OTHER_CREATIVE'
        end as creative_strategy,

        -- Hierarchy keys for aggregations
        concat(c.platform_standardized, '_', c.industry) as platform_industry_key,
        concat(ag.audience_type_standardized, '_', ag.audience_size_segment) as audience_key,
        concat(a.creative_format_standardized, '_', a.creative_type_standardized) as creative_key

    from campaigns c
    inner join adgroups ag on c.campaign_id = ag.campaign_id
    inner join ads a on ag.adgroup_id = a.adgroup_id
)

select * from hierarchy

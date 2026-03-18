{{ config(
    materialized='view',
    tags=['staging']
) }}

with source_data as (
    select
        campaign_id,
        campaign_name,
        platform,
        industry,
        objective,
        status,
        daily_budget,
        created_date,
        target_region
    from {{ source('ad_data', 'campaigns') }}
),

cleaned as (
    select
        -- Primary key
        campaign_id,

        -- Descriptive fields
        trim(campaign_name) as campaign_name,
        upper(trim(platform)) as platform,
        upper(trim(industry)) as industry,
        upper(trim(objective)) as objective,
        upper(trim(status)) as status,
        upper(trim(target_region)) as target_region,

        -- Numeric fields
        cast(daily_budget as float64) as daily_budget_usd,

        -- Date fields
        cast(created_date as date) as created_date,

        -- Derived fields
        case
            when upper(trim(status)) = 'ACTIVE' then true
            else false
        end as is_active,

        case
            when upper(trim(platform)) in ('META', 'FACEBOOK', 'INSTAGRAM') then 'META'
            when upper(trim(platform)) in ('GOOGLE ADS', 'GOOGLE', 'ADWORDS') then 'GOOGLE ADS'
            when upper(trim(platform)) in ('TIKTOK', 'TIK TOK') then 'TIKTOK'
            when upper(trim(platform)) in ('LINKEDIN') then 'LINKEDIN'
            when upper(trim(platform)) in ('TWITTER', 'X') then 'TWITTER'
            else upper(trim(platform))
        end as platform_standardized,

        -- Metadata
        current_timestamp() as _loaded_at

    from source_data
),

final as (
    select
        *,
        -- Add data quality flags
        case
            when campaign_id is null then 'Missing campaign_id'
            when campaign_name is null or campaign_name = '' then 'Missing campaign_name'
            when platform_standardized is null then 'Missing platform'
            when daily_budget_usd < 0 then 'Negative daily_budget'
            when created_date is null then 'Missing created_date'
            else null
        end as data_quality_issue

    from cleaned
)

select * from final

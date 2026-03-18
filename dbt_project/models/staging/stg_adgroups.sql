{{ config(
    materialized='view',
    tags=['staging']
) }}

with source_data as (
    select
        adgroup_id,
        adgroup_name,
        campaign_id,
        audience_type,
        audience_size,
        bid_strategy,
        created_date
    from {{ source('ad_data', 'adgroups') }}
),

cleaned as (
    select
        -- Primary key
        adgroup_id,

        -- Foreign key
        campaign_id,

        -- Descriptive fields
        trim(adgroup_name) as adgroup_name,
        upper(trim(audience_type)) as audience_type,
        upper(trim(bid_strategy)) as bid_strategy,

        -- Numeric fields
        cast(audience_size as int64) as audience_size,

        -- Date fields
        cast(created_date as date) as created_date,

        -- Derived fields
        case
            when upper(trim(audience_type)) like '%CUSTOM%' then 'CUSTOM AUDIENCE'
            when upper(trim(audience_type)) like '%LOOKALIKE 1%' then 'LOOKALIKE 1%'
            when upper(trim(audience_type)) like '%LOOKALIKE 2%' or upper(trim(audience_type)) like '%LOOKALIKE 3%' then 'LOOKALIKE 2-3%'
            when upper(trim(audience_type)) like '%INTEREST%' then 'INTEREST TARGETING'
            when upper(trim(audience_type)) like '%BEHAVIORAL%' then 'BEHAVIORAL'
            when upper(trim(audience_type)) like '%BROAD%' then 'BROAD'
            else upper(trim(audience_type))
        end as audience_type_standardized,

        case
            when audience_size < 1000 then 'VERY_SMALL'
            when audience_size < 10000 then 'SMALL'
            when audience_size < 100000 then 'MEDIUM'
            when audience_size < 1000000 then 'LARGE'
            when audience_size < 10000000 then 'VERY_LARGE'
            else 'MASSIVE'
        end as audience_size_segment,

        case
            when upper(trim(bid_strategy)) like '%LOWEST%' then 'LOWEST_COST'
            when upper(trim(bid_strategy)) like '%COST CAP%' then 'COST_CAP'
            when upper(trim(bid_strategy)) like '%BID CAP%' then 'BID_CAP'
            when upper(trim(bid_strategy)) like '%TARGET%' then 'TARGET_COST'
            else upper(trim(bid_strategy))
        end as bid_strategy_standardized,

        -- Metadata
        current_timestamp() as _loaded_at

    from source_data
),

final as (
    select
        *,
        -- Add data quality flags
        case
            when adgroup_id is null then 'Missing adgroup_id'
            when campaign_id is null then 'Missing campaign_id'
            when adgroup_name is null or adgroup_name = '' then 'Missing adgroup_name'
            when audience_size <= 0 then 'Invalid audience_size'
            when created_date is null then 'Missing created_date'
            else null
        end as data_quality_issue

    from cleaned
)

select * from final

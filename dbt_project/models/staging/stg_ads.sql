{{ config(
    materialized='view',
    tags=['staging']
) }}

with source_data as (
    select
        ad_id,
        ad_name,
        adgroup_id,
        creative_format,
        creative_type,
        headline,
        call_to_action,
        created_date
    from {{ source('ad_data', 'ads') }}
),

cleaned as (
    select
        -- Primary key
        ad_id,

        -- Foreign key
        adgroup_id,

        -- Descriptive fields
        trim(ad_name) as ad_name,
        upper(trim(creative_format)) as creative_format,
        upper(trim(creative_type)) as creative_type,
        trim(headline) as headline,
        upper(trim(call_to_action)) as call_to_action,

        -- Date fields
        cast(created_date as date) as created_date,

        -- Derived fields
        case
            when upper(trim(creative_format)) like '%VIDEO%' then 'VIDEO'
            when upper(trim(creative_format)) like '%CAROUSEL%' then 'CAROUSEL'
            when upper(trim(creative_format)) like '%SINGLE IMAGE%' or upper(trim(creative_format)) like '%IMAGE%' then 'SINGLE_IMAGE'
            when upper(trim(creative_format)) like '%COLLECTION%' then 'COLLECTION'
            when upper(trim(creative_format)) like '%TEXT%' then 'TEXT_AD'
            when upper(trim(creative_format)) like '%DISPLAY%' then 'DISPLAY_BANNER'
            when upper(trim(creative_format)) like '%SHOPPING%' then 'SHOPPING_AD'
            when upper(trim(creative_format)) like '%APP%' then 'APP_INSTALL'
            when upper(trim(creative_format)) like '%INSTANT%' then 'INSTANT_EXPERIENCE'
            when upper(trim(creative_format)) like '%IN-FEED%' then 'IN_FEED_VIDEO'
            when upper(trim(creative_format)) like '%BRAND TAKEOVER%' then 'BRAND_TAKEOVER'
            when upper(trim(creative_format)) like '%TOPVIEW%' then 'TOPVIEW'
            when upper(trim(creative_format)) like '%BRANDED EFFECT%' then 'BRANDED_EFFECT'
            when upper(trim(creative_format)) like '%SPONSORED%' then 'SPONSORED_CONTENT'
            when upper(trim(creative_format)) like '%PROMOTED%' then 'PROMOTED_TWEET'
            else upper(trim(creative_format))
        end as creative_format_standardized,

        case
            when upper(trim(creative_type)) like '%PRODUCT%' then 'PRODUCT_FOCUS'
            when upper(trim(creative_type)) like '%LIFESTYLE%' then 'LIFESTYLE'
            when upper(trim(creative_type)) like '%USER%' or upper(trim(creative_type)) like '%UGC%' then 'USER_GENERATED'
            when upper(trim(creative_type)) like '%PROMO%' then 'PROMOTIONAL'
            when upper(trim(creative_type)) like '%EDUCATION%' then 'EDUCATIONAL'
            else upper(trim(creative_type))
        end as creative_type_standardized,

        case
            when upper(trim(call_to_action)) like '%SHOP%' then 'SHOP_NOW'
            when upper(trim(call_to_action)) like '%LEARN%' then 'LEARN_MORE'
            when upper(trim(call_to_action)) like '%SIGN%' then 'SIGN_UP'
            when upper(trim(call_to_action)) like '%DOWNLOAD%' then 'DOWNLOAD'
            when upper(trim(call_to_action)) like '%QUOTE%' then 'GET_QUOTE'
            when upper(trim(call_to_action)) like '%BOOK%' then 'BOOK_NOW'
            else upper(trim(call_to_action))
        end as call_to_action_standardized,

        -- Creative categorization
        case
            when upper(trim(creative_format)) in ('VIDEO', 'IN_FEED_VIDEO', 'TOPVIEW') then 'VIDEO_BASED'
            when upper(trim(creative_format)) in ('CAROUSEL', 'COLLECTION') then 'MULTI_ASSET'
            when upper(trim(creative_format)) in ('SINGLE_IMAGE', 'DISPLAY_BANNER') then 'STATIC_IMAGE'
            when upper(trim(creative_format)) in ('TEXT_AD', 'SPONSORED_CONTENT') then 'TEXT_BASED'
            else 'OTHER'
        end as creative_category,

        -- Metadata
        current_timestamp() as _loaded_at

    from source_data
),

final as (
    select
        *,
        -- Add data quality flags
        case
            when ad_id is null then 'Missing ad_id'
            when adgroup_id is null then 'Missing adgroup_id'
            when ad_name is null or ad_name = '' then 'Missing ad_name'
            when creative_format_standardized is null then 'Missing creative_format'
            when created_date is null then 'Missing created_date'
            else null
        end as data_quality_issue

    from cleaned
)

select * from final

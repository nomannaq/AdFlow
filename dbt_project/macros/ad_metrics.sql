{% macro calculate_performance_metrics(impressions_col, clicks_col, conversions_col, spend_col, revenue_col) %}
  case
    when {{ impressions_col }} > 0 then round({{ clicks_col }} * 100.0 / {{ impressions_col }}, 4)
    else 0
  end as ctr,

  case
    when {{ clicks_col }} > 0 then round({{ conversions_col }} * 100.0 / {{ clicks_col }}, 4)
    else 0
  end as cvr,

  case
    when {{ impressions_col }} > 0 then round({{ spend_col }} * 1000.0 / {{ impressions_col }}, 4)
    else 0
  end as cpm,

  case
    when {{ conversions_col }} > 0 then round({{ spend_col }} / {{ conversions_col }}, 4)
    else 0
  end as cpa,

  case
    when {{ spend_col }} > 0 then round({{ revenue_col }} / {{ spend_col }}, 4)
    else 0
  end as roas
{% endmacro %}

{% macro performance_tier(roas_col) %}
  case
    when {{ roas_col }} >= 4.0 then 'EXCELLENT'
    when {{ roas_col }} >= 3.0 then 'GOOD'
    when {{ roas_col }} >= 2.0 then 'FAIR'
    when {{ roas_col }} >= 1.0 then 'BREAK_EVEN'
    else 'POOR'
  end
{% endmacro %}

{% macro weekend_flag(date_col) %}
  case
    when extract(dayofweek from {{ date_col }}) in (1, 7) then 'WEEKEND'
    else 'WEEKDAY'
  end
{% endmacro %}

{% macro standardize_platform(platform_col) %}
  case
    when upper(trim({{ platform_col }})) in ('META', 'FACEBOOK', 'INSTAGRAM') then 'META'
    when upper(trim({{ platform_col }})) in ('GOOGLE ADS', 'GOOGLE', 'ADWORDS') then 'GOOGLE_ADS'
    when upper(trim({{ platform_col }})) in ('TIKTOK', 'TIK TOK') then 'TIKTOK'
    when upper(trim({{ platform_col }})) in ('LINKEDIN') then 'LINKEDIN'
    when upper(trim({{ platform_col }})) in ('TWITTER', 'X') then 'TWITTER'
    else upper(trim({{ platform_col }}))
  end
{% endmacro %}

{% macro audience_size_bucket(size_col) %}
  case
    when {{ size_col }} < 1000 then 'VERY_SMALL'
    when {{ size_col }} < 10000 then 'SMALL'
    when {{ size_col }} < 100000 then 'MEDIUM'
    when {{ size_col }} < 1000000 then 'LARGE'
    when {{ size_col }} < 10000000 then 'VERY_LARGE'
    else 'MASSIVE'
  end
{% endmacro %}

{% macro budget_tier(budget_col) %}
  case
    when {{ budget_col }} < 50 then 'LOW_BUDGET'
    when {{ budget_col }} < 200 then 'MEDIUM_BUDGET'
    when {{ budget_col }} < 500 then 'HIGH_BUDGET'
    else 'PREMIUM_BUDGET'
  end
{% endmacro %}

{% macro calculate_moving_average(metric_col, partition_cols, order_col, window_days=7) %}
  avg({{ metric_col }}) over (
    partition by {{ partition_cols }}
    order by {{ order_col }}
    rows between {{ window_days - 1 }} preceding and current row
  )
{% endmacro %}

{% macro platform_ctr_benchmark(platform_col, ctr_col) %}
  case
    when {{ platform_col }} = 'META' and {{ ctr_col }} >= 2.0 then 'ABOVE_BENCHMARK'
    when {{ platform_col }} = 'META' and {{ ctr_col }} >= 1.0 then 'AT_BENCHMARK'
    when {{ platform_col }} = 'GOOGLE_ADS' and {{ ctr_col }} >= 1.5 then 'ABOVE_BENCHMARK'
    when {{ platform_col }} = 'GOOGLE_ADS' and {{ ctr_col }} >= 0.8 then 'AT_BENCHMARK'
    when {{ platform_col }} = 'TIKTOK' and {{ ctr_col }} >= 3.0 then 'ABOVE_BENCHMARK'
    when {{ platform_col }} = 'TIKTOK' and {{ ctr_col }} >= 1.8 then 'AT_BENCHMARK'
    when {{ platform_col }} = 'LINKEDIN' and {{ ctr_col }} >= 1.0 then 'ABOVE_BENCHMARK'
    when {{ platform_col }} = 'LINKEDIN' and {{ ctr_col }} >= 0.6 then 'AT_BENCHMARK'
    else 'BELOW_BENCHMARK'
  end
{% endmacro %}

{% macro creative_category(format_col) %}
  case
    when upper({{ format_col }}) in ('VIDEO', 'IN_FEED_VIDEO', 'TOPVIEW') then 'VIDEO_BASED'
    when upper({{ format_col }}) in ('CAROUSEL', 'COLLECTION') then 'MULTI_ASSET'
    when upper({{ format_col }}) in ('SINGLE_IMAGE', 'DISPLAY_BANNER') then 'STATIC_IMAGE'
    when upper({{ format_col }}) in ('TEXT_AD', 'SPONSORED_CONTENT') then 'TEXT_BASED'
    else 'OTHER'
  end
{% endmacro %}

{% macro data_quality_check(required_cols) %}
  case
    {% for col in required_cols %}
    when {{ col }} is null then 'Missing {{ col }}'
    {% endfor %}
    else null
  end
{% endmacro %}

{% macro calculate_efficiency_score(actual_metric, benchmark_metric, cap=100) %}
  least({{ cap }}, greatest(0, round(
    case
      when {{ benchmark_metric }} > 0 then ({{ actual_metric }} / {{ benchmark_metric }}) * 50
      else 0
    end, 2
  )))
{% endmacro %}

{% macro fatigue_recommendation(days_running, ctr_decline, roas_decline, consecutive_decline) %}
  case
    when {{ days_running }} <= 3 then 'MONITOR_LEARNING'
    when {{ ctr_decline }} <= -30 or {{ consecutive_decline }} >= 3 then 'PAUSE_IMMEDIATELY'
    when {{ ctr_decline }} <= -20 or {{ roas_decline }} <= -25 then 'REFRESH_CREATIVE'
    when {{ ctr_decline }} <= -10 or {{ days_running }} >= 14 then 'CONSIDER_REFRESH'
    when {{ days_running }} >= 21 then 'SCHEDULE_REFRESH'
    else 'CONTINUE_RUNNING'
  end
{% endmacro %}

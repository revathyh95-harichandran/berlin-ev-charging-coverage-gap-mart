{#
  german_to_double: turns German number text into a number.
  "22,5" -> 22.5, "1.234,5" -> 1234.5, "150" -> 150. Empty text -> null.
#}
{% macro german_to_double(column) -%}
    case
        when nullif(trim({{ column }}), '') is null then null
        when {{ column }} like '%,%'
            then try_cast(replace(replace(trim({{ column }}), '.', ''), ',', '.') as double)
        else try_cast(trim({{ column }}) as double)
    end
{%- endmacro %}

{#
  zscore: how many standard deviations a value is above the average,
  computed separately for each snapshot.
#}
{% macro zscore(column, partition_by='snapshot') -%}
    ({{ column }} - avg({{ column }}) over (partition by {{ partition_by }}))
    / nullif(stddev_samp({{ column }}) over (partition by {{ partition_by }}), 0)
{%- endmacro %}

import pandas as pd

from bq import run_query


def get_row_count(table):

    sql = f"""
    SELECT COUNT(*) cnt
    FROM `{table}`
    """

    return int(
        run_query(sql).iloc[0]["cnt"]
    )


def compare_volume(source_table, target_table):

    source_count = get_row_count(source_table)
    target_count = get_row_count(target_table)

    return pd.DataFrame([
        {
            "source_rows": source_count,
            "target_rows": target_count,
            "delta_rows":
                target_count - source_count,
            "delta_percent":
                round(
                    (
                        (target_count - source_count)
                        / source_count
                    ) * 100,
                    4
                )
                if source_count
                else None
        }
    ])


def get_schema(table):

    project, dataset, table_name = table.split(".")

    sql = f"""
    SELECT
        column_name,
        data_type
    FROM
    `{project}.{dataset}.INFORMATION_SCHEMA.COLUMNS`
    WHERE table_name = '{table_name}'
    ORDER BY ordinal_position
    """

    return run_query(sql)


def is_nested_type(data_type):
    return (
        "ARRAY" in data_type
        or "STRUCT" in data_type
    )


def get_column_stats(table):

    schema = get_schema(table)

    select_parts = ["COUNT(*) AS total_rows"]

    for _, col_row in schema.iterrows():

        col = col_row["column_name"]

        expr = (
            f"TO_JSON_STRING({col})"
            if is_nested_type(col_row["data_type"])
            else col
        )

        select_parts.append(
            f"COUNTIF({expr} IS NULL) AS null__{col}"
        )

        select_parts.append(
            f"APPROX_COUNT_DISTINCT({expr}) AS distinct__{col}"
        )

    select_clause = ",\n        ".join(select_parts)

    sql = f"""
    SELECT
        {select_clause}
    FROM `{table}`
    """

    row = run_query(sql).iloc[0]

    total_rows = int(row["total_rows"])

    results = []

    for col in schema["column_name"]:

        null_rows = int(row[f"null__{col}"])

        results.append({
            "column_name": col,
            "total_rows": total_rows,
            "null_rows": null_rows,
            "null_percent":
                round(null_rows * 100 / total_rows, 4)
                if total_rows
                else None,
            "distinct_values": int(row[f"distinct__{col}"])
        })

    return pd.DataFrame(results)


def get_missing_keys(
    source_table,
    target_table,
    keys
):

    cols = ",".join(keys)

    sql = f"""
    SELECT {cols}
    FROM `{source_table}`

    EXCEPT DISTINCT

    SELECT {cols}
    FROM `{target_table}`

    LIMIT 10000
    """

    return run_query(sql)


def get_duplicates(
    table,
    keys
):

    cols = ",".join(keys)

    sql = f"""
    SELECT
        {cols},
        COUNT(*) AS duplicate_count
    FROM `{table}`
    GROUP BY {cols}
    HAVING COUNT(*) > 1
    ORDER BY duplicate_count DESC
    LIMIT 10000
    """

    return run_query(sql)


def get_value_diff(
    source_table,
    target_table,
    keys,
    column_name
):

    schema = get_schema(source_table)

    data_type = schema.loc[
        schema["column_name"] == column_name,
        "data_type"
    ].iloc[0]

    cast = (
        "TO_JSON_STRING({alias}.{col})"
        if is_nested_type(data_type)
        else "CAST({alias}.{col} AS STRING)"
    )

    join_clause = " AND ".join(
        [
            f"s.{k}=t.{k}"
            for k in keys
        ]
    )

    key_select = ",".join(
        [
            f"s.{k}"
            for k in keys
        ]
    )

    source_value = cast.format(alias="s", col=column_name)
    target_value = cast.format(alias="t", col=column_name)

    sql = f"""
    SELECT
        {key_select},
        '{column_name}' AS column_name,
        {source_value}
            AS source_value,
        {target_value}
            AS target_value
    FROM `{source_table}` s
    INNER JOIN `{target_table}` t
        ON {join_clause}
    WHERE
        COALESCE(
            {source_value},
            '__NULL__'
        )
        !=
        COALESCE(
            {target_value},
            '__NULL__'
        )
    LIMIT 10000
    """

    return run_query(sql)


def build_value_diff(
    source_table,
    target_table,
    keys
):

    source_schema = get_schema(source_table)
    target_schema = get_schema(target_table)

    common_columns = (
        set(source_schema["column_name"])
        & set(target_schema["column_name"])
    )

    types_by_column = dict(
        zip(
            source_schema["column_name"],
            source_schema["data_type"]
        )
    )

    columns = [
        c
        for c in source_schema["column_name"]
        if c in common_columns and c not in keys
    ]

    join_clause = " AND ".join(
        [f"s.{k}=t.{k}" for k in keys]
    )

    key_select = ", ".join(
        [f"s.{k}" for k in keys]
    )

    diff_rows = []

    for col in columns:

        cast = (
            "TO_JSON_STRING({alias}.{col})"
            if is_nested_type(types_by_column[col])
            else "CAST({alias}.{col} AS STRING)"
        )

        source_value = cast.format(alias="s", col=col)
        target_value = cast.format(alias="t", col=col)

        diff_rows.append(
            f"""
            STRUCT(
                '{col}' AS column_name,
                {source_value} AS source_value,
                {target_value} AS target_value
            )
            """
        )

    diff_structs = ",\n".join(diff_rows)

    sql = f"""
    WITH joined AS (

        SELECT

            {key_select},

            ARRAY(

                SELECT d

                FROM UNNEST([
                    {diff_structs}
                ]) d

                WHERE
                    COALESCE(
                        d.source_value,
                        '__NULL__'
                    )
                    !=
                    COALESCE(
                        d.target_value,
                        '__NULL__'
                    )

            ) differences

        FROM `{source_table}` s

        INNER JOIN `{target_table}` t
            ON {join_clause}

    )

    SELECT

        {",".join(keys)},
        diff.column_name,
        diff.source_value,
        diff.target_value

    FROM joined

    CROSS JOIN UNNEST(
        differences
    ) diff

    LIMIT 10000
    """

    return run_query(sql)


def build_value_diff_summary(
    value_diff
):
    return (
        value_diff
        .groupby("column_name")
        .size()
        .reset_index(name="diff_count")
        .sort_values(
            "diff_count",
            ascending=False
        )
    )

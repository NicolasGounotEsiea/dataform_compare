import re
from pathlib import Path
from typing import Optional

import pandas as pd
import typer

from bq import (
    create_snapshot_current,
    create_snapshot_time_travel,
    drop_table
)

from compare import (
    compare_volume,
    get_schema,
    get_column_stats,
    get_missing_keys,
    get_duplicates,
    build_value_diff
)

from excel import generate_report

from dataform_runner import (
    run_dataform
)

app = typer.Typer()

IDENTIFIER_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


def parse_keys(keys: str):

    key_list = [
        x.strip()
        for x in keys.split(",")
        if x.strip()
    ]

    if not key_list:
        raise typer.BadParameter(
            "At least one key column is required"
        )

    for k in key_list:
        if not IDENTIFIER_RE.match(k):
            raise typer.BadParameter(
                f"Invalid key column name: {k!r}"
            )

    return key_list


def split_table(table: str):

    parts = table.split(".")

    if len(parts) != 3:
        raise typer.BadParameter(
            "Table must be fully qualified as "
            f"project.dataset.table, got: {table!r}"
        )

    return parts


def run_compare(
    source_table: str,
    target_table: str,
    keys: str,
    report_name: Optional[str] = None
):

    key_list = parse_keys(keys)

    print(f"Source : {source_table}")
    print(f"Target : {target_table}")

    summary = compare_volume(
        source_table,
        target_table
    )

    source_schema = get_schema(
        source_table
    )

    target_schema = get_schema(
        target_table
    )

    schema_diff = source_schema.merge(
        target_schema,
        how="outer",
        on="column_name",
        suffixes=(
            "_source",
            "_target"
        )
    )

    source_stats = get_column_stats(
        source_table
    )

    target_stats = get_column_stats(
        target_table
    )

    missing_target = get_missing_keys(
        source_table,
        target_table,
        key_list
    )

    missing_source = get_missing_keys(
        target_table,
        source_table,
        key_list
    )

    print("Checking duplicates...")

    duplicates_source = get_duplicates(
        source_table,
        key_list
    )

    duplicates_target = get_duplicates(
        target_table,
        key_list
    )

    print(
        f"Duplicate keys - source: {len(duplicates_source)}, "
        f"target: {len(duplicates_target)}"
    )

    print("Building value diff...")

    value_diff = build_value_diff(
        source_table,
        target_table,
        key_list
    )

    print(
        f"Value diff rows: {len(value_diff)}"
    )

    if value_diff.empty:

        summary_diff = pd.DataFrame(
            columns=[
                "column_name",
                "diff_count"
            ]
        )

    else:

        summary_diff = (
            value_diff
            .groupby("column_name")
            .size()
            .reset_index(name="diff_count")
            .sort_values(
                "diff_count",
                ascending=False
            )
        )

    Path("reports").mkdir(
        exist_ok=True
    )

    table_name = (
        report_name
        or target_table.split(".")[-1]
    )

    output = (
        f"reports/{table_name}.xlsx"
    )

    generate_report(
        output,
        summary,
        schema_diff,
        source_stats,
        target_stats,
        missing_target,
        missing_source,
        duplicates_source,
        duplicates_target,
        value_diff,
        summary_diff
    )

    print(
        f"Report generated : {output}"
    )


@app.command()
def compare(
    source: str = typer.Option(...),
    target: str = typer.Option(...),
    keys: str = typer.Option(...)
):

    run_compare(
        source,
        target,
        keys
    )


@app.command("regression-test")
def regression_test(
    table: str = typer.Option(...),
    keys: str = typer.Option(...),
    hours: int = typer.Option(0),
    keep_snapshot: bool = typer.Option(False)
):

    project, dataset, table_name = split_table(table)

    v2_test_table = (
        f"{project}.{dataset}.{table_name}_v2_test"
    )

    backup_table = (
        f"{project}.{dataset}.{table_name}_pre_run_backup"
    )

    print(
        f"Backing up {table} before running Dataform..."
    )

    create_snapshot_current(
        table,
        backup_table
    )

    try:

        if hours > 0:

            baseline_table = (
                f"{project}.{dataset}.{table_name}_baseline"
            )

            print(
                f"Creating time travel baseline snapshot ({hours}h)..."
            )

            create_snapshot_time_travel(
                table,
                baseline_table,
                hours
            )

        else:

            print(
                "Current snapshot used as baseline"
            )

            baseline_table = backup_table

        print(
            f"Running Dataform action {table_name}"
        )

        run_dataform(
            table_name
        )

        print(
            f"Saving modified output to {v2_test_table}"
        )

        create_snapshot_current(
            table,
            v2_test_table
        )

        run_compare(
            baseline_table,
            v2_test_table,
            keys,
            report_name=table_name
        )

    finally:

        print(
            f"Restoring original table {table}"
        )

        try:

            create_snapshot_current(
                backup_table,
                table
            )

        except Exception as e:

            print(
                f"CRITICAL: failed to restore {table} "
                f"from {backup_table}, restore it manually. "
                f"Error: {e}"
            )

            raise

        print(
            f"Dropping backup {backup_table}"
        )

        try:

            drop_table(
                backup_table
            )

        except Exception as e:

            print(
                f"Unable to drop backup: {e}"
            )

        if hours > 0:

            try:

                drop_table(
                    baseline_table
                )

            except Exception as e:

                print(
                    f"Unable to drop baseline snapshot: {e}"
                )

        if not keep_snapshot:

            print(
                f"Dropping snapshot {v2_test_table}"
            )

            try:

                drop_table(
                    v2_test_table
                )

            except Exception as e:

                print(
                    f"Unable to drop snapshot: {e}"
                )


if __name__ == "__main__":
    app()

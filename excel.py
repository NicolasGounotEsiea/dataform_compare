import pandas as pd


def generate_report(
    output_file,
    summary,
    schema_diff,
    prod_stats,
    dev_stats,
    missing_target,
    missing_source,
    duplicates_source,
    duplicates_target,
    value_diff,
    summary_diff
):

    with pd.ExcelWriter(
        output_file,
        engine="openpyxl"
    ) as writer:

        summary.to_excel(
            writer,
            sheet_name="Summary",
            index=False
        )

        summary_diff.to_excel(
            writer,
            sheet_name="DiffSummary",
            index=False
        )


        schema_diff.to_excel(
            writer,
            sheet_name="Schema",
            index=False
        )

        prod_stats.to_excel(
            writer,
            sheet_name="SourceStats",
            index=False
        )

        dev_stats.to_excel(
            writer,
            sheet_name="TargetStats",
            index=False
        )

        missing_target.to_excel(
            writer,
            sheet_name="MissingInTarget",
            index=False
        )

        missing_source.to_excel(
            writer,
            sheet_name="MissingInSource",
            index=False
        )

        duplicates_source.to_excel(
            writer,
            sheet_name="DuplicatesSource",
            index=False
        )

        duplicates_target.to_excel(
            writer,
            sheet_name="DuplicatesTarget",
            index=False
        )

        value_diff.to_excel(
            writer,
            sheet_name="ValueDiff",
            index=False
        )

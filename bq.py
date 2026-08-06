from google.cloud import bigquery

client = bigquery.Client()


def run_query(sql):
    return client.query(sql).to_dataframe()


def execute(sql):
    client.query(sql).result()


def create_snapshot_time_travel(
    source_table: str,
    snapshot_table: str,
    hours: int
):

    sql = f"""
    CREATE OR REPLACE TABLE `{snapshot_table}`
    AS
    SELECT *
    FROM `{source_table}`
    FOR SYSTEM_TIME AS OF
        TIMESTAMP_SUB(
            CURRENT_TIMESTAMP(),
            INTERVAL {hours} HOUR
        )
    """

    execute(sql)


def create_snapshot_current(
    source_table: str,
    snapshot_table: str
):

    sql = f"""
    CREATE OR REPLACE TABLE `{snapshot_table}`
    AS
    SELECT *
    FROM `{source_table}`
    """

    execute(sql)


def drop_table(table_name: str):

    sql = f"""
    DROP TABLE IF EXISTS `{table_name}`
    """

    execute(sql)

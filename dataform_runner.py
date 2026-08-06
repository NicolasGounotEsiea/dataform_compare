import subprocess

def run_dataform(action: str):

    subprocess.run(
        f"dataform run --actions {action} --timeout 5m",
        shell=True,
        check=True
    )

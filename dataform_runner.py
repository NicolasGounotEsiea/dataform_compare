import subprocess

def run_dataform(action: str):

    subprocess.run(
        [
            "dataform", "run",
            "--actions", action,
            "--timeout", "5m"
        ],
        check=True
    )

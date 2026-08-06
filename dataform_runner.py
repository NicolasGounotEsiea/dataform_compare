import shutil
import subprocess


def run_dataform(action: str):

    dataform_bin = shutil.which("dataform")

    if dataform_bin is None:
        raise FileNotFoundError(
            "'dataform' executable not found on PATH. "
            "Make sure the Dataform CLI is installed and "
            "available in your PATH."
        )

    subprocess.run(
        [
            dataform_bin, "run",
            "--actions", action,
            "--timeout", "5m"
        ],
        check=True
    )

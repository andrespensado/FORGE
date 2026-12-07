"""Exercise the installed CLI and both deterministic graph routes."""

import json
import subprocess
import sys

import pytest


@pytest.mark.parametrize(
    ("extra_args", "expected_outcome"),
    [
        ([], "Demo check passed for aggregate_net_by_currency"),
        (["--reject"], "Demo check rejected aggregate_net_by_currency"),
    ],
)
def test_demo_cli_routes(extra_args: list[str], expected_outcome: str) -> None:
    completed = subprocess.run(
        [
            sys.executable,
            "-m",
            "forge.cli",
            "demo",
            "aggregate_net_by_currency",
            *extra_args,
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    result = json.loads(completed.stdout)
    assert result["outcome"] == expected_outcome
    assert result["proposal"] == "aggregate_net_by_currency"


def test_demo_cli_rejects_empty_proposal() -> None:
    completed = subprocess.run(
        [sys.executable, "-m", "forge.cli", "demo", "   "],
        capture_output=True,
        text=True,
        check=False,
    )
    assert completed.returncode != 0
    assert "proposal must contain non-whitespace characters" in completed.stderr

from pathlib import Path
from typing import Callable
from e2b import Sandbox

def load_request(path: Path) -> dict:
    ...

def load_tool(path: Path, entrypoint: str) -> Callable:
    ...

def execute_tool(function: Callable, input_data: dict) -> dict:
    ...

def write_result(path: Path, result: dict) -> None:
    ...

def main() -> None:
    ...


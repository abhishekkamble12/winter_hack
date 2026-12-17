"""Minimal smoke test proving the pytest pipeline is real."""

from pathlib import Path


def test_pyproject_pytest_config_exists() -> None:
    project_root = Path(__file__).resolve().parents[1]
    assert (project_root / "pyproject.toml").is_file()

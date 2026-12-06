"""Read-only preflight checks. This module never launches a game or enables input."""

from __future__ import annotations

import os
import platform
import shutil
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Check:
    name: str
    passed: bool
    detail: str


def run_preflight(data_root: Path, *, minimum_free_gib: int = 50) -> tuple[Check, ...]:
    checks: list[Check] = []
    checks.append(Check("operating_system", platform.system() == "Windows", platform.system()))
    checks.append(Check("data_root_absolute", data_root.is_absolute(), str(data_root)))
    existing = data_root if data_root.exists() else data_root.parent
    if existing.exists():
        free = shutil.disk_usage(existing).free
        checks.append(Check("free_disk", free >= minimum_free_gib * 1024**3, f"{free / 1024**3:.1f} GiB free"))
    else:
        checks.append(Check("free_disk", False, "data root parent does not exist"))
    checks.append(
        Check(
            "input_opt_in",
            False,
            "off by default; requires explicit arming after Windows hardware acceptance",
        )
    )
    checks.append(Check("runtime_mode", False, "practice-range runtime not installed"))
    return tuple(checks)


def default_data_root() -> Path:
    if platform.system() == "Windows" and os.path.exists("D:\\"):
        return Path("D:/Agent47/Athena")
    return Path.home() / "AthenaData"

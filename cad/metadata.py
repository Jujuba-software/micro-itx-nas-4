# SPDX-License-Identifier: MIT
"""Deterministic metadata scrubbing for STEP and 3MF deliverables."""
from __future__ import annotations

from pathlib import Path
import re
import zipfile

DETERMINISTIC_ZIP_TIME = (2026, 1, 1, 0, 0, 0)
DETERMINISTIC_ISO_TIME = "2026-01-01T00:00:00"

_STEP_FILE_NAME_RE = re.compile(r"FILE_NAME\s*\([^;]*\);", re.DOTALL)


def scrub_step_file(path: Path) -> None:
    """Replace OpenCASCADE FILE_NAME header fields with deterministic, path-free values."""
    text = path.read_text(encoding="utf-8", errors="replace")
    clean_name = path.name.replace("'", "")
    replacement = (
        f"FILE_NAME('{clean_name}','{DETERMINISTIC_ISO_TIME}',('micro-itx-nas-4'),"
        f"(''),'Open CASCADE STEP processor','CadQuery','');"
    )
    scrubbed, count = _STEP_FILE_NAME_RE.subn(replacement, text, count=1)
    if count != 1:
        raise RuntimeError(f"Expected 1 FILE_NAME header in {path}, found {count}")
    path.write_text(scrubbed, encoding="utf-8")


def write_clean_zip_entry(zf: zipfile.ZipFile, arcname: str, data: bytes | str) -> None:
    """Write a deterministic ZIP entry with fixed timestamp and normalized permissions."""
    payload = data.encode("utf-8") if isinstance(data, str) else data
    info = zipfile.ZipInfo(filename=arcname, date_time=DETERMINISTIC_ZIP_TIME)
    info.compress_type = zipfile.ZIP_DEFLATED
    info.external_attr = 0o644 << 16
    zf.writestr(info, payload)

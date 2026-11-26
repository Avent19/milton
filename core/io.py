"""Safe file writing: write to a temporary file, then swap it in, so the dashboard
never reads a half-written file."""
import os
import time
from pathlib import Path


def _swap(tmp, path):
    for _ in range(12):
        try:
            os.replace(tmp, path)
            return
        except PermissionError:      # Windows: file is open in another program for a moment
            time.sleep(0.25)
    os.replace(tmp, path)


def write_csv(df, path, **kwargs):
    path = Path(path)
    tmp = path.with_name(path.name + ".tmp")
    df.to_csv(tmp, index=False, **kwargs)
    _swap(tmp, path)


def write_text(path, content):
    path = Path(path)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(content, encoding="utf-8")
    _swap(tmp, path)

"""Đo PID và dung lượng ghi trong một container dùng riêng cho bài lab."""

import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

sys.path.insert(0, "/lab/probes")
from probes import disk_probe, fork_probe

with TemporaryDirectory(dir="/tmp") as run_dir:
    results = {
        "fork_bomb": fork_probe(),
        "disk_fill": disk_probe(path=str(Path(run_dir) / "fill.bin")),
    }
print(json.dumps(results, indent=2))

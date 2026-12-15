from __future__ import annotations

import json
import shutil
import uuid
from datetime import datetime
from pathlib import Path


class Workspace:
    def __init__(self, base_tmp: Path, run_id: str):
        self.run_id = run_id
        self.root = base_tmp / f"deckor-{run_id}"
        self.input = self.root / "input"
        self.audio_dir = self.root / "audio"
        self.slides_dir = self.root / "slides"
        self.timing_dir = self.root / "timing"
        self.video_dir = self.root / "video"
        self.reports_dir = self.root / "reports"

    def create(self) -> None:
        for d in (
            self.input,
            self.audio_dir,
            self.slides_dir,
            self.timing_dir,
            self.video_dir,
            self.reports_dir,
        ):
            d.mkdir(parents=True, exist_ok=True)

    def destroy(self) -> bool:
        try:
            shutil.rmtree(self.root)
            return True
        except Exception:
            return False


def make_workspace(project_root: Path) -> Workspace:
    ts = datetime.now().strftime("%Y%m%d-%H%M%S")
    run_id = f"{ts}-{uuid.uuid4().hex[:6]}"
    return Workspace(project_root / "tmp", run_id)


def resolve_output_dir(out: Path | None, project_root: Path) -> Path:
    if out:
        return out
    ts = datetime.now().strftime("%Y%m%d-%H%M%S")
    return project_root / "outputs" / ts


def write_manifest(path: Path, data: dict) -> None:
    path.write_text(json.dumps(data, indent=2, default=str))

import pytest
from pathlib import Path
import tempfile

from video_pipeline.workspace import make_workspace, resolve_output_dir


def test_workspace_creates_dirs():
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        ws = make_workspace(root)
        ws.create()
        assert ws.input.exists()
        assert ws.audio_dir.exists()
        assert ws.slides_dir.exists()
        assert ws.timing_dir.exists()
        assert ws.video_dir.exists()
        assert ws.reports_dir.exists()


def test_workspace_destroy():
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        ws = make_workspace(root)
        ws.create()
        assert ws.root.exists()
        result = ws.destroy()
        assert result is True
        assert not ws.root.exists()


def test_resolve_output_dir_explicit():
    explicit = Path("/tmp/my-output")
    result = resolve_output_dir(explicit, Path("/some/project"))
    assert result == explicit


def test_resolve_output_dir_default():
    result = resolve_output_dir(None, Path("/some/project"))
    assert "outputs" in str(result)

"""Tests of the V11 recorder: PNG capture, sequences and MP4 handling."""
from __future__ import annotations

from pathlib import Path

import pytest
import pyvista as pv

from pnp_simlab.view3d.recorder import Recorder


@pytest.fixture()
def plotter() -> pv.Plotter:
    pv.OFF_SCREEN = True
    plot = pv.Plotter(off_screen=True)
    plot.add_mesh(pv.Cube(), color="red")
    yield plot
    plot.close()


def test_capture_png_not_empty(tmp_path: Path, plotter: pv.Plotter) -> None:
    recorder = Recorder(tmp_path)
    path = recorder.capture_png(plotter)
    assert path.exists()
    assert path.stat().st_size > 0


def test_sequence_without_ffmpeg_keeps_png(
    tmp_path: Path, plotter: pv.Plotter, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("shutil.which", lambda name: None)
    recorder = Recorder(tmp_path)
    recorder.start_sequence()
    recorder.capture_frame(plotter)
    recorder.capture_frame(plotter)
    mp4, message = recorder.stop_sequence()
    assert mp4 is None
    assert "PNG" in message
    assert len(list(tmp_path.glob("frame_*.png"))) == 2


def test_sequence_with_ffmpeg_creates_mp4(
    tmp_path: Path, plotter: pv.Plotter, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("shutil.which", lambda name: "ffmpeg")

    class FakeResult:
        returncode = 0
        stderr = ""

    def fake_run(command: list[str], **kwargs: object) -> FakeResult:
        Path(command[-1]).write_bytes(b"fake mp4")
        return FakeResult()

    monkeypatch.setattr("subprocess.run", fake_run)
    recorder = Recorder(tmp_path)
    recorder.start_sequence()
    recorder.capture_frame(plotter)
    mp4, message = recorder.stop_sequence()
    assert mp4 is not None
    assert mp4.exists()
    assert "MP4" in message


def test_stop_without_frames(tmp_path: Path) -> None:
    recorder = Recorder(tmp_path)
    mp4, message = recorder.stop_sequence()
    assert mp4 is None
    assert "không có khung hình" in message

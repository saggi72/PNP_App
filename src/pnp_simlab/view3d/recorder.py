"""Capture PNG screenshots and PNG sequences; MP4 via ffmpeg when available."""
from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import numpy as np
import pyvista as pv

FRAME_RATE = 10


class Recorder:
    """Saves screenshots and frame sequences from a pyvista plotter."""

    def __init__(self, output_dir: Path) -> None:
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self._frames: list[Path] = []

    def capture_png(self, plotter: pv.Plotter, path: Path | None = None) -> Path:
        """Save one screenshot; raises when the image is empty."""
        target = Path(path) if path is not None else self.output_dir / "capture.png"
        target.parent.mkdir(parents=True, exist_ok=True)
        image = plotter.screenshot(filename=str(target), return_img=True)
        if image is None or np.asarray(image).size == 0:
            raise RuntimeError("screenshot rỗng")
        return target

    def start_sequence(self) -> None:
        """Begin a new PNG sequence."""
        self._frames = []

    def capture_frame(self, plotter: pv.Plotter) -> Path:
        """Save the next frame of the running sequence."""
        index = len(self._frames) + 1
        target = self.output_dir / f"frame_{index:04d}.png"
        self.capture_png(plotter, target)
        self._frames.append(target)
        return target

    def stop_sequence(self, mp4_path: Path | None = None) -> tuple[Path | None, str]:
        """Merge the frames into MP4 when ffmpeg exists, else keep the PNGs."""
        if not self._frames:
            return None, "không có khung hình nào"
        ffmpeg = shutil.which("ffmpeg")
        if ffmpeg is None:
            return None, f"ffmpeg không có trong PATH — giữ {len(self._frames)} ảnh PNG"
        target = Path(mp4_path) if mp4_path is not None else self.output_dir / "video.mp4"
        pattern = self.output_dir / "frame_%04d.png"
        command = [
            ffmpeg,
            "-y",
            "-framerate",
            str(FRAME_RATE),
            "-i",
            str(pattern),
            "-pix_fmt",
            "yuv420p",
            str(target),
        ]
        result = subprocess.run(command, capture_output=True, text=True, check=False)
        if result.returncode != 0:
            return None, f"ffmpeg lỗi: {result.stderr.strip()[:200]}"
        return target, f"đã ghép {len(self._frames)} khung hình thành MP4"

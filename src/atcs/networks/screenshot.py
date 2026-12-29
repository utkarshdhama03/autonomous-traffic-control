"""Take a sumo-gui screenshot of a network with traffic (visual check of an import)."""

from __future__ import annotations

import struct
import subprocess
import zlib
from pathlib import Path
from typing import Any

from atcs import sumo_paths

PNG_MAGIC = bytes([0x89, 0x50, 0x4E, 0x47])


def png_size(path: Path) -> tuple[int, int]:
    head = path.read_bytes()[:24]
    if head[:4] != PNG_MAGIC:
        return (0, 0)
    w, h = struct.unpack(">II", head[16:24])
    return int(w), int(h)


def png_distinct_bytes(path: Path) -> int:
    """Number of distinct byte values in the decompressed image data (a blank image has ~2)."""
    data = path.read_bytes()
    pos, idat = 8, b""
    while pos + 8 <= len(data):
        length = struct.unpack(">I", data[pos : pos + 4])[0]
        kind = data[pos + 4 : pos + 8]
        if kind == b"IDAT":
            idat += data[pos + 8 : pos + 8 + length]
        pos += 12 + length
    try:
        raw = zlib.decompress(idat)
    except zlib.error:
        return 0
    return len(set(raw))


def screenshot_checked(*args: Any, tries: int = 5, **kwargs: Any) -> Path:
    """``screenshot`` with retries: with the display off sumo-gui sometimes writes a 1x1 or a
    blank image; such images are rejected rather than kept."""
    out = Path()
    for _ in range(tries):
        out = screenshot(*args, **kwargs)
        if min(png_size(out)) > 100 and png_distinct_bytes(out) > 8:
            return out
    raise RuntimeError(f"sumo-gui produced no valid image after {tries} tries: {out}")


def screenshot(
    net: Path,
    routes: Path,
    out_png: Path,
    at_time: float = 300.0,
    center: tuple[float, float] | None = None,
    zoom: float | None = None,
) -> Path:
    """Run headless to ``at_time`` - 2 s, save the state, then open sumo-gui from that state and
    snapshot at ``at_time`` (stepping the GUI for minutes is very slow when the display is off).
    ``center`` (network x, y) and ``zoom`` (SUMO percent) set the view; default: whole network."""
    out_png.parent.mkdir(parents=True, exist_ok=True)
    settings = out_png.with_suffix(".gui.xml")
    state = out_png.with_suffix(".state.xml")
    begin = max(0.0, at_time - 2)
    viewport = (
        f'<viewport zoom="{zoom}" x="{center[0]:.1f}" y="{center[1]:.1f}"/>\n    '
        if center is not None and zoom is not None
        else ""
    )
    settings.write_text(
        f"""<viewsettings>
    <scheme name="real world"/>
    <delay value="0"/>
    {viewport}<snapshot file="{out_png.resolve().as_posix()}" time="{at_time}"/>
</viewsettings>
""",
        encoding="utf-8",
    )
    common = ["--time-to-teleport", "-1", "--no-step-log", "true", "--no-warnings", "true"]
    subprocess.run(
        [
            str(sumo_paths.binary("sumo")),
            "-n", str(net),
            "-r", str(routes),
            "--end", str(begin + 1),
            "--save-state.times", str(begin),
            "--save-state.files", str(state),
            *common,
        ],
        check=True,
        timeout=600,
    )  # fmt: skip
    subprocess.run(
        [
            str(sumo_paths.binary("sumo-gui")),
            "-n", str(net),
            "-r", str(routes),
            "--load-state", str(state),
            "--gui-settings-file", str(settings),
            "--window-size", "1600,1100",
            "--start", "true",
            "--quit-on-end", "true",
            "--end", str(at_time + 1),
            *common,
        ],
        check=True,
        timeout=240,
    )  # fmt: skip
    settings.unlink(missing_ok=True)
    state.unlink(missing_ok=True)
    return out_png

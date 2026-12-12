"""Animate a camera around the two actual touch coordinates. Keep the 60 Hz app timeline."""
from fractions import Fraction
import json
from pathlib import Path
import subprocess


def camera(screen, events, trim, bounds):
    by_id = {e["id"]: e for e in events}
    bubble, button = by_id["message"], by_id["original"]
    start = bubble["time"] - trim - 0.48
    end = by_id["profile"]["time"] - trim - 0.97
    if start < 0 or end < button["time"] - trim + 1.1:
        raise ValueError("Not enough context for the reveal")
    left, top, width, height = screen
    # Limit horizontal travel so both ends of a long line remain comfortably in view.
    mx = left + width * (bubble["x"] + button["x"]) / (2 * bounds[0])
    my = top + height * (bubble["y"] + button["y"]) / (2 * bounds[1])
    cx = min(1020, max(900, mx))
    cy = min(1280, max(640, my))
    # Perspective uses subpixel source coordinates. All four sides move together; no keystone.
    def ramp(t, duration):
        return f"(0.5-0.5*cos(PI*clip((in/60-{t:.6f})/{duration},0,1)))"
    amount = f"({ramp(start, 0.76)}-{ramp(end, 0.66)})"
    half = f"960/(1+0.5*{amount})"
    def edge(c, sign):
        return f"'960+({c-960:.5f})*{amount}{sign}{half}'"
    fields = [f"x{i}={edge(cx, x)}:y{i}={edge(cy, y)}"
              for i, (x, y) in enumerate([('-', '-'), ('+', '-'), ('-', '+'), ('+', '+')])]
    spec = "perspective=eval=frame:interpolation=cubic:" + ":".join(fields)
    return spec, dict(center=[cx, cy], zoom=1.5, start=start, settled=start + 0.76,
                      pull_back=end, full=end + 0.66, reveal=button["time"] - trim)


def probe(path):
    raw = subprocess.check_output(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                                   "stream=width,height,avg_frame_rate,nb_frames,duration", "-of", "json", str(path)])
    return json.loads(raw)["streams"][0]


def zoom(source, events, trim, bounds):
    report = json.loads(source.with_suffix(".render.json").read_text())
    spec, motion = camera(report["geometry"]["screen"], events, trim, bounds)
    out = source.parent / "Show-Original.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(source), "-vf", spec,
                    "-c:v", "libx264", "-preset", "veryfast", "-crf", "15", "-pix_fmt", "yuv420p",
                    "-movflags", "+faststart", "-an", str(out)], check=True)
    before, after = probe(source), probe(out)
    assert (after["width"], after["height"], Fraction(after["avg_frame_rate"])) == (1920, 1920, 60)
    assert int(before["nb_frames"]) == int(after["nb_frames"])
    (source.parent / "camera.json").write_text(json.dumps(dict(motion=motion, output=after), indent=2))
    for label, point in [("menu", -0.2), ("exit", 0.28), ("pop", 0.49), ("settled", 1.1)]:
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-ss", str(motion["reveal"] + point),
                        "-i", str(out), "-frames:v", "1", str(source.parent / (label + ".png"))], check=True)

#!/usr/bin/env python3
"""Drive the Telegram edit menu and compose its simulator capture with Showtime."""

import argparse
import os
import re
from zoom import zoom
import json
from pathlib import Path
import signal
import subprocess
import time


def command(*args, capture=False, env=None):
    return subprocess.run(args, check=True, text=True, stdout=subprocess.PIPE if capture else None, env=env).stdout


def wait_for(predicate, name, timeout=16):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        value = predicate()
        if value is not None and value is not False:
            return value
        time.sleep(0.18)
    raise RuntimeError(f"Timed out waiting for {name}")


class Demo:
    def __init__(self, simulator, app, run, showtime):
        self.simulator = simulator
        self.app = app
        self.run = run
        self.showtime = showtime
        self.events = []
        self.checkpoints = []
        self.bounds = (402, 874)  # iPhone 18 Pro native points.
        self.trim = 0

    def simctl(self, *args, **kwargs):
        return command("xcrun", "simctl", *args, **kwargs)

    def read(self):
        image = self.run / "latest.png"
        subprocess.run(["xcrun", "simctl", "io", self.simulator, "screenshot", str(image)],
                       check=True, stderr=subprocess.PIPE)
        return json.loads(command(str(self.run.parent / "vision"), str(image), capture=True))

    def locate(self, pattern, last=False, timeout=20, lower=0, upper=1):
        def match():
            rows = sorted(self.read(), key=lambda row: row["y"])
            for row in (reversed(rows) if last else rows):
                if lower <= row["y"] <= upper and re.search(pattern, row["text"], flags=re.I):
                    return row["x"] * self.bounds[0], row["y"] * self.bounds[1]
            return None
        try:
            return wait_for(match, pattern, timeout)
        except RuntimeError:
            (self.run / "missing.json").write_text(json.dumps(self.read(), indent=2))
            raise

    def touch(self, name, xy, hold=None):
        x, y = xy
        args = ["axe", "tap", "-x", str(round(x)), "-y", str(round(y)), "--udid", self.simulator]
        event = {"id": name, "x": x, "y": y, "type": "tap"}
        if hold:
            args.extend(["--hold", str(hold)])
            event.update(type="long_press", hold_seconds=hold, hold_timing="hid_dispatch_estimate")
        event["time"] = time.monotonic() - self.start
        command(*args)
        self.events.append(event)
        print(f"Input {name} at {event['time']:.3f}s", flush=True)
        time.sleep(0.42)

    def checkpoint(self, name):
        self.simctl("io", self.simulator, "screenshot", str(self.run / f"{name}.png"))
        self.checkpoints.append({"name": name, "time": time.monotonic() - self.start})

    def prepare(self):
        # Warm the real chat and dismiss only the keyboard's first-launch tutorial, before recording.
        bundle = "org.lowkgenuine.TGEdited"
        self.simctl("launch", self.simulator, bundle, "--wait-for-pavel-draft",
                    "-AppleLanguages", "(en)", "-AppleLocale", "en_US")
        container = self.simctl("get_app_container", self.simulator, bundle, "data", capture=True).strip()
        self.trigger = Path(container) / "tmp/pavel.start"
        self.locate("love your designs", timeout=120)
        time.sleep(1.0)
        rows = self.read()
        tutorial = any(re.search("sliding your finger|speed up your typing|compose a word", row["text"], re.I) for row in rows)
        if tutorial:
            x, y = self.locate("^continue$", lower=0.65)
            command("axe", "tap", "-x", str(round(x)), "-y", str(round(y)), "--udid", self.simulator)
            time.sleep(1.0)
        self.locate("love your designs")
        if any("sliding your finger" in row["text"].lower() for row in self.read()):
            raise RuntimeError("The keyboard tutorial did not close")
        self.checkpoint_before_recording = self.run / "00-ready.png"
        self.simctl("io", self.simulator, "screenshot", str(self.checkpoint_before_recording))

    def scene(self):
        self.trim = 0.0
        self.trigger.touch()
        self.locate("thank you so much", timeout=20)
        time.sleep(0.8)
        self.checkpoint("01-edited")
        bubble = self.locate("love your designs")
        self.touch("message", bubble, 0.8)
        button = self.locate("show original")
        self.checkpoint("02-menu")
        time.sleep(0.7)
        self.touch("original", button)
        time.sleep(0.88)
        self.locate("lmao|aint real designer|hate ur designs")
        self.locate("thank you so much")
        self.checkpoint("03-original")
        time.sleep(1.6)
        self.touch("profile", self.locate(r"^pavel\b", upper=0.25))
        self.touch("more", self.locate(r"^more$", upper=0.7))
        self.touch("block", self.locate(r"^block( user| pavel)?$"))
        time.sleep(0.35)
        confirm = self.locate(r"^block( pavel| user)?$", last=True)
        self.checkpoint("04-confirm")
        time.sleep(0.5)
        self.touch("confirm", confirm)
        time.sleep(0.6)
        if not any("unblock" in row["text"].lower() and row["y"] > 0.7 for row in self.read()):
            self.touch("back", (29, 82))
        self.locate("unblock", lower=0.65)
        self.checkpoint("05-blocked")
        time.sleep(1.35)

    def record(self):
        self.simctl("install", self.simulator, str(self.app))
        self.simctl("status_bar", self.simulator, "override", "--time", "9:41", "--dataNetwork", "wifi", "--wifiMode", "active", "--wifiBars", "3", "--cellularMode", "active", "--cellularBars", "4", "--batteryState", "discharging", "--batteryLevel", "100")
        self.prepare()
        raw = self.run / "native-capture.mp4"
        log_path = self.run / "recorder.log"
        with log_path.open("w", encoding="utf-8") as log:
            recorder = subprocess.Popen(
                ["xcrun", "simctl", "io", self.simulator, "recordVideo", "--codec=h264", "--force", str(raw)],
                stdout=log, stderr=subprocess.STDOUT,
            )
            try:
                wait_for(lambda: "Recording started" in log_path.read_text(encoding="utf-8"), "simulator recorder")
                self.start = time.monotonic()
                time.sleep(0.6)
                self.scene()
                self.end = time.monotonic() - self.start
                self.simctl("status_bar", self.simulator, "override", "--time", "9:42")
                time.sleep(0.4)
            finally:
                if recorder.poll() is None:
                    recorder.send_signal(signal.SIGINT)
                    recorder.wait(timeout=20)
                self.simctl("status_bar", self.simulator, "clear")
                (self.run / "checkpoints.json").write_text(json.dumps(self.checkpoints, indent=2), encoding="utf-8")
                self.save_events()

    def save_events(self):
        events = {"coordinate_space": dict(zip(("width", "height"), self.bounds)), "events": self.events}
        (self.run / "actions.json").write_text(json.dumps(events, indent=2), encoding="utf-8")

        if hasattr(self, "end"):
            data = {"trim": self.trim, "end": self.end, "model": os.environ["PHONE_MODEL"]}
            (self.run / "take.json").write_text(json.dumps(data, indent=2))

    def render(self):
        session = json.loads((self.run / "take.json").read_text())
        self.trim, self.end = session["trim"], session["end"]
        self.events = json.loads((self.run / "actions.json").read_text())["events"]
        os.environ["PHONE_MODEL"] = session["model"]
        profiles = self.showtime / "profiles"
        catalog_path = self.showtime / "assets/showtime/phones.json"
        catalog = json.loads(catalog_path.read_text(encoding="utf-8"))
        device = next(phone for phone in catalog["phones"] if phone["id"] == os.environ.get("PHONE_MODEL", "iphone-18-pro-silver"))
        config = json.loads((profiles / "telegram-product.json").read_text(encoding="utf-8"))
        for parent, key in [(config["background"], "source"), (config["tap"], "sequence")]:
            parent[key] = str((profiles / parent[key]).resolve())
        config["device"].update(device | {
            "source": str(catalog_path.parent / device["source"]),
            "manifest": str(catalog_path),
        })
        config["layout"] = "full"
        profile = self.run / "profile.json"
        profile.write_text(json.dumps(config, indent=2), encoding="utf-8")
        scripts = self.showtime / "scripts"
        raw = self.run / "native-capture.mp4"
        duration = float(command("ffprobe", "-v", "error", "-show_entries", "format=duration",
                                 "-of", "default=noprint_wrappers=1:nokey=1", str(raw), capture=True))
        output = self.run / "full.mp4"
        command("python3", str(scripts / "compose_pilot.py"), "--config", str(profile),
                "--work-dir", str(self.run.parent / "render-work"), "render", "--layout", "full",
                "--capture", str(raw), "--events", str(self.run / "actions.json"), "--capture-start",
                str(self.trim), "--duration", str(min(duration, self.end) - self.trim - 0.04), "--output", str(output))
        command("python3", str(scripts / "render_quality.py"), str(output),
                "--render-report", str(output.with_suffix(".render.json")),
                "--report", str(self.run / "full-quality.json"))
        zoom(output, self.events, self.trim, self.bounds)
        command("python3", str(scripts / "render_quality.py"), str(self.run / "Show-Original.mp4"),
                "--cadence-only", "--report", str(self.run / "camera-quality.json"))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--simulator")
    parser.add_argument("--render", action="store_true")
    parser.add_argument("--app", type=Path, default=Path("."))
    parser.add_argument("--showtime", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    demo = Demo(args.simulator, args.app.resolve(), args.output.resolve(), args.showtime.resolve())
    if args.render:
        demo.render()
    else:
        demo.record()

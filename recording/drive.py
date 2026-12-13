"""One screenshot per acknowledged draft character, then the native reveal and block."""
from pathlib import Path
import subprocess
import sys
import time
from PIL import Image
from record import Demo, wait_for
import os, signal, json


class TestCapture(Demo):
    def snap(self, name):
        path = self.run / (name + ".png")
        self.simctl("io", self.simulator, "screenshot", str(path))
        return Image.open(path).convert("RGB")

    def send(self, value):
        done = self.channel / "done.txt"
        done.unlink(missing_ok=True)
        tmp = self.channel / "new.txt"
        tmp.write_text(value)
        tmp.replace(self.channel / "input.txt")
        if value != "quit":
            wait_for(done.exists, "XCTest input " + value, 70)

    def touch(self, name, xy, hold=None):
        x, y = xy
        event = dict(id=name, x=x, y=y, time=time.monotonic()-self.start, type="long_press" if hold else "tap")
        self.send(f"{x} {y} {hold or 0}")
        self.events.append(event)
        print("Input", event)
        time.sleep(.45)

    def scene(self):
        for i in range(1, len("Aw, thanks!") + 1):
            self.trigger.touch()
            wait_for(lambda: not self.trigger.exists(), "composer update", 35)
            time.sleep(.28)
            self.checkpoint(f"draft-{i:02d}")
        self.checkpoint("01-edited")
        self.touch("message",(117,450),.78)
        time.sleep(.8)
        self.checkpoint("02-menu")
        self.touch("original",(106,489))
        time.sleep(2.6)
        self.checkpoint("03-original")
        self.touch("profile",(202,82))
        time.sleep(.85)
        self.checkpoint("04-profile")
        self.touch("more",(350,317))
        time.sleep(.6)
        self.checkpoint("05-actions")
        self.touch("block",(236,684))
        time.sleep(.7)
        im = self.snap("06-confirm")
        red = im.crop((710,1470,1070,1660))
        points = [(n%red.width,n//red.width) for n,(r,g,b) in enumerate(red.get_flattened_data())
                  if r>200 and g<110 and b<120]
        if len(points)<1000:
            raise RuntimeError("Missing simulator block confirmation")
        self.touch("confirm",((710+sum(p[0] for p in points)/len(points))/3,
                              (1470+sum(p[1] for p in points)/len(points))/3))
        time.sleep(1.4)
        self.checkpoint("07-after")
        self.touch("back",(30,84))
        time.sleep(1.6)
        self.checkpoint("08-chat")

    def record(self):
        sim = self.simulator
        base = Path.home() / "Library/Developer/CoreSimulator/Devices" / sim / "data/Containers/Data/Application"
        ready = wait_for(lambda: next(base.glob("*/Documents/pavel-ready"), None), "XCTest launch", 480)
        self.channel = ready.parent
        container = self.simctl("get_app_container", sim, "org.lowkgenuine.TGEdited", "data", capture=True).strip()
        self.trigger = Path(container) / "tmp/pavel.start"
        log = self.run / "recorder.log"
        with log.open("w") as out:
            rec = subprocess.Popen(["xcrun","simctl","io",sim,"recordVideo","--codec=h264","--force",
                                    str(self.run / "native-capture.mp4")], stdout=out, stderr=subprocess.STDOUT)
        self.start = time.monotonic()
        try:
            time.sleep(2)
            print(log.read_text())
            for i in range(3):
                im = self.snap(f"keyboard{i}")
                area = im.crop((480,2440,726,2515))
                if sum(1 for r,g,b in area.get_flattened_data() if b>195 and b-r>120) <= 250:
                    break
                self.touch("tutorial", (201,826))
                time.sleep(1.0)
            self.checkpoint("00-ready")
            self.trim = time.monotonic() - self.start
            self.scene()
        finally:
            time.sleep(1.2)
            self.end = time.monotonic() - self.start
            if rec.poll() is None:
                rec.send_signal(signal.SIGINT)
                rec.wait(timeout=90)
            self.save_events()
            (self.run / "checkpoints.json").write_text(json.dumps(self.checkpoints))
            self.send("quit")
            print(log.read_text())


if __name__ == "__main__":
    TestCapture(sys.argv[1], None, Path("evidence").resolve(), None).record()

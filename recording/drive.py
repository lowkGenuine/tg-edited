from native import Capture, command, Path, subprocess, sys, time, re
from record import wait_for
import os, signal, json


class TestCapture(Capture):
    def send(self, value):
        done = self.channel / "done.txt"
        done.unlink(missing_ok=True)
        tmp = self.channel / "new.txt"
        tmp.write_text(value)
        tmp.replace(self.channel / "input.txt")
        if value != "quit":
            wait_for(done.exists, "XCTest input " + value, 35)

    def touch(self, name, xy, hold=None):
        x, y = xy
        event = dict(id=name, x=x, y=y, time=time.monotonic()-self.start, type="long_press" if hold else "tap")
        self.send(f"{x} {y} {hold or 0}")
        self.events.append(event)
        print("Input", event)
        time.sleep(.45)

    def find(self, name, pattern, box=(0, 100, 402, 860), last=False):
        hit = super().find(name, pattern, box, last)
        if hit or name == "blocked":
            return hit
        self.send("tree")
        tree = (self.channel / "tree.txt").read_text()
        (self.run / (name + "-tree.txt")).write_text(tree)
        for row in tree.splitlines():
            if not any(re.search(pattern, w, re.I) for w in row.replace("'", "").split()):
                continue
            match = re.search(r"\{\{([\d.]+), ([\d.]+)\}, \{([\d.]+), ([\d.]+)\}\}", row)
            if match:
                x,y,w,h = map(float, match.groups())
                if h < 90 and box[1] < y+h/2 < box[3]:
                    return (x+w/2, y+h/2)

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
                if not any(re.search("continue|sliding|compose a word", label, re.I)
                           for label, _, _ in self.labels(im, (0,720,402,868))):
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
                rec.wait(timeout=45)
            self.save_events()
            (self.run / "checkpoints.json").write_text(json.dumps(self.checkpoints))
            self.send("quit")
            print(log.read_text())


TestCapture(sys.argv[1], None, Path("evidence").resolve(), None).record()

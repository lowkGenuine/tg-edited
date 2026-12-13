"""Capture the simulator directly. Keep the MP4 even if a later interaction fails."""
import re
import sys
import time
import subprocess
from pathlib import Path
from PIL import Image, ImageOps
from record import Demo, command


class Capture(Demo):
    def snap(self, name):
        path = self.run / (name + ".png")
        self.simctl("io", self.simulator, "screenshot", str(path))
        return Image.open(path).convert("RGB")

    def labels(self, image, box, psm=11, threshold=None):
        factor = image.width / self.bounds[0]
        left, top, right, bottom = box
        crop = image.crop(tuple(round(v * factor) for v in box))
        crop = ImageOps.grayscale(crop)
        if threshold:
            crop = crop.point(lambda v: 255 if v > threshold else 0)
        crop = ImageOps.expand(crop, border=24, fill=255)
        path = self.run / "labels.png"
        crop.save(path)
        out = command("tesseract", str(path), "stdout", "--psm", str(psm), "tsv", capture=True)
        lines = {}
        for row in out.splitlines()[1:]:
            cols = row.split("\t")
            if len(cols) < 12 or cols[0] != "5":
                continue
            x, y, w, h = map(int, cols[6:10])
            lines.setdefault(tuple(cols[1:5]), []).append((cols[11], x, y, w, h))
        for words in lines.values():
            label = " ".join(w[0] for w in words)
            for word, x, y, w, h in words:
                yield label, word, (left + (x + w/2 - 24)/factor, top + (y + h/2 - 24)/factor)

    def find(self, name, pattern, box=(0, 100, 402, 860), last=False):
        for attempt in range(3):
            image = self.snap(name + str(attempt))
            for psm, threshold in ((11,None), (6,165), (11,205), (3,None)):
                rows = list(self.labels(image, box, psm, threshold))
                print(name, list(dict.fromkeys(r[0] for r in rows)))
                matches = [xy for label, word, xy in rows if re.search(pattern, word, re.I)]
                if matches:
                    return matches[-1 if last else 0]
            time.sleep(.5)
        return None

    def prepare(self):
        bundle = "org.lowkgenuine.TGEdited"
        self.simctl("launch", self.simulator, bundle, "--wait-for-pavel-draft",
                    "-AppleLanguages", "(en)", "-AppleLocale", "en_US")
        container = self.simctl("get_app_container", self.simulator, bundle, "data", capture=True).strip()
        self.trigger = Path(container) / "tmp/pavel.start"
        for attempt in range(30):
            time.sleep(1)
            im = self.snap("launch")
            if any("design" in label.lower() for label, _, _ in self.labels(im, (5,380,395,500))):
                break
        time.sleep(1.6)
        for i in range(3):
            im = self.snap("keyboard")
            if not any(re.search("continue|sliding|compose a word", label, re.I)
                       for label, _, _ in self.labels(im, (0,720,402,868))):
                break
            command("axe", "tap", "-x", "201", "-y", "826", "--udid", self.simulator)
            time.sleep(1.5)
        self.snap("00-ready")

    def scene(self):
        self.trigger.touch()
        time.sleep(3.35)
        self.checkpoint("01-edited")
        self.touch("message", (145,452), .9)
        time.sleep(.6)
        self.checkpoint("02-menu")
        button = self.find("menu", r"orig[i1l]na[l1i]|^show\b", (0,100,402,856))
        if not button:
            raise RuntimeError("Show Original unavailable")
        self.touch("original", button)
        time.sleep(1.55)
        self.checkpoint("03-original")
        time.sleep(1.25)
        self.touch("profile", (202,82))
        time.sleep(.65)
        self.checkpoint("04-profile")
        more = self.find("profile", r"\bmore\b", (0,125,402,490))
        if not more:
            return
        self.touch("more", more)
        time.sleep(.45)
        block = self.find("actions", r"^block\b", (0,80,402,865))
        if not block:
            return
        self.touch("block", block)
        time.sleep(.45)
        confirm = self.find("confirm", r"^block\b", (0,240,402,862), last=True)
        if not confirm:
            return
        self.touch("confirm", confirm)
        time.sleep(1.1)
        if not self.find("blocked", "unblock", (0,680,402,874)):
            self.touch("back", (30,84))
        time.sleep(1.7)
        self.checkpoint("05-blocked")


if __name__ == "__main__":
    demo = Capture(sys.argv[1], Path(sys.argv[2]), Path("evidence").resolve(), None)
    demo.record()

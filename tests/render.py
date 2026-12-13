"""Check the two-line fixture before encoding. Run from the repository root."""
from pathlib import Path
import sys
import numpy as np
from PIL import ImageChops

root = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(root), str(root / "showtime/scripts")]
from recording.focus import Scene
from compose_pilot import mesh_background

scene = Scene(root / "take", mesh_background)
assert ImageChops.difference(scene.typing(1.20), scene.base).getbbox() is None
assert ImageChops.difference(scene.lift(4.405), scene.base).getbbox() is None
assert ImageChops.difference(scene.reveal(2.65), scene.orig).getbbox() is None

active = []
for n in range(94):
    t = n / 60
    card = np.asarray(scene.inside(t))
    neutral = np.asarray(scene.inside(t, paint=False))
    affected = (card != neutral).any(axis=2)
    y, x = np.nonzero(affected)
    if len(y):
        assert y.min() >= 13 and y.max() <= 152
        assert x.min() >= 32 and x.max() < card.shape[1] - 16
        assert card[affected, 3].min() == 255
        assert not affected[85:, 445:].any(), "Neon over timestamp"
        active.append(n)

assert active and active[-1] < 93
print("Checked typing, return from menu, reveal bounds and 94 frames of the trail.")

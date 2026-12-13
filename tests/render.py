"""Check the two-line fixture before encoding. Run from the repository root."""
from pathlib import Path
import sys
import numpy as np
from PIL import ImageChops

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root))
from recording.focus import Scene

scene = Scene(root / "take")
assert ImageChops.difference(scene.typing(1.20), scene.base).getbbox() is None
assert ImageChops.difference(scene.lift(4.405), scene.base).getbbox() is None
assert ImageChops.difference(scene.reveal(1.46), scene.orig).getbbox() is None

# Test actual color channels, including partially resolved glyphs. Exclude
# the timestamp and the native antialiased boundary of the white bubble.
widths = []
ref = np.asarray(scene.nextcard)
for n in range(90):
    card = np.asarray(scene.inside(n / 60))
    widths.append(card.shape[1])
    for ink in (card[13:85, 40:-27, :3], card[85:151, 40:337, :3]):
        assert np.ptp(ink, axis=2).max() <= 1, "Tint on original text"
    if n >= 14:
        np.testing.assert_array_equal(card[98:149, -170:-26], ref[98:149, -170:-26])
    if n == 32:
        assert card[15:80, 46:164, 0].min() == 0
        assert card[15:80, 480:600, 0].min() == 255
        assert card[90:150, 44:440, 0].min() == 255
    if n == 86:
        np.testing.assert_allclose(card[14:150, 42:450, :3], ref[14:150, 42:450, :3], atol=2)
assert widths == sorted(widths)
print("Verified native checkpoints, reading order, monochrome lettering and time across 90 frames.")

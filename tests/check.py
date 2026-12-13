"""Validate only the touched Telegram sources. No iOS SDK or submodules needed."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import subprocess
import tempfile

root = Path(__file__).resolve().parents[1]
rev = (root / "telegram.rev").read_text().strip()
patches = [root / "feature/show-original.patch", root / "demo/pavel.patch"]
files = [line[6:] for patch in patches for line in patch.read_text().splitlines() if line.startswith("+++ b/")]

with tempfile.TemporaryDirectory() as work:
    def run(*args):
        subprocess.run(args, cwd=work, check=True)

    def download(name):
        dst = Path(work) / name
        dst.parent.mkdir(parents=True, exist_ok=True)
        run("curl", "--retry", "3", "-fsSL", f"https://raw.githubusercontent.com/TelegramMessenger/Telegram-iOS/{rev}/{name}", "-o", dst)

    atomic = "submodules/SSignalKit/SwiftSignalKit/Source/Atomic.swift"
    run("git", "init", "-q")
    with ThreadPoolExecutor(max_workers=6) as pool:
        list(pool.map(download, files + [atomic]))
    for patch in patches:
        run("git", "apply", "--whitespace=error", str(patch))
    for name in files:
        run("swiftc", "-frontend", "-parse", name)

    def source(name):
        return next((Path(work) / f).read_text() for f in files if f.endswith("/" + name + ".swift"))

    menu = source("ChatInterfaceStateContextMenus")
    # These are insertions at index zero. Check the actual rendered order.
    start = menu.index("if isEdited {", menu.index("let showsBubblelessInfoRows"))
    end = menu.index("if showsBubblelessInfoRows {", start)
    section = menu[start:end]
    assert section.index('"Show Original"') < section.index(".separator") < section.index("info: .edited")
    assert section.count("at: 0)") == 3
    assert "revealed: false" in section
    assert "UIAccessibility.isReduceMotionEnabled" in source("ChatMessageTextBubbleContentNode")
    bubble = source("ChatMessageTextBubbleContentNode")
    assert "initialOffsetY: -6.0" in bubble and "cancelOriginalReveal()" in bubble
    assert "initialOffsetY: 6.0" in source("InteractiveTextComponent")
    assert "Pavel" not in patches[0].read_text()
    assert "updateTextInputState" in patches[1].read_text()
    assert ".withUpdatedBusinessIntro(nil)" in source("AppDelegate")
    assert "sendMessage(" not in patches[1].read_text()
    assert "TGEdited" in source("BlockedPeers")
    assert 'let isUITest = true' not in source("AppDelegate")
    assert 'let rootPath = rootPathForBasePath(testDataPath.path)' in source("AppDelegate")
    print(f"Both patches applied, {len(files)} files parsed, menu order and fixture boundaries checked.")

    interaction = source("ChatControllerInteraction")
    state = interaction[interaction.index("    private struct Original {"):interaction.index("    public var summarizedMessageIds:")]
    template = (root / "tests/Reveal.swift").read_text()
    (Path(work) / "main.swift").write_text(template.replace("    // INSERT_STATE", state))
    run("swiftc", atomic, "main.swift", "-o", "reveal")
    run("./reveal")

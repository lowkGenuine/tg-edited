# Show Original

An unofficial, simulator-only experiment built from [Telegram iOS at 4334a025](https://github.com/TelegramMessenger/Telegram-iOS/tree/4334a025cfdfcbf10ed5d98d5f07914797e7c19f). It uses Telegram's chat, composer, message layout, reaction strip, context menu, profile and block confirmation.

## Try it

1. Download **TGEdited-Simulator** from a successful [iOS Simulator build](https://github.com/lowkGenuine/tg-edited/actions/workflows/ios.yml). Extract the archive and drag the enclosed app onto an Apple Silicon iPhone Simulator.
2. Open the app. Pavel's edited message appears and “Aw, thanks!” is typed into the composer. Leave the draft unsent.
3. Hold the message. **Show Original** is the first action below the separator, above **Reply**. Tap it to reveal the previous text.
4. Tap Pavel, open **More** and choose **Block**. Confirm and return to the chat. The input area should offer **Unblock**. Relaunch the app to reset the demo.

The demo uses a disposable local account and a loopback proxy. It contains a single synthetic edit and handles blocking locally. It cannot retrieve edit histories from Telegram. There is no sign-in, device signing or production account involved.

## Integrating the UI

Only [feature/show-original.patch](feature/show-original.patch) belongs in a client integration. Apply it in a clean checkout of the pinned upstream revision.

```sh
git apply --check /path/to/tg-edited/feature/show-original.patch
git apply /path/to/tg-edited/feature/show-original.patch
```

Supply an available plain-text revision with `controllerInteraction.setOriginal(text, for: messageId, edited: currentText)`. Pass `nil` to remove it. Only a single eligible edited text message with a matching current version gets the action. The prior version is scoped to the chat controller. Revealing it requests a native relayout and leaves the stored message untouched. A real integration needs its own authorized revision source and retention policy.

Show Original uses Telegram’s built-in character reveal in InteractiveTextComponent. The old text fades out over 190 ms. Each new character settles from 6 pt above its baseline and comes into focus over 220 ms in the current text color. The chat keeps the final layout throughout. Offscreen messages, Reduce Motion and originals longer than 120 UTF-16 units skip playback. Normal draft animations keep their stock direction.

Keep [demo/pavel.patch](demo/pavel.patch) separate. It seeds the conversation, enters the draft and handles block state on the simulator only.

## Build and video

| Workflow | Scope |
| --- | --- |
| [Patch checks](https://github.com/lowkGenuine/tg-edited/actions/workflows/checks.yml) | Downloads only touched files and SwiftSignalKit's Atomic, parses Swift, verifies insertion order and exercises the reveal state. |
| [iOS Simulator](https://github.com/lowkGenuine/tg-edited/actions/workflows/ios.yml) | Builds the arm64 debug target with Xcode 27 and Bazel, skips extensions and provisioning, caches source dependencies and build results, then launches the app. |
| [Pavel MP4](https://github.com/lowkGenuine/tg-edited/actions/runs/49082783506) | Runs a UI test on an iPhone 18 Pro using [this simulator build](https://github.com/lowkGenuine/tg-edited/actions/runs/49081338181). Records a native MP4, tap positions, each draft prefix and the key screens. |

### Reproduce the two edits

Extract the **Pavel-MP4** artifact into `take/`. Keep its PNG files, `actions.json` and the uncut video together. The original recording includes time spent waiting for XCTest and saving frames.

```sh
git clone https://github.com/mishanaer/showtime.git showtime
git -C showtime checkout 0fde55cfbe3388f92a5863e7d0392ac53a34d9ef
python3 -m pip install -r showtime/requirements.txt
python3 tests/render.py
python3 recording/focus.py take
for movie in exports/*.mp4; do
  python3 showtime/scripts/render_quality.py "$movie" --report "${movie%.mp4}.json"
done
```

Install FFmpeg with libx264 and ffprobe before rendering. Run from the repository root. The edit uses the 402 × 874 pt English fixture at 3×. For a different device, theme or script, check the layer bounds and update the cues.

- **Show-Original.mp4** ends after revealing the previous message.
- **Show-Original-Story.mp4** continues through blocking Pavel and returning to the conversation.

The editor composites Telegram's rendered states at 60 fps. It places each recorded draft prefix on the timeline and samples the menu lift, line motion and navigation between native checkpoints. The movies illustrate the interaction. See `native-capture.mp4` in the artifact for unmodified simulator timing.

The motion reference is [Currency Converter by alex_astero](https://github.com/haoadmakfbjkvba/telegram-currency-converter). Its author describes the letter animation as part of the recording setup. This project uses the existing Telegram [InteractiveTextComponent](https://github.com/TelegramMessenger/Telegram-iOS/blob/4334a025cfdfcbf10ed5d98d5f07914797e7c19f/submodules/TelegramUI/Components/InteractiveTextComponent/Sources/InteractiveTextComponent.swift#L3123) in the app. The editor approximates that motion using the actual glyphs from the captured conversation. Each black letter enters from above and resolves from soft to sharp. No footage from the reference is included.

The video uses the pinned Showtime compositor, a black iPhone 18 Pro, a soft green backdrop and the Showtime tap sequence. The camera settles before the text changes. The edit omits the keyboard and selection tutorial, moves the composer down and shortens the context menu. These presentation changes only apply to the MP4. The output is 1920 × 1920, H.264, 60 fps.

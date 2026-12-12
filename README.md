# Show Original

An unofficial, simulator-only experiment built from [Telegram iOS at 4334a025](https://github.com/TelegramMessenger/Telegram-iOS/tree/4334a025cfdfcbf10ed5d98d5f07914797e7c19f). It uses Telegram's chat, composer, message layout, reaction strip, context menu, profile and block confirmation.

## Try it

1. Download **TGEdited-Simulator** from a successful [iOS Simulator build](https://github.com/lowkGenuine/tg-edited/actions/workflows/ios.yml). Extract the archive and drag the enclosed app onto an Apple Silicon iPhone Simulator.
2. Open the app. Pavel's edited message appears and “Aww thank you so much!” is typed into the composer. Leave the draft unsent.
3. Hold the message. **Show Original** sits directly below **Edited**, above the separator. Tap it to reveal the previous text.
4. Tap Pavel, open **More** and choose **Block**. Confirm and return to the chat. The input area should offer **Unblock**. Relaunch the app to reset the demo.

The demo uses a disposable local account and a loopback proxy. It contains a single synthetic edit and handles blocking locally. It cannot retrieve edit histories from Telegram. There is no sign-in, device signing or production account involved.

## Integrating the UI

Only [feature/show-original.patch](feature/show-original.patch) belongs in a client integration. Apply it in a clean checkout of the pinned upstream revision.

```sh
git apply --check /path/to/tg-edited/feature/show-original.patch
git apply /path/to/tg-edited/feature/show-original.patch
```

Supply an available plain-text revision with `controllerInteraction.setOriginal(text, for: messageId, edited: currentText)`. Pass `nil` to remove it. Only a single eligible edited text message with a matching current version gets the action. The prior version is scoped to the chat controller. Revealing it requests a native relayout and leaves the stored message untouched. A real integration needs its own authorized revision source and retention policy.

The transition adapts [Number pop-in](https://transitions.dev/transitions/number-pop-in/) to lines rendered by Telegram. The old lines rise out over 155 ms. The replacements begin 50 ms later, staggered by 40 ms, then settle over 600 ms. Reduce Motion skips the animated strips.

Keep [demo/pavel.patch](demo/pavel.patch) separate. It seeds the conversation, enters the draft and handles block state on the simulator only.

## Build and video

| Workflow | Scope |
| --- | --- |
| [Patch checks](https://github.com/lowkGenuine/tg-edited/actions/workflows/checks.yml) | Downloads only touched files and SwiftSignalKit's Atomic, parses Swift, verifies insertion order and exercises the reveal state. |
| [iOS Simulator](https://github.com/lowkGenuine/tg-edited/actions/workflows/ios.yml) | Builds the arm64 debug target with Xcode 27 and Bazel, skips extensions and provisioning, caches source dependencies and build results, then launches the app. |
| [Pavel • Showtime 150%](https://github.com/lowkGenuine/tg-edited/actions/workflows/record.yml) | Runs after a successful simulator workflow. For a new take, run it manually with the existing numeric build run ID. Changes to recording code and documentation do not rebuild Telegram. |

The recorder uses real AXe inputs and reads visible text using Vision. [Showtime](https://github.com/mishanaer/showtime/tree/0fde55cfbe3388f92a5863e7d0392ac53a34d9ef) supplies the iPhone 18 Pro Silver frame, background and touch indicators, following [tg-grouping](https://github.com/lowkGenuine/tg-grouping). The camera moves from the full phone to 150% on the long press and stays there through the reveal. It pulls back before the profile opens. Export is 1920 × 1920 at 60 fps.

The **Show-Original** artifact contains the MP4. **Pavel-sources** includes the native capture, full-phone render, gesture journal, checkpoints and technical reports. Check the recording for a visible unsent draft, the menu order, text and bubble moving together, and a legible original before the block.

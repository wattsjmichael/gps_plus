# ForeverVoice

Controller-first local speech-to-text chat for WoW Forever.

## End-user install

Public users should download and run:

`ForeverVoiceSetup-v0.4.2.exe`

The Setup app:

- detects WoW Forever
- detects an XInput controller
- lets the user choose a microphone
- installs the addon
- installs the helper to `%LOCALAPPDATA%\ForeverVoice`
- saves microphone settings to `%APPDATA%\ForeverVoice\config.json`
- adds the helper to Windows Startup
- starts the helper

The WoW addon itself cannot install or launch Windows software, so the Setup EXE is the one-time bootstrap. After that, the helper starts automatically with Windows.

## In-game setup

Type:

`/fv setup`

The four D-pad directions are configurable channel slots. Supported destinations include General, Trade, Say, Party, Guild, Raid, Instance, Reply to Last Whisper, numbered channels, and Off.

## Development

Build the public one-click installer:

`./build-setup.ps1`

Output:

`installer/dist/ForeverVoiceSetup.exe`

Prepare the versioned release artifact and SHA256:

`./release.ps1`

Output:

- `release/ForeverVoiceSetup-v0.4.2.exe`
- `release/ForeverVoiceSetup-v0.4.2-SHA256.txt`

The legacy `install.ps1` and `run-helper.ps1` scripts remain available for development only.

## Architecture

The helper owns microphone capture, Whisper transcription, XInput input, and the real recording/channel state.

The addon owns onboarding, HUD presentation, SavedVariables, and temporary WoW-side D-pad suppression while recording.

Speech transcription is local to the PC.


## Uninstall

ForeverVoice registers itself with Windows. Remove it from:

**Settings → Apps → Installed apps → ForeverVoice → Uninstall**

You can also reopen `ForeverVoiceSetup.exe` and click **Uninstall ForeverVoice**.

Uninstall removes the helper, saved microphone settings, Windows Startup entry, and the WoW addon folder.

## v0.4.2 desktop helper (beta)

Open the helper to view standalone diagnostics, even with WoW closed. Closing the
window keeps the helper in the tray. Use tray **Open**, **Start with Windows**, or
**Exit**. **Test Microphone** records three seconds and displays a transcription;
it does not type into WoW. Whisper must finish loading before recording is enabled.
A second launch opens the existing window rather than starting another helper.

Startup uses `HKCU\Software\Microsoft\Windows\CurrentVersion\Run\ForeverVoice`.
The helper migrates the known `ForeverVoice Helper.cmd` and `.lnk` Startup entries
on first launch. Exit disables no startup setting; the toggle controls the next sign-in.
Logs: `%APPDATA%\ForeverVoice\forevervoice.log` (rotating application/errors) and
`native.log` (native library output). Logs can contain transcripts; inspect before sharing.
Exit stops controller polling and recording and waits for current model/transcription
work to finish. No separate Whisper daemon or unrelated Python process is killed.

Validation and Windows smoke-test steps: [docs/V0.4.0-VALIDATION.md](docs/V0.4.0-VALIDATION.md).

### v0.4.2 settings and addon repair

Open diagnostics, choose tiny.en, base.en, small.en or medium.en and a microphone, then Apply & Save. The first model download requires internet; status shows cache checking, downloading, loading and ready (not a byte percentage). Settings are applied only after a successful load and retained across restarts. The default is small.en when no model was saved.

If the addon is missing, open Install / Repair Addon. Launch WoW first to help detection, or browse to its actual client folder containing the WoW executable. Verify the displayed destination and use Repair addon only. Restart the helper if the path changed and /reload in game. SavedVariables remain untouched.

## Hotbar mode (v0.4.2 beta)

1. Open the Windows helper and enable Hotbar mode. Review the consent prompt: it reads a visible color marker in foreground WoW, in memory, with no image files or upload.
2. In WoW, out of combat, type /fv hotbar or open /fv setup and drag/pick up the voice macro. Drop FV StartSend on any action-bar slot. You can also create a macro with the body /fv voice and place it yourself, after /fv hotbar enables the marker.
3. Use the normal action-bar controls to activate it once to record and again to transcribe/send. Modifier+D-pad channel choices still work while recording. The raw controller Start/Send button no longer starts or sends in Hotbar mode.
4. Use windowed or borderless SDR mode and leave the small top-left signal unobstructed. Wait until the helper sees the marker. After reload or foreground changes, the first valid frame is a baseline rather than a press.
5. To restore direct control, uncheck Hotbar mode in the helper and type /fv hotbaroff in game to hide the marker.

The external helper and simulated chat input have not been approved by Blizzard; confirm game rules before using or distributing. Do not use the addon/helper for gameplay automation.

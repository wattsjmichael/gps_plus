# ForeverVoice

**Controller-first local speech-to-text chat for WoW Forever.**

> **Beta — Windows only**
>
> ForeverVoice requires the included Windows companion app. The WoW addon handles the in-game UI and controller behavior; the helper handles microphone capture and local speech-to-text.

## Download

**Latest beta:**  
https://github.com/wattsjmichael/gps_plus/releases

Download:

`ForeverVoiceSetup-v0.4.5.exe`

Run it once. The setup app:

- finds WoW Forever automatically
- detects an Xbox/XInput controller
- lets you choose your microphone
- installs the WoW addon
- installs the ForeverVoice helper under your Windows profile
- enables autostart
- starts the helper

Choose **Action bar microphone** and click **Install / Update + Enable Voice Button**. Start WoW (or reload if already running) and drag the microphone from the ForeverVoice welcome window onto your action bar.

## What ForeverVoice does

Press one controller button to start recording. Keep playing while you talk.

Say a destination at the beginning, e.g. “Guild, anyone up for a dungeon?” Press the same Voice button again to transcribe and send. The destination stays selected until you say another one; “Switch to party” changes channel without sending chat.

Legacy controller mode only — recommended layout:

- LT + Up → General
- LT + Right → Trade
- LT + Down → Reply to last whisper
- LT + Left → Party

Each direction can instead be assigned to:

- General
- Trade
- Say
- Party
- Guild
- Raid
- Instance
- Reply to Last Whisper
- any joined numbered channel
- Off

Hotbar mode never intercepts raw D-pad input, even during recording. In legacy direct-controller mode, the optional channel shortcuts temporarily suppress their corresponding gameplay bindings.

## Local transcription

Speech-to-text runs locally on your PC using Whisper.

ForeverVoice does not send your microphone audio to a hosted transcription service.

## v0.4.5 desktop helper

The helper starts silently, provides a system tray icon and standalone diagnostics, and prevents duplicate instances. Open its window to check microphone, Whisper, controller, and WoW status. **Test Microphone** transcribes a three-second recording locally without sending game input. Use the tray to open diagnostics, toggle Windows startup, or exit.

## In-game commands

- `/fv setup` — controller and channel setup
- `/fv slots` — show current channel assignments
- `/fv move` — move the recording HUD
- `/fv hide` — hide HUD preview
- `/fv reset` — reset HUD position

## Requirements

- Windows
- WoW Forever
- XInput-compatible controller
- microphone

## Beta feedback

If something breaks, open a GitHub issue and include:

- controller model
- whether Setup found WoW automatically
- whether your microphone worked
- what channel slot you were using
- whether LT + D-pad fired a gameplay ability
- any helper error text

Issues:  
https://github.com/wattsjmichael/gps_plus/issues

## Trust and verification

ForeverVoice is open source.

Each public Windows release includes a SHA256 checksum for the Setup EXE so testers can verify they downloaded the same file that was published.

## Uninstall

ForeverVoice appears in **Windows Settings → Apps → Installed apps**. Choose **ForeverVoice → Uninstall** to remove the helper, saved settings, Startup entry, and WoW addon. You can also reopen ForeverVoice Setup and click **Uninstall ForeverVoice**.

## Development

ForeverVoice lives in the `ForeverVoice/` directory.

Useful scripts:

- `build-setup.ps1` — build the one-click Windows installer
- `release.ps1` — create the versioned Setup EXE + SHA256
- `build-helper.ps1` — build the helper by itself

Release candidate branch:

`forevervoice/v0.3-oneclick-rc`

Known-good controller snapshot:

`forevervoice/known-good-controller`

## Status

ForeverVoice v0.4.5 is a beta. Windows packaging is automated; physical microphone, controller, sign-in startup, and in-game smoke testing remain necessary.

### v0.4.5 settings

Choose a Whisper model (small.en by default), microphone, and Apply & Save in the helper. Model download/loading is shown in diagnostics. Use Install / Repair Addon to validate the client and repair missing addon files.

### Hotbar mode

Choose Action bar microphone in Setup and click Install / Update + Enable Voice Button. Start or reload WoW and drag the microphone from the welcome window (or Options → AddOns → ForeverVoice) onto your action bar. Press once to record (the button turns red), again to send (amber while transcribing). The separate floating HUD is hidden in voice-button mode. No extra helper toggle or voice slash command is needed. The bridge processes a small visible marker locally in foreground WoW and never saves images. Direct controller Start/Send is disabled in this mode; legacy mode remains available.

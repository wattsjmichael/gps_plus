# ForeverVoice

Controller-first local speech-to-text chat for WoW Forever.

## End-user install

Public users should download and run:

`ForeverVoiceSetup-v0.4.6.exe`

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

Choose Action bar microphone during Windows Setup, then start or reload WoW. Drag the microphone from the welcome window onto a free action-bar slot. Open Options → AddOns → ForeverVoice to bring the icon back, or select Controller & channel settings for advanced controls.

In legacy controller mode only, the four D-pad directions are configurable channel slots. Supported destinations include General, Trade, Say, Party, Guild, Raid, Instance, Reply to Last Whisper, numbered channels, and Off.

## Development

Build the public one-click installer:

`./build-setup.ps1`

Output:

`installer/dist/ForeverVoiceSetup.exe`

Prepare the versioned release artifact and SHA256:

`./release.ps1`

Output:

- `release/ForeverVoiceSetup-v0.4.6.exe`
- `release/ForeverVoiceSetup-v0.4.6-SHA256.txt`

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

## v0.4.6 desktop helper (beta)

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

### v0.4.6 settings and addon repair

Open diagnostics, choose tiny.en, base.en, small.en or medium.en and a microphone, then Apply & Save. The first model download requires internet; status shows cache checking, downloading, loading and ready (not a byte percentage). Settings are applied only after a successful load and retained across restarts. The default is small.en when no model was saved.

If the addon is missing, open Install / Repair Addon. Launch WoW first to help detection, or browse to its actual client folder containing the WoW executable. Verify the displayed destination and use Repair addon only. Restart the helper if the path changed and /reload in game. SavedVariables remain untouched.

## Voice button (v0.4.6 beta)

1. Run Setup and choose the recommended **Action bar microphone** option. The Install / Update + Enable Voice Button action authorizes local visual-marker detection; select Legacy if you do not want it.
2. Start or reload WoW. The ForeverVoice window opens once; drag its microphone onto any free action-bar slot outside combat. Reopen through Options → AddOns → ForeverVoice. No voice-related slash command or helper toggle is required.
3. Press your action-bar button once to record, again to transcribe/send. The voice action-bar button itself turns red with REC and the channel label while recording, amber with ... while transcribing, and normal when idle. The separate floating HUD is hidden in voice-button mode (legacy mode retains it). Default action bars and compatible secure third-party action buttons are supported; live ConsolePort testing is pending. Say a channel at the beginning, such as “Guild, hello!”; the default destination is sticky, and the idle button displays its abbreviation. Hotbar mode leaves the D-pad alone at all times. Bind the slot normally in WoW or your controller addon.
4. Use windowed or borderless SDR, leave the small top-left signal visible, and wait until Whisper is ready. First valid marker after focus/reload establishes a baseline.
5. Legacy direct control is available in Setup or helper diagnostics. Existing explicit mode, model, microphone, macro and keybindings are preserved; choose Action bar microphone during upgrade to change modes. /fv hotbaroff hides the marker if returning to legacy.

The external helper and simulated chat input have not been approved by Blizzard; confirm game rules before using or distributing. Do not use the addon/helper for gameplay automation.

## Spoken chat channels

- Say “Guild, hello everyone” and press Start/Send again: sends /g hello everyone and selects Guild.
- Say “Guild” or “Switch to guild” alone to select Guild silently. The next recording goes to Guild unless you specify another destination.
- Supported: General, Trade, Party, Guild, Say, Reply (last whisper), Raid, Instance, and Channel 1–99 (must be joined). The helper remembers the selected channel across restarts, defaulting to General if unset or invalid.
- The button shows the current sticky destination while idle and recording; a spoken change takes effect after Whisper transcribes on the second press, not mid-recording. Numbered custom channels use # on the button.
- Leading channel words are reserved; say “Literal message, guild chat is busy” to send the words literally to the current destination. Commands elsewhere in a sentence are ordinary chat. Invalid explicit “switch to” commands send nothing.
- Hotbar mode does not intercept controller directions. Legacy mode still supports its saved controller shortcuts.

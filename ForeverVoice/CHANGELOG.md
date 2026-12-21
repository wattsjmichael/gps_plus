# Changelog

## 0.4.7 — Critical status shortcut fix (Beta)

- Remove Alt from every helper-to-addon status signal, and never use F4 or Delete. Guild and Reply idle status now use Up and Down with Ctrl+Shift.
- Require WoW foreground before status keys in both input modes, and always release synthetic keys on errors or focus loss.
- Upgrade both helper and addon together. Prevents the suspected accidental Alt+F4 close after sending to Guild; actual client reproduction pending.

## 0.4.6 — Upgrade and hotbar repair (Beta)

- Reuse existing voice macros despite whitespace/case differences, including manually created ForeverVoice macros. On name conflict, select an unused name and preserve the existing macro.
- Reopen onboarding when hotbar mode is enabled but a compatible named macro is missing; confirm pickup and provide manual fallback.
- Retry transient Windows executable locks with staged replacement; retain prior executable if replacement fails and identify the locked filename. Stop the helper process tree before upgrade.
- No changes to speech routing, existing keybindings or selected model. Live Windows and WoW validation pending.

## 0.4.5 — Spoken chat channels (Beta)

- Speak a leading channel name and message to route chat; select a channel alone or say “Switch to guild” to change without sending.
- Sticky channel saved between recordings and helper restarts. Idle button shows the destination; updates after transcription.
- “Literal message” escape prevents leading words from being treated as commands. Invalid explicit switch commands do not send chat.
- No raw controller interception or D-pad suppression in hotbar mode; old bindings retained for legacy mode.
- Live Windows/Whisper and WoW integration testing pending.

## 0.4.4 — Recording on the action bar (Beta)

- Voice button turns red with REC and channel while recording, amber while transcribing; normal icon returns on idle.
- Hide separate floating recording HUD in voice-button mode; retain it for legacy and explicit idle preview.
- Discover standard action buttons and compatible secure third-party action buttons (including ConsolePort-style resolved action attributes); preallocate non-interactive visual layers outside combat. Never modify macro, action, bindings or original icon.
- Preserve existing hotbar placement, preferences and keybindings. Live Windows/WoW and ConsolePort validation pending.

## 0.4.3 — Drag-and-drop voice button (Beta)

- Recommended Action bar microphone option in Windows Setup with an explicit enable/install action and local screen-reading disclosure. Preserve saved mode if present.
- One-time in-game welcome with a draggable voice icon; reopen via Options → AddOns → ForeverVoice. Advanced channel and legacy controller choices remain accessible.
- Recording and transcription status dots on supported default action buttons plus the existing HUD. Existing macro and bindings are not replaced.
- Fixed macro icon fallback when the client returns zero as the texture ID.
- Windows and live-client smoke testing still required.

## 0.4.2 — Hotbar voice action (Beta)

- Create or drag the FV StartSend action-bar macro from /fv setup or /fv hotbar.
- Opt-in Hotbar mode in the helper reads a visible marker in foreground WoW. It does not save or upload images.
- Direct controller Start/Send is disabled in hotbar mode; modifier channel selection remains available while recording.
- Ignore repeated frames and baseline after focus or UI-session changes; send only on explicit macro press.
- Retain the old direct controller mode as a fallback. Use windowed/borderless SDR; Windows capture and in-game macro usability require smoke tests.


## 0.4.1 — Settings & Addon Repair (Beta)

- English Whisper model choice and persistent microphone settings; new installations default to small.en.
- Visible cache check, download, loading, ready and failure states; test transcribes without sending chat.
- Detect running WoW executable or validated saved/common client locations; browse to select other clients.
- Stage and verify the addon payload before replacement, verify installed copies, and expose addon-only repair.
- Preserve other settings and WoW SavedVariables during upgrades.
- Windows installer and live hardware/game smoke tests remain required.


## 0.4.0 — Silent Startup & Diagnostics (Beta)

- Use a per-user Windows Run entry and windowless helper; migrate the known
  ForeverVoice Startup `.cmd` and `.lnk` entries without touching other entries.
- Add tray Open, Start with Windows, and Exit; duplicate launches open the existing
  diagnostics window. Shutdown closes audio and waits for owned worker threads.
- Add standalone microphone, Whisper, XInput slot 0, and WoW process diagnostics.
- Add a three-second microphone transcription test that never sends game input.
- Keep rotating application error logs and native output in the configuration folder.
- Preserve controller bindings, addon/HUD bridge, and chat transcription behavior.
- Validation: 12 automated tests, Python compilation, and diff checks passed on Linux.
  Windows packaging is automated; physical devices, sign-in startup, and in-game integration still
  require manual verification.

## 0.3.1 — Beta

- Added a proper Windows uninstall entry under **Settings → Apps → Installed apps**.
- Setup now copies an installed uninstaller to `%LOCALAPPDATA%\ForeverVoice`.
- Added **Uninstall ForeverVoice** to the Setup app when an installation is detected.
- Uninstall removes the helper, saved microphone/config settings, Windows Startup entry, and the WoW addon.
- Setup now saves the WoW installation path so uninstall removes the correct addon folder.
- Setup can be run again to install/update an existing ForeverVoice installation.

## 0.3.0 — Beta

- Added controller-first Start / Send flow.
- Added recording-only channel selection.
- Added temporary D-pad suppression while recording so channel changes do not fire gameplay abilities.
- Added configurable channel slots.
- Added Reply to Last Whisper using `/r`.
- Added General, Trade, Say, Party, Guild, Raid, Instance, numbered-channel, and Off slot options.
- Added context-aware in-game onboarding with `/fv setup`.
- Added recording/transcribing/channel HUD.
- Added direct Windows XInput controller handling.
- Added persistent microphone selection.
- Added Windows Startup integration.
- Added standalone `ForeverVoiceHelper.exe` build path.
- Added one-click Windows Setup EXE and SHA256 release packaging.

### Known limitation

WoW restricts changing secure override bindings during combat. If recording begins while already in combat, D-pad suppression may not activate until combat ends.

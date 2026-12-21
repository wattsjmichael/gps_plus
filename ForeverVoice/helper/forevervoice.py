from __future__ import annotations
import argparse
import ctypes
import json
import logging
import os
import platform
import re
import threading
import time
from pathlib import Path

import numpy as np
import sounddevice as sd
from faster_whisper import WhisperModel
from pynput.keyboard import Controller, Key
from fv_install import DEFAULT_MODEL, MODELS, selected_model, update_settings, read_settings
from fv_hotbar import HotbarWatcher
from fv_voice import channel_prefix, parse_voice_command

SYSTEM = platform.system()
SAMPLE_RATE = 16000

DEFAULT_CONTROLLER = {
    "toggle": "PADDUP",
    "modifier": "PADLTRIGGER",
    "up_button": "PADDUP",
    "right_button": "PADDRIGHT",
    "down_button": "PADDDOWN",
    "left_button": "PADDLEFT",
    "up_channel": "general",
    "right_channel": "trade",
    "down_channel": "reply",
    "left_channel": "party",
}

def log(s: str):
    logging.info(s)

def default_wow_dir() -> Path:
    candidates = [
        Path(r"D:\World of Warcraft\_classic_beta_"),
        Path(r"C:\Program Files (x86)\World of Warcraft\_classic_beta_"),
        Path(r"C:\Program Files\World of Warcraft\_classic_beta_"),
    ]
    for p in candidates:
        if p.exists():
            return p
    return candidates[0]

def appdata_dir() -> Path:
    if SYSTEM == "Windows":
        base = Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming"))
    else:
        base = Path.home() / ".config"
    p = base / "ForeverVoice"
    p.mkdir(parents=True, exist_ok=True)
    return p

def load_local_config() -> dict:
    p = appdata_dir() / "config.json"
    return read_settings(p)

def save_local_config(data: dict):
    update_settings(appdata_dir() / "config.json", **data)

def frontmost_app_name():
    if SYSTEM == "Windows":
        try:
            u = ctypes.windll.user32
            hwnd = u.GetForegroundWindow()
            n = u.GetWindowTextLengthW(hwnd)
            buf = ctypes.create_unicode_buffer(n + 1)
            u.GetWindowTextW(hwnd, buf, n + 1)
            return buf.value or None
        except Exception:
            return None
    return None

def wow_frontmost():
    n = (frontmost_app_name() or "").lower()
    return "warcraft" in n or n.startswith("wow")

class ForeverVoiceSettings:
    def __init__(self, wow_dir: Path):
        self.wow_dir = wow_dir
        self.path = None
        self.mtime = None
        self.controller = dict(DEFAULT_CONTROLLER)

    def locate(self):
        root = self.wow_dir / "WTF" / "Account"
        if not root.exists():
            return None
        found = list(root.glob("*/SavedVariables/ForeverVoice.lua"))
        if not found:
            return None
        return max(found, key=lambda p: p.stat().st_mtime)

    @staticmethod
    def value(text: str, key: str):
        m = re.search(r'\["%s"\]\s*=\s*"([^"]*)"' % re.escape(key), text)
        return m.group(1) if m else None

    def refresh(self):
        p = self.locate()
        if p is None:
            return False
        mtime = p.stat().st_mtime
        if self.path == p and self.mtime == mtime:
            return False
        self.path, self.mtime = p, mtime
        text = p.read_text(encoding="utf-8", errors="replace")
        new = dict(DEFAULT_CONTROLLER)
        mapping = {
            "toggle": "controllerToggle",
            "modifier": "controllerModifier",
            "up_button": "controllerUpButton",
            "right_button": "controllerRightButton",
            "down_button": "controllerDownButton",
            "left_button": "controllerLeftButton",
            "up_channel": "controllerUpChannel",
            "right_channel": "controllerRightChannel",
            "down_channel": "controllerDownChannel",
            "left_channel": "controllerLeftChannel",
        }
        for dst, src in mapping.items():
            v = self.value(text, src)
            if v:
                new[dst] = v
        changed = new != self.controller
        self.controller = new
        return changed

class Recorder:
    def __init__(self, device=None):
        self.device = device
        self.chunks = []
        self.stream = None
        self.lock = threading.Lock()

    def _cb(self, data, frames, info, status):
        if status:
            log(f"Audio: {status}")
        with self.lock:
            self.chunks.append(data[:, 0].copy())

    def start(self):
        self.chunks = []
        self.stream = sd.InputStream(
            samplerate=SAMPLE_RATE, channels=1, dtype="float32",
            blocksize=1024, device=self.device, callback=self._cb,
        )
        try:
            self.stream.start()
        except Exception:
            self.stream.close()
            self.stream = None
            raise

    def stop(self):
        if self.stream:
            stream, self.stream = self.stream, None
            try:
                stream.stop()
            finally:
                stream.close()
        with self.lock:
            out = np.concatenate(self.chunks) if self.chunks else np.zeros(0, dtype="float32")
            self.chunks = []
        return out

XINPUT_BITS = {
    "PADDUP": 0x0001, "PADDDOWN": 0x0002, "PADDLEFT": 0x0004, "PADDRIGHT": 0x0008,
    "PADFORWARD": 0x0010, "PADSOCIAL": 0x0020, "PADLSTICK": 0x0040, "PADRSTICK": 0x0080,
    "PADLSHOULDER": 0x0100, "PADRSHOULDER": 0x0200,
    "PAD1": 0x1000, "PAD2": 0x2000, "PAD3": 0x4000, "PAD4": 0x8000,
}

class XINPUT_GAMEPAD(ctypes.Structure):
    _fields_ = [
        ("wButtons", ctypes.c_ushort), ("bLeftTrigger", ctypes.c_ubyte),
        ("bRightTrigger", ctypes.c_ubyte), ("sThumbLX", ctypes.c_short),
        ("sThumbLY", ctypes.c_short), ("sThumbRX", ctypes.c_short), ("sThumbRY", ctypes.c_short),
    ]

class XINPUT_STATE(ctypes.Structure):
    _fields_ = [("dwPacketNumber", ctypes.c_ulong), ("Gamepad", XINPUT_GAMEPAD)]

class XInputWatcher:
    def __init__(self, app):
        self.app = app
        self.xinput = None
        self.previous = set()
        self.connected = False
        if SYSTEM == "Windows":
            for dll in ("xinput1_4.dll", "xinput1_3.dll", "xinput9_1_0.dll"):
                try:
                    self.xinput = ctypes.WinDLL(dll)
                    break
                except OSError:
                    pass

    def controls(self):
        if self.xinput is None:
            return set()
        state = XINPUT_STATE()
        self.connected = self.xinput.XInputGetState(0, ctypes.byref(state)) == 0
        if not self.connected:
            return set()
        gp = state.Gamepad
        pressed = {name for name, bit in XINPUT_BITS.items() if gp.wButtons & bit}
        if gp.bLeftTrigger >= 80:
            pressed.add("PADLTRIGGER")
        if gp.bRightTrigger >= 80:
            pressed.add("PADRTRIGGER")
        return pressed

    def run(self):
        if self.xinput is None:
            log("Direct controller: XInput unavailable")
            return
        log("Direct controller: XInput enabled")
        while not self.app.stopping.is_set():
            current = self.controls()
            downs = current - self.previous
            self.previous = current
            modifier = self.app.settings.controller["modifier"]
            modifier_held = modifier in current

            for button in downs:
                self.app.on_controller_press(button, modifier_held)

            if self.app.settings.refresh():
                c = self.app.settings.controller
                log(
                    "Controller mapping updated: "
                    f"voice={c['toggle']} modifier={c['modifier']} "
                    f"slots=[{c['up_channel']}, {c['right_channel']}, "
                    f"{c['down_channel']}, {c['left_channel']}]"
                )
            time.sleep(0.01)

class App:
    def __init__(self, args):
        self.args = args
        self.stopping = threading.Event()
        self.model_status = "Preparing model..."
        self.model = None
        self.workers = []
        self.worker_lock = threading.Lock()
        self.state = "idle"
        self.channel = "general"
        self.prefix = "/1 "
        self.active_channel = None
        self.active_prefix = None

        local = load_local_config()
        saved_channel = local.get("voice_channel")
        if channel_prefix(saved_channel):
            self.channel, self.prefix = saved_channel, channel_prefix(saved_channel)
        self.hotbar_enabled = local.get("hotbar_enabled") is True
        self.hotbar_status = "Waiting for WoW marker" if self.hotbar_enabled else "Off (direct controller mode)"
        device = args.input_device
        if device is None and isinstance(local.get("input_device"), int):
            device = local["input_device"]

        self.recorder = Recorder(device)
        self.keyboard = Controller()
        log("Starting ForeverVoice Helper...")
        log(f"Loading Whisper model '{args.model}' on CPU...")

        self.lock = threading.Lock()
        self.last_toggle = 0.0
        self.settings = ForeverVoiceSettings(Path(args.wow_dir))
        self.settings.refresh()

    def build_model(self, name):
        from faster_whisper.utils import download_model
        self.model_status = "Checking cache: " + name
        try:
            folder = download_model(name, local_files_only=True)
        except Exception:
            self.model_status = "Downloading: " + name + " (first use may take a while)"
            folder = download_model(name)
        self.model_status = "Loading: " + name
        return WhisperModel(folder, device="cpu", compute_type="int8")

    def load_model(self):
        try:
            self.model = self.build_model(self.args.model)
            self.model_status = "Ready: " + self.args.model
        except Exception as exc:
            self.model_status = "Failed: " + str(exc)
            logging.exception("Model load failed")

    def worker(self, target, *args):
        with self.worker_lock:
            self.workers = [w for w in self.workers if w.is_alive()]
            thread = threading.Thread(target=target, args=args)
            self.workers.append(thread)
            thread.start()

    def apply_settings(self, name, device, report):
        with self.lock:
            if self.stopping.is_set() or self.state != "idle" or self.model_status.startswith(("Preparing", "Checking", "Downloading", "Loading")):
                report("Busy. Wait for recording or model loading to finish.")
                return
            if name not in MODELS:
                report("Choose a supported English model.")
                return
            self.state = "settings"
        old_model, old_name = self.model, self.args.model
        try:
            sd.check_input_settings(device=device, channels=1, dtype="float32", samplerate=SAMPLE_RATE)
            candidate = old_model if name == old_name and old_model is not None else self.build_model(name)
            if self.stopping.is_set():
                return
            save_local_config({"model": name, "input_device": device})
            self.model = candidate
            self.args.model = name
            self.recorder.device = device
            self.model_status = "Ready: " + name
            report("Settings saved. Ready to test.")
        except Exception as exc:
            self.model_status = "Ready: " + old_name if old_model is not None else "Failed: " + str(exc)
            logging.exception("Settings change failed")
            report("Settings not changed: " + str(exc))
        finally:
            with self.lock:
                self.state = "idle"

    def set_hotbar(self, enabled):
        with self.lock:
            if self.stopping.is_set() or self.state != "idle":
                raise RuntimeError("Finish recording or testing before switching input modes.")
            save_local_config({"hotbar_enabled": bool(enabled)})
            self.hotbar_enabled = bool(enabled)

    def on_hotbar_press(self):
        if not self.hotbar_enabled or self.stopping.is_set() or not wow_frontmost():
            return
        if self.state == "idle":
            self.start_recording()
        elif self.state == "recording":
            self.send_recording()

    def bridge_signal(self, state, channel=None):
        if self.stopping.is_set() or not wow_frontmost():
            return
        # Ctrl+Shift only. Never synthesize Alt+F4 or Ctrl+Alt+Delete.
        signals = {
            ("recording", "general"): Key.f5,
            ("recording", "trade"): Key.f6,
            ("recording", "party"): Key.f7,
            ("recording", "guild"): Key.f8,
            ("recording", "say"): Key.f9,
            ("recording", "reply"): Key.f10,
            ("recording", "raid"): Key.f11,
            ("recording", "instance"): Key.f12,
            ("recording", "custom"): Key.home,
            ("transcribing", None): Key.end,
            ("idle", None): Key.page_down,
            ("idle", "general"): Key.f1,
            ("idle", "trade"): Key.f2,
            ("idle", "party"): Key.f3,
            ("idle", "guild"): Key.up,
            ("idle", "say"): Key.insert,
            ("idle", "reply"): Key.down,
            ("idle", "raid"): Key.page_up,
            ("idle", "instance"): Key.left,
            ("idle", "custom"): Key.right,
        }
        bridge_channel = channel
        if channel and channel.startswith("channel:"):
            bridge_channel = "custom"
        final = signals.get((state, bridge_channel)) or signals.get((state, None))
        if final is None or final in (Key.f4, Key.delete):
            return
        pressed = []
        try:
            for mod in (Key.ctrl, Key.shift):
                pressed.append(mod)
                self.keyboard.press(mod)
            time.sleep(0.01)
            if self.stopping.is_set() or not wow_frontmost():
                return
            pressed.append(final)
            self.keyboard.press(final)
            time.sleep(0.02)
            log(f"HUD: {state}{'/' + channel if channel else ''}")
        except Exception as e:
            log(f"HUD bridge failed: {e}")
        finally:
            # A failure or focus change must never leave synthetic modifiers held.
            for key in reversed(pressed):
                try:
                    self.keyboard.release(key)
                except Exception as e:
                    log(f"HUD bridge key release failed: {e}")

    def start_recording(self):
        with self.lock:
            now = time.monotonic()
            if self.stopping.is_set() or self.model is None or now - self.last_toggle < 0.25 or self.state != "idle":
                return
            self.last_toggle = now
            try:
                self.recorder.start()
            except Exception as e:
                log(f"Mic failed: {e}")
                return
            self.active_channel = self.channel
            self.active_prefix = self.prefix
            self.state = "recording"
            log(f"Recording... channel={self.active_channel} destination={self.active_prefix.strip()}")
            self.bridge_signal("recording", self.active_channel)

    def send_recording(self):
        with self.lock:
            now = time.monotonic()
            if now - self.last_toggle < 0.25 or self.state != "recording":
                return
            self.last_toggle = now
            audio = self.recorder.stop()
            self.state = "transcribing"
            log(f"Send pressed. destination={self.active_prefix.strip()} Transcribing...")
            self.bridge_signal("transcribing")
            self.worker(self.finish, audio)

    def select_channel(self, name):
        prefix = channel_prefix(name)
        if prefix is None:
            if name != "off":
                log(f"Unsupported channel slot: {name}")
            return
        changed = name != self.channel
        self.channel, self.prefix = name, prefix
        if changed:
            try:
                save_local_config({"voice_channel": name})
            except Exception:
                logging.exception("Could not save voice channel; kept for this session")
        if self.state == "recording":
            self.active_channel, self.active_prefix = name, prefix
            log(f"Recording destination changed: {name} ({prefix.strip()})")
            self.bridge_signal("recording", name)

    def on_controller_press(self, button, modifier_held):
        if self.stopping.is_set() or self.hotbar_enabled:
            return  # Voice-button mode never intercepts raw controller input.
        c = self.settings.controller
        if self.state == "idle":
            if not self.hotbar_enabled and button == c["toggle"] and not modifier_held:
                self.start_recording()
            return
        if self.state != "recording":
            return
        if modifier_held:
            slots = {
                c["up_button"]: c["up_channel"],
                c["right_button"]: c["right_channel"],
                c["down_button"]: c["down_channel"],
                c["left_button"]: c["left_channel"],
            }
            choice = slots.get(button)
            if choice and choice != "off":
                self.select_channel(choice)
            return
        if not self.hotbar_enabled and button == c["toggle"]:
            self.send_recording()

    def finish(self, audio):
        try:
            segs, _ = self.model.transcribe(
                audio, beam_size=1, best_of=1, vad_filter=True,
                condition_on_previous_text=False, without_timestamps=True,
            )
            text = re.sub(r"\s+", " ", " ".join(s.text.strip() for s in segs)).strip()
            if not text:
                log("Nothing transcribed")
                return
            log(f"Transcript: {text}")
            if self.stopping.is_set():
                return
            if not wow_frontmost() and (self.hotbar_enabled or not self.args.any_app):
                log(f"WoW is not frontmost ({frontmost_app_name()}); not typing")
                return
            intent = parse_voice_command(text)
            if intent.error:
                log(f"Voice command not sent: {intent.error}")
                return
            if intent.channel:
                self.select_channel(intent.channel)
                self.active_channel, self.active_prefix = self.channel, self.prefix
                log(f"Voice channel selected: {self.channel}")
            if not intent.message:
                return  # Channel-only commands and empty escaped messages never send chat.
            outgoing = (self.active_prefix or self.prefix) + intent.message
            if self.stopping.is_set() or (self.hotbar_enabled and not wow_frontmost()):
                return
            log(f"Sending: {outgoing}")
            self.deliver(outgoing)
            log(f"Sent to {self.active_channel or self.channel}")
        except Exception as e:
            log(f"Transcription/send failed: {e}")
        finally:
            with self.lock:
                self.active_channel = None
                self.active_prefix = None
                self.bridge_signal("idle", self.channel if self.hotbar_enabled else None)
                self.state = "idle"

    def type_text(self, text):
        for ch in text:
            self.keyboard.press(ch)
            self.keyboard.release(ch)
            time.sleep(0.002)

    def deliver(self, text):
        self.keyboard.press(Key.enter); self.keyboard.release(Key.enter)
        time.sleep(0.12)
        self.type_text(text)
        time.sleep(0.04)
        self.keyboard.press(Key.enter); self.keyboard.release(Key.enter)
        if self.hotbar_enabled:
            return  # Do not send the legacy PAD2 action after hotbar chat.
        time.sleep(0.15)
        self.type_text("/click InputFunctionBindingButton_PAD2 LeftButton 1")
        time.sleep(0.03)
        self.keyboard.press(Key.enter); self.keyboard.release(Key.enter)

    def test_microphone(self, report):
        with self.lock:
            if self.stopping.is_set() or self.state != "idle" or self.model is None:
                report("Helper is busy or Whisper is not ready.")
                return
            self.state = "testing"
        try:
            report("Recording for 3 seconds…")
            self.recorder.start()
            self.stopping.wait(3)
            audio = self.recorder.stop()
            if self.stopping.is_set():
                return
            report("Transcribing…")
            segments, _ = self.model.transcribe(
                audio, beam_size=1, best_of=1, vad_filter=True,
                condition_on_previous_text=False, without_timestamps=True)
            report(" ".join(segment.text.strip() for segment in segments).strip()
                   or "No speech detected.")
        except Exception as exc:
            logging.exception("Microphone test failed")
            report("Microphone test failed: " + str(exc))
        finally:
            self.recorder.stop()
            self.state = "idle"

    def run(self, instance):
        from fv_desktop import Desktop
        self.watcher = XInputWatcher(self)
        self.worker(self.load_model)
        self.worker(self.watcher.run)
        self.hotbar_watcher = HotbarWatcher(self)
        self.worker(self.hotbar_watcher.run)
        Desktop(self, instance).run()


def setup_mic():
    import tkinter as tk
    from tkinter import ttk, messagebox

    devices = []
    for i, dev in enumerate(sd.query_devices()):
        if int(dev.get("max_input_channels", 0)) > 0:
            devices.append((i, dev["name"]))

    root = tk.Tk()
    root.title("ForeverVoice Setup")
    root.geometry("540x210")
    root.resizable(False, False)

    ttk.Label(root, text="ForeverVoice", font=("Segoe UI", 16, "bold")).pack(pady=(18, 4))
    ttk.Label(root, text="Choose the microphone ForeverVoice should use.").pack(pady=(0, 12))

    values = [f"{i}: {name}" for i, name in devices]
    combo = ttk.Combobox(root, values=values, state="readonly", width=65)
    combo.pack()
    if values:
        combo.current(0)

    def save():
        if combo.current() < 0:
            messagebox.showerror("ForeverVoice", "Choose a microphone first.")
            return
        idx = devices[combo.current()][0]
        cfg = load_local_config()
        cfg["input_device"] = idx
        save_local_config(cfg)
        messagebox.showinfo("ForeverVoice", "Microphone saved. Restart ForeverVoice Helper.")
        root.destroy()

    ttk.Button(root, text="Save microphone", command=save).pack(pady=18)
    root.mainloop()

def main():
    p = argparse.ArgumentParser()
    p.add_argument("--wow-dir", default=str(default_wow_dir()))
    p.add_argument("--input-device", type=int)
    p.add_argument("--model", default=None)
    p.add_argument("--any-app", action="store_true")
    p.add_argument("--enable-startup", action="store_true")
    p.add_argument("--background", action="store_true")
    p.add_argument("--setup", action="store_true")
    p.add_argument("--list-devices", action="store_true")
    args = p.parse_args()

    if args.enable_startup:
        from fv_runtime import set_startup
        set_startup(True)
        return
    if args.list_devices:
        print(sd.query_devices())
        return
    if args.setup:
        setup_mic()
        return
    from fv_runtime import InstanceLock, configure_logging, migrate_startup
    instance = InstanceLock(appdata_dir())
    if not instance.acquire():
        return
    stream = configure_logging(appdata_dir())
    app = None
    try:
        migrate_startup()
        local = load_local_config()
        args.model = selected_model(local, args.model)
        if args.wow_dir == str(default_wow_dir()) and local.get("wow_dir"):
            args.wow_dir = local["wow_dir"]
        app = App(args)
        app.run(instance)
    except Exception:
        logging.exception("ForeverVoice startup failed")
        import tkinter.messagebox
        tkinter.messagebox.showerror("ForeverVoice", "Startup failed. See " + str(appdata_dir() / "forevervoice.log"))
    finally:
        if app is not None:
            app.stopping.set()
            for worker in app.workers:
                worker.join()
            app.recorder.stop()
        instance.close()
        logging.shutdown()
        stream.close()

if __name__ == "__main__":
    main()

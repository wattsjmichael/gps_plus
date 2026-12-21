"""Tray and standalone diagnostics. All Tk operations stay on the main thread."""
import logging
import queue
import threading
import os
import subprocess
from pathlib import Path
from fv_install import MODELS, verify_addon, addon_destination
from fv_voice import channel_name
import tkinter as tk
from tkinter import ttk, messagebox

from fv_runtime import set_startup, startup_enabled


class Desktop:
    def __init__(self, app, instance):
        self.app, self.instance = app, instance
        self.events = queue.Queue()
        self.root = tk.Tk()
        self.root.title('ForeverVoice Diagnostics')
        self.root.geometry('720x710')
        self.root.minsize(680, 660)
        self.root.protocol('WM_DELETE_WINDOW', self.root.withdraw)
        frame = ttk.Frame(self.root, padding=16)
        frame.pack(fill='both', expand=True)
        self.status = tk.StringVar()
        ttk.Label(frame, textvariable=self.status, wraplength=580).pack(anchor='w')
        ttk.Separator(frame).pack(fill="x", pady=10)
        ttk.Label(frame, text="Whisper model").pack(anchor="w")
        self.model_choice = ttk.Combobox(frame, values=MODELS, state="readonly")
        self.model_choice.set(app.args.model if app.args.model in MODELS else "small.en")
        self.model_choice.pack(fill="x", pady=(2, 8))
        ttk.Label(frame, text="Microphone").pack(anchor="w")
        self.mic_choice = ttk.Combobox(frame, state="readonly")
        self.mic_choice.pack(fill="x", pady=(2, 4))
        controls = ttk.Frame(frame)
        controls.pack(fill="x")
        ttk.Button(controls, text="Refresh microphones", command=self.refresh_mics).pack(side="left")
        self.apply_button = ttk.Button(controls, text="Apply & Save", command=self.apply)
        self.apply_button.pack(side="right")
        self.refresh_mics()
        self.result = tk.StringVar(value='Test records 3 seconds and displays text here; nothing is sent to WoW.')
        self.test_button = ttk.Button(frame, text='Test Microphone', command=self.test)
        self.test_button.pack(anchor='w', pady=8)
        ttk.Label(frame, textvariable=self.result, wraplength=580).pack(anchor='w')
        self.addon_status = tk.StringVar()
        ttk.Label(frame, textvariable=self.addon_status, wraplength=650).pack(anchor="w", pady=(8, 2))
        ttk.Button(frame, text="Install / Repair Addon", command=self.repair).pack(anchor="w")
        self.hotbar = tk.BooleanVar(value=app.hotbar_enabled)
        ttk.Checkbutton(frame, text="Voice button (uncheck for legacy direct controller mode)",
                        variable=self.hotbar, command=self.toggle_hotbar).pack(anchor="w", pady=(10, 2))
        self.hotbar_status = tk.StringVar(value=app.hotbar_status)
        ttk.Label(frame, textvariable=self.hotbar_status, wraplength=650).pack(anchor="w")
        ttk.Label(frame, text="In WoW: drag the microphone from Options → AddOns → ForeverVoice to your action bar.",
                  wraplength=650).pack(anchor="w")
        self.startup = tk.BooleanVar(value=startup_enabled())
        ttk.Checkbutton(frame, text='Start with Windows', variable=self.startup,
                        command=self.toggle).pack(anchor='w', pady=12)
        ttk.Button(frame, text='Exit ForeverVoice', command=self.exit).pack(anchor='w')
        self.tray = None
        self.tray_thread = None
        try:
            import pystray
            from PIL import Image, ImageDraw
            image = Image.new('RGB', (64, 64), '#203348')
            ImageDraw.Draw(image).text((14, 22), 'FV', fill='white')
            self.tray = pystray.Icon('ForeverVoice', image, 'ForeverVoice', pystray.Menu(
                pystray.MenuItem('Open', lambda *_: self.events.put(('open', None)), default=True),
                pystray.MenuItem('Start with Windows', lambda *_: self.events.put(('toggle', None)),
                                  checked=lambda _: startup_enabled()),
                pystray.MenuItem('Exit', lambda *_: self.events.put(('exit', None)))))
            self.tray_thread = threading.Thread(target=self.tray.run)
            self.tray_thread.start()
        except Exception:
            logging.exception('Tray unavailable; keeping diagnostics visible')
        if app.args.background and self.tray:
            self.root.withdraw()
        self.root.after(100, self.poll)
        self.refresh()

    def refresh_mics(self):
        import sounddevice as sd
        previous = self.app.recorder.device
        self.devices = [None]
        values = ["Windows default microphone"]
        try:
            for index, device in enumerate(sd.query_devices()):
                if device.get("max_input_channels", 0) > 0:
                    self.devices.append(index)
                    values.append(f"{index}: {device['name']}")
        except Exception:
            logging.exception("Could not enumerate microphones")
        self.mic_choice["values"] = values
        if previous not in self.devices:
            self.devices.append(previous)
            self.mic_choice["values"] = values + [f"{previous}: unavailable (saved)"]
        self.mic_choice.current(self.devices.index(previous))

    def apply(self):
        index = self.mic_choice.current()
        if index < 0:
            self.result.set("Choose a microphone.")
            return
        self.app.worker(self.app.apply_settings, self.model_choice.get(), self.devices[index],
                        lambda text: self.events.put(("result", text)))

    def repair(self):
        setup = Path(os.environ.get("LOCALAPPDATA", "")) / "ForeverVoice" / "ForeverVoiceSetup.exe"
        if not setup.is_file():
            self.result.set("Setup not found. Run the downloaded v0.4.5 installer.")
            return
        try:
            subprocess.Popen([str(setup), "--repair"], cwd=str(setup.parent))
            self.result.set("Select the correct client in Setup and repair. Restart the helper if the path changes.")
        except OSError as exc:
            self.result.set("Could not open Setup: " + str(exc))

    def test(self):
        self.app.worker(self.app.test_microphone,
                        lambda text: self.events.put(('result', text)))

    def toggle_hotbar(self):
        enabled = self.hotbar.get()
        if enabled and not messagebox.askyesno("Enable hotbar mode",
                "ForeverVoice will read a small visible color marker at the top-left of the foreground WoW window. "
                "Images are processed locally in memory, never saved or uploaded. Direct controller Start/Send is disabled; "
                "say the destination at the beginning of your message instead. Use windowed or borderless SDR mode. Enable?",
                parent=self.root):
            self.hotbar.set(self.app.hotbar_enabled)
            return
        try:
            self.app.set_hotbar(enabled)
            self.result.set("Voice button enabled. Drag the microphone onto your WoW action bar." if enabled else "Direct controller mode restored.")
        except Exception as exc:
            self.result.set(str(exc))
        self.hotbar.set(self.app.hotbar_enabled)

    def toggle(self):
        try:
            set_startup(not startup_enabled())
        except Exception as exc:
            logging.exception('Startup toggle failed')
            self.result.set('Startup change failed: ' + str(exc))
        self.startup.set(startup_enabled())
        if self.tray:
            self.tray.update_menu()

    def refresh(self):
        import sounddevice as sd
        import psutil
        try:
            mic = sd.query_devices(self.app.recorder.device, 'input')
            sd.check_input_settings(device=self.app.recorder.device, channels=1,
                                    dtype='float32', samplerate=16000)
            microphone = mic['name'] + ' (available; use Test to verify capture)'
        except Exception as exc:
            microphone = 'Unavailable: ' + str(exc)
        try:
            wow = any((p.info['name'] or '').lower() in
                      {'wow.exe', 'wowclassic.exe', 'wowclassicb.exe', 'wowb.exe', 'wow-64.exe'}
                      for p in psutil.process_iter(['name']))
            wow_status = 'Running' if wow else 'Not running'
        except (psutil.Error, OSError):
            wow_status = 'Unable to query processes'
        try:
            destination = verify_addon(addon_destination(self.app.settings.wow_dir))
            self.addon_status.set("Addon verified: " + str(destination))
        except (OSError, RuntimeError):
            self.addon_status.set("Addon missing or outdated — use Install / Repair Addon.")
        busy = self.app.state != "idle" or self.app.model_status.startswith(("Preparing", "Checking", "Downloading", "Loading"))
        self.apply_button.configure(state="disabled" if busy else "normal")
        self.test_button.configure(state="disabled" if busy or self.app.model is None else "normal")
        self.hotbar_status.set("Hotbar: " + self.app.hotbar_status + " | Chat: " + channel_name(self.app.channel))
        watcher = self.app.watcher
        controller = ('Connected (XInput slot 0)' if watcher.connected else
                      'Disconnected (XInput slot 0)' if watcher.xinput else 'XInput unavailable')
        self.status.set('Microphone: ' + microphone + '\n\nWhisper: ' + self.app.model_status +
                        '\n\nController: ' + controller + '\n\nWoW: ' + wow_status)
        if not self.app.stopping.is_set():
            self.root.after(2000, self.refresh)

    def poll(self):
        if self.instance.request.exists():
            self.instance.request.unlink(missing_ok=True)
            self.events.put(('open', None))
        while not self.events.empty():
            action, value = self.events.get_nowait()
            if action == 'open':
                self.root.deiconify(); self.root.lift()
            elif action == 'result':
                self.result.set(value)
            elif action == 'toggle':
                self.toggle()
            elif action == 'exit':
                self.exit()
        if self.app.stopping.is_set():
            if any(w.is_alive() for w in self.app.workers):
                self.result.set('Stopping… waiting for audio/model work to finish.')
            else:
                self.app.recorder.stop()
                if self.tray:
                    self.tray.stop()
                if self.tray_thread:
                    self.tray_thread.join(timeout=2)
                self.root.destroy()
                return
        self.root.after(100, self.poll)

    def exit(self):
        self.app.stopping.set()
        self.root.deiconify()
        # Active test owns its stream until its worker observes the stop event.
        with self.app.lock:
            if self.app.state == 'recording':
                self.app.recorder.stop()
                self.app.state = 'idle'

    def run(self):
        self.root.mainloop()

from __future__ import annotations

import ctypes
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
import winreg

import sounddevice as sd
from fv_runtime import set_startup, startup_enabled
from fv_install import VERSION, DEFAULT_MODEL, MODELS, setup_hotbar_choice, detect_wow, resolve_wow, running_wow_paths, install_addon, verify_addon, addon_destination, update_settings, replace_executable

APP_NAME = "ForeverVoice"
APP_VERSION = VERSION
UNINSTALL_KEY = r"Software\Microsoft\Windows\CurrentVersion\Uninstall\ForeverVoice"

WOW_CANDIDATES = [
    Path(r"D:\World of Warcraft\_classic_beta_"),
    Path(r"C:\Program Files (x86)\World of Warcraft\_classic_beta_"),
    Path(r"C:\Program Files\World of Warcraft\_classic_beta_"),
]


def resource_root() -> Path:
    return Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))


def payload_root() -> Path:
    return resource_root() / "payload"


def find_wow() -> Path | None:
    candidates = list(WOW_CANDIDATES)
    for letter in "CDEFGHIJKLMNOPQRSTUVWXYZ":
        drive = Path(letter + ":\\")
        if drive.exists():
            for prefix in ("World of Warcraft", "Games/World of Warcraft", "Program Files (x86)/World of Warcraft", "Program Files/World of Warcraft", "WoW Forever"):
                for client in ("_classic_beta_", "_forever_"):
                    candidates.append(drive / prefix / client)
    try:
        running = running_wow_paths()
    except Exception:
        running = []
    return detect_wow(load_config().get("wow_dir"), candidates, running)


class XINPUT_GAMEPAD(ctypes.Structure):
    _fields_ = [
        ("wButtons", ctypes.c_ushort),
        ("bLeftTrigger", ctypes.c_ubyte),
        ("bRightTrigger", ctypes.c_ubyte),
        ("sThumbLX", ctypes.c_short),
        ("sThumbLY", ctypes.c_short),
        ("sThumbRX", ctypes.c_short),
        ("sThumbRY", ctypes.c_short),
    ]


class XINPUT_STATE(ctypes.Structure):
    _fields_ = [
        ("dwPacketNumber", ctypes.c_ulong),
        ("Gamepad", XINPUT_GAMEPAD),
    ]


def controller_detected() -> bool:
    for dll in ("xinput1_4.dll", "xinput1_3.dll", "xinput9_1_0.dll"):
        try:
            xinput = ctypes.WinDLL(dll)
            for index in range(4):
                state = XINPUT_STATE()
                if xinput.XInputGetState(index, ctypes.byref(state)) == 0:
                    return True
        except OSError:
            continue
    return False


def input_devices():
    out = []
    try:
        for index, dev in enumerate(sd.query_devices()):
            if int(dev.get("max_input_channels", 0)) > 0:
                out.append((index, str(dev["name"])))
    except Exception:
        pass
    return out


def startup_dir() -> Path:
    appdata = Path(os.environ["APPDATA"])
    return appdata / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup"


def config_dir() -> Path:
    return Path(os.environ["APPDATA"]) / APP_NAME


def config_path() -> Path:
    return config_dir() / "config.json"


def app_dir() -> Path:
    return Path(os.environ["LOCALAPPDATA"]) / APP_NAME


def installed_setup_path() -> Path:
    return app_dir() / "ForeverVoiceSetup.exe"


def load_config() -> dict:
    path = config_path()
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def save_config(data: dict) -> None:
    update_settings(config_path(), **data)


def is_installed() -> bool:
    if (app_dir() / "ForeverVoiceHelper.exe").exists():
        return True
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, UNINSTALL_KEY):
            return True
    except FileNotFoundError:
        return False


def register_uninstaller(setup_path: Path, install_path: Path) -> None:
    uninstall_cmd = f'"{setup_path}" --uninstall'
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, UNINSTALL_KEY) as key:
        winreg.SetValueEx(key, "DisplayName", 0, winreg.REG_SZ, "ForeverVoice")
        winreg.SetValueEx(key, "DisplayVersion", 0, winreg.REG_SZ, APP_VERSION)
        winreg.SetValueEx(key, "Publisher", 0, winreg.REG_SZ, "ForeverVoice")
        winreg.SetValueEx(key, "InstallLocation", 0, winreg.REG_SZ, str(install_path))
        winreg.SetValueEx(key, "UninstallString", 0, winreg.REG_SZ, uninstall_cmd)
        winreg.SetValueEx(key, "DisplayIcon", 0, winreg.REG_SZ, str(setup_path))
        winreg.SetValueEx(key, "NoModify", 0, winreg.REG_DWORD, 1)
        winreg.SetValueEx(key, "NoRepair", 0, winreg.REG_DWORD, 1)


def unregister_uninstaller() -> None:
    try:
        winreg.DeleteKey(winreg.HKEY_CURRENT_USER, UNINSTALL_KEY)
    except FileNotFoundError:
        pass


def stop_helper() -> None:
    subprocess.run(
        ["taskkill", "/IM", "ForeverVoiceHelper.exe", "/T", "/F"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )


def remove_addon() -> None:
    candidates: list[Path] = []
    saved = load_config().get("wow_dir")
    if saved:
        candidates.append(Path(saved))
    candidates.extend(WOW_CANDIDATES)

    seen: set[str] = set()
    for wow in candidates:
        key = str(wow).lower()
        if key in seen:
            continue
        seen.add(key)
        addon = wow / "Interface" / "AddOns" / "ForeverVoice"
        if addon.exists():
            shutil.rmtree(addon, ignore_errors=True)


def schedule_app_dir_removal() -> None:
    target = app_dir()
    # The installed setup EXE may be running from this directory. Let this
    # process exit, then remove the directory from a detached cmd process.
    command = f'ping 127.0.0.1 -n 3 > nul & rmdir /s /q "{target}"'
    subprocess.Popen(
        ["cmd.exe", "/d", "/c", command],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )


def uninstall_forevervoice(parent: tk.Misc | None = None, quiet: bool = False) -> bool:
    if not quiet:
        if not messagebox.askyesno(
            "Uninstall ForeverVoice",
            "Remove ForeverVoice from this PC?\n\n"
            "This removes the helper, microphone settings, Windows startup entry, "
            "and the WoW addon.",
            parent=parent,
        ):
            return False

    stop_helper()

    set_startup(False)

    remove_addon()
    unregister_uninstaller()

    shutil.rmtree(config_dir(), ignore_errors=True)
    schedule_app_dir_removal()

    if not quiet:
        messagebox.showinfo(
            "ForeverVoice",
            "ForeverVoice has been uninstalled.",
            parent=parent,
        )
    return True


class SetupApp:
    def __init__(self, repair=False):
        self.repair_mode = repair
        self.root = tk.Tk()
        self.root.title("ForeverVoice Setup")
        self.root.geometry("760x740")
        self.root.minsize(720, 690)
        self.root.resizable(False, True)

        self.wow_path = tk.StringVar(value=str(find_wow() or ""))
        self.autostart = tk.BooleanVar(value=startup_enabled() if is_installed() else True)
        self.launch_now = tk.BooleanVar(value=True)
        self.devices = [(None, "Windows default microphone")] + input_devices()
        self.model = tk.StringVar(value=load_config().get("model") or DEFAULT_MODEL)
        self.hotbar = tk.BooleanVar(value=setup_hotbar_choice(load_config()))

        self._build_ui()

    def _build_ui(self):
        frame = ttk.Frame(self.root, padding=16)
        frame.pack(fill="both", expand=True)

        ttk.Label(frame, text="ForeverVoice", font=("Segoe UI", 22, "bold")).pack(anchor="w")
        ttk.Label(
            frame,
            text="Controller-first local speech-to-text for WoW Forever",
            font=("Segoe UI", 10),
        ).pack(anchor="w", pady=(0, 12))

        wow = find_wow()
        wow_text = "Detected client — confirm this is WoW Forever" if wow else "Select the WoW Forever client; launch the game to auto-detect it."
        ttk.Label(frame, text=wow_text, font=("Segoe UI", 11, "bold")).pack(anchor="w")

        path_row = ttk.Frame(frame)
        path_row.pack(fill="x", pady=(4, 8))
        ttk.Entry(path_row, textvariable=self.wow_path, width=64).pack(side="left", fill="x", expand=True)
        ttk.Button(path_row, text="Browse…", command=self.browse_wow).pack(side="left", padx=(8, 0))
        ttk.Button(frame, text="Detect again", command=self.redetect).pack(anchor="w")

        controller_text = "✓ Xbox/XInput controller detected" if controller_detected() else "⚠ No XInput controller detected yet"
        ttk.Label(frame, text=controller_text, font=("Segoe UI", 11, "bold")).pack(anchor="w", pady=(0, 8))

        ttk.Label(frame, text="Microphone", font=("Segoe UI", 11, "bold")).pack(anchor="w")
        values = [f"{idx}: {name}" for idx, name in self.devices]
        self.mic_combo = ttk.Combobox(frame, values=values, state="readonly", width=76)
        self.mic_combo.pack(anchor="w", fill="x", pady=(4, 8))

        saved_input = load_config().get("input_device")
        selected = 0
        if saved_input is not None:
            for i, (device_index, _) in enumerate(self.devices):
                if device_index == saved_input:
                    selected = i
                    break
        if saved_input is not None and saved_input not in [idx for idx, _ in self.devices]:
            self.devices.append((saved_input, "Unavailable — saved microphone"))
            self.mic_combo["values"] = [f"{idx}: {name}" for idx, name in self.devices]
            selected = len(self.devices) - 1
        self.mic_combo.current(selected)
        ttk.Label(frame, text="Whisper model").pack(anchor="w")
        ttk.Combobox(frame, textvariable=self.model, values=MODELS, state="readonly").pack(fill="x", pady=(4, 12))

        ttk.Label(frame, text="Voice control", font=("Segoe UI", 11, "bold")).pack(anchor="w")
        ttk.Radiobutton(frame, text="Action bar microphone (recommended)", variable=self.hotbar,
                        value=True, command=self.update_install_label).pack(anchor="w")
        ttk.Label(frame, text="Enable local reading of a small visible marker in foreground WoW; "
                              "no images are saved or uploaded. Windowed/borderless SDR required. "
                              "The old direct Start/Send binding is disabled.",
                  wraplength=680).pack(anchor="w", pady=(0, 4))
        ttk.Radiobutton(frame, text="Legacy direct controller binding (no screen reading)",
                        variable=self.hotbar, value=False,
                        command=self.update_install_label).pack(anchor="w", pady=(0, 8))

        ttk.Checkbutton(frame, text="Start ForeverVoice automatically with Windows", variable=self.autostart).pack(anchor="w")
        ttk.Checkbutton(frame, text="Start ForeverVoice Helper after setup", variable=self.launch_now).pack(anchor="w", pady=(4, 0))

        ttk.Separator(frame).pack(fill="x", pady=12)

        ttk.Label(
            frame,
            text="Speech transcription runs locally on this PC.",
            font=("Segoe UI", 9),
        ).pack(anchor="w")

        if is_installed():
            ttk.Label(
                frame,
                text="✓ ForeverVoice is currently installed",
                font=("Segoe UI", 9, "bold"),
            ).pack(anchor="w", pady=(6, 0))

        self.status = ttk.Label(frame, text="")
        self.status.pack(anchor="w", pady=(8, 0))

        buttons = ttk.Frame(frame)
        buttons.pack(side="bottom", fill="x", pady=(20, 0))

        if is_installed() and not self.repair_mode:
            ttk.Button(
                buttons,
                text="Uninstall ForeverVoice",
                command=self.start_uninstall,
            ).pack(side="left", ipadx=10, ipady=5)

        ttk.Button(buttons, text="Repair addon only", command=self.repair_addon).pack(side="right", padx=8)
        self.install_button = ttk.Button(buttons, text="Install / Update", command=self.install)
        self.install_button.pack(side="right", ipadx=16, ipady=5)
        self.update_install_label()

    def update_install_label(self):
        self.install_button.configure(text="Install / Update + Enable Voice Button" if self.hotbar.get()
                                      else "Install / Update (Legacy)")

    def redetect(self):
        found = find_wow()
        if found:
            self.wow_path.set(str(found))
        else:
            messagebox.showwarning("ForeverVoice", "No unique client found. Browse to the actual client folder.")

    def repair_addon(self):
        wow = self.validate_wow()
        if not wow:
            return
        try:
            dest = install_addon(payload_root() / "addon" / "ForeverVoice", wow)
            save_config({"wow_dir": str(wow)})
            self.set_status("Verified addon: " + str(dest))
            messagebox.showinfo("ForeverVoice", f"Addon repaired and verified at:\n{dest}\n\nRestart the helper if the client path changed, then /reload in WoW.")
        except Exception as exc:
            messagebox.showerror("Addon repair failed", str(exc))

    def browse_wow(self):
        folder = filedialog.askdirectory(title="Select your WoW Forever _classic_beta_ folder")
        if folder:
            normalized = resolve_wow(folder)
            self.wow_path.set(str(normalized or folder))

    def set_status(self, text: str):
        self.status.configure(text=text)
        self.root.update_idletasks()

    def validate_wow(self):
        wow = resolve_wow(self.wow_path.get())
        if not wow:
            messagebox.showerror("ForeverVoice", "Select the actual WoW Forever client folder containing its WoW executable. If you selected the parent with multiple clients, browse to the correct subfolder.")
            return None
        self.wow_path.set(str(wow))
        if not messagebox.askyesno("Confirm WoW Forever client", f"Install the addon in this client?\n\n{wow}\n\nConfirm that this is the version of WoW Forever you play."):
            return None
        return wow

    def validate(self):
        wow = self.validate_wow()
        if not wow:
            return None
        if self.mic_combo.current() < 0:
            messagebox.showerror("ForeverVoice", "Choose a microphone or Windows default.")
            return None
        return wow, self.devices[self.mic_combo.current()][0]

    def start_uninstall(self):
        installed_setup = installed_setup_path()
        current = Path(sys.executable).resolve()

        if installed_setup.exists() and installed_setup.resolve() != current:
            subprocess.Popen(
                [str(installed_setup), "--uninstall"],
                cwd=str(app_dir()),
            )
            self.root.destroy()
            return

        if uninstall_forevervoice(self.root):
            self.root.destroy()

    def install(self):
        valid = self.validate()
        if not valid:
            return

        wow, mic_index = valid
        self.install_button.configure(state="disabled")

        try:
            payload = payload_root()
            addon_source = payload / "addon" / "ForeverVoice"
            helper_source = payload / "ForeverVoiceHelper.exe"
            if not addon_source.exists() or not helper_source.exists():
                raise RuntimeError("The setup payload is incomplete. Re-download ForeverVoice Setup.")

            self.set_status("Installing ForeverVoice Helper…")
            target_dir = app_dir()
            target_dir.mkdir(parents=True, exist_ok=True)
            helper_dest = target_dir / "ForeverVoiceHelper.exe"
            setup_dest = installed_setup_path()

            stop_helper()
            self.set_status("Waiting for Windows to release the old helper…")
            replace_executable(helper_source, helper_dest)

            self.set_status("Installing Windows uninstaller…")
            current_exe = Path(sys.executable).resolve()
            if getattr(sys, "frozen", False):
                if current_exe != setup_dest.resolve():
                    replace_executable(current_exe, setup_dest)
            else:
                raise RuntimeError("Public setup must be run from the built ForeverVoiceSetup.exe.")

            self.set_status("Installing WoW addon…")
            addon_dest = install_addon(addon_source, wow)

            self.set_status("Saving settings…")
            save_config(
                {
                    "input_device": mic_index,
                    "wow_dir": str(wow),
                    "model": self.model.get() or DEFAULT_MODEL,
                    "hotbar_enabled": bool(self.hotbar.get()),
                }
            )

            set_startup(self.autostart.get(), [str(helper_dest)])

            register_uninstaller(setup_dest, target_dir)

            if self.launch_now.get():
                self.set_status("Starting ForeverVoice Helper…")
                subprocess.Popen(
                    [str(helper_dest), "--background"],
                    cwd=str(target_dir),
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )

            verify_addon(addon_dest, addon_source)
            if not helper_dest.is_file() or helper_dest.stat().st_size != helper_source.stat().st_size:
                raise RuntimeError("Helper verification failed.")
            self.set_status("Installed successfully.")
            messagebox.showinfo(
                "ForeverVoice",
                f"ForeverVoice helper and addon verified.\nAddon location: {addon_dest}\n\n"
                "You can remove it later from Windows Settings → Apps → Installed apps, "
                "or by reopening ForeverVoice Setup.\n\n"
                + ("Start or reload WoW Forever. Drag the microphone from the ForeverVoice "
                   "window onto your action bar. Press once to record, again to send. "
                   "If the window is closed, open Options → AddOns → ForeverVoice."
                   if self.hotbar.get() else
                   "Start or reload WoW Forever. Open Options → AddOns → ForeverVoice "
                   "for the legacy controller and channel settings."),
            )
            self.root.destroy()
        except Exception as exc:
            self.install_button.configure(state="normal")
            self.set_status("Install failed.")
            messagebox.showerror("ForeverVoice Setup", str(exc))

    def run(self):
        self.root.mainloop()


def main():
    args = {arg.lower() for arg in sys.argv[1:]}
    if "--uninstall" in args:
        root = tk.Tk()
        root.withdraw()
        try:
            removed = uninstall_forevervoice(root, quiet="--quiet" in args)
            if removed:
                root.destroy()
        finally:
            try:
                root.destroy()
            except tk.TclError:
                pass
        return

    app = SetupApp(repair="--repair" in args)
    if app.repair_mode:
        app.install_button.configure(state="disabled")
    app.run()


if __name__ == "__main__":
    main()

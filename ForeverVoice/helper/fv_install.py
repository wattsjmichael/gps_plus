"""Shared, testable settings and WoW client installation utilities."""
import json
import os
from pathlib import Path
import shutil
import tempfile
import time

VERSION = "0.4.6"
MODELS = ("tiny.en", "base.en", "small.en", "medium.en")
DEFAULT_MODEL = "small.en"
WOW_EXES = ("Wow.exe", "WowClassic.exe", "WowClassicB.exe", "WowB.exe", "Wow-64.exe")
CLIENT_DIRS = ("_classic_beta_", "_forever_", "_classic_era_", "_classic_", "_retail_")


def selected_model(config, override=None):
    if override:
        return override
    return config.get("model") or DEFAULT_MODEL


def setup_hotbar_choice(config):
    """Recommend hotbar for new/older configs; honor an explicit saved choice.
    This only selects the installer option, never authorizes screen capture itself.
    """
    return config.get("hotbar_enabled") is not False


def read_settings(path):
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
        return value if isinstance(value, dict) else {}
    except (OSError, ValueError):
        return {}


def update_settings(path, **updates):
    """Merge rather than replacing unknown keys; atomically replace the JSON."""
    data = read_settings(path)
    data.update(updates)
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent,
                                     delete=False) as handle:
        temp = Path(handle.name)
        json.dump(data, handle, indent=2)
    try:
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)
    return data


def replace_executable(source, destination, attempts=20, delay=0.5):
    """Stage an executable and retry transient Windows lock errors without truncating the old file."""
    source, destination = Path(source), Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(prefix=".fv-update-", suffix=".exe", dir=destination.parent, delete=False) as handle:
        stage = Path(handle.name)
    try:
        shutil.copy2(source, stage)
        if stage.stat().st_size != source.stat().st_size:
            raise RuntimeError(f"Staging failed: {source}")
        for attempt in range(attempts):
            try:
                os.replace(stage, destination)
                return
            except OSError as exc:
                if getattr(exc, "winerror", None) not in (5, 32, 33):
                    raise
                if attempt == attempts - 1:
                    raise RuntimeError(f"Could not replace {destination.name}: Windows still has it locked. "
                                       "Close ForeverVoice Helper and other Setup windows, then retry.") from exc
                time.sleep(delay)
    finally:
        stage.unlink(missing_ok=True)


def is_client(path):
    try:
        return path.is_dir() and any((path / name).is_file() for name in WOW_EXES)
    except OSError:
        return False


def resolve_wow(value):
    """Accept an executable, client directory, or parent containing one client.
    Never accept a random folder just because it has an Interface subdirectory.
    An ambiguous parent must be resolved by explicitly selecting the client.
    """
    if not value or not str(value).strip():
        return None
    path = Path(os.path.expandvars(str(value).strip().strip('"'))).expanduser()
    if path.is_file() and path.name.lower() in {n.lower() for n in WOW_EXES}:
        path = path.parent
    if is_client(path):
        return path.resolve()
    matches = [path / name for name in CLIENT_DIRS if is_client(path / name)]
    if len(matches) == 1:
        return matches[0].resolve()
    return None


def detect_wow(saved=None, candidates=(), running=()):
    # An active Forever beta process is stronger evidence than stale saved paths.
    live = list(dict.fromkeys(p for e in running if (p := resolve_wow(e))))
    beta = [p for p in live if p.name.lower() in ("_classic_beta_", "_forever_")]
    if len(beta) == 1:
        return beta[0]
    if len(live) == 1:
        return live[0]
    if len(live) > 1:
        return None
    if (p := resolve_wow(saved)):
        return p
    found = list(dict.fromkeys(p for e in candidates if (p := resolve_wow(e))))
    return found[0] if len(found) == 1 else None


def running_wow_paths():
    import psutil
    paths = []
    for proc in psutil.process_iter(["name", "exe"]):
        try:
            if (proc.info["name"] or "").lower() in {n.lower() for n in WOW_EXES}:
                if proc.info["exe"]:
                    paths.append(proc.info["exe"])
        except (psutil.Error, OSError):
            continue
    return paths


def addon_destination(client):
    return client / "Interface" / "AddOns" / "ForeverVoice"


def verify_addon(folder, source=None):
    toc = folder / "ForeverVoice.toc"
    lua = folder / "ForeverVoice.lua"
    if not toc.is_file() or not lua.is_file() or not lua.stat().st_size:
        raise RuntimeError(f"Missing addon files in {folder}")
    lines = toc.read_text(encoding="utf-8-sig").splitlines()
    if f"## Version: {VERSION}" not in lines or "ForeverVoice.lua" not in lines:
        raise RuntimeError(f"Wrong or incomplete addon version in {folder}")
    if source:
        for path in source.rglob("*"):
            if path.is_file():
                installed = folder / path.relative_to(source)
                if not installed.is_file() or installed.read_bytes() != path.read_bytes():
                    raise RuntimeError(f"Addon verification failed: {installed}")
    return folder


def install_addon(source, client):
    """Stage, verify and replace only the addon; keep WTF/SavedVariables intact."""
    client = resolve_wow(client)
    if not client:
        raise RuntimeError("Select the actual WoW Forever client containing Wow.exe or WowClassic*.exe.")
    verify_addon(source)
    dest = addon_destination(client)
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".forevervoice-", dir=dest.parent) as work:
        stage = Path(work) / "new"
        backup = Path(work) / "old"
        shutil.copytree(source, stage)
        verify_addon(stage, source)
        if dest.exists():
            dest.rename(backup)
        try:
            stage.rename(dest)
            verify_addon(dest, source)
        except Exception:
            if dest.exists():
                shutil.rmtree(dest)
            if backup.exists():
                backup.rename(dest)
            raise
    return dest

from pathlib import Path
import tempfile
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "helper"))
from fv_install import (VERSION, selected_model, setup_hotbar_choice, update_settings, read_settings,
                        resolve_wow, detect_wow, install_addon, verify_addon, replace_executable)
import fv_install


class InstallTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        # Windows CI may use an 8.3 alias (RUNNER~1) for its temp directory.
        # Production resolves paths, so fixtures must use the same canonical form.
        self.root = Path(self.temp.name).resolve()
        self.client = self.root / "Game path with spaces" / "_classic_beta_"
        self.client.mkdir(parents=True)
        (self.client / "WowClassicB.exe").touch()
        self.source = self.root / "source"
        self.source.mkdir()
        (self.source / "ForeverVoice.toc").write_text(f"## Version: {VERSION}\nForeverVoice.lua\n")
        (self.source / "ForeverVoice.lua").write_text("-- Lua source\n")

    def tearDown(self):
        self.temp.cleanup()

    def test_locked_executable_retries_and_replaces(self):
        src, dest = self.root / "new.exe", self.root / "old.exe"
        src.write_bytes(b"new")
        dest.write_bytes(b"old")
        original = fv_install.os.replace
        lock = OSError("sharing violation"); lock.winerror = 32
        calls = []
        def replace(stage, target):
            calls.append(target)
            if len(calls) == 1:
                raise lock
            original(stage, target)
        with patch.object(fv_install.os, "replace", side_effect=replace):
            replace_executable(src, dest, attempts=2, delay=0)
        self.assertEqual(dest.read_bytes(), b"new")
        self.assertEqual(len(calls), 2)
        self.assertFalse(list(self.root.glob(".fv-update-*")))

    def test_locked_executable_preserves_original_after_timeout(self):
        src, dest = self.root / "new.exe", self.root / "old.exe"
        src.write_bytes(b"new")
        dest.write_bytes(b"old")
        lock = OSError("sharing violation"); lock.winerror = 32
        with patch.object(fv_install.os, "replace", side_effect=lock):
            with self.assertRaisesRegex(RuntimeError, "old.exe"):
                replace_executable(src, dest, attempts=2, delay=0)
        self.assertEqual(dest.read_bytes(), b"old")
        self.assertFalse(list(self.root.glob(".fv-update-*")))

    def test_fresh_defaults_and_preserved_config(self):
        self.assertEqual(selected_model({}), "small.en")
        self.assertEqual(selected_model({"model": "medium.en"}), "medium.en")
        self.assertEqual(selected_model({"model": "medium.en"}, "tiny.en"), "tiny.en")
        config = self.root / "config.json"
        update_settings(config, input_device=2, custom="keep", model="base.en")
        update_settings(config, wow_dir=str(self.client))
        self.assertEqual(read_settings(config)["custom"], "keep")
        self.assertEqual(read_settings(config)["input_device"], 2)
        self.assertEqual(read_settings(config)["model"], "base.en")

    def test_voice_button_installer_choice_preserves_explicit_setting(self):
        self.assertTrue(setup_hotbar_choice({}))
        self.assertTrue(setup_hotbar_choice({"model": "medium.en"}))
        self.assertTrue(setup_hotbar_choice({"hotbar_enabled": True}))
        self.assertFalse(setup_hotbar_choice({"hotbar_enabled": False}))
        path = self.root / "config.json"
        update_settings(path, model="medium.en", input_device=3, hotbar_enabled=False, custom="keep")
        update_settings(path, hotbar_enabled=setup_hotbar_choice(read_settings(path)))
        self.assertEqual(read_settings(path), {"model": "medium.en", "input_device": 3,
                                               "hotbar_enabled": False, "custom": "keep"})

    def test_reject_interface_only_and_normalize_parent(self):
        wrong = self.root / "wrong"
        (wrong / "Interface").mkdir(parents=True)
        self.assertIsNone(resolve_wow(wrong))
        self.assertIsNone(resolve_wow(""))
        self.assertEqual(resolve_wow(self.client.parent), self.client)
        self.assertEqual(resolve_wow(self.client / "WowClassicB.exe"), self.client)

    def test_running_client_beats_stale_saved(self):
        wrong = self.root / "wrong"
        wrong.mkdir()
        (wrong / "Wow.exe").touch()
        self.assertEqual(detect_wow(wrong, (), [self.client / "WowClassicB.exe"]), self.client)

    def test_ambiguous_parent_requires_manual_choice(self):
        alt = self.client.parent / "_retail_"
        alt.mkdir()
        (alt / "Wow.exe").touch()
        self.assertIsNone(resolve_wow(self.client.parent))

    def test_install_and_repair_preserve_saved_variables(self):
        wtf = self.client / "WTF" / "Account" / "SavedVariables"
        wtf.mkdir(parents=True)
        settings = wtf / "ForeverVoice.lua"
        settings.write_text("bindings")
        dest = install_addon(self.source, self.client)
        self.assertEqual(dest, self.client / "Interface" / "AddOns" / "ForeverVoice")
        (dest / "ForeverVoice.lua").unlink()
        install_addon(self.source, self.client)
        self.assertEqual(settings.read_text(), "bindings")
        verify_addon(dest, self.source)

    def test_invalid_payload_does_not_destroy_existing_addon(self):
        dest = install_addon(self.source, self.client)
        (self.source / "ForeverVoice.lua").unlink()
        with self.assertRaises(RuntimeError):
            install_addon(self.source, self.client)
        self.assertTrue((dest / "ForeverVoice.lua").is_file())

    def test_failed_postcopy_verification_rolls_back(self):
        dest = install_addon(self.source, self.client)
        (dest / "ForeverVoice.lua").write_text("old")
        original_verify = fv_install.verify_addon
        def fail_dest(folder, source=None):
            if folder == dest:
                raise RuntimeError("verification failure")
            return original_verify(folder, source)
        with patch.object(fv_install, "verify_addon", side_effect=fail_dest):
            with self.assertRaises(RuntimeError):
                install_addon(self.source, self.client)
        self.assertEqual((dest / "ForeverVoice.lua").read_text(), "old")


if __name__ == "__main__":
    unittest.main()

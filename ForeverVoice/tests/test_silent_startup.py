import importlib
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import types
import unittest
from unittest.mock import Mock, patch

HELPER = Path(__file__).resolve().parents[1] / 'helper'
sys.path.insert(0, str(HELPER))
import fv_runtime as runtime

# Audio/keyboard/model stubs allow testing the application without devices, GPU or WoW.
for name in ('numpy', 'sounddevice', 'faster_whisper', 'pynput', 'pynput.keyboard'):
    sys.modules[name] = types.ModuleType(name)
sys.modules['faster_whisper'].WhisperModel = Mock()
sys.modules['pynput.keyboard'].Controller = Mock()
sys.modules['pynput.keyboard'].Key = types.SimpleNamespace(**{
    name: name for name in ['f1','f2','f3','f4','insert','delete','page_up','left','right','up','down','f5','f6','f7','f8','f9','f10','f11','f12','home','end',
                            'page_down','ctrl','alt','shift','enter']})
import forevervoice as fv


class LifecycleTests(unittest.TestCase):
    def test_duplicate_lock_and_recovery(self):
        with tempfile.TemporaryDirectory() as d:
            first = runtime.InstanceLock(Path(d))
            self.assertTrue(first.acquire())
            code = ('import sys; from pathlib import Path; from fv_runtime import InstanceLock; '
                    'x=InstanceLock(Path(sys.argv[1])); sys.exit(0 if x.acquire() else 3)')
            result = subprocess.run([sys.executable, '-c', code, d],
                                    env={**os.environ, 'PYTHONPATH': str(HELPER)})
            self.assertEqual(result.returncode, 3)
            self.assertTrue(first.request.exists())
            first.close()
            recovered = runtime.InstanceLock(Path(d))
            self.assertTrue(recovered.acquire())
            recovered.close()

    def test_windows_duplicate_does_not_read_locked_byte(self):
        with tempfile.TemporaryDirectory() as d:
            instance = runtime.InstanceLock(Path(d))
            handle = Mock()
            handle.read.side_effect = PermissionError('locked byte')
            msvcrt = Mock(LK_NBLCK=1)
            msvcrt.locking.side_effect = OSError('already locked')
            with patch('builtins.open', return_value=handle), \
                 patch.dict(sys.modules, msvcrt=msvcrt), \
                 patch.object(runtime, 'os', types.SimpleNamespace(name='nt')):
                self.assertFalse(instance.acquire())
            handle.read.assert_not_called()
            handle.close.assert_called_once()
            self.assertTrue(instance.request.exists())

    def make_app(self, config=None):
        with patch.object(fv, 'load_local_config', return_value=config or {}), patch.object(fv, 'Controller', return_value=Mock()):
            return fv.App(types.SimpleNamespace(input_device=None, model='base', wow_dir='/missing', any_app=False))

    def test_test_microphone_never_sends_keys(self):
        app = self.make_app()
        app.recorder = Mock()
        app.recorder.stop.return_value = [0.2]
        app.model = Mock()
        app.model.transcribe.return_value = ([types.SimpleNamespace(text=' hello world ')], None)
        app.stopping.wait = Mock(return_value=False)
        app.bridge_signal = Mock()
        app.deliver = Mock()
        reports = []
        app.test_microphone(reports.append)
        self.assertEqual(reports[-1], 'hello world')
        app.bridge_signal.assert_not_called()
        app.deliver.assert_not_called()
        self.assertEqual(app.state, 'idle')
        app.recorder.start.assert_called_once()

    def test_busy_test_does_not_touch_microphone(self):
        app = self.make_app(); app.state = 'recording'; app.recorder = Mock()
        app.test_microphone(Mock())
        app.recorder.start.assert_not_called()

    def test_model_failure_is_visible(self):
        app = self.make_app()
        with self.assertLogs(level='ERROR'), patch.object(app, 'build_model', side_effect=RuntimeError('offline')):
            app.load_model()
        self.assertIn('Failed: offline', app.model_status)
        self.assertIsNone(app.model)

    def test_apply_persists_model_and_microphone(self):
        app = self.make_app()
        app.model = Mock()
        app.model_status = "Ready: base"
        new_model = Mock()
        reports = []
        with patch.object(app, "build_model", return_value=new_model), \
             patch.object(fv.sd, "check_input_settings", create=True), \
             patch.object(fv, "save_local_config") as save:
            app.apply_settings("small.en", 4, reports.append)
        save.assert_called_once_with({"model": "small.en", "input_device": 4})
        self.assertIs(app.model, new_model)
        self.assertEqual(app.recorder.device, 4)
        self.assertEqual(app.model_status, "Ready: small.en")
        self.assertEqual(app.state, "idle")

    def test_apply_failure_preserves_previous_model(self):
        app = self.make_app()
        previous = app.model = Mock()
        app.model_status = "Ready: base"
        reports = []
        with patch.object(app, "build_model", side_effect=RuntimeError("offline")), \
             patch.object(fv.sd, "check_input_settings", create=True), \
             patch.object(fv, "save_local_config") as save, self.assertLogs(level="ERROR"):
            app.apply_settings("medium.en", None, reports.append)
        save.assert_not_called()
        self.assertIs(app.model, previous)
        self.assertIn("offline", reports[-1])
        self.assertEqual(app.state, "idle")

    def test_apply_while_recording_rejected(self):
        app = self.make_app()
        app.state = "recording"
        with patch.object(app, "build_model") as build:
            app.apply_settings("small.en", None, Mock())
        build.assert_not_called()
        self.assertEqual(app.state, "recording")

    def test_download_and_loading_phases(self):
        app = self.make_app()
        fake_utils = types.ModuleType("faster_whisper.utils")
        calls = []
        def download(name, local_files_only=False):
            calls.append((name, local_files_only, app.model_status))
            if local_files_only:
                raise FileNotFoundError()
            return "/cached/model"
        fake_utils.download_model = download
        with patch.dict(sys.modules, {"faster_whisper.utils": fake_utils}), patch.object(fv, "WhisperModel") as model:
            app.load_model()
        model.assert_called_once_with("/cached/model", device="cpu", compute_type="int8")
        self.assertIn("Checking cache", calls[0][2])
        self.assertIn("Downloading", calls[1][2])
        self.assertEqual(app.model_status, "Ready: base")

    def test_controller_mapping_preserved(self):
        app = self.make_app(); app.start_recording = Mock(); app.send_recording = Mock()
        app.on_controller_press('PADDUP', False)
        app.start_recording.assert_called_once()
        app.state = 'recording'
        with patch.object(fv, 'save_local_config'):
            app.on_controller_press('PADDRIGHT', True)
        self.assertEqual((app.channel, app.prefix), ('trade', '/2 '))
        app.on_controller_press('PADDUP', False)
        app.send_recording.assert_called_once()

    def test_hotbar_mode_does_not_intercept_dpad_start_or_send(self):
        app = self.make_app(); app.hotbar_enabled = True
        app.start_recording = Mock(); app.send_recording = Mock(); app.bridge_signal = Mock()
        app.on_controller_press("PADDUP", False)
        app.start_recording.assert_not_called()
        app.state = "recording"
        app.on_controller_press("PADDUP", False)
        app.send_recording.assert_not_called()
        app.on_controller_press("PADDRIGHT", True)
        self.assertEqual((app.channel, app.prefix), ("general", "/1 "))

    def test_hotbar_explicit_press_and_foreground_guard(self):
        app = self.make_app(); app.hotbar_enabled = True
        app.start_recording = Mock(); app.send_recording = Mock()
        with patch.object(fv, "wow_frontmost", return_value=False):
            app.on_hotbar_press()
        app.start_recording.assert_not_called()
        with patch.object(fv, "wow_frontmost", return_value=True):
            app.on_hotbar_press()
            app.start_recording.assert_called_once()
            app.state = "recording"
            app.on_hotbar_press()
            app.send_recording.assert_called_once()
            app.state = "transcribing"
            app.on_hotbar_press()
            app.send_recording.assert_called_once()

    def test_hotbar_preference_is_persisted_and_busy_guarded(self):
        app = self.make_app()
        with patch.object(fv, "save_local_config") as save:
            app.set_hotbar(True)
            save.assert_called_once_with({"hotbar_enabled": True})
            app.state = "recording"
            with self.assertRaises(RuntimeError):
                app.set_hotbar(False)
        self.assertTrue(app.hotbar_enabled)

    def test_hotbar_delivery_only_types_chat(self):
        app = self.make_app(); app.hotbar_enabled = True; app.type_text = Mock()
        with patch.object(fv.time, "sleep"):
            app.deliver("/g hello")
        app.type_text.assert_called_once_with("/g hello")

    def test_spoken_channels_stick_and_commands_never_send_chat(self):
        app = self.make_app({"hotbar_enabled": True})
        app.model = Mock(); app.deliver = Mock(); app.bridge_signal = Mock()
        def say(text):
            app.state = "transcribing"
            app.active_channel, app.active_prefix = app.channel, app.prefix
            app.model.transcribe.return_value = ([types.SimpleNamespace(text=text)], None)
            app.finish([0.1])
        with patch.object(fv, "wow_frontmost", return_value=True), patch.object(fv, "save_local_config") as save:
            say("Guild, anyone up for a dungeon?")
            app.deliver.assert_called_once_with("/g anyone up for a dungeon?")
            save.assert_called_once_with({"voice_channel": "guild"})
            app.bridge_signal.assert_called_with("idle", "guild")
            app.deliver.reset_mock(); save.reset_mock()
            say("I am ready")
            app.deliver.assert_called_once_with("/g I am ready")
            save.assert_not_called()
            app.deliver.reset_mock()
            say("Switch to party.")
            app.deliver.assert_not_called()
            save.assert_called_once_with({"voice_channel": "party"})
            app.bridge_signal.assert_called_with("idle", "party")
            say("Say.")
            app.deliver.assert_not_called()
            say("Switch to bananas.")
            app.deliver.assert_not_called()
            self.assertEqual((app.channel, app.prefix), ("say", "/s "))
            say("Literal message guild chat is great")
            app.deliver.assert_called_once_with("/s guild chat is great")
        self.assertEqual(app.state, "idle")

    def test_saved_channel_and_bad_config(self):
        app = self.make_app({"voice_channel": "guild"})
        self.assertEqual((app.channel, app.prefix), ("guild", "/g "))
        self.assertEqual(self.make_app({"voice_channel": "/run"}).channel, "general")

    def test_voice_command_does_not_switch_or_send_outside_game(self):
        app = self.make_app({"hotbar_enabled": True})
        app.model = Mock(); app.deliver = Mock(); app.bridge_signal = Mock()
        app.model.transcribe.return_value = ([types.SimpleNamespace(text="guild hello")], None)
        app.args.any_app = True
        with patch.object(fv, "wow_frontmost", return_value=False), patch.object(fv, "save_local_config") as save:
            app.finish([0.1])
            save.assert_not_called()
        app.deliver.assert_not_called()
        self.assertEqual(app.channel, "general")

    def test_idle_channel_bridge_has_distinct_state_keys(self):
        app = self.make_app({"hotbar_enabled": True})
        with patch.object(fv, "wow_frontmost", return_value=True), patch.object(fv.time, "sleep"):
            app.bridge_signal("idle", "guild")
        app.keyboard.press.assert_any_call(fv.Key.up)
        self.assertNotIn(unittest.mock.call(fv.Key.f8), app.keyboard.press.call_args_list)

    def test_bridge_never_emits_os_close_or_secure_attention_shortcuts(self):
        app = self.make_app({"hotbar_enabled": True})
        channels = ("general", "trade", "party", "guild", "say", "reply", "raid", "instance", "channel:3")
        with patch.object(fv, "wow_frontmost", return_value=True), patch.object(fv.time, "sleep"):
            for channel in channels:
                app.bridge_signal("recording", channel)
                app.bridge_signal("idle", channel)
            app.bridge_signal("transcribing")
            app.bridge_signal("idle")
        pressed = [call.args[0] for call in app.keyboard.press.call_args_list]
        self.assertNotIn(fv.Key.alt, pressed)
        self.assertNotIn(fv.Key.f4, pressed)
        self.assertNotIn(fv.Key.delete, pressed)
        self.assertIn(fv.Key.up, pressed)
        self.assertIn(fv.Key.down, pressed)
        self.assertCountEqual(pressed, [call.args[0] for call in app.keyboard.release.call_args_list])

    def test_bridge_focus_change_and_exception_release_modifiers(self):
        app = self.make_app({"hotbar_enabled": True})
        with patch.object(fv, "wow_frontmost", side_effect=[True, False]), patch.object(fv.time, "sleep"):
            app.bridge_signal("idle", "guild")
        self.assertEqual([call.args[0] for call in app.keyboard.press.call_args_list], [fv.Key.ctrl, fv.Key.shift])
        self.assertEqual([call.args[0] for call in app.keyboard.release.call_args_list], [fv.Key.shift, fv.Key.ctrl])
        app.keyboard.reset_mock()
        app.keyboard.press.side_effect = [None, None, RuntimeError("key failed")]
        with patch.object(fv, "wow_frontmost", return_value=True), patch.object(fv.time, "sleep"):
            app.bridge_signal("idle", "guild")
        self.assertEqual([call.args[0] for call in app.keyboard.release.call_args_list], [fv.Key.up, fv.Key.shift, fv.Key.ctrl])

    def test_legacy_bridge_never_emits_outside_wow(self):
        app = self.make_app()
        with patch.object(fv, "wow_frontmost", return_value=False):
            app.bridge_signal("recording", "general")
        app.keyboard.press.assert_not_called()

    def test_shutdown_prevents_transcript_delivery(self):
        app = self.make_app(); app.stopping.set(); app.model = Mock()
        app.model.transcribe.return_value = ([types.SimpleNamespace(text='hello')], None)
        app.deliver = Mock(); app.bridge_signal = Mock()
        app.finish([0.1]); app.deliver.assert_not_called()

    def test_startup_registry_and_legacy_cleanup(self):
        fake = Mock(); fake.HKEY_CURRENT_USER = 1; fake.REG_SZ = 1
        fake.CreateKey.return_value.__enter__ = Mock(return_value='key')
        fake.CreateKey.return_value.__exit__ = Mock(return_value=False)
        with tempfile.TemporaryDirectory() as d:
            startup = Path(d) / 'Microsoft/Windows/Start Menu/Programs/Startup'
            startup.mkdir(parents=True)
            for name in ('ForeverVoice Helper.cmd', 'ForeverVoice Helper.lnk', 'Other.cmd'):
                (startup / name).touch()
            with patch.dict(sys.modules, winreg=fake), patch.object(runtime, 'os', types.SimpleNamespace(name='nt', environ={**os.environ, 'APPDATA': d})):
                runtime.set_startup(True, ['C:\\App Path\\ForeverVoiceHelper.exe'])
                command = fake.SetValueEx.call_args.args[-1]
                self.assertEqual(command, '"C:\\App Path\\ForeverVoiceHelper.exe" --background')
                runtime.set_startup(False)
                fake.DeleteValue.assert_called_once_with('key', 'ForeverVoice')
            self.assertTrue((startup / 'Other.cmd').exists())
            self.assertFalse((startup / 'ForeverVoice Helper.cmd').exists())
            self.assertFalse((startup / 'ForeverVoice Helper.lnk').exists())

    def test_microphone_failure_recovers_state(self):
        app = self.make_app(); app.model = Mock(); app.recorder = Mock()
        app.recorder.start.side_effect = RuntimeError('permission denied')
        reports = []
        with self.assertLogs(level='ERROR'):
            app.test_microphone(reports.append)
        self.assertIn('permission denied', reports[-1])
        self.assertEqual(app.state, 'idle')
        app.recorder.stop.assert_called()

    def test_controller_shutdown_guard(self):
        app = self.make_app(); app.stopping.set(); app.start_recording = Mock()
        app.on_controller_press('PADDUP', False)
        app.start_recording.assert_not_called()

    def test_background_and_windowless_build_paths(self):
        root = HELPER.parent
        self.assertIn('--noconsole', (root / 'build-helper.ps1').read_text())
        self.assertIn('--noconsole', (root / 'build-setup.ps1').read_text())
        self.assertIn('pythonw.exe', (root / 'run-helper.ps1').read_text())

    def test_record_start_failure_closes_stream(self):
        stream = Mock(); stream.start.side_effect = RuntimeError('unavailable')
        with patch.object(fv.sd, 'InputStream', return_value=stream, create=True):
            recorder = fv.Recorder()
            with self.assertRaises(RuntimeError): recorder.start()
            stream.close.assert_called_once()
            self.assertIsNone(recorder.stream)


if __name__ == '__main__':
    unittest.main()

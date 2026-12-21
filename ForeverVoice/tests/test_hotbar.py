"""Hardware-independent tests for the visual signal protocol."""
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "helper"))
from fv_hotbar import PALETTE, decode_marker, HotbarEdges, HotbarWatcher


class MarkerImage:
    def __init__(self, token=(42, 0), widths=(5,), rows=5, bad=False):
        session, press = token
        bits = f"{session:08b}{press}"
        symbols = "RGB" + "W".join(bits) + "C"
        if bad:
            symbols = symbols[:7] + 'B' + symbols[8:]
        line = [(17, 17, 17)] * 6
        for i, symbol in enumerate(symbols):
            line += [PALETTE[symbol]] * widths[i % len(widths)]
        line += [(17, 17, 17)] * 8
        self.width = len(line)
        self.height = rows + 4
        self.data = [[(17, 17, 17)] * self.width] * 2 + [line] * rows + [[(17, 17, 17)] * self.width] * 2
    def convert(self, _):
        return self
    def load(self):
        return self
    def __getitem__(self, xy):
        x, y = xy
        return self.data[y][x]


class HotbarTests(unittest.TestCase):
    def test_decode_all_sessions_and_bits(self):
        for session in range(256):
            for bit in (0, 1):
                self.assertEqual(decode_marker(MarkerImage((session, bit))), (session, bit))

    def test_fractional_ui_scale(self):
        for widths in ((2, 3), (3, 4, 3), (7, 8), (10,)):
            self.assertEqual(decode_marker(MarkerImage((255, 1), widths)), (255, 1))

    def test_bad_or_single_row_marker_rejected(self):
        self.assertIsNone(decode_marker(MarkerImage(bad=True)))
        self.assertIsNone(decode_marker(MarkerImage(rows=1)))

    def test_press_once_and_reset_on_focus_or_new_session(self):
        edges = HotbarEdges()
        for sample, expected in [
            ((9, 10, 0), False), ((9, 10, 1), True), ((9, 10, 1), False),
            ((9, 10, 0), False), ((9, 10, 1), True), (None, False), ((9, 10, 1), False),
            ((9, 11, 0), False), ((9, 11, 1), True), ((11, 11, 0), False)
        ]:
            self.assertEqual(edges.observe(sample), expected)

    def test_opt_out_never_reads_screen(self):
        app = Mock(hotbar_enabled=False)
        read = Mock()
        watcher = HotbarWatcher(app, read)
        watcher.tick()
        read.assert_not_called()
        app.on_hotbar_press.assert_not_called()

    def test_watcher_only_dispatches_edges(self):
        app = Mock(hotbar_enabled=True)
        read = Mock(side_effect=[(8, 12, 0), (8, 12, 1), (8, 12, 1), None, (8, 12, 0)])
        watcher = HotbarWatcher(app, read)
        for _ in range(5):
            watcher.tick()
        app.on_hotbar_press.assert_called_once()

    def test_voice_button_ui_contract(self):
        lua = (Path(__file__).resolve().parents[1] / "addon" / "ForeverVoice" / "ForeverVoice.lua").read_text(encoding="utf-8")
        self.assertIn('button:SetScript("OnDragStart", pickupHotbarMacro)', lua)
        self.assertIn('makeVoicePage(welcome)', lua)
        self.assertIn('makeVoicePage(options)', lua)
        self.assertIn('Settings.RegisterAddOnCategory(category)', lua)
        self.assertIn('InterfaceOptions_AddCategory(options)', lua)
        self.assertIn('if not ForeverVoiceDB.voiceButtonIntroSeen or', lua)
        self.assertIn('ForeverVoiceDB.voiceButtonIntroSeen = true', lua)
        self.assertIn('return isVoiceBody(voiceMacroBody(id))', lua)

    def test_macro_collision_fallback_contract(self):
        lua = (Path(__file__).resolve().parents[1] / "addon" / "ForeverVoice" / "ForeverVoice.lua").read_text(encoding="utf-8")
        self.assertIn('local names = {HOTBAR_MACRO, "ForeverVoice", "FV Voice"}', lua)
        self.assertIn('local index, name = findVoiceMacro()', lua)
        self.assertIn('pcall(CreateMacro, name, textureID, HOTBAR_BODY, false)', lua)
        self.assertNotIn('EditMacro(', lua)

    def test_action_tile_presentation_contract(self):
        lua = (Path(__file__).resolve().parents[1] / "addon" / "ForeverVoice" / "ForeverVoice.lua").read_text(encoding="utf-8")
        self.assertIn('ForeverVoiceDB.hotbarEnabled == true and (state ~= "idle" or not preview)', lua)
        self.assertIn('tile.label:SetText("REC " .. channelInfo(channel).label)', lua)
        self.assertIn('tile.label:SetText("...")', lua)
        self.assertIn('tile.tint:Hide()', lua)
        self.assertIn('frame:GetAttribute("labtype-" .. tostring(labState))', lua)
        tile_code = lua.split('-- Voice tile rendering:', 1)[1].split('local controllerCapture', 1)[0]
        self.assertNotIn('SetAttribute(', tile_code)
        self.assertNotIn('EditMacro(', tile_code)
        self.assertNotIn('SetVertexColor(', tile_code)

    def test_addon_protocol_matches_helper(self):
        lua = (Path(__file__).resolve().parents[1] / "addon" / "ForeverVoice" / "ForeverVoice.lua").read_text(encoding="utf-8")
        self.assertIn('local HOTBAR_BODY = "/fv voice"', lua)
        self.assertIn('for i = 1, 21 do', lua)
        self.assertIn('hotbarSequence = 1', lua)
        self.assertIn('C_Timer.After(0.40', lua)
        self.assertIn('for bit = 7, 0, -1 do', lua)
        self.assertIn('hotbarMarker:SetShown(ForeverVoiceDB.hotbarEnabled == true)', lua)


if __name__ == "__main__":
    unittest.main()

import sys
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "helper"))
from fv_voice import channel_prefix, parse_voice_command, VoiceIntent


class VoiceCommands(unittest.TestCase):
    def test_named_channels(self):
        for channel in ("guild", "party", "say", "general", "trade", "reply", "raid", "instance"):
            with self.subTest(channel=channel):
                self.assertEqual(parse_voice_command(f"{channel.title()}, hello there"), VoiceIntent(channel, "hello there"))
                self.assertEqual(parse_voice_command(f"{channel} Hello there"), VoiceIntent(channel, "Hello there"))
                self.assertEqual(parse_voice_command(f"{channel.upper()}!"), VoiceIntent(channel, ""))
                self.assertEqual(parse_voice_command(f"Switch to {channel}."), VoiceIntent(channel, ""))

    def test_aliases_and_punctuation(self):
        self.assertEqual(parse_voice_command("Guild chat: Hello."), VoiceIntent("guild", "Hello."))
        self.assertEqual(parse_voice_command("Reply to last whisper — yes"), VoiceIntent("reply", "yes"))
        self.assertEqual(parse_voice_command("Party. Ready?"), VoiceIntent("party", "Ready?"))
        self.assertEqual(parse_voice_command("  SAY  "), VoiceIntent("say", ""))

    def test_only_leading_whole_words(self):
        for text in ("I joined a guild", "Guildmates are great", "Saying hello", "partying today", "I say hello"):
            self.assertEqual(parse_voice_command(text), VoiceIntent(None, text))

    def test_literal_escape(self):
        self.assertEqual(parse_voice_command("Literal message, Guild chat is busy"), VoiceIntent(None, "Guild chat is busy"))
        self.assertEqual(parse_voice_command("Literal message switch to guild"), VoiceIntent(None, "switch to guild"))
        self.assertEqual(parse_voice_command("Literal message."), VoiceIntent(None, ""))

    def test_invalid_switch_cannot_send(self):
        for text in ("Switch to", "Switch to banana", "Switch to guild hello", "Switch to channel 100", "Channel 0 hi"):
            intent = parse_voice_command(text)
            self.assertTrue(intent.error, text)
            self.assertEqual(intent.message, "")
            self.assertIsNone(intent.channel)

    def test_numbered_channels(self):
        for text, dest, message in (
            ("Channel three, hi", "channel:3", "hi"),
            ("Channel 4 hi", "channel:4", "hi"),
            ("Switch to channel twenty-one", "channel:21", ""),
            ("Channel ninety nine, hi", "channel:99", "hi"),
            ("Channel 1 hi", "general", "hi"), ("Channel two hi", "trade", "hi"),
        ):
            self.assertEqual(parse_voice_command(text), VoiceIntent(dest, message))
        self.assertEqual(channel_prefix("channel:3"), "/3 ")
        self.assertIsNone(channel_prefix("channel:0"))
        self.assertIsNone(channel_prefix("channel:3 /g"))
        self.assertIsNone(channel_prefix(123))

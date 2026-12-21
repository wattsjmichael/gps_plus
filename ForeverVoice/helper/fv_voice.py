"""Parse only leading, explicit spoken channel commands; no network or model calls."""
import re
from dataclasses import dataclass

PREFIXES = {
    "general": "/1 ", "trade": "/2 ", "party": "/p ", "guild": "/g ",
    "say": "/s ", "reply": "/r ", "raid": "/raid ", "instance": "/i ",
}
ALIASES = {
    "general": "general", "general chat": "general",
    "trade": "trade", "trade chat": "trade",
    "party": "party", "party chat": "party",
    "guild": "guild", "guild chat": "guild",
    "say": "say", "say chat": "say",
    "reply": "reply", "reply to last whisper": "reply",
    "raid": "raid", "raid chat": "raid",
    "instance": "instance", "instance chat": "instance",
}
NUMBER_WORDS = {word: i for i, word in enumerate(
    "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen twenty".split())}
TENS = {word: i * 10 for i, word in enumerate(
    "zero ten twenty thirty forty fifty sixty seventy eighty ninety".split()) if i >= 2}
UNITS = "|".join(word for word, n in NUMBER_WORDS.items() if 1 <= n <= 9)
NUMBER = rf"[0-9]+|(?:{'|'.join(TENS)})(?:[-\s]+(?:{UNITS}))?|{'|'.join(NUMBER_WORDS)}"
# A bounded first token, optionally followed by punctuation Whisper commonly emits.
SEPARATORS = r"[\s,.:;!?—–-]"
NAME = "|".join(re.escape(alias) for alias in sorted(ALIASES, key=len, reverse=True))
DESTINATION = re.compile(rf"^({NAME}|channel\s+(?:{NUMBER}))(?=$|{SEPARATORS})", re.I)
SWITCH = re.compile(r"^switch\s+to(?=$|\s|[,.:;!?—–-])", re.I)
LITERAL = re.compile(r"^literal\s+message(?=$|\s|[,.:;!?—–-])", re.I)


@dataclass(frozen=True)
class VoiceIntent:
    channel: str | None
    message: str
    error: str | None = None


def channel_prefix(name):
    if not isinstance(name, str):
        return None
    if name in PREFIXES:
        return PREFIXES[name]
    match = re.fullmatch(r"channel:([1-9][0-9]?)", name)
    return f"/{match.group(1)} " if match else None


def channel_name(name):
    return name.replace("channel:", "Channel ").title() if isinstance(name, str) else "General"


def remainder(text):
    return text.lstrip(" \t\r\n,.:;!?—–-")


def parse_voice_command(text):
    """A channel alone switches silently. A leading channel + message sends it.
    An explicit 'switch to' phrase must contain a valid destination only.
    'literal message' safely escapes a message that starts with a command word.
    """
    text = text.strip()
    literal = LITERAL.match(text)
    if literal:
        return VoiceIntent(None, remainder(text[literal.end():]))
    switch = SWITCH.match(text)
    candidate = remainder(text[switch.end():]) if switch else text
    match = DESTINATION.match(candidate)
    if not match:
        if switch:
            return VoiceIntent(None, "", "Unknown voice channel")
        return VoiceIntent(None, text)
    name = re.sub(r"\s+", " ", match.group(1).lower())
    if name.startswith("channel "):
        token = name.removeprefix("channel ").strip()
        if token.isdigit():
            n = int(token) if len(token) <= 2 else 0
        else:
            parts = re.split(r"[-\s]+", token)
            n = TENS.get(parts[0], NUMBER_WORDS.get(parts[0], 0))
            if len(parts) == 2:
                n += NUMBER_WORDS.get(parts[1], 0)
        if not 1 <= n <= 99:
            return VoiceIntent(None, "", "Channel number must be 1–99")
        dest = {1: "general", 2: "trade"}.get(n, f"channel:{n}")
    else:
        dest = ALIASES[name]
    body = remainder(candidate[match.end():])
    if switch and body:
        return VoiceIntent(None, "", "Say 'switch to' followed by a channel only")
    return VoiceIntent(dest, body)

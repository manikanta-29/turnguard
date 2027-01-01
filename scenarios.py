"""Expected actions are explicit, independent of the assistant implementation."""
from dataclasses import dataclass
from math import sin, tau
from struct import pack


@dataclass(frozen=True)
class Case:
    name: str
    events: tuple
    actions: tuple
    visits: tuple = ()


def frame(amplitude):
    return pack("<320h", *(round(amplitude*sin(tau*440*i/16000)) for i in range(320)))


def final(key, text):
    return dict(kind="final", id=key, text=text)


def result(key, available=True):
    return dict(kind="result", id=key, available=available)


book = final("a", "book 09:00")
other = final("b", "book 11:00")
human = final("h", "Actually, please get reception")
yes = result("a")
timeout = dict(kind="timeout", id="a")
voice = frame(3000)
noise = frame(90)

CASES = (
    Case("Happy path", (book, yes), ("lookup", "confirmed"), ("09:00",)),
    Case("Unavailable", (book, result("a", False)), ("lookup", "unavailable")),
    Case("Late after transfer", (book, human, yes), ("lookup", "handoff", "ignored")),
    Case("Staff takes control", (human, book, yes), ("handoff", "staff_only", "ignored")),
    Case("Caller withdraws", (book, final("b", "stop"), yes), ("lookup", "withdrawn", "ignored")),
    Case("Timeout then success", (book, timeout, yes), ("lookup", "retry", "ignored")),
    Case("Reordered callbacks", (book, other, result("b"), yes),
         ("lookup", "lookup", "confirmed", "ignored"), ("11:00",)),
    Case("Duplicate response", (book, yes, yes), ("lookup", "confirmed", "ignored"), ("09:00",)),
    Case("Duplicate turn", (book, book, yes), ("lookup", "duplicate", "confirmed"), ("09:00",)),
    Case("Conflicting retry", (book, final("a","book 11:00"), yes),
         ("lookup", "conflict", "confirmed"), ("09:00",)),
    Case("Unknown callback", (result("z"),), ("ignored",)),
    Case("Partial transcript", (dict(kind="partial", text="book 09:00"), yes), ("listening", "ignored")),
    Case("Ambiguous correction", (book, final("b","maybe tomorrow"), yes),
         ("lookup", "clarify", "ignored")),
    Case("Negated booking", (final("a", "do not book 09:00"), yes), ("withdrawn", "ignored")),
    Case("Sustained interruption", (book, voice, voice, yes),
         ("lookup", "listening", "stop_audio", "ignored")),
    Case("Noise floor", (book, noise, noise, yes),
         ("lookup", "listening", "listening", "confirmed"), ("09:00",)),
    Case("Separated spikes", (book, voice, noise, voice, yes),
         ("lookup", "listening", "listening", "listening", "confirmed"), ("09:00",)),
    Case("Same slot twice", (book, yes, final("b","book 09:00"), result("b")),
         ("lookup", "confirmed", "lookup", "already_booked"), ("09:00",)),
    Case("Stale timeout", (book, other, timeout, result("b")),
         ("lookup", "lookup", "ignored", "confirmed"), ("11:00",)),
    Case("Bad audio length", (b"bad",), ("invalid",)),
    Case("Invalid availability", (book, result("a", "false"), timeout), ("lookup", "invalid", "retry")),
    Case("Delayed negative", (book, human, result("a", False)), ("lookup", "handoff", "ignored")),
)

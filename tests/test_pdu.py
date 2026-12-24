"""The format of the messages, against examples made elsewhere and against itself."""

from datetime import UTC, datetime

import pytest

from custom_components.sms import pdu
from custom_components.sms.pdu import Incoming, PduError, Report, decode, encode, simplify

from .common import ALEX, deliver, report, sent


def test_a_known_message_is_read() -> None:
    # The example every description of the format gives.
    message = decode("07911326040000F0040B911346610089F60000208062917314080CC8F71D14969741F977FD07")
    assert isinstance(message, Incoming)
    assert (message.sender, message.text) == ("+31641600986", "How are you?")
    assert message.sent_at == datetime(2002, 8, 26, 19, 37, 41, tzinfo=UTC)


def test_a_known_message_is_written() -> None:
    ((hexadecimal, length),) = encode("+46708251358", "hellohello", 0)
    assert hexadecimal == "0031000B916407281553F80000A70AE8329BFD4697D9EC37"
    assert length == len(hexadecimal) // 2 - 1


@pytest.mark.parametrize(
    "text",
    ["Leak!", "Été à 19,4 {ok} [€]", "x" * 160, "€" * 80, "Привет, дом", "🏠 ok", "@", "ab" * 80 + "c", "€x" * 200],
)
def test_what_is_written_can_be_read(text: str) -> None:
    parts = encode(ALEX, text, 7)
    assert all(number == ALEX for number, _ in (sent(p) for p, _ in parts))
    assert "".join(sent(p)[1] for p, _ in parts) == simplify(text)


def test_long_messages_are_cut_at_the_right_place() -> None:
    assert [len(encode(ALEX, "x" * n, 1)) for n in (160, 161, 306, 307)] == [1, 2, 2, 3]
    assert [len(encode(ALEX, "ж" * n, 1)) for n in (70, 71)] == [1, 2]
    # Neither an escaped sign nor an emoji is cut in two.
    for text in ("x" * 152 + "€" * 10, "ж" * 66 + "🏠" * 5):
        assert "".join(sent(p)[1] for p, _ in encode(ALEX, text, 1)) == text
    with pytest.raises(PduError):
        encode(ALEX, "x" * 2000, 1)


def test_accents_no_phone_letter_has_are_dropped() -> None:
    assert simplify("Fenêtre ouverte… l’eau à 19°") == "Fenetre ouverte... l'eau à 19o"
    assert simplify("Fenêtre 🏠") == "Fenêtre 🏠"
    assert len(encode(ALEX, "ê" * 100, 1)) == 1


def test_a_part_of_a_long_message() -> None:
    message = decode(deliver(ALEX, "one", part=(42, 2, 1)))
    assert isinstance(message, Incoming)
    assert (message.text, message.reference, message.parts, message.part) == ("one", 42, 2, 1)


def test_a_sender_with_a_name() -> None:
    name = pdu._pack([pdu.GSM.index(c) for c in "INFO"]).hex()
    message = decode(f"000407D0{name}0000" + "62216041000000" + "02" + "C834")
    assert isinstance(message, Incoming)
    assert (message.sender, message.text) == ("INFO", "Hi")


def test_reports() -> None:
    assert decode(report(9)) == Report(9, True, False)
    assert decode(report(9, 0x30)) == Report(9, False, True)
    assert decode(report(9, 0x46)) == Report(9, False, False)


@pytest.mark.parametrize("bad", ["", "zz", "00", "0004", "07911326", "0004FF"])
def test_what_cannot_be_read_says_so(bad: str) -> None:
    with pytest.raises(PduError):
        decode(bad)

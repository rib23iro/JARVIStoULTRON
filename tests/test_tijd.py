from datetime import datetime

import pytest

from kern.tijd import vind_tijd

NU = datetime(2026, 12, 25, 15, 0)  # een vrijdag


@pytest.mark.parametrize("tekst, verwacht", [
    ("at five", "25 17:00"), ("at 5", "25 17:00"), ("at 5 p.m.", "25 17:00"), ("at 5:30", "25 17:30"),
    ("at 17:45", "25 17:45"), ("5pm", "25 17:00"), ("at 2", "26 14:00"), ("at 9 am", "26 09:00"),
    ("at half past five", "25 17:30"), ("at quarter to six", "25 17:45"), ("at ten past six", "25 18:10"),
    ("at five thirty", "25 17:30"), ("at eight o'clock", "25 20:00"), ("at noon", "26 12:00"),
    ("at midnight", "26 00:00"), ("in ten minutes", "25 15:10"), ("in 20 minutes", "25 15:20"),
    ("in twenty-five minutes", "25 15:25"), ("in half an hour", "25 15:30"), ("in an hour", "25 16:00"),
    ("in an hour and a half", "25 16:30"), ("in 2 hours and 15 minutes", "25 17:15"),
    ("in a quarter of an hour", "25 15:15"), ("in two days", "27 15:00"), ("in two days at 9", "27 09:00"),
    ("tomorrow", "26 09:00"), ("tomorrow at nine", "26 09:00"), ("tomorrow at 3", "26 15:00"),
    ("at seven tomorrow evening", "26 19:00"), ("tomorrow morning at 8", "26 08:00"), ("tonight", "25 20:00"),
    ("tonight at 11", "25 23:00"), ("this evening at 7", "25 19:00"), ("at 7 in the evening", "25 19:00"),
    ("at 6 in the morning", "26 06:00"), ("on Monday at 10", "28 10:00"), ("on Friday at 6", "25 18:00"),
    ("Friday at 8 pm", "25 20:00"), ("on Friday at 2 pm", "1 14:00"), ("next Friday at 4 pm", "1 16:00"),
    ("on January 3rd at 10", "3 10:00"), ("on 3 January", "3 09:00"), ("the day after tomorrow", "27 09:00"),
    ("om vijf uur", "25 17:00"), ("over tien minuten", "25 15:10"), ("om half zes", "25 17:30"),
    ("om half 6", "25 17:30"), ("om kwart voor zes", "25 17:45"), ("morgen om 9 uur", "26 09:00"),
    ("over een half uur", "25 15:30"), ("over een kwartier", "25 15:15"), ("vanavond om 8 uur", "25 20:00"),
    ("morgenochtend", "26 09:00"), ("overmorgen om 10 uur", "27 10:00"), ("om 16.30 uur", "25 16:30"),
])
def test_tijden(tekst, verwacht):
    moment, rest = vind_tijd(f"call Sam {tekst}", NU)
    assert moment is not None
    assert f"{moment.day} {moment:%H:%M}" == verwacht
    assert " ".join(rest.replace("\x00", " ").split()) == "call Sam"


@pytest.mark.parametrize("tekst", [
    "call Sam", "buy 5 apples", "I have two brothers", "spend at 5 euros", "meet three people", "",
])
def test_geen_tijd(tekst):
    assert vind_tijd(tekst, NU) == (None, tekst)


def test_voorbije_en_onmogelijke_tijd():
    assert vind_tijd("today at 9 am", NU)[0] < NU
    assert vind_tijd("on 31 February", NU)[0] is None
    assert vind_tijd("at 99:99", NU)[0] is None

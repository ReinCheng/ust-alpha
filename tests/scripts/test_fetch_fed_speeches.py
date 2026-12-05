from datetime import date

import pytest
from scripts.fetch_fed_speeches import (
    Item,
    blackout_start,
    finish_time,
    parse_feed_time,
    role_of,
    to_et,
)


def test_feed_time_is_parsed_with_and_without_a_clock() -> None:
    assert parse_feed_time("11/20/2026 12:15:00 PM") == ("2026-11-20", "12:15")
    assert parse_feed_time("11/28/2006") == ("2006-11-28", "")
    with pytest.raises(ValueError, match="unparsed"):
        parse_feed_time("2026-11-20")


@pytest.mark.parametrize(
    ("speaker", "role"),
    [
        ("Chairman Ben S. Bernanke", "Chair"),
        ("Chiarman Ben S. Bernanke", "Chair"),
        ("Chair Pro Tempore Jerome H. Powell", "Chair"),
        ("Vice Chairman Stanley Fischer", "Vice Chair"),
        ("Vice Chairman for Supervision Randal K. Quarles", "Vice Chair for Supervision"),
        ("Governor Lisa D. Cook", "Governor"),
        ("Scott G. Alvarez, General Counsel", "Staff"),
    ],
)
def test_role_is_the_title_at_the_time(speaker: str, role: str) -> None:
    assert role_of(speaker) == role


def test_zones_shift_to_new_york_clock() -> None:
    assert to_et("08:00", "MDT", "2016-08-26") == "10:00"
    assert to_et("12:15", "EST", "2026-11-20") == "12:15"
    assert to_et("14:00", "GMT", "2015-01-12") == "09:00"
    assert to_et("08:00", "MST", "2019-07-10") == "10:00"  # Denver wall clock on that date
    assert to_et("19:30", "EST", "2011-03-24") == "19:30"  # an EST slip after the DST switch
    assert to_et("23:30", "PT", "2019-07-10") == ""  # the next day in New York
    assert to_et("12:00", "", "2019-07-10") == ""


def test_blackout_starts_on_the_second_saturday_before_the_meeting() -> None:
    # Meeting of 2018-12-18/19 (Tuesday): blackout from Saturday 2018-12-08.
    assert blackout_start(date(2018, 12, 18)) == date(2018, 12, 8)
    # A meeting starting on a Sunday still goes back two Saturdays.
    assert blackout_start(date(2020, 3, 15)) == date(2020, 3, 7)
    # Before 2017-01-31: the Tuesday of the week before (2016-06-14 meeting: from 2016-06-07).
    assert blackout_start(date(2016, 6, 14)) == date(2016, 6, 7)
    assert blackout_start(date(2014, 1, 28)) == date(2014, 1, 21)


def _item(feed: str) -> Item:
    return Item(
        kind="speech",
        date="2018-11-28",
        time_feed_et=feed,
        role="Chair",
        speaker="Chairman Jerome H. Powell",
        title="t",
        venue="v",
        url="/u.htm",
        prerecorded=False,
    )


def test_pdf_time_with_zone_wins_and_is_stamped_in_utc() -> None:
    it = _item("12:00")
    it.time_pdf, it.tz_pdf = "12:00", "EST"
    finish_time(it)
    assert (it.time_et, it.time_source, it.time_flag) == ("12:00", "pdf", "agree")
    assert it.ts_utc == "2018-11-28T17:00:00+00:00"
    it = _item("")
    finish_time(it)
    assert (it.time_usable, it.time_flag, it.ts_utc) == (False, "no_time", "")

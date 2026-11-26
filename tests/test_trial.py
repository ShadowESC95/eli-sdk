"""The local trial: seven days from first use, and none of the simple ways round it work."""
import json
from datetime import datetime, timedelta, timezone

import pytest

from eli_sdk.trial import LocalTrial, default_locations

START = datetime(2026, 11, 1, 9, 0, tzinfo=timezone.utc)
MACHINE = "f" * 64


class Clock:
    def __init__(self, now):
        self.now = now

    def __call__(self):
        return self.now


@pytest.fixture()
def places(tmp_path):
    return [tmp_path / "a", tmp_path / "b" / "deep", tmp_path / "c"]


def trial(places, clock, **kw):
    return LocalTrial("legal", locations=places, machine=kw.pop("machine", MACHINE), clock=clock, **kw)


def test_it_starts_on_first_use_and_lasts_seven_days(places):
    clock = Clock(START)
    t = trial(places, clock)
    assert t.status().state == "available"
    got = t.start()
    assert got.active and got.reference.startswith("TRIAL-")
    assert all(p.is_file() for p in t.paths()), "mirrored to every place"
    clock.now = START + timedelta(days=6, hours=23)
    assert t.touch().active
    clock.now = START + timedelta(days=7, minutes=1)
    ended = t.touch()
    assert ended.state == "ended" and ended.final and "ended on 2026-11-08" in ended.why
    assert t.start().state == "ended", "starting again does not restart it"


def test_deleting_some_copies_changes_nothing_and_they_come_back(places):
    clock = Clock(START)
    t = trial(places, clock)
    t.start()
    for p in t.paths()[:2]:
        p.unlink()
    clock.now = START + timedelta(days=1)
    assert t.touch().active
    assert all(p.is_file() for p in t.paths())
    first = json.loads(t.paths()[0].read_text())
    assert first["started_at"] == "2026-11-01T09:00:00+00:00", "the original start, not a new one"


def test_deleting_every_copy_does_not_start_another_once_the_product_has_been_used(places):
    clock = Clock(START)
    used = {"yes": False}
    t = trial(places, clock, used_before=lambda: used["yes"])
    t.start()
    used["yes"] = True  # its cases, its database
    for p in t.paths():
        p.unlink()
    got = t.start()
    assert got.state == "ended" and "used on this machine before" in got.why


def test_an_edited_copy_ends_the_trial(places):
    clock = Clock(START)
    t = trial(places, clock)
    t.start()
    path = t.paths()[1]
    raw = json.loads(path.read_text())
    raw["ends_at"] = "2099-01-01T00:00:00+00:00"
    path.write_text(json.dumps(raw))
    got = t.touch()
    assert got.state == "ended" and "altered" in got.why
    path.unlink()
    assert t.touch().state == "ended", "and stays ended once the altered copy is removed"


def test_a_copy_from_another_machine_is_not_honoured(places, tmp_path):
    clock = Clock(START)
    trial(places, clock, machine="a" * 64).start()
    other = trial(places, clock, machine="b" * 64)
    assert other.status().state == "ended", "copied records end the trial rather than open one"


def test_setting_the_clock_back_stops_the_trial_until_it_is_right(places):
    clock = Clock(START)
    t = trial(places, clock)
    t.start()
    clock.now = START + timedelta(days=5)
    t.touch()
    clock.now = START + timedelta(days=2)  # set back three days
    behind = t.touch()
    assert behind.state == "ended" and not behind.final and "clock" in behind.why
    clock.now = START + timedelta(days=5, hours=1)
    assert t.touch().active, "a clock put right again goes on"
    clock.now = START + timedelta(days=8)
    t.touch()
    clock.now = START + timedelta(days=3)
    assert t.touch().state == "ended", "once past the end, no clock brings it back"


def test_environment_variables_do_not_move_the_record(monkeypatch, tmp_path):
    before = default_locations()
    for name in ("HOME", "XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_STATE_HOME", "APPDATA",
                 "LOCALAPPDATA", "USERPROFILE", "ELI_KEYS_DIR"):
        monkeypatch.setenv(name, str(tmp_path / "elsewhere"))
    assert default_locations() == before

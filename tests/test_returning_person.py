"""R-F: returning person at the Main Gate (counts night-hour visits across the day)."""
from alerts import AlertEngine, CONFIG, is_night
from models import Frame
from pipeline import extract_objects


def run(specs):
    """Feed (frame_id, time, location, description) tuples to a fresh engine.
    Returns the alerts raised, in order."""
    engine = AlertEngine()
    alerts = []
    for fid, t, loc, desc in specs:
        h, m = map(int, t.split(":"))
        frame = Frame(frame_id=fid, time=t, minutes=h * 60 + m, location=loc,
                      altitude_m=20.0, x=1.0, y=1.0, description=desc)
        alert = engine.process(frame, extract_objects(desc))
        if alert:
            alerts.append(alert)
    return alerts


def rf(alerts):
    return [a for a in alerts if a.rule == "R-F"]


def test_rf_fires_for_two_visits_in_the_same_night():
    """R-F: 21:30 and 23:00 at Main Gate raise one HIGH returning-person alert"""
    alerts = run([
        (1, "21:30", "Main Gate", "A person stands near the Main Gate."),
        (2, "23:00", "Main Gate", "A person walks near the Main Gate."),
    ])
    assert len(rf(alerts)) == 1
    assert rf(alerts)[0].severity == "HIGH"
    assert "2 night-hour visits" in rf(alerts)[0].message
    assert "21:30" in rf(alerts)[0].message


def test_rf_fires_for_visits_on_both_sides_of_midnight():
    """R-F (design choice A): 00:01 and 21:00 count as two night-hour visits today"""
    alerts = run([
        (1, "00:01", "Main Gate", "A person is standing near the closed Main Gate."),
        (2, "21:00", "Main Gate", "A person is at the Main Gate."),
    ])
    assert len(rf(alerts)) == 1
    assert "2 night-hour visits" in rf(alerts)[0].message
    assert "00:01" in rf(alerts)[0].message


def test_rf_does_not_fire_for_a_single_night_visit():
    """R-F: one night visit is not a returning person"""
    alerts = run([(1, "22:00", "Main Gate", "A person stands near the Main Gate.")])
    assert rf(alerts) == []


def test_rf_ignores_daytime_visits():
    """R-F: person visits at 12:00 and 14:00 are outside night hours, so no R-F"""
    assert not is_night("12:00", CONFIG["night_start"], CONFIG["night_end"])
    alerts = run([
        (1, "12:00", "Main Gate", "A person stands near the Main Gate."),
        (2, "14:00", "Main Gate", "A person walks near the Main Gate."),
    ])
    assert rf(alerts) == []


def test_rf_does_not_pair_a_gate_visit_with_a_garage_visit():
    """R-F: a night visit at the Garage does not pair with one at the Main Gate"""
    alerts = run([
        (1, "22:00", "Main Gate", "A person stands near the Main Gate."),
        (2, "23:00", "Garage", "A person walks near the Garage."),
    ])
    assert rf(alerts) == []
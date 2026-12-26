import sqlite3
from datetime import date

import pytest

from tracker import db


@pytest.fixture
def db_path(tmp_path):
    path = tmp_path / "tracker.db"
    db.init_db(path)
    return path


def test_init_db_can_run_twice(db_path):
    entry_id = db.add_body_weight_entry("2026-12-25", 75.0, db_path=db_path)

    db.init_db(db_path)

    assert [entry["id"] for entry in db.list_body_weight_entries(db_path)] == [entry_id]


def test_body_weight_entries_can_be_listed_edited_and_deleted(db_path):
    first = db.add_body_weight_entry("2026-12-25", 75.0, "Morning", db_path)
    older = db.add_body_weight_entry("2026-12-24", 76.0, db_path=db_path)
    same_day = db.add_body_weight_entry("2026-12-25", 74.5, db_path=db_path)

    assert [entry["id"] for entry in db.list_body_weight_entries(db_path)] == [
        same_day, first, older
    ]
    assert db.edit_body_weight_entry(first, weight_kg=74.25, db_path=db_path)
    entries = {row["id"]: row for row in db.list_body_weight_entries(db_path)}
    assert (entries[first]["weight_kg"], entries[first]["note"]) == (74.25, "Morning")

    assert db.edit_body_weight_entry(first, note=None, db_path=db_path)
    entries = {row["id"]: row for row in db.list_body_weight_entries(db_path)}
    assert entries[first]["note"] is None
    assert db.delete_body_weight_entry(first, db_path)
    assert not db.delete_body_weight_entry(first, db_path)
    assert not db.edit_body_weight_entry(first, weight_kg=80, db_path=db_path)


def test_exercise_catalog_allows_shared_categories(db_path):
    squat = db.add_exercise("Squat", "Legs", db_path)
    lunge = db.add_exercise("Lunge", "Legs", db_path)
    with pytest.raises(sqlite3.IntegrityError):
        db.add_exercise("Squat", "Other", db_path)

    assert [exercise["id"] for exercise in db.list_exercises(db_path)] == [lunge, squat]
    assert db.edit_exercise(lunge, name="Step-up", db_path=db_path)
    assert [exercise["name"] for exercise in db.list_exercises(db_path)] == ["Squat", "Step-up"]
    assert db.delete_exercise(lunge, db_path)
    assert not db.delete_exercise(lunge, db_path)
    assert not db.edit_exercise(lunge, category="Legs", db_path=db_path)


def test_workout_sessions_have_unique_ids_and_list_by_date(db_path):
    first = db.start_workout("2026-12-25", "Morning", db_path)
    older = db.start_workout("2026-12-24", db_path=db_path)
    same_day = db.start_workout("2026-12-25", db_path=db_path)

    assert [session["id"] for session in db.list_workout_sessions(db_path)] == [
        same_day, first, older
    ]
    assert tuple(db.get_workout_session(first, db_path)) == (first, "2026-12-25", "Morning")
    assert db.get_workout_session(same_day + 1, db_path) is None


@pytest.mark.parametrize("workout_date", ["2026-02-30", "20261225"])
def test_start_workout_rejects_invalid_dates(db_path, workout_date):
    with pytest.raises(ValueError, match="YYYY-MM-DD"):
        db.start_workout(workout_date, db_path=db_path)

    assert db.list_workout_sessions(db_path) == []


def test_workout_details_show_sets_only_for_selected_session(db_path):
    session = db.start_workout("2026-12-25", db_path=db_path)
    other = db.start_workout("2026-12-24", db_path=db_path)
    squat = db.add_exercise("Squat", "Legs", db_path)
    lunge = db.add_exercise("Lunge", "Legs", db_path)

    assert db.get_workout_details(session, db_path)[0]["set_id"] is None
    assert db.get_workout_details(other + 1, db_path) == []

    assert db.log_workout_sets(session, squat, [(8, 60.0), (6, 65.5)], db_path) == 2
    db.log_workout_sets(session, lunge, [(10, None)], db_path)
    db.log_workout_sets(other, squat, [(3, 90.0)], db_path)

    details = db.get_workout_details(session, db_path)
    assert [(row["exercise_name"], row["reps"], row["weight"]) for row in details] == [
        ("Squat", 8, 60.0), ("Squat", 6, 65.5), ("Lunge", 10, None)
    ]
    with pytest.raises(sqlite3.IntegrityError):
        db.delete_exercise(squat, db_path)


def test_log_workout_sets_leaves_no_partial_batch_with_invalid_reps(db_path):
    session = db.start_workout("2026-12-25", db_path=db_path)
    squat = db.add_exercise("Squat", "Legs", db_path)

    with pytest.raises(ValueError, match="Reps"):
        db.log_workout_sets(session, squat, [(8, 60), (0, 70)], db_path)
    with pytest.raises(sqlite3.IntegrityError):
        db.log_workout_sets(session, squat + 1, [(8, 60)], db_path)

    assert db.get_workout_details(session, db_path)[0]["set_id"] is None


def test_exercise_weight_record_prefers_weight_then_reps_then_date(db_path):
    bench = db.add_exercise("Bench Press", "Push", db_path)
    pushup = db.add_exercise("Push-up", "Push", db_path)
    older = db.start_workout("2026-12-24", db_path=db_path)
    latest = db.start_workout("2026-12-25", db_path=db_path)
    db.log_workout_sets(older, bench, [(20, 60), (5, 80)], db_path)
    db.log_workout_sets(latest, bench, [(4, 80), (5, 80), (30, None)], db_path)
    db.log_workout_sets(latest, pushup, [(10, None)], db_path)

    record = db.get_exercise_weight_record("bench press", db_path)
    assert (record["weight"], record["reps"], record["session_id"]) == (80.0, 5, latest)
    assert db.get_exercise_weight_record("Push-up", db_path)["weight"] is None
    assert db.get_exercise_weight_record("Unknown", db_path) is None


def test_exercise_weekly_volume_sums_sets_within_inclusive_dates(db_path):
    bench = db.add_exercise("Bench Press", "Push", db_path)
    pushup = db.add_exercise("Push-up", "Push", db_path)
    for workout_date, sets in [
        ("2025-12-27", [(8, 100)]),
        ("2025-12-28", [(8, 60), (8, 60)]),
        ("2026-01-03", [(6, 65.5), (20, None)]),
        ("2026-01-04", [(8, 100)]),
    ]:
        session = db.start_workout(workout_date, db_path=db_path)
        db.log_workout_sets(session, bench, sets, db_path)
        db.log_workout_sets(session, pushup, [(10, None)], db_path)

    end_date = date(2026, 1, 3)
    assert db.get_exercise_weekly_volume("Bench Press", db_path, end_date=end_date) == 1353
    assert db.get_exercise_weekly_volume("Push-up", db_path, end_date=end_date) == 0
    assert db.get_exercise_weekly_volume("Unknown", db_path, end_date=end_date) is None


def test_body_weight_trend_averages_days_with_entries(db_path):
    for logged_date, weight in [
        ("2025-12-27", 100),
        ("2025-12-28", 70),
        ("2025-12-28", 74),
        ("2026-01-03", 84),
        ("2026-01-04", 100),
    ]:
        db.add_body_weight_entry(logged_date, weight, db_path=db_path)

    assert db.get_body_weight_trend(db_path, end_date=date(2026, 1, 3)) == 78
    assert db.get_body_weight_trend(db_path, end_date=date(2026, 1, 11)) is None


def test_exercise_history_keeps_workouts_separate_and_sorts_by_date(db_path):
    squat = db.add_exercise("Squat", "Legs", db_path)
    bench = db.add_exercise("Bench Press", "Push", db_path)
    latest = db.start_workout("2026-12-26", db_path=db_path)
    older = db.start_workout("2026-12-25", db_path=db_path)
    same_day = db.start_workout("2026-12-26", db_path=db_path)
    db.log_workout_sets(latest, squat, [(8, 60), (6, 65)], db_path)
    db.log_workout_sets(older, squat, [(10, 55)], db_path)
    db.log_workout_sets(same_day, squat, [(9, None)], db_path)

    history = db.get_exercise_history("  squat  ", db_path)
    assert [row["session_id"] for row in history] == [same_day, latest, latest, older]
    assert [row["reps"] for row in history] == [9, 8, 6, 10]
    assert db.get_exercise_history("Bench Press", db_path)[0]["exercise_id"] == bench
    assert db.get_exercise_history("Bench Press", db_path)[0]["set_id"] is None
    assert db.get_exercise_history("Unknown", db_path) == []


def test_edit_workout_set_preserves_omitted_fields_and_supports_bodyweight(db_path):
    squat = db.add_exercise("Squat", "Legs", db_path)
    session = db.start_workout("2026-12-26", db_path=db_path)
    db.log_workout_sets(session, squat, [(8, 60)], db_path)
    set_id = db.get_workout_details(session, db_path)[0]["set_id"]

    assert db.edit_workout_set(set_id, reps=10, db_path=db_path)
    row = db.get_workout_details(session, db_path)[0]
    assert (row["reps"], row["weight"]) == (10, 60)

    with pytest.raises(ValueError, match="Weight"):
        db.edit_workout_set(set_id, reps=6, weight_kg=float("inf"), db_path=db_path)
    with pytest.raises(ValueError, match="Reps"):
        db.edit_workout_set(set_id, reps=0, db_path=db_path)

    assert db.edit_workout_set(set_id, bodyweight=True, db_path=db_path)
    row = db.get_workout_details(session, db_path)[0]
    assert (row["reps"], row["weight"]) == (10, None)
    assert db.edit_workout_set(set_id, weight_kg=0, db_path=db_path)
    assert db.get_workout_details(session, db_path)[0]["weight"] == 0
    assert not db.edit_workout_set(set_id + 1, reps=8, db_path=db_path)

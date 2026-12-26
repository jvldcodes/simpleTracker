import sys

import pytest

from tracker import db
from tracker.__main__ import main


def test_history_commands_supply_ids_for_edits_and_deletes(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    db.init_db()
    target = db.start_workout("2026-12-25")
    other = db.start_workout("2026-12-26")
    squat = db.add_exercise("Squat", "Legs")
    db.log_workout_sets(target, squat, [(8, 60), (6, 70)])
    db.log_workout_sets(other, squat, [(5, 85)])
    first, second = (row["set_id"] for row in db.get_workout_details(target))
    other_set = db.get_workout_details(other)[0]["set_id"]

    def run(*args):
        monkeypatch.setattr(sys, "argv", ["tracker", *args])
        assert main() == 0
        return capsys.readouterr().out

    assert f"Workout {target}" in run("workout-history")
    assert f"Exercise {squat}" in run("list-exercises")
    history = run("exercise-history", "squat")
    assert history.index(f"Workout {other}") < history.index(f"Workout {target}")
    assert f"[ID {other_set}]" in history
    assert f"[ID {first}]" in run("list-workout", str(target))

    run("edit-exercise", str(squat), "--name", "Front Squat", "--category", "Lower")
    run("edit-set", str(first), "--reps", "12", "--bodyweight")
    updated = run("exercise-history", "Front Squat")
    assert "Front Squat (Lower)" in updated
    assert f"12 reps × bodyweight [ID {first}]" in updated

    run("delete-set", str(second))
    assert [row["set_id"] for row in db.get_workout_details(target)] == [first]

    run("delete-workout", str(target))
    assert db.get_workout_session(target) is None
    remaining = db.get_exercise_history("Front Squat")
    assert [row["set_id"] for row in remaining] == [other_set]


@pytest.mark.parametrize(
    ("args", "message"),
    [
        (["exercise-history", "Missing"], "No exercise named"),
        (["edit-exercise", "1"], "Supply --name or --category"),
        (["edit-set", "1", "--weight", "nan"], "Weight must be a finite number"),
        (["delete-set", "1"], "Set 1 does not exist"),
        (["delete-workout", "0"], "Enter a positive whole-number ID"),
    ],
)
def test_history_and_edit_commands_report_invalid_requests(tmp_path, monkeypatch, capsys, args, message):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(sys, "argv", ["tracker", *args])
    with pytest.raises(SystemExit) as error:
        main()
    assert error.value.code == 2
    assert message in capsys.readouterr().err


def test_log_weight_records_date_weight_and_note(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(
        sys, "argv", ["tracker", "log-weight", "74.5", "--date", "2026-12-26", "--note", "Morning"]
    )

    assert main() == 0
    assert "Logged 74.5 kg for 2026-12-26" in capsys.readouterr().out
    entry = db.list_body_weight_entries()[0]
    assert (entry["date"], entry["weight_kg"], entry["note"]) == ("2026-12-26", 74.5, "Morning")


def test_workout_starts_a_session_and_logs_sets(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(sys, "argv", ["tracker", "workout"])
    answers = iter(["2026-12-26", "", "new", "Squat", "Legs", "8", "60", "", ""])
    monkeypatch.setattr("builtins.input", lambda _prompt: next(answers))

    assert main() == 0
    assert "Saved 1 set for Squat" in capsys.readouterr().out
    row = db.get_workout_details(db.list_workout_sessions()[0]["id"])[0]
    assert (row["exercise_name"], row["reps"], row["weight"]) == ("Squat", 8, 60.0)

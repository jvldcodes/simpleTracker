import sys

import pytest

from tracker import db
from tracker.__main__ import main


@pytest.fixture
def cli_db(tmp_path, monkeypatch):
    database = tmp_path / "data" / "tracker.db"
    monkeypatch.setattr(db, "DEFAULT_DB", database)
    monkeypatch.chdir(tmp_path)
    return database


def test_history_commands_supply_ids_for_edits_and_deletes(cli_db, monkeypatch, capsys):
    db.init_db(cli_db)
    target = db.start_workout("2026-12-25", db_path=cli_db)
    other = db.start_workout("2026-12-26", db_path=cli_db)
    squat = db.add_exercise("Squat", "Legs", cli_db)
    db.log_workout_sets(target, squat, [(8, 60), (6, 70)], cli_db)
    db.log_workout_sets(other, squat, [(5, 85)], cli_db)
    first, second = (row["set_id"] for row in db.get_workout_details(target, cli_db))
    other_set = db.get_workout_details(other, cli_db)[0]["set_id"]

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
    assert [row["set_id"] for row in db.get_workout_details(target, cli_db)] == [first]

    run("delete-workout", str(target))
    assert db.get_workout_session(target, cli_db) is None
    remaining = db.get_exercise_history("Front Squat", cli_db)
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
def test_history_and_edit_commands_report_invalid_requests(cli_db, monkeypatch, capsys, args, message):
    monkeypatch.setattr(sys, "argv", ["tracker", *args])
    with pytest.raises(SystemExit) as error:
        main()
    assert error.value.code == 2
    assert message in capsys.readouterr().err


def test_log_weight_records_date_weight_and_note(cli_db, monkeypatch, capsys):
    monkeypatch.setattr(
        sys, "argv", ["tracker", "log-weight", "74.5", "--date", "2026-12-26", "--note", "Morning"]
    )

    assert main() == 0
    assert "Logged 74.5 kg for 2026-12-26" in capsys.readouterr().out
    entry = db.list_body_weight_entries(cli_db)[0]
    assert (entry["date"], entry["weight_kg"], entry["note"]) == ("2026-12-26", 74.5, "Morning")


def test_workout_starts_a_session_and_logs_sets(cli_db, monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", ["tracker", "workout"])
    answers = iter(["2026-12-26", "", "new", "Squat", "Legs", "8", "60", "", ""])
    monkeypatch.setattr("builtins.input", lambda _prompt: next(answers))

    assert main() == 0
    assert "Saved 1 set for Squat" in capsys.readouterr().out
    session_id = db.list_workout_sessions(cli_db)[0]["id"]
    row = db.get_workout_details(session_id, cli_db)[0]
    assert (row["exercise_name"], row["reps"], row["weight"]) == ("Squat", 8, 60.0)


def test_db_override_applies_to_workout_creation_and_sets(cli_db, tmp_path, monkeypatch, capsys):
    override = tmp_path / "imported" / "tracker.db"
    monkeypatch.setattr(sys, "argv", ["tracker", "--db", str(override), "workout"])
    answers = iter(["2026-12-26", "", "new", "Squat", "Legs", "8", "60", "", ""])
    monkeypatch.setattr("builtins.input", lambda _prompt: next(answers))

    assert main() == 0
    assert not cli_db.exists()
    session = db.list_workout_sessions(override)[0]
    row = db.get_workout_details(session["id"], override)[0]
    assert (row["exercise_name"], row["reps"], row["weight"]) == ("Squat", 8, 60.0)

    monkeypatch.setattr(sys, "argv", ["tracker", "--db", str(override), "list-workout", str(session["id"])])
    assert main() == 0
    assert "8 reps × 60.0 kg" in capsys.readouterr().out

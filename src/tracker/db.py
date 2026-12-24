import sqlite3
from contextlib import closing
from datetime import date
from math import isfinite
from pathlib import Path

DEFAULT_DB = "tracker.db" #we use these constants to get the db file and the schema file for the functions
SCHEMA_PATH = Path(__file__).resolve().parents[2]/"schema.sql" #This whole command gives us the path for schema sql 2 parents folders above


def get_connection(db_path=DEFAULT_DB):
    conn = sqlite3.connect(db_path)
    conn.execute("PRAGMA foreign_keys = ON")#we need this command first because we aren`t reading schema at this point
    conn.row_factory = sqlite3.Row # tells sqlite to return rows that can be accessed by column name
    return conn

def init_db(db_path=DEFAULT_DB):
    conn = get_connection(db_path)
    schema = SCHEMA_PATH.read_text() #we read the whole schema file because it contains the instructions
    conn.executescript(schema) #then execute the whole text as commands to create the formatted databases
    conn.close() #close the connection

#we can test these two functions by running them in a simple python command and an sqlite3 command to show the tables created:
# PYTHONPATH=src python -c "from tracker import db; db.init_db('test.db'); db.init_db('test.db')"
# sqlite3 test.db ".tables"


# An omitted note keeps its current value. An explicit None clears it to SQL NULL.
_UNCHANGED_NOTE = object()


def add_body_weight_entry(date, weight_kg, note=None, db_path=DEFAULT_DB):
    """Store a weight in kilograms for a YYYY-MM-DD date and return its ID."""
    # The connection context commits or rolls back. closing() then releases the connection.
    with closing(get_connection(db_path)) as conn, conn:
        # Bind values as parameters so note text is passed to SQLite as data.
        cursor = conn.execute(
            "INSERT INTO body_weight_entries (date, weight_kg, note) VALUES (?, ?, ?)",
            (date, weight_kg, note),
        )
        return cursor.lastrowid


def list_body_weight_entries(db_path=DEFAULT_DB):
    """Return all entries newest first, with higher IDs first on the same date."""
    with closing(get_connection(db_path)) as conn:
        # ISO dates sort chronologically as text. IDs break ties between same-day entries.
        # Fetch the rows before closing the connection so callers can use them afterward.
        return conn.execute(
            "SELECT id, date, weight_kg, note FROM body_weight_entries ORDER BY date DESC, id DESC"
        ).fetchall()


def edit_body_weight_entry(
    entry_id, *, date=None, weight_kg=None, note=_UNCHANGED_NOTE, db_path=DEFAULT_DB
):
    """Update supplied fields by ID and return whether the entry exists.

    Pass None for note to clear it. Use YYYY-MM-DD when changing the date.
    """
    change_note = note is not _UNCHANGED_NOTE
    with closing(get_connection(db_path)) as conn, conn:
        # COALESCE preserves omitted dates and weights. CASE lets an explicit None clear a note.
        # Updating in one statement keeps omitted fields current without a separate read.
        cursor = conn.execute(
            """
            UPDATE body_weight_entries
            SET date = COALESCE(?, date),
                weight_kg = COALESCE(?, weight_kg),
                note = CASE WHEN ? THEN ? ELSE note END
            WHERE id = ?
            """,
            (date, weight_kg, change_note, note if change_note else None, entry_id),
        )
        return cursor.rowcount == 1


def delete_body_weight_entry(entry_id, db_path=DEFAULT_DB):
    """Delete the entry with this ID and return whether a row was removed."""
    with closing(get_connection(db_path)) as conn, conn:
        # The ID is the primary key, so the delete can affect at most one entry.
        cursor = conn.execute(
            "DELETE FROM body_weight_entries WHERE id = ?",
            (entry_id,),
        )
        # A missing ID leaves the table unchanged and reports False.
        return cursor.rowcount == 1


def add_exercise(name, category, db_path=DEFAULT_DB):
    """Store an exercise and return its ID."""
    with closing(get_connection(db_path)) as conn, conn:
        cursor = conn.execute(
            "INSERT INTO exercises (name, category) VALUES (?, ?)",
            (name, category),
        )
        return cursor.lastrowid


def list_exercises(db_path=DEFAULT_DB):
    """Return exercise rows in alphabetical order by name."""
    with closing(get_connection(db_path)) as conn:
        return conn.execute(
            "SELECT id, name, category FROM exercises ORDER BY name COLLATE NOCASE, id"
        ).fetchall()


def edit_exercise(exercise_id, *, name=None, category=None, db_path=DEFAULT_DB):
    """Update supplied fields by ID and return whether the exercise exists."""
    with closing(get_connection(db_path)) as conn, conn:
        # Both columns are required. None keeps the field's current value.
        cursor = conn.execute(
            """
            UPDATE exercises
            SET name = COALESCE(?, name),
                category = COALESCE(?, category)
            WHERE id = ?
            """,
            (name, category, exercise_id),
        )
        return cursor.rowcount == 1


def delete_exercise(exercise_id, db_path=DEFAULT_DB):
    """Delete an exercise by ID and return whether a row was removed."""
    with closing(get_connection(db_path)) as conn, conn:
        # SQLite rejects deletion if a workout set references this exercise.
        cursor = conn.execute("DELETE FROM exercises WHERE id = ?", (exercise_id,))
        return cursor.rowcount == 1


def start_workout(workout_date=None, note=None, db_path=DEFAULT_DB):
    """Create a workout session for a YYYY-MM-DD date and return its ID."""
    if workout_date is None:
        workout_date = date.today().isoformat()
    try:
        parsed_date = date.fromisoformat(workout_date)
    except ValueError:
        raise ValueError("Enter a valid workout date in YYYY-MM-DD format.") from None
    if workout_date != parsed_date.isoformat():
        raise ValueError("Enter the workout date in YYYY-MM-DD format.")

    with closing(get_connection(db_path)) as conn, conn:
        cursor = conn.execute(
            "INSERT INTO workout_sessions (date, note) VALUES (?, ?)",
            (workout_date, note),
        )
        return cursor.lastrowid


def list_workout_sessions(db_path=DEFAULT_DB) -> list[sqlite3.Row]:
    """Return saved sessions with the newest workout dates first."""
    with closing(get_connection(db_path)) as conn:
        return conn.execute(
            "SELECT id, date, note FROM workout_sessions ORDER BY date DESC, id DESC"
        ).fetchall()


def get_workout_session(session_id, db_path=DEFAULT_DB) -> sqlite3.Row | None:
    """Return the session row, or None if the ID is unknown."""
    with closing(get_connection(db_path)) as conn:
        return conn.execute(
            "SELECT id, date, note FROM workout_sessions WHERE id = ?", (session_id,)
        ).fetchone()


def get_workout_details(session_id, db_path=DEFAULT_DB) -> list[sqlite3.Row]:
    """Return the session and its sets, with a session row even if it has no sets."""
    with closing(get_connection(db_path)) as conn:
        return conn.execute(
            """
            SELECT session.id, session.date, session.note,
                   logged_set.id AS set_id, exercise.name AS exercise_name,
                   logged_set.reps, logged_set.weight
            FROM workout_sessions AS session
            LEFT JOIN sets AS logged_set ON logged_set.session_id = session.id
            LEFT JOIN exercises AS exercise ON exercise.id = logged_set.exercise_id
            WHERE session.id = ?
            ORDER BY logged_set.id
            """,
            (session_id,),
        ).fetchall()


def log_workout_sets(session_id, exercise_id, sets, db_path=DEFAULT_DB):
    """Save an exercise's (reps, weight_kg) pairs and return the number saved."""
    rows = []
    for reps, weight_kg in sets:
        if type(reps) is not int or not 0 < reps < 2**63:
            raise ValueError("Reps must be a positive whole number that fits in SQLite.")
        if weight_kg is not None and (not isfinite(weight_kg) or weight_kg < 0):
            raise ValueError("Weight must be a finite number of kilograms or blank.")
        rows.append((session_id, exercise_id, reps, weight_kg))

    with closing(get_connection(db_path)) as conn, conn:
        cursor = conn.executemany(
            "INSERT INTO sets (session_id, exercise_id, reps, weight) VALUES (?, ?, ?, ?)",
            rows,
        )
        return cursor.rowcount

import argparse
import sqlite3
from datetime import date
from itertools import groupby
from math import isfinite
from pathlib import Path

from tracker import db


def create_workout(db_path: Path, parser: argparse.ArgumentParser) -> int | None:
    today = date.today().isoformat()
    try:
        workout_date = input(f"Workout date [{today}]: ").strip() or today
        note = input("Workout note (optional): ").strip() or None
    except (EOFError, KeyboardInterrupt):
        print("\nWorkout canceled.")
        return None

    db.init_db(db_path)
    try:
        session_id = db.start_workout(workout_date, note, db_path=db_path)
    except ValueError as error:
        parser.error(str(error))

    print(f"Started workout {session_id} for {workout_date}.")
    return session_id


def start_workout(args: argparse.Namespace, parser: argparse.ArgumentParser) -> int:
    return 1 if create_workout(args.db, parser) is None else 0


def log_workout(args: argparse.Namespace, parser: argparse.ArgumentParser) -> int:
    session_id = create_workout(args.db, parser)
    if session_id is None:
        return 1
    return log_session_sets(session_id, args.db, parser)


def log_weight(args: argparse.Namespace, parser: argparse.ArgumentParser) -> int:
    if not isfinite(args.weight_kg) or args.weight_kg <= 0:
        parser.error("Enter a positive, finite weight in kilograms.")
    logged_date = args.date if args.date is not None else date.today()
    db.init_db(args.db)
    entry_id = db.add_body_weight_entry(
        logged_date.isoformat(), args.weight_kg, args.note, db_path=args.db
    )
    print(f"Logged {args.weight_kg} kg for {logged_date} (entry {entry_id}).")
    return 0


def choose_exercise(db_path: Path):
    """Return the selected exercise ID and name, or None when finished."""
    while True:
        exercises = db.list_exercises(db_path=db_path)
        for number, exercise in enumerate(exercises, start=1):
            print(f"{number}. {exercise['name']} ({exercise['category']})")

        choice = input("Exercise number, 'new', or Enter to finish: ").strip()
        if not choice:
            return None
        if choice.lower() == "new":
            name = input("Exercise name: ").strip()
            if not name:
                print("Enter an exercise name.")
                continue
            for exercise in exercises:
                if exercise["name"].casefold() == name.casefold():
                    return exercise["id"], exercise["name"]

            category = input("Category: ").strip()
            if not category:
                print("Enter an exercise category.")
                continue
            try:
                exercise_id = db.add_exercise(name, category, db_path=db_path)
            except sqlite3.IntegrityError as error:
                print(f"Could not add the exercise ({error}).")
                continue
            return exercise_id, name

        try:
            number = int(choice)
        except ValueError:
            number = 0
        if 1 <= number <= len(exercises):
            exercise = exercises[number - 1]
            return exercise["id"], exercise["name"]
        print("Choose a number from the list or enter 'new'.")


def read_sets():
    """Collect (reps, weight_kg) pairs until the user finishes the exercise."""
    sets = []
    while True:
        value = input(f"Set {len(sets) + 1} reps (Enter to finish exercise): ").strip()
        if not value:
            return sets
        try:
            reps = int(value)
        except ValueError:
            reps = 0
        if not 0 < reps < 2**63:
            print("Enter a positive whole number of reps.")
            continue

        while True:
            value = input("Weight in kg (Enter for bodyweight): ").strip()
            if not value:
                weight_kg = None
                break
            try:
                weight_kg = float(value)
            except ValueError:
                print("Enter a non-negative number of kilograms.")
                continue
            if isfinite(weight_kg) and weight_kg >= 0:
                break
            print("Enter a non-negative number of kilograms.")
        sets.append((reps, weight_kg))


def log_sets(args: argparse.Namespace, parser: argparse.ArgumentParser) -> int:
    if not 0 < args.session_id < 2**63:
        parser.error("Enter a valid workout ID.")
    db.init_db(args.db)
    session = db.get_workout_session(args.session_id, db_path=args.db)
    if session is None:
        parser.error(f"Workout {args.session_id} does not exist. Run start-workout first.")

    print(f"Workout {session['id']} ({session['date']})")
    return log_session_sets(session["id"], args.db, parser)


def log_session_sets(session_id: int, db_path: Path, parser: argparse.ArgumentParser) -> int:
    try:
        while (exercise := choose_exercise(db_path)) is not None:
            exercise_id, name = exercise
            print(name)
            sets = read_sets()
            if sets:
                count = db.log_workout_sets(
                    session_id, exercise_id, sets, db_path=db_path
                )
                print(f"Saved {count} {'set' if count == 1 else 'sets'} for {name}.")
    except (EOFError, KeyboardInterrupt):
        print("\nSet logging canceled. Previously saved sets are still in the workout.")
        return 1
    except sqlite3.IntegrityError:
        parser.error("Could not save the sets. Check that the workout and exercise still exist.")
    return 0


def list_workouts(args: argparse.Namespace, _parser: argparse.ArgumentParser) -> int:
    db.init_db(args.db)
    sessions = db.list_workout_sessions(db_path=args.db)
    if not sessions:
        print("No workouts yet. Run start-workout to create one.")
        return 0

    for session in sessions:
        note = f" ({session['note']})" if session["note"] else ""
        print(f"Workout {session['id']} — {session['date']}{note}")
    return 0


def print_set(number: int, row: sqlite3.Row) -> None:
    weight = "bodyweight" if row["weight"] is None else f"{row['weight']} kg"
    print(f"  Set {number}: {row['reps']} reps × {weight} [ID {row['set_id']}]")


def list_workout(args: argparse.Namespace, parser: argparse.ArgumentParser) -> int:
    if not 0 < args.session_id < 2**63:
        parser.error("Enter a valid workout ID.")
    db.init_db(args.db)
    rows = db.get_workout_details(args.session_id, db_path=args.db)
    if not rows:
        parser.error(f"Workout {args.session_id} does not exist. Run list-workouts to find an ID.")

    session = rows[0]
    print(f"Workout {session['id']} — {session['date']}")
    if session["note"]:
        print(f"Note: {session['note']}")
    if session["set_id"] is None:
        print("No sets logged yet.")
        return 0

    exercises: dict[str, list[sqlite3.Row]] = {}
    for row in rows:
        exercises.setdefault(row["exercise_name"], []).append(row)

    for name, exercise_sets in exercises.items():
        print(f"\n{name}")
        for number, row in enumerate(exercise_sets, start=1):
            print_set(number, row)
    return 0


def list_exercises(args: argparse.Namespace, _parser: argparse.ArgumentParser) -> int:
    db.init_db(args.db)
    exercises = db.list_exercises(db_path=args.db)
    if not exercises:
        print("No exercises saved yet.")
    for exercise in exercises:
        print(f"Exercise {exercise['id']} — {exercise['name']} ({exercise['category']})")
    return 0


def exercise_history(args: argparse.Namespace, parser: argparse.ArgumentParser) -> int:
    db.init_db(args.db)
    rows = db.get_exercise_history(args.exercise_name, db_path=args.db)
    if not rows:
        parser.error(f"No exercise named {args.exercise_name!r}. Run list-exercises to find it.")

    exercise = rows[0]
    print(f"Exercise {exercise['exercise_id']} — {exercise['name']} ({exercise['category']})")
    if exercise["set_id"] is None:
        print("No sets logged yet.")
        return 0

    for (session_id, session_date), sets in groupby(
        rows, key=lambda row: (row["session_id"], row["date"])
    ):
        print(f"\nWorkout {session_id} — {session_date}")
        for number, row in enumerate(sets, start=1):
            print_set(number, row)
    return 0


def edit_exercise(args: argparse.Namespace, parser: argparse.ArgumentParser) -> int:
    name = None if args.name is None else args.name.strip()
    category = None if args.category is None else args.category.strip()
    if name is None and category is None:
        parser.error("Supply --name or --category to edit the exercise.")
    if name == "" or category == "":
        parser.error("The exercise name and category cannot be blank.")

    db.init_db(args.db)
    try:
        updated = db.edit_exercise(
            args.exercise_id, name=name, category=category, db_path=args.db
        )
    except sqlite3.IntegrityError as error:
        parser.error(f"Could not edit exercise {args.exercise_id}: {error}.")
    if not updated:
        parser.error(f"Exercise {args.exercise_id} does not exist.")
    print(f"Updated exercise {args.exercise_id}.")
    return 0


def edit_set(args: argparse.Namespace, parser: argparse.ArgumentParser) -> int:
    if args.reps is None and args.weight is None and not args.bodyweight:
        parser.error("Supply --reps, --weight, or --bodyweight to edit the set.")

    db.init_db(args.db)
    try:
        updated = db.edit_workout_set(
            args.set_id, reps=args.reps, weight_kg=args.weight,
            bodyweight=args.bodyweight, db_path=args.db,
        )
    except ValueError as error:
        parser.error(str(error))
    if not updated:
        parser.error(f"Set {args.set_id} does not exist.")
    print(f"Updated set {args.set_id}.")
    return 0


def delete_set(args: argparse.Namespace, parser: argparse.ArgumentParser) -> int:
    db.init_db(args.db)
    if not db.delete_workout_set(args.set_id, db_path=args.db):
        parser.error(f"Set {args.set_id} does not exist.")
    print(f"Deleted set {args.set_id}.")
    return 0


def delete_workout(args: argparse.Namespace, parser: argparse.ArgumentParser) -> int:
    db.init_db(args.db)
    if not db.delete_workout_session(args.session_id, db_path=args.db):
        parser.error(f"Workout {args.session_id} does not exist.")
    print(f"Deleted workout {args.session_id} and its sets.")
    return 0


def personal_record(args: argparse.Namespace, parser: argparse.ArgumentParser) -> int:
    db.init_db(args.db)
    record = db.get_exercise_weight_record(args.exercise_name, db_path=args.db)
    if record is None:
        parser.error(f"No exercise named {args.exercise_name!r}.")

    name = record["exercise_name"]
    if record["weight"] is None:
        print(f"No weighted sets logged for {name} yet.")
        return 0

    reps = record["reps"]
    rep_label = "rep" if reps == 1 else "reps"
    print(
        f"{name} — {record['weight']} kg × {reps} {rep_label} "
        f"(workout {record['session_id']}, {record['date']})"
    )
    return 0


def weekly_volume(args: argparse.Namespace, parser: argparse.ArgumentParser) -> int:
    db.init_db(args.db)
    name = args.exercise_name.strip()
    volume = db.get_exercise_weekly_volume(name, db_path=args.db)
    if volume is None:
        parser.error(f"No exercise named {name!r}.")

    print(f"{name} — last 7 days: {volume} kg·reps")
    return 0


def weight_trend(args: argparse.Namespace, _parser: argparse.ArgumentParser) -> int:
    db.init_db(args.db)
    trend = db.get_body_weight_trend(db_path=args.db)
    if trend is None:
        print("No body weight entries in the last 7 days.")
        return 0

    print(f"7-day body weight trend: {trend:.2f} kg")
    return 0


def entry_id(value: str) -> int:
    message = "Enter a positive whole-number ID that fits in SQLite."
    try:
        number = int(value)
    except ValueError:
        raise argparse.ArgumentTypeError(message) from None
    if not 0 < number < 2**63:
        raise argparse.ArgumentTypeError(message)
    return number


def main() -> int:
    parser = argparse.ArgumentParser(description="Log workouts in simpleTracker.")
    parser.add_argument(
        "--db", type=Path, default=db.DEFAULT_DB, metavar="PATH",
        help="Use this SQLite database (default: %(default)s).",
    )
    commands = parser.add_subparsers(dest="command", required=True)
    start = commands.add_parser("start-workout", help="Create a workout session.")
    start.set_defaults(run=start_workout)
    workouts = commands.add_parser(
        "list-workouts", aliases=["workout-history"], help="Show saved workouts and their IDs."
    )
    workouts.set_defaults(run=list_workouts)
    workout = commands.add_parser("list-workout", help="Show a workout and its sets.")
    workout.add_argument("session_id", type=int, help="Workout ID from list-workouts.")
    workout.set_defaults(run=list_workout)
    log = commands.add_parser("log-sets", help="Choose exercises and log sets for a workout.")
    log.add_argument("session_id", type=int, help="Workout ID printed by start-workout.")
    log.set_defaults(run=log_sets)
    record = commands.add_parser("pr", help="Show an exercise's personal weight record.")
    record.add_argument("exercise_name", help="Exercise name. Quote names with spaces.")
    record.set_defaults(run=personal_record)
    volume = commands.add_parser("volume", help="Show an exercise's volume over the last 7 days.")
    volume.add_argument("exercise_name", help="Exercise name. Quote names with spaces.")
    volume.set_defaults(run=weekly_volume)
    trend = commands.add_parser("weight-trend", help="Show the seven-day average body weight.")
    trend.set_defaults(run=weight_trend)
    exercises = commands.add_parser("list-exercises", help="Show the exercise catalog and IDs.")
    exercises.set_defaults(run=list_exercises)
    history = commands.add_parser("exercise-history", help="Show all logged sets for an exercise.")
    history.add_argument("exercise_name", help="Exercise name. Quote names with spaces.")
    history.set_defaults(run=exercise_history)

    exercise_edit = commands.add_parser("edit-exercise", help="Rename or recategorize an exercise.")
    exercise_edit.add_argument("exercise_id", type=entry_id, help="ID from list-exercises.")
    exercise_edit.add_argument("--name", help="New exercise name.")
    exercise_edit.add_argument("--category", help="New exercise category.")
    exercise_edit.set_defaults(run=edit_exercise)

    set_edit = commands.add_parser("edit-set", help="Change a logged set's reps or weight.")
    set_edit.add_argument("set_id", type=entry_id, help="Set ID from a workout or exercise history.")
    set_edit.add_argument("--reps", type=int, help="New repetition count.")
    weight = set_edit.add_mutually_exclusive_group()
    weight.add_argument("--weight", type=float, help="New weight in kilograms.")
    weight.add_argument("--bodyweight", action="store_true", help="Clear the logged weight.")
    set_edit.set_defaults(run=edit_set)

    set_delete = commands.add_parser("delete-set", help="Delete a set from its workout.")
    set_delete.add_argument("set_id", type=entry_id, help="Set ID from a workout or exercise history.")
    set_delete.set_defaults(run=delete_set)

    workout_delete = commands.add_parser("delete-workout", help="Delete a workout and all its sets.")
    workout_delete.add_argument("session_id", type=entry_id, help="Workout ID from list-workouts.")
    workout_delete.set_defaults(run=delete_workout)
    quick_workout = commands.add_parser("workout", help="Start a workout and log its sets.")
    quick_workout.set_defaults(run=log_workout)
    weight_log = commands.add_parser("log-weight", help="Log a body-weight entry in kilograms.")
    weight_log.add_argument("weight_kg", type=float, help="Body weight in kilograms.")
    weight_log.add_argument("--date", type=date.fromisoformat, metavar="YYYY-MM-DD", help="Defaults to today.")
    weight_log.add_argument("--note", help="Optional note.")
    weight_log.set_defaults(run=log_weight)
    args = parser.parse_args()
    args.db = args.db.expanduser()
    return args.run(args, parser)


if __name__ == "__main__":
    raise SystemExit(main())

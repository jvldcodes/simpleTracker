import argparse
import sqlite3
from datetime import date
from math import isfinite

from tracker import db


def start_workout(_args: argparse.Namespace, parser: argparse.ArgumentParser) -> int:
    today = date.today().isoformat()
    try:
        workout_date = input(f"Workout date [{today}]: ").strip() or today
        note = input("Workout note (optional): ").strip() or None
    except (EOFError, KeyboardInterrupt):
        print("\nWorkout canceled.")
        return 1

    db.init_db()
    try:
        session_id = db.start_workout(workout_date, note)
    except ValueError as error:
        parser.error(str(error))

    print(f"Started workout {session_id} for {workout_date}.")
    return 0


def choose_exercise():
    """Return the selected exercise ID and name, or None when finished."""
    while True:
        exercises = db.list_exercises()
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
                exercise_id = db.add_exercise(name, category)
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
    db.init_db()
    session = db.get_workout_session(args.session_id)
    if session is None:
        parser.error(f"Workout {args.session_id} does not exist. Run start-workout first.")

    print(f"Workout {session['id']} ({session['date']})")
    try:
        while (exercise := choose_exercise()) is not None:
            exercise_id, name = exercise
            print(name)
            sets = read_sets()
            if sets:
                count = db.log_workout_sets(session["id"], exercise_id, sets)
                print(f"Saved {count} {'set' if count == 1 else 'sets'} for {name}.")
    except (EOFError, KeyboardInterrupt):
        print("\nSet logging canceled. Previously saved sets are still in the workout.")
        return 1
    except sqlite3.IntegrityError:
        parser.error("Could not save the sets. Check that the workout and exercise still exist.")
    return 0


def list_workouts(_args: argparse.Namespace, _parser: argparse.ArgumentParser) -> int:
    db.init_db()
    sessions = db.list_workout_sessions()
    if not sessions:
        print("No workouts yet. Run start-workout to create one.")
        return 0

    for session in sessions:
        note = f" ({session['note']})" if session["note"] else ""
        print(f"Workout {session['id']} — {session['date']}{note}")
    return 0


def list_workout(args: argparse.Namespace, parser: argparse.ArgumentParser) -> int:
    if not 0 < args.session_id < 2**63:
        parser.error("Enter a valid workout ID.")
    db.init_db()
    rows = db.get_workout_details(args.session_id)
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
            weight = "bodyweight" if row["weight"] is None else f"{row['weight']} kg"
            print(f"  Set {number}: {row['reps']} reps × {weight}")
    return 0


def personal_record(args: argparse.Namespace, parser: argparse.ArgumentParser) -> int:
    db.init_db()
    record = db.get_exercise_weight_record(args.exercise_name)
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
    db.init_db()
    name = args.exercise_name.strip()
    volume = db.get_exercise_weekly_volume(name)
    if volume is None:
        parser.error(f"No exercise named {name!r}.")

    print(f"{name} — last 7 days: {volume} kg·reps")
    return 0


def weight_trend(_args: argparse.Namespace, _parser: argparse.ArgumentParser) -> int:
    db.init_db()
    trend = db.get_body_weight_trend()
    if trend is None:
        print("No body weight entries in the last 7 days.")
        return 0

    print(f"7-day body weight trend: {trend:.2f} kg")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Log workouts in simpleTracker.")
    commands = parser.add_subparsers(dest="command", required=True)
    start = commands.add_parser("start-workout", help="Create a workout session.")
    start.set_defaults(run=start_workout)
    workouts = commands.add_parser("list-workouts", help="Find a saved workout ID.")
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
    args = parser.parse_args()
    return args.run(args, parser)


if __name__ == "__main__":
    raise SystemExit(main())

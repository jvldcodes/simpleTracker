# simpleTracker
simpleTracker is a cli that allows you to: 
- Log workouts;
- Log exercises from each workouts;
- Track your weights on each exercise;
- Track your body weight everytime you workout;


## Install and run

From the project root, with your virtual environment active:

```bash
python -m pip install -e .
simpletracker workout
simpletracker list-workouts
```

To make `simpletracker` available in a regular terminal with uv, run this
once from the project root:

```bash
uv tool install --editable .
```

On Linux the database lives at `$XDG_DATA_HOME/simpletracker/tracker.db`,
with `~/.local/share/simpletracker/tracker.db` as the default when
`XDG_DATA_HOME` is unset. To keep using an existing database, put `--db` before
the command and pass its path:

```bash
simpletracker --db /path/to/tracker.db list-workouts
```

v1 feature list:
- Log workout: Date, exercises, reps x weight
- Bodweight log: Date, weight and note
- View Workout History: List all the past workouts in a time frame from the last to the first
- Edit and delete entries


later features list:
- Progress graph for weights and body weight;
- Workout Programs;
- Login: Different Users;
- Mobile UI;

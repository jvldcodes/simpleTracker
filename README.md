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

## Preview the offline workout web app

From the project root:

```bash
python -m http.server 8000 --bind 127.0.0.1 --directory pwa
```

Open <http://127.0.0.1:8000>. Once the screen says **Offline ready**, you can
disconnect, log a workout, and reload the screen. The app saves sets as you log
them and reopens an unfinished workout. Selecting an exercise fills in its last
logged reps and weight.

Use **Edit** next to a set to change its exercise, reps, or weight, or to delete
it. **Edit workout** lets you adjust the date and note or delete the workout
and its sets. Open **Workout history** to make corrections to earlier sessions.

To try it on a phone, serve the `pwa/` directory over HTTPS. Open it once while
connected, then install it from the browser. In Safari on iPhone, use **Add to
Home Screen**. In Chrome on Android, use **Install app** or **Add to Home screen**
in the browser menu.

Workouts stay in browser storage on that device. The web app and desktop CLI
have separate databases. Clearing site data removes the web app's workouts.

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

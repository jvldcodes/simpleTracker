PRAGMA foreign_keys = ON;
CREATE TABLE body_weight_entries (
    id        INTEGER PRIMARY KEY,
    date      TEXT NOT NULL,
    weight_kg REAL NOT NULL,
    note      TEXT
);

CREATE TABLE workout_sessions (
    id          INTEGER PRIMARY KEY,
    date        TEXT NOT NULL,
    note        TEXT
);

CREATE TABLE exercises (
    id          INTEGER PRIMARY KEY,
    name        TEXT NOT NULL UNIQUE,
    category    TEXT NOT NULL UNIQUE
);

CREATE TABLE sets (
    id          INTEGER PRIMARY KEY,
    session_id  INTEGER NOT NULL,
    exercise_id INTEGER NOT NULL,
    weight      REAL,
    REPS        INTEGER NOT NULL,
    FOREIGN KEY (session_id) REFERENCES workout_sessions(id) ON DELETE CASCADE,
    FOREIGN KEY (exercise_id) REFERENCES exercises(id)
);

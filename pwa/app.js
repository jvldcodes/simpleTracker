import { openLog, readLog, updateLog } from "./storage.js?v=3";

const builtInExercises = [
  "Bench press", "Deadlift", "Dumbbell row", "Lat pulldown", "Leg press",
  "Overhead press", "Pull-up", "Push-up", "Squat",
];
const dateLabel = new Intl.DateTimeFormat(undefined, {
  weekday: "short", month: "short", day: "numeric", year: "numeric",
});
const numericLabel = new Intl.NumberFormat(undefined, { maximumFractionDigits: 8 });
const elements = Object.fromEntries(
  [...document.querySelectorAll("[id]")].map(element => [element.id, element]),
);
const exercise = elements.exercise;
const reps = elements.reps;
const weight = elements.weight;
const buttons = [
  elements.start, elements["save-set"], elements["save-exercise"], elements.finish,
  elements["save-edit"], elements["delete-entry"],
];

let database;
let log;
let busy = false;
let offlineReady = false;
let viewedWorkoutId;
let editTarget;

function activeWorkout(currentLog) {
  return currentLog.workouts.find(workout => workout.finishedAt === null);
}

function sessionForUpdate(currentLog, expectedId) {
  const workout = activeWorkout(currentLog);
  if (workout?.id !== expectedId) throw new Error("This workout changed in another tab. Reload this screen.");
  return workout;
}

function localDate(timestamp = Date.now()) {
  const date = new Date(timestamp);
  const year = String(date.getFullYear()).padStart(4, "0");
  const month = String(date.getMonth() + 1).padStart(2, "0");
  const day = String(date.getDate()).padStart(2, "0");
  return `${year}-${month}-${day}`;
}

function workoutDate(workout) {
  return workout.date ?? localDate(workout.startedAt);
}

function formattedDate(date) {
  return dateLabel.format(new Date(`${date}T12:00:00`));
}

function setDate(date) {
  elements["workout-date"].dateTime = date;
  elements["workout-date"].textContent = formattedDate(date);
}

function shownWorkout() {
  return log.workouts.find(workout => workout.id === viewedWorkoutId)
    ?? activeWorkout(log) ?? log.workouts[0];
}

function workoutForUpdate(currentLog, id) {
  const workout = currentLog.workouts.find(entry => entry.id === id);
  if (!workout) throw new Error("This workout was deleted in another tab. Reload this screen.");
  return workout;
}

function weightLabel(value) {
  return value === null ? "Bodyweight" : `${numericLabel.format(value)} kg`;
}

function renderLog(workout) {
  const groups = new Map();
  for (const set of workout?.sets ?? []) {
    if (!groups.has(set.exercise)) groups.set(set.exercise, []);
    groups.get(set.exercise).push(set);
  }

  const fragment = document.createDocumentFragment();
  for (const [name, sets] of groups) {
    const group = elements["log-group-template"].content.cloneNode(true);
    group.querySelector("h3").textContent = name;
    const table = group.querySelector("table");
    table.setAttribute("aria-label", `${name} sets`);
    const body = table.tBodies[0];
    for (const [index, set] of sets.entries()) {
      const row = body.insertRow();
      for (const value of [index + 1, set.reps, weightLabel(set.weight)]) {
        row.insertCell().textContent = value;
      }
      const edit = document.createElement("button");
      edit.type = "button";
      edit.className = "row-action";
      edit.dataset.setId = set.id;
      edit.textContent = "Edit";
      edit.setAttribute("aria-label", `Edit ${name} set ${index + 1}`);
      row.insertCell().append(edit);
    }
    fragment.append(group);
  }
  elements["exercise-log"].replaceChildren(fragment);
  elements["log-empty"].hidden = groups.size > 0;
  elements["log-empty"].textContent = workout ? "No sets logged yet." : "No workout logged yet.";
}

function exerciseNames(currentLog) {
  return [...builtInExercises, ...currentLog.customExercises].sort((a, b) => a.localeCompare(b));
}

function fillSetInputs() {
  let last;
  for (const workout of log.workouts) {
    last = workout.sets.findLast(set => set.exercise === exercise.value);
    if (last) break;
  }

  reps.value = last?.reps ?? "";
  weight.value = last?.weight ?? "";
  elements["last-set"].hidden = !last;
  elements["last-set"].textContent = last
    ? `Last set: ${last.reps} ${last.reps === 1 ? "rep" : "reps"}, ${weightLabel(last.weight)}`
    : "";
}

function renderHistory(shown) {
  const history = document.createDocumentFragment();
  for (const workout of log.workouts) {
    const item = document.createElement("li");
    const button = document.createElement("button");
    const name = document.createElement("span");
    const detail = document.createElement("span");
    const count = workout.sets.length;

    button.type = "button";
    button.dataset.workoutId = workout.id;
    button.setAttribute("aria-current", String(workout.id === shown?.id));
    name.textContent = `Workout ${workout.id} · ${formattedDate(workoutDate(workout))}`;
    detail.className = "muted";
    detail.textContent = workout.finishedAt === null ? "In progress" : `${count} ${count === 1 ? "set" : "sets"}`;
    button.append(name, detail);
    item.append(button);
    history.append(item);
  }
  elements["workout-list"].replaceChildren(history);
  elements["workout-history"].hidden = log.workouts.length === 0;
}

function render(selectedExercise) {
  const active = activeWorkout(log);
  const historical = log.workouts.find(workout => workout.id === viewedWorkoutId);
  if (!historical) viewedWorkoutId = undefined;
  const shown = historical ?? active ?? log.workouts[0];
  elements["start-panel"].hidden = Boolean(active || historical);
  elements["active-panel"].hidden = !active || Boolean(historical);
  elements["saved-panel"].hidden = !historical;
  elements["back-to-workout"].textContent = active ? "Back to active workout" : "Back to start";
  elements["workout-summary"].hidden = !shown;
  elements["set-count"].textContent = shown?.sets.length ?? 0;
  elements["set-label"].textContent = shown?.sets.length === 1 ? "Set" : "Sets";
  elements["log-title"].textContent = !active && !historical && shown ? "Last workout" : "Workout log";
  elements["edit-workout"].hidden = !shown;
  elements["workout-note"].hidden = !shown?.note;
  elements["workout-note"].textContent = shown?.note ?? "";
  setDate(shown ? workoutDate(shown) : localDate());
  renderLog(shown);
  renderHistory(shown);

  if (active && !historical) {
    const name = selectedExercise ?? (exercise.value || active.sets.at(-1)?.exercise);
    exercise.replaceChildren(new Option("Choose an exercise", ""));
    for (const option of exerciseNames(log)) exercise.add(new Option(option, option));
    exercise.value = name ?? "";
    fillSetInputs();
  }
}

async function persist(change, announcement, selectedExercise) {
  if (busy || !database) return false;
  busy = true;
  for (const button of buttons) button.disabled = true;
  elements.error.hidden = true;
  elements["editor-error"].hidden = true;
  try {
    log = await updateLog(database, change);
    render(selectedExercise);
    elements.announcement.textContent = announcement;
    return true;
  } catch (error) {
    showError(error);
    return false;
  } finally {
    busy = false;
    for (const button of buttons) button.disabled = false;
  }
}

function showError(error) {
  const output = elements.editor.open ? elements["editor-error"] : elements.error;
  output.textContent = error?.name === "QuotaExceededError"
    ? "Storage is full. The change could not be saved."
    : error?.message || "The workout could not be saved to this device.";
  output.hidden = false;
}

elements.start.addEventListener("click", async () => {
  const saved = await persist(currentLog => {
    if (activeWorkout(currentLog)) return;
    currentLog.workouts.unshift({
      id: currentLog.nextWorkoutId++,
      startedAt: Date.now(),
      finishedAt: null,
      sets: [],
      nextSetId: 1,
    });
  }, "Workout started.", "");
  if (saved) exercise.focus();
});

exercise.addEventListener("change", fillSetInputs);

function readSet(exerciseInput, repsInput, weightInput) {
  const set = {
    exercise: exerciseInput.value,
    reps: repsInput.valueAsNumber,
    weight: weightInput.value === "" ? null : weightInput.valueAsNumber,
  };
  if (!Number.isSafeInteger(set.reps) || set.reps < 1) {
    repsInput.focus();
    throw new Error("Enter a positive whole number of reps.");
  }
  if (set.weight !== null && (!Number.isFinite(set.weight) || set.weight < 0)) {
    weightInput.focus();
    throw new Error("Enter a non-negative weight in kilograms.");
  }
  if (!exerciseNames(log).includes(set.exercise)) {
    exerciseInput.focus();
    throw new Error("Choose an exercise.");
  }
  return set;
}

elements["set-form"].addEventListener("submit", async event => {
  event.preventDefault();
  const workout = activeWorkout(log);
  if (!workout) return;
  let set;
  try {
    set = readSet(exercise, reps, weight);
  } catch (error) {
    showError(error);
    return;
  }
  const saved = await persist(currentLog => {
    const active = sessionForUpdate(currentLog, workout.id);
    active.sets.push({ ...set, id: active.nextSetId++ });
  }, `Saved ${set.exercise}, ${set.reps} ${set.reps === 1 ? "rep" : "reps"}, ${weightLabel(set.weight)}.`);
  if (saved) elements["save-set"].focus({ preventScroll: true });
});

elements["exercise-form"].addEventListener("submit", async event => {
  event.preventDefault();
  const input = elements["exercise-name"];
  const requested = input.value.trim();
  if (!requested) {
    showError(new Error("Enter an exercise name."));
    input.focus();
    return;
  }
  const name = exerciseNames(log).find(item => item.toLowerCase() === requested.toLowerCase()) ?? requested;
  const saved = await persist(currentLog => {
    if (!exerciseNames(currentLog).some(item => item.toLowerCase() === name.toLowerCase())) {
      currentLog.customExercises.push(name);
    }
  }, `${name} selected.`, name);
  if (saved) {
    event.target.reset();
    elements["exercise-details"].open = false;
    exercise.focus();
  }
});

elements.finish.addEventListener("click", async () => {
  const workout = activeWorkout(log);
  if (!workout) return;
  const saved = await persist(currentLog => {
    sessionForUpdate(currentLog, workout.id).finishedAt = Date.now();
  }, "Workout finished.");
  if (saved) elements.start.focus();
});

elements["workout-list"].addEventListener("click", event => {
  const button = event.target.closest("button[data-workout-id]");
  if (!button || busy) return;
  const id = Number(button.dataset.workoutId);
  viewedWorkoutId = activeWorkout(log)?.id === id ? undefined : id;
  render();
  elements["log-title"].focus();
});

elements["back-to-workout"].addEventListener("click", () => {
  viewedWorkoutId = undefined;
  render();
  (activeWorkout(log) ? exercise : elements.start).focus();
});

function openEditor(workout, set) {
  if (busy) return;
  editTarget = { workoutId: workout.id, setId: set?.id };
  elements["editor-title"].textContent = set ? "Edit set" : "Edit workout";
  elements["editor-context"].textContent = `Workout ${workout.id} · ${formattedDate(workoutDate(workout))}`;
  elements["delete-entry"].textContent = set ? "Delete set" : "Delete workout";
  elements["editor-error"].hidden = true;
  elements["set-fields"].hidden = elements["set-fields"].disabled = !set;
  elements["workout-fields"].hidden = elements["workout-fields"].disabled = Boolean(set);

  if (set) {
    const select = elements["edit-exercise"];
    select.replaceChildren(...exerciseNames(log).map(name => new Option(name, name)));
    select.value = set.exercise;
    elements["edit-reps"].value = set.reps;
    elements["edit-weight"].value = set.weight ?? "";
  } else {
    elements["edit-date"].value = workoutDate(workout);
    elements["edit-note"].value = workout.note ?? "";
  }
  elements.editor.showModal();
  (set ? elements["edit-reps"] : elements["edit-date"]).focus();
}

elements["edit-workout"].addEventListener("click", () => {
  const workout = shownWorkout();
  if (workout) openEditor(workout);
});

elements["exercise-log"].addEventListener("click", event => {
  const button = event.target.closest("button[data-set-id]");
  if (!button) return;
  const workout = shownWorkout();
  const set = workout?.sets.find(entry => entry.id === Number(button.dataset.setId));
  if (set) openEditor(workout, set);
});

function setIndexForUpdate(workout, setId) {
  const index = workout.sets.findIndex(set => set.id === setId);
  if (index === -1) throw new Error("This set was deleted in another tab. Reload this screen.");
  return index;
}

function closeEditor() {
  elements.editor.close();
  elements["log-title"].focus();
}

elements["cancel-edit"].addEventListener("click", () => {
  if (!busy) closeEditor();
});

elements.editor.addEventListener("cancel", event => {
  if (busy) event.preventDefault();
});

elements["editor-form"].addEventListener("submit", async event => {
  event.preventDefault();
  if (!editTarget) return;
  const { workoutId, setId } = editTarget;
  let set;
  try {
    if (setId !== undefined) {
      set = readSet(elements["edit-exercise"], elements["edit-reps"], elements["edit-weight"]);
    }
  } catch (error) {
    showError(error);
    return;
  }
  const date = elements["edit-date"].value;
  const note = elements["edit-note"].value.trim();
  const saved = await persist(currentLog => {
    const workout = workoutForUpdate(currentLog, workoutId);
    if (set) {
      const index = setIndexForUpdate(workout, setId);
      workout.sets[index] = { ...set, id: setId };
    } else {
      workout.date = date;
      workout.note = note;
    }
  }, set ? "Set updated." : "Workout updated.");
  if (saved) closeEditor();
});

elements["delete-entry"].addEventListener("click", async () => {
  if (!editTarget || busy) return;
  const { workoutId, setId } = editTarget;
  const deletingWorkout = setId === undefined;
  if (!window.confirm(deletingWorkout ? "Delete this workout and all its sets?" : "Delete this set?")) return;
  const saved = await persist(currentLog => {
    const workout = workoutForUpdate(currentLog, workoutId);
    if (deletingWorkout) {
      currentLog.workouts = currentLog.workouts.filter(entry => entry.id !== workout.id);
    } else {
      workout.sets.splice(setIndexForUpdate(workout, setId), 1);
    }
  }, deletingWorkout ? "Workout deleted." : "Set deleted.");
  if (saved) closeEditor();
});

function updateConnection() {
  if (!offlineReady) return;
  elements.connection.hidden = false;
  elements.connection.textContent = navigator.onLine ? "Offline ready" : "Offline";
}

async function prepareOffline() {
  if (!("serviceWorker" in navigator)) return;
  try {
    await navigator.serviceWorker.register("./sw.js");
    await navigator.serviceWorker.ready;
    offlineReady = true;
    updateConnection();
  } catch {
    elements.connection.hidden = false;
    elements.connection.textContent = "Offline unavailable";
  }
}

async function init() {
  setDate(localDate());
  window.addEventListener("online", updateConnection);
  window.addEventListener("offline", updateConnection);
  void prepareOffline();

  try {
    database = await openLog();
    log = await readLog(database);
    render();
    elements.start.disabled = false;
  } catch (error) {
    showError(error);
  }
}

void init();

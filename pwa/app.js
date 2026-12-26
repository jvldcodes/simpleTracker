import { openLog, readLog, updateLog } from "./storage.js";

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
const buttons = [elements.start, elements["save-set"], elements["save-exercise"], elements.finish];

let database;
let log;
let busy = false;
let offlineReady = false;

function activeWorkout(currentLog) {
  return currentLog.workouts.find(workout => workout.finishedAt === null);
}

function sessionForUpdate(currentLog, expectedId) {
  const workout = activeWorkout(currentLog);
  if (workout?.id !== expectedId) throw new Error("This workout changed in another tab. Reload this screen.");
  return workout;
}

function setDate(timestamp) {
  const date = new Date(timestamp);
  const month = String(date.getMonth() + 1).padStart(2, "0");
  const day = String(date.getDate()).padStart(2, "0");
  elements["workout-date"].dateTime = `${date.getFullYear()}-${month}-${day}`;
  elements["workout-date"].textContent = dateLabel.format(date);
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

function render(selectedExercise) {
  const active = activeWorkout(log);
  const shown = active ?? log.workouts[0];
  elements["start-panel"].hidden = Boolean(active);
  elements["active-panel"].hidden = !active;
  elements["workout-summary"].hidden = !shown;
  elements["set-count"].textContent = shown?.sets.length ?? 0;
  elements["set-label"].textContent = shown?.sets.length === 1 ? "Set" : "Sets";
  elements["log-title"].textContent = !active && shown ? "Last workout" : "Workout log";
  setDate(shown?.startedAt ?? Date.now());
  renderLog(shown);

  if (active) {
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
  elements.error.textContent = error?.name === "QuotaExceededError"
    ? "Storage is full. The change could not be saved."
    : error?.message || "The workout could not be saved to this device.";
  elements.error.hidden = false;
}

elements.start.addEventListener("click", async () => {
  const saved = await persist(currentLog => {
    if (activeWorkout(currentLog)) return;
    currentLog.workouts.unshift({
      id: (currentLog.workouts[0]?.id ?? 0) + 1,
      startedAt: Date.now(),
      finishedAt: null,
      sets: [],
    });
  }, "Workout started.", "");
  if (saved) exercise.focus();
});

exercise.addEventListener("change", fillSetInputs);

elements["set-form"].addEventListener("submit", async event => {
  event.preventDefault();
  const workout = activeWorkout(log);
  if (!workout) return;
  const set = {
    exercise: exercise.value,
    reps: reps.valueAsNumber,
    weight: weight.value === "" ? null : weight.valueAsNumber,
  };
  if (!Number.isSafeInteger(set.reps) || set.reps < 1) {
    showError(new Error("Enter a positive whole number of reps."));
    reps.focus();
    return;
  }
  if (set.weight !== null && (!Number.isFinite(set.weight) || set.weight < 0)) {
    showError(new Error("Enter a non-negative weight in kilograms."));
    weight.focus();
    return;
  }
  if (!exerciseNames(log).includes(set.exercise)) {
    showError(new Error("Choose an exercise."));
    exercise.focus();
    return;
  }
  const saved = await persist(currentLog => {
    sessionForUpdate(currentLog, workout.id).sets.push(set);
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
  setDate(Date.now());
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

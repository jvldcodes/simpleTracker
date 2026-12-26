const databaseName = "simpletracker-pwa";
const storeName = "log";
const recordKey = "workouts";

export function openLog() {
  return new Promise((resolve, reject) => {
    const request = indexedDB.open(databaseName, 1);
    request.onupgradeneeded = () => request.result.createObjectStore(storeName);
    request.onsuccess = () => {
      const database = request.result;
      database.onversionchange = () => database.close();
      resolve(database);
    };
    request.onerror = () => reject(request.error);
    request.onblocked = () => reject(new Error("Close the other SimpleTracker tabs and reload."));
  });
}

function accessLog(database, change) {
  return new Promise((resolve, reject) => {
    const transaction = database.transaction(storeName, change ? "readwrite" : "readonly");
    const store = transaction.objectStore(storeName);
    const read = store.get(recordKey);
    let log;
    let failure;

    read.onsuccess = () => {
      log = read.result ?? { workouts: [], customExercises: [] };
      if (!change) return;
      try {
        change(log);
        store.put(log, recordKey);
      } catch (error) {
        failure = error;
        transaction.abort();
      }
    };

    transaction.oncomplete = () => resolve(log);
    transaction.onabort = () => reject(failure ?? transaction.error);
  });
}

export function readLog(database) {
  return accessLog(database);
}

export function updateLog(database, change) {
  return accessLog(database, change);
}

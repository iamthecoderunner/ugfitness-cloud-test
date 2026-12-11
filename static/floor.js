"use strict";

const feed = document.getElementById("floorDisplay").dataset.feed;
const time = new Intl.DateTimeFormat("en-PH", {timeZone: "Asia/Manila", timeStyle: "medium"});
const show = (id, value) => {
  const element = document.getElementById(id);
  if (element.textContent !== String(value)) element.textContent = value;
};
let lastUpdated = null;
let inFlight = false;
let timer;

async function refresh() {
  if (document.hidden || inFlight) return;
  inFlight = true;
  try {
    const response = await fetch(feed, {cache: "no-store", signal: AbortSignal.timeout(5000)});
    if (!response.ok) throw new Error("Floor feed unavailable");
    const snapshot = await response.json();
    if (!Number.isInteger(snapshot.people) || typeof snapshot.crowd !== "string") {
      throw new Error("Invalid floor snapshot");
    }
    show("people", snapshot.people);
    show("crowd", snapshot.crowd + " crowd level");
    show("temp", Number.isFinite(snapshot.celsius) ? snapshot.celsius.toFixed(1) : "—");
    show("humidity", Number.isFinite(snapshot.humidity) ? snapshot.humidity.toFixed(0) : "—");
    show("reading", snapshot.sample_label || "No recorded reading");
    show("scan", snapshot.feedback || "Waiting for a scan");
    lastUpdated = new Date();
    show("sync", "Updated " + time.format(lastUpdated) + " PHT");
  } catch {
    if (!lastUpdated) {
      show("crowd", "Occupancy unavailable");
      show("reading", "Sensor data unavailable");
    }
    show("scan", "Reader status unavailable");
    show("sync", lastUpdated
      ? "Data stale · Last updated " + time.format(lastUpdated) + " PHT · Retrying"
      : "Connection interrupted · Retrying");
  } finally {
    inFlight = false;
    if (!document.hidden) timer = setTimeout(refresh, 2000);
  }
}

document.addEventListener("visibilitychange", () => {
  clearTimeout(timer);
  refresh();
});
refresh();

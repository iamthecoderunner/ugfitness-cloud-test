"use strict";

const display = document.getElementById("floorDisplay");
const feed = display.dataset.feed;
const crowd = document.getElementById("crowd");
const entrance = document.getElementById("scan");
const time = new Intl.DateTimeFormat("en-PH", {timeZone: "Asia/Manila", timeStyle: "medium"});
const crowdLevels = new Map([["Low", "low"], ["Moderate", "moderate"], ["High", "high"]]);
const feedbackResults = new Map([
  ["Check-in recorded", "accepted"],
  ["Checkout recorded", "accepted"],
  ["Please see the front desk", "attention"],
]);
const show = (id, value) => {
  const element = document.getElementById(id);
  if (element.textContent !== String(value)) element.textContent = value;
};
let lastUpdated = null;
let hasReading = false;
let inFlight = false;
let timer;

async function refresh() {
  if (document.hidden || inFlight) return;
  inFlight = true;
  try {
    const response = await fetch(feed, {cache: "no-store", signal: AbortSignal.timeout(5000)});
    if (!response.ok) throw new Error("Floor feed unavailable");
    const snapshot = await response.json();
    if (!Number.isInteger(snapshot.people) || snapshot.people < 0 || !crowdLevels.has(snapshot.crowd)) {
      throw new Error("Invalid floor snapshot");
    }
    show("people", snapshot.people);
    crowd.dataset.level = crowdLevels.get(snapshot.crowd);
    show("crowd", snapshot.crowd + " crowd level");
    show("temp", Number.isFinite(snapshot.celsius) ? snapshot.celsius.toFixed(1) : "—");
    show("humidity", Number.isFinite(snapshot.humidity) ? snapshot.humidity.toFixed(0) : "—");
    hasReading = Number.isFinite(snapshot.celsius) || Number.isFinite(snapshot.humidity);
    show("reading", snapshot.sample_label || (hasReading ? "Sample age unavailable" : "No recorded reading"));
    const result = feedbackResults.get(snapshot.feedback);
    entrance.dataset.result = result || "idle";
    show("scan", result ? snapshot.feedback : "Waiting for a scan");
    lastUpdated = new Date();
    display.dataset.connection = "live";
    show("connection", "Live feed");
    show("sync", "Updated " + time.format(lastUpdated) + " PHT");
  } catch {
    if (!lastUpdated) {
      show("crowd", "Occupancy unavailable");
      show("reading", "Sensor data unavailable");
    } else {
      show("reading", hasReading ? "Showing the last received sample" : "No recorded reading");
    }
    entrance.dataset.result = "idle";
    show("scan", "Reader status unavailable");
    display.dataset.connection = lastUpdated ? "stale" : "disconnected";
    show("connection", lastUpdated ? "Feed interrupted" : "Connection interrupted");
    show("sync", lastUpdated
      ? "Data stale · Last updated " + time.format(lastUpdated) + " PHT · Retrying"
      : "Retrying automatically");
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

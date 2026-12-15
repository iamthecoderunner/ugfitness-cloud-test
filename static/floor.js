"use strict";

const display = document.getElementById("floorDisplay");
const feed = display.dataset.feed;
const crowd = document.getElementById("crowd");
const entrance = document.getElementById("scan");
const time = new Intl.DateTimeFormat("en-PH", {timeZone: "Asia/Manila", timeStyle: "medium"});
const crowdLevels = new Map([["Low", "low"], ["Moderate", "moderate"], ["High", "high"]]);
const occupancyBasis = "Occupancy is estimated from recorded check-ins and checkouts.";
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

function showMeasurement(id, value, decimals) {
  const available = Number.isFinite(value);
  show(id, available ? value.toFixed(decimals) : "No reading yet");
  document.getElementById(id).dataset.empty = String(!available);
}

function updateAge() {
  const seconds = Math.floor((Date.now() - lastUpdated.getTime()) / 1000);
  if (seconds < 10) return "just now";
  if (seconds < 60) return `${seconds} sec ago`;
  if (seconds < 3600) return `${Math.floor(seconds / 60)} min ago`;
  return `${Math.floor(seconds / 3600)} hr ago`;
}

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
    const readerReporting = snapshot.reporting?.reader === true;
    display.dataset.readerUnconfirmed = String(!readerReporting);
    show("people", snapshot.people);
    document.getElementById("people").dataset.empty = "false";
    show("occupancyNote", readerReporting ? "People inside" : "Recorded count may be incomplete");
    crowd.dataset.level = crowdLevels.get(snapshot.crowd);
    show("crowd", snapshot.crowd);
    show("floorGuidance", !readerReporting
      ? "Card reader reporting unconfirmed. Ask the front desk for current availability."
      : snapshot.crowd === "High"
      ? "Ask the front desk about available workout areas. Occupancy is estimated from recorded visits."
      : occupancyBasis);
    showMeasurement("temp", snapshot.celsius, 1);
    showMeasurement("humidity", snapshot.humidity, 0);
    hasReading = Number.isFinite(snapshot.celsius) || Number.isFinite(snapshot.humidity);
    const olderSample = /^Last sample (\d+) min ago$/.exec(snapshot.sample_label ?? "");
    const freshLabel = snapshot.sample_label === "Sample received within the last minute";
    const currentSample = freshLabel && snapshot.reporting?.sensor === true;
    display.dataset.sampleState = hasReading && !currentSample ? "stale" : "current";
    const sampleLabel = currentSample ? snapshot.sample_label
      : olderSample ? `Last reported sample · ${olderSample[1]} min ago. Ask staff for current conditions.`
      : "Current conditions unconfirmed. Ask staff for current readings.";
    show("reading", hasReading ? sampleLabel : "No current readings. Ask staff for indoor conditions.");
    const result = feedbackResults.get(snapshot.feedback);
    entrance.dataset.result = result || "idle";
    show("scan", result ? snapshot.feedback : "Tap your card");
    lastUpdated = new Date();
    display.dataset.connection = "live";
    show("connection", "Live updates");
    show("sync", "Updated just now");
    document.getElementById("sync").title = time.format(lastUpdated) + " PHT";
  } catch {
    if (!lastUpdated) {
      show("people", "Count unavailable");
      show("crowd", "Level unavailable");
      show("temp", "Unavailable");
      show("humidity", "Unavailable");
      show("reading", "Sensor data unavailable");
    } else {
      show("occupancyNote", "Last reported count");
      display.dataset.sampleState = hasReading ? "stale" : "current";
      show("reading", hasReading ? "Last reported readings" : "");
    }
    entrance.dataset.result = "idle";
    display.dataset.readerUnconfirmed = "true";
    show("scan", "Reader status unavailable");
    show("floorGuidance", lastUpdated
      ? "Showing last reported conditions. Ask the front desk for current information."
      : "Ask the front desk for current gym information.");
    display.dataset.connection = lastUpdated ? "stale" : "disconnected";
    show("connection", "Connection interrupted");
    show("sync", lastUpdated
      ? "Last reported " + updateAge() + " · Reconnecting"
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

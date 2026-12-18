"use strict";

const $ = id => document.getElementById(id);
const timeZone = "Asia/Manila";
const dateTime = new Intl.DateTimeFormat("en-PH", {
  timeZone, month: "short", day: "numeric", hour: "2-digit", minute: "2-digit", second: "2-digit",
});
const fmt = value => value ? dateTime.format(new Date(value)) : "Not recorded";
const groups = {
  live: {label: "Visits", interval: 3000, run: refreshLive},
  facility: {label: "Gym data", interval: 15000, run: refreshFacility},
  history: {label: "History", interval: 60000, run: refreshHistory},
  attendance: {label: "Attendance", interval: 300000, run: refreshAttendance},
};
const historyBuckets = {1: 1, 6: 5, 24: 15, 168: 60};
const requests = new Set();
let staffUser = null;
let csrfToken = null;
let sessionGeneration = 0;
let activeView = "monitor";
let historyData = null;
let historyState = "waiting";
let environmentSample = null;
let environmentReceivedAt = 0;
let sampleRefreshFailed = false;
let crowdLevel = null;
let liveDevices = [];
let attendanceAsOf = null;
let bandsDirty = false;

function ageLabel(value) {
  const seconds = Math.max(0, Math.floor((Date.now() - new Date(value).getTime()) / 1000));
  if (!Number.isFinite(seconds)) return "Update time unavailable";
  if (seconds < 10) return "just now";
  if (seconds < 60) return `${seconds} sec ago`;
  if (seconds < 3600) return `${Math.floor(seconds / 60)} min ago`;
  if (seconds < 86400) return `${Math.floor(seconds / 3600)} hr ago`;
  return `${Math.floor(seconds / 86400)} d ago`;
}

function setMetric(id, value, missingText) {
  const element = $(id);
  element.textContent = value ?? missingText;
  element.dataset.missing = String(value == null);
}

function resetMetrics() {
  crowdLevel = environmentSample = null;
  liveDevices = [];
  sampleRefreshFailed = false;
  setMetric("occupancy", null, "Checking count");
  setMetric("tempC", null, "Checking sensor");
  setMetric("humidity", null, "Checking sensor");
  $("occupancyContext").textContent = "People checked in";
  $("crowd").textContent = "Checking level";
  $("crowd").className = "badge";
  $("crowdRetained").hidden = true;
  $("crowdInsight").textContent = "";
  renderFeedSummary("environmentInsight", "");
  $("tempF").textContent = "";
  $("readingAt").textContent = "";
  $("readingAt").removeAttribute("title");
  $("readingAt").classList.remove("stale-reading");
  for (const indicator of document.querySelectorAll(".conditions-card .reading-stale")) indicator.hidden = true;
}

function renderRows(id, rows, emptyMessage = "No records") {
  const body = $(id);
  const focusKey = body.contains(document.activeElement) && document.activeElement.dataset.actionKey;
  body.replaceChildren();
  if (!rows.length) {
    const cell = body.insertRow().insertCell();
    cell.colSpan = body.closest("table").tHead.rows[0].cells.length;
    cell.className = "empty-row";
    cell.textContent = emptyMessage;
  } else {
    for (const values of rows) {
      const row = body.insertRow();
      for (const value of values) {
        const cell = row.insertCell();
        if (value instanceof Node) cell.append(value);
        else cell.textContent = value ?? "";
      }
    }
  }
  if (focusKey) {
    const action = Array.from(body.querySelectorAll("[data-action-key]"))
      .find(button => button.dataset.actionKey === focusKey);
    (action ?? body.closest("[tabindex]"))?.focus({preventScroll: true});
  }
}

function badge(status, label = status) {
  const element = document.createElement("span");
  element.className = "badge";
  if (/^[A-Z_]+$/.test(status)) element.classList.add(status);
  element.textContent = label;
  return element;
}

function renderFeedSummary(id, label, tone = "neutral") {
  const summary = $(id);
  if (summary.textContent !== label) summary.textContent = label;
  summary.dataset.tone = tone;
}

async function api(path, options = {}) {
  const generation = sessionGeneration;
  const controller = new AbortController();
  requests.add(controller);
  const timer = setTimeout(() => controller.abort(), 8000);
  try {
    const response = await fetch(path, {
      ...options, credentials: "same-origin", cache: "no-store", signal: controller.signal,
      headers: {
        "Accept": "application/json", "Content-Type": "application/json",
        ...(csrfToken && options.method ? {"X-CSRF-Token": csrfToken} : {}), ...options.headers,
      },
    });
    const data = await response.json().catch(() => null);
    if (generation !== sessionGeneration) throw new DOMException("Session changed", "AbortError");
    if (response.status === 401 && staffUser && path !== "/api/auth/login") {
      showLogin("Your session has ended. Sign in again.");
    }
    if (!response.ok) throw new Error(data?.message || "Request failed (" + response.status + ").");
    if (!data || typeof data !== "object") throw new Error("The server did not return dashboard data.");
    return data;
  } catch (error) {
    if (error.name === "AbortError") {
      throw new Error(generation === sessionGeneration ? "The request timed out." : "Session changed.");
    }
    if (error instanceof TypeError) throw new Error("Unable to reach the dashboard. Check the connection.");
    throw error;
  } finally {
    clearTimeout(timer);
    requests.delete(controller);
  }
}

function showLogin(message = "") {
  const hadSession = Boolean(staffUser);
  if (staffUser) {
    sessionGeneration++;
    for (const controller of requests) controller.abort();
    for (const group of Object.values(groups)) {
      group.lastSuccess = null;
      group.failed = false;
      group.revision = (group.revision ?? 0) + 1;
    }
    for (const table of ["membersBody", "tempCardsBody", "walkinsBody", "occupantsBody",
                         "activityBody", "nodesBody", "alertBody"]) $(table).replaceChildren();
    for (const id of ["checkoutNotice", "alertStatus", "deviceStatusNote", "bandStatus", "memberNotice", "tempNotice",
                      "walkinNotice", "sessionNotice", "reasonHelp", "cardHelp", "inactivateHelp", "memberListStatus",
                      "walkinListStatus"]) $(id).textContent = "";
    for (const id of ["cardDialog", "reasonDialog", "inactivateDialog"]) $(id).close();
    for (const id of ["memberSearch", "memberForm", "tempForm", "walkinForm", "cardForm", "reasonForm",
                      "bandForm"]) $(id).reset();
    $("memberForm").classList.add("hidden");
    $("memberFormTitle").textContent = "";
    $("wUid").replaceChildren();
    editingMember = assigningMember = memberFormTrigger = reasonOperation = null;
    bandsDirty = false;
    memberSearchVersion++;
    walkinListVersion++;
    historyData = attendanceAsOf = null;
    historyState = "waiting";
    $("historyTable").open = false;
    renderHistory();
    $("historyFreshness").textContent = "";
    $("attendanceData").hidden = true;
    $("attendanceDays").replaceChildren();
    for (const id of ["attendanceSummary", "attendanceBreakdown", "attendancePeak", "attendanceToday"]) {
      $(id).replaceChildren();
    }
    $("attendanceNote").textContent = "Checking recorded check-ins";
    resetMetrics();
    renderFeedSummary("deviceSummary", "Checking devices");
    renderFeedSummary("alertSummary", "Checking alerts");
    $("thresholds").replaceChildren();
    delete $("thresholds").dataset.bands;
  }
  staffUser = null;
  csrfToken = null;
  $("who").textContent = "";
  $("password").value = "";
  $("app").classList.add("hidden");
  $("loginBox").classList.remove("hidden");
  $("accountBar").classList.add("hidden");
  $("skipDashboard").classList.add("hidden");
  $("loginError").textContent = message;
  if (hadSession) $("username").focus();
}

function showApp(user, token) {
  sessionGeneration++;
  staffUser = user;
  csrfToken = token;
  const canSetBands = ["ADMIN", "MANAGEMENT"].includes(user.role);
  $("bands").classList.toggle("hidden", !canSetBands);
  $("settingsNav").classList.toggle("hidden", !canSetBands);
  $("loginBox").classList.add("hidden");
  $("app").classList.remove("hidden");
  $("accountBar").classList.remove("hidden");
  $("skipDashboard").classList.remove("hidden");
  $("password").value = "";
  const roleLabels = {ADMIN: "Administrator", MANAGEMENT: "Management", STAFF: "Staff"};
  $("who").textContent = user.full_name + " · " + (roleLabels[user.role] ?? "Staff");
  resetMetrics();
  $("historyNote").textContent = "Checking recorded samples";
  for (const id of ["occupantsBody", "activityBody", "nodesBody", "alertBody"]) renderRows(id, [], "Loading…");
  selectView("monitor");
}

$("loginForm").onsubmit = async event => {
  event.preventDefault();
  $("signIn").disabled = true;
  $("loginError").textContent = "";
  try {
    const response = await api("/api/auth/login", {
      method: "POST", body: JSON.stringify({username: $("username").value, password: $("password").value}),
    });
    showApp(response.user, response.csrf_token);
    $("monitorHeading").focus();
  } catch (error) {
    $("loginError").textContent = error.message;
    $("password").select();
  } finally {
    $("signIn").disabled = false;
  }
};

$("logoutBtn").onclick = async () => {
  $("logoutBtn").disabled = true;
  try {
    await api("/api/auth/logout", {method: "POST"});
    showLogin();
  } catch (error) {
    $("sessionNotice").textContent = error.message;
  } finally {
    $("logoutBtn").disabled = false;
  }
};

function selectView(view) {
  activeView = view;
  for (const button of $("staffNav").querySelectorAll("button[data-view]")) {
    const selected = button.dataset.view === view;
    button.classList.toggle("active", selected);
    button.setAttribute("aria-pressed", String(selected));
    $(button.dataset.view).classList.toggle("hidden", !selected);
  }
  if (view === "monitor") {
    drawCharts();
    renderSync();
    refreshAll();
  } else if (view === "members") {
    loadMembers();
  } else {
    loadWalkins();
  }
  renderConsoleStatus();
}
for (const button of $("staffNav").querySelectorAll("button[data-view]")) {
  button.onclick = () => {
    selectView(button.dataset.view);
    $(button.dataset.view).querySelector("h1").focus();
  };
}
$("settingsNav").onclick = event => {
  event.preventDefault();
  if ($("bands").classList.contains("hidden")) return;
  selectView("monitor");
  $("bandsHeading").focus();
};

function canPoll() {
  return staffUser && activeView === "monitor" && !document.hidden;
}

function renderConsoleStatus() {
  const feeds = Object.values(groups);
  const failed = feeds.filter(group => group.failed);
  let state = "waiting";
  let label = "Connecting to gym data";
  if (!canPoll()) {
    label = "Monitoring paused";
  } else if (failed.some(group => !group.lastSuccess)) {
    state = "offline";
    label = "Some updates unavailable";
  } else if (failed.length) {
    state = "stale";
    label = "Showing last reported data";
  } else if (feeds.every(group => group.lastSuccess)) {
    state = "fresh";
    label = "Gym data up to date";
  }
  const status = $("consoleStatus");
  status.dataset.state = state;
  if (status.textContent !== label) status.textContent = label;
}

function renderSync() {
  renderConsoleStatus();
  $("sync").replaceChildren(...Object.values(groups).map(group => {
    const item = document.createElement("li");
    const stamp = group.lastSuccess ? ageLabel(group.lastSuccess) : "";
    if (group.lastSuccess) item.title = fmt(group.lastSuccess) + " PHT";
    item.classList.toggle("unavailable", Boolean(group.failed));
    item.textContent = group.label + " · " + (
      group.failed ? stamp ? "Last reported " + stamp : "Unavailable" : stamp ? "Updated " + stamp : "Checking"
    );
    return item;
  }));
  const liveRetained = groups.live.failed && Boolean(groups.live.lastSuccess);
  const readers = liveDevices.filter(node => (node.node_type ?? node.node_code?.split("-")[0]) === "RFID" &&
    node.node_status !== "DISABLED");
  const readersReporting = readers.length > 0 && readers.every(node => node.node_status === "ONLINE");
  const countUnconfirmed = crowdLevel !== null && !readersReporting;
  $("occupancyContext").textContent = liveRetained ? "Last reported count"
    : countUnconfirmed ? "Recorded count · May be incomplete" : "People checked in";
  $("crowdRetained").hidden = !liveRetained;
  if (groups.live.failed && !groups.live.lastSuccess) {
    setMetric("occupancy", null, "Count unavailable");
    $("crowd").textContent = "Level unavailable";
  }
  const crowdAdvice = countUnconfirmed
    ? "Card reader reporting is unconfirmed. Verify recent check-ins and the floor before guiding arrivals."
    : liveRetained ? "Confirm recent visits before using the last reported count to guide arrivals."
    : crowdLevel === "HIGH" ? "Check the gym floor and direct arrivals to available workout areas."
    : crowdLevel === "MODERATE" ? "Check equipment availability in the busiest areas."
    : "";
  renderFeedSummary("crowdInsight", crowdAdvice, countUnconfirmed || liveRetained ? "warning" : "neutral");
  const sampleTime = environmentSample?.recorded_at;
  const time = Date.parse(sampleTime);
  const reportedAge = environmentSample?.sample_age_seconds;
  const seconds = Number.isFinite(reportedAge) && reportedAge >= 0
    ? reportedAge + (performance.now() - environmentReceivedAt) / 1000 : (Date.now() - time) / 1000;
  const hasAge = Number.isFinite(seconds) && seconds >= 0;
  const stale = hasAge && seconds >= 60;
  const sensorReporting = liveDevices.some(node => node.node_code === "COMFORT-01" && node.node_status === "ONLINE");
  const current = !sampleRefreshFailed && sensorReporting && hasAge && !stale;
  const unconfirmed = Boolean(environmentSample && !current);
  $("readingAt").classList.toggle("stale-reading", unconfirmed);
  for (const indicator of document.querySelectorAll(".conditions-card .reading-stale")) {
    indicator.hidden = !unconfirmed;
    indicator.textContent = sampleRefreshFailed ? "Last reported" : stale ? "Stale" : "Unconfirmed";
  }
  if (hasAge) {
    const label = stale && !sampleRefreshFailed ? "Stale sample" : current ? "Sample" : "Last reported sample";
    $("readingAt").textContent = `${label} · ${ageLabel(Date.now() - seconds * 1000)}`;
  } else {
    $("readingAt").textContent = environmentSample ? "Reading time unavailable" : "";
  }
  if (Number.isFinite(time)) {
    $("readingAt").title = fmt(sampleTime) + " PHT";
  } else {
    $("readingAt").removeAttribute("title");
  }
  renderEnvironmentInsight(current, sensorReporting);
  for (const timestamp of $("nodesBody").querySelectorAll("time")) timestamp.textContent = ageLabel(timestamp.dateTime);
  const freshness = $("readingAt").textContent;
  if ($("historyFreshness").textContent !== freshness) $("historyFreshness").textContent = freshness;
  $("historyFreshness").classList.toggle("stale-reading", unconfirmed);
}

function renderEnvironmentInsight(current, sensorReporting) {
  if (!environmentSample) {
    renderFeedSummary("environmentInsight", "");
  } else if (!current) {
    const advice = sensorReporting ? "Confirm a fresh sensor sample before acting on these readings."
      : "Check Environment Sensor reporting and confirm a fresh sample before acting.";
    renderFeedSummary("environmentInsight", `Current conditions unconfirmed. ${advice}`, "warning");
  } else {
    const thresholds = environmentSample.advisory_thresholds;
    const metrics = [
      ["Temperature", environmentSample.temperature_c, thresholds?.temperature_c, " °C"],
      ["Humidity", environmentSample.humidity, thresholds?.humidity_percent, "% RH"],
    ].filter(([, , limit]) => Number.isFinite(limit));
    const reached = metrics.filter(([, value, limit]) => value >= limit);
    if (reached.length) {
      const alerts = reached.map(([label, , limit, unit]) => `${label} is at or above the ${limit}${unit} advisory.`);
      renderFeedSummary("environmentInsight", alerts.join(" ") + " Check ventilation and verify the next reading.", "warning");
    } else if (metrics.length) {
      const limits = metrics.map(([label, , limit, unit]) => `${label.toLowerCase()} ${limit}${unit}`);
      renderFeedSummary("environmentInsight", `Below advisory settings for ${limits.join(" and ")}.`);
    } else {
      renderFeedSummary("environmentInsight", "Advisory settings unavailable.");
    }
  }
}

function refreshGroup(name, force = false) {
  const group = groups[name];
  if (!canPoll()) return Promise.resolve();
  if (group.inflight) {
    if (force && !group.queued) {
      group.revision = (group.revision ?? 0) + 1;
      group.queued = group.inflight.then(() => {
        group.queued = null;
        return refreshGroup(name);
      });
    }
    return group.queued || group.inflight;
  }
  const generation = sessionGeneration;
  const revision = group.revision;
  const current = () => canPoll() && generation === sessionGeneration && revision === group.revision;
  group.inflight = (async () => {
    try {
      await group.run(current);
      if (current()) {
        group.lastSuccess = new Date();
        group.failed = false;
      }
    } catch {
      if (current()) group.failed = true;
    } finally {
      group.inflight = null;
      if (current()) renderSync();
    }
  })();
  return group.inflight;
}

function refreshAll(force = false) {
  return Promise.all(Object.keys(groups).map(name => refreshGroup(name, force)));
}
$("refreshAll").onclick = async () => {
  $("refreshAll").disabled = true;
  try {
    await refreshAll(true);
  } finally {
    $("refreshAll").disabled = false;
  }
};

function correctionButton(visit) {
  const button = actionButton("Manual checkout", () => showReasonDialog(
    "Manual checkout", "Close the visit for " + visit.name + ".",
    "/api/visits/" + visit.visit_id + "/force-checkout", "checkoutNotice",
    "Checkout recorded.", () => refreshGroup("live", true)
  ));
  button.dataset.actionKey = "checkout-" + visit.visit_id;
  return button;
}

function renderCrowdBands({low_max: low, moderate_max: moderate}, status) {
  const scale = $("thresholds");
  const signature = `${low}/${moderate}/${status}`;
  if (scale.dataset.bands === signature) return;
  const bands = [
    ["LOW", "Low", `≤ ${low}`],
    ["MODERATE", "Moderate", `${low + 1}–${moderate}`],
    ["HIGH", "High", `≥ ${moderate + 1}`],
  ];
  scale.replaceChildren(...bands.map(([name, label, range]) => {
    const band = document.createElement("li");
    band.className = "crowd-band " + name;
    if (name === status) band.setAttribute("aria-current", "true");
    const title = document.createElement("span");
    title.textContent = label;
    const threshold = document.createElement("strong");
    threshold.textContent = range;
    band.append(title, " ", threshold);
    return band;
  }));
  scale.dataset.bands = signature;
}

async function refreshLive(current) {
  const snapshot = await api("/api/dashboard/live");
  if (!current()) return;
  setMetric("occupancy", snapshot.occupancy, "Count unavailable");
  $("crowd").replaceWith(Object.assign(badge(snapshot.crowd_status), {id: "crowd"}));
  crowdLevel = snapshot.crowd_status;
  renderCrowdBands(snapshot.thresholds, snapshot.crowd_status);
  renderRows("occupantsBody", snapshot.occupants.map(visit => [
    visit.name, visit.type === "WALK_IN" ? "Walk-in" : "Member", fmt(visit.check_in_at), correctionButton(visit)
  ]), "No one is currently checked in.");
  renderRows("activityBody", snapshot.activity.map(event => [
    badge(event.result, event.result.replaceAll("_", " ")), event.message, fmt(event.scanned_at)
  ]), "No card reader activity recorded.");
  if (!bandsDirty) {
    $("bandLow").value = snapshot.thresholds.low_max;
    $("bandMed").value = snapshot.thresholds.moderate_max;
  }
}

function alertAction(notice) {
  const button = actionButton("Acknowledge", async () => {
    button.disabled = true;
    try {
      await api("/api/alerts/" + notice.id + "/ack", {method: "POST"});
      await refreshGroup("facility", true);
    } catch (error) {
      $("alertStatus").textContent = error.message;
    } finally {
      button.disabled = false;
    }
  });
  button.dataset.actionKey = "ack-" + notice.id;
  return button;
}

const deviceNames = new Map([
  ["RFID", "Membership Card Reader"], ["RFID-01", "Membership Card Reader"],
  ["COMFORT", "Environment Sensor"], ["COMFORT-01", "Environment Sensor"],
]);

function deviceIdentity(node) {
  const identity = document.createElement("div");
  const label = document.createElement("strong");
  const code = document.createElement("small");
  const location = document.createElement("small");
  label.textContent = deviceNames.get(node.node_type) ?? deviceNames.get(node.node_code) ?? "Gym device";
  code.textContent = node.node_code;
  code.className = "device-code";
  location.className = "device-location";
  location.textContent = node.location || "Location not set";
  identity.append(label, code, location);
  return identity;
}

function lastDeviceUpdate(value) {
  if (!value || !Number.isFinite(Date.parse(value))) return "No update received";
  const timestamp = document.createElement("time");
  timestamp.dateTime = value;
  timestamp.title = fmt(value) + " PHT";
  timestamp.textContent = ageLabel(value);
  return timestamp;
}

async function refreshFacility(current) {
  const paths = ["/api/comfort/latest", "/api/nodes", "/api/alerts"];
  const results = await Promise.allSettled(paths.map(path => api(path)));
  if (!current()) return;
  const [comfort, devices, notices] = results.map(result => result.status === "fulfilled" ? result.value : null);
  sampleRefreshFailed = !comfort;
  if (comfort) {
    const available = comfort.reading !== null;
    environmentSample = available ? comfort : null;
    environmentReceivedAt = performance.now();
    setMetric("tempC", available ? comfort.temperature_c.toFixed(1) + " °C" : null, "No reading yet");
    $("tempF").textContent = available ? comfort.temperature_f.toFixed(1) + " °F" : "";
    setMetric("humidity", available ? comfort.humidity.toFixed(1) + " %" : null, "No reading yet");
    if (!comfort.recorded_at) $("readingAt").textContent = "";
  } else if (!environmentSample) {
    setMetric("tempC", null, "Reading unavailable");
    setMetric("humidity", null, "Reading unavailable");
  }
  liveDevices = devices?.nodes ?? [];
  if (devices) {
    const active = devices.nodes.filter(node => node.node_status !== "DISABLED");
    const online = active.filter(node => node.node_status === "ONLINE").length;
    renderFeedSummary("deviceSummary", active.length ? `${online} of ${active.length} online` : "No active devices",
      active.length ? (online === active.length ? "healthy" : "warning") : "neutral");
    const notes = [];
    if (active.some(node => node.node_status === "STALE")) notes.push("Stale devices have delayed updates.");
    if (active.some(node => node.node_status === "OFFLINE")) notes.push("Offline devices have stopped reporting.");
    if (active.some(node => node.node_status === "UNKNOWN")) notes.push("Devices with unknown status have no recorded contact.");
    if (notes.length) notes.push("Check power and Wi-Fi at the affected device.");
    renderFeedSummary("deviceStatusNote", notes.join(" "), notes.length ? "warning" : "neutral");
    renderRows("nodesBody", devices.nodes.map(node => [
      deviceIdentity(node), node.location || "Location not set", badge(node.node_status), lastDeviceUpdate(node.last_seen_at)
    ]), "No devices configured.");
  } else {
    renderFeedSummary("deviceSummary", "Unavailable", "warning");
    if ($("nodesBody").querySelector(".empty-row")) renderRows("nodesBody", [], "Device status unavailable.");
    else renderFeedSummary("deviceStatusNote", "Showing last reported device status. Retry before relying on these states.", "warning");
  }
  if (notices) {
    const count = notices.alerts.length;
    const critical = notices.alerts.filter(notice => notice.severity === "CRITICAL").length;
    const total = count === 100 ? "100+" : count;
    const label = count ? `${total} open${critical ? ` · ${critical} critical` : ""}` : "No open alerts";
    renderFeedSummary("alertSummary", label, critical ? "critical" : count ? "warning" : "healthy");
    $("alertStatus").textContent = count ? `${total} awaiting review. Compare environmental alerts with the latest sample.` : "";
    renderRows("alertBody", notices.alerts.map(notice => {
      const message = document.createElement("span");
      message.append(badge(notice.severity), document.createTextNode(" " + notice.message));
      return [fmt(notice.created_at), message, alertAction(notice)];
    }), "No open alerts.");
  } else {
    renderFeedSummary("alertSummary", "Unavailable", "warning");
    $("alertStatus").textContent = "Could not refresh alerts.";
  }
  if (results.some(result => result.status === "rejected")) throw new Error("Facility refresh incomplete");
}

function attendanceBreakdown(days) {
  if (!days.every(day => Number.isSafeInteger(day.member_check_ins) && Number.isSafeInteger(day.walkin_check_ins))) {
    return "Member and walk-in counts unavailable";
  }
  const members = days.reduce((sum, day) => sum + day.member_check_ins, 0);
  const walkins = days.reduce((sum, day) => sum + day.walkin_check_ins, 0);
  return `${members} member · ${walkins} walk-in`;
}

async function refreshAttendance(current) {
  try {
    const {days, as_of: asOf} = await api("/api/dashboard/attendance");
    if (!current()) return;
    const completed = days.filter(day => day.complete);
    const today = days.find(day => !day.complete);
    if (!completed.length || !today || !Number.isFinite(Date.parse(asOf))) throw new Error("Incomplete attendance summary");
    const total = completed.reduce((sum, day) => sum + day.check_ins, 0);
    const peak = Math.max(...completed.map(day => day.check_ins));
    const peakDays = completed.filter(day => day.check_ins === peak);
    $("attendanceSummary").textContent = `${total} check-ins across ${completed.length} completed days` +
      ` · ${(total / completed.length).toFixed(1)} per day`;
    $("attendanceBreakdown").textContent = attendanceBreakdown(completed);
    $("attendancePeak").textContent = `Highest recorded completed day ${peak}` + (peak === 0 ? ""
      : peakDays.length === 1 ? ` · ${historyDay.format(new Date(peakDays[0].date))}` : ` · ${peakDays.length} days tied`);
    $("attendanceDays").replaceChildren(...completed.map(day => {
      const cell = document.createElement("li");
      const date = document.createElement("time");
      const count = document.createElement("strong");
      const track = document.createElement("div");
      const bar = document.createElement("span");
      date.dateTime = day.date;
      date.textContent = historyDay.format(new Date(day.date));
      count.textContent = day.check_ins;
      track.className = "attendance-bar";
      track.setAttribute("aria-hidden", "true");
      bar.style.inlineSize = `${peak > 0 ? day.check_ins / peak * 100 : 0}%`;
      track.append(bar);
      cell.append(date, count, track);
      return cell;
    }));
    const partialTitle = document.createElement("span");
    partialTitle.textContent = `Today so far · ${historyDay.format(new Date(today.date))}`;
    const partialCount = document.createElement("strong");
    partialCount.textContent = `${today.check_ins} check-ins`;
    $("attendanceToday").replaceChildren(partialTitle, partialCount, attendanceBreakdown([today]));
    attendanceAsOf = asOf;
    $("attendanceNote").textContent = `Recorded check-ins · Philippine time · Updated ${fmt(asOf)} PHT`;
    $("attendanceData").hidden = false;
  } catch (error) {
    if (current()) {
      $("attendanceNote").textContent = attendanceAsOf
        ? `Attendance could not refresh. Showing records as of ${fmt(attendanceAsOf)} PHT.`
        : "Recorded attendance unavailable.";
    }
    throw error;
  }
}

async function refreshHistory(current) {
  const hours = Number($("historyRange").value);
  const bucket = historyBuckets[hours];
  const requestedAt = Date.now();
  try {
    const result = await api("/api/comfort/history?hours=" + hours + "&limit=200&bucket_minutes=" + bucket);
    if (!current()) return;
    const rows = result.readings
      .map(row => ({...row, time: Date.parse(row.recorded_at)}))
      .filter(row => Number.isFinite(row.time) && Number.isFinite(row.temperature_c) && Number.isFinite(row.humidity))
      .sort((first, second) => first.time - second.time);
    const interval = bucket * 60_000;
    const serverStart = Date.parse(result.window?.start);
    const serverEnd = Date.parse(result.window?.end);
    const hasServerWindow = Number.isFinite(serverStart) && Number.isFinite(serverEnd) && serverEnd > serverStart;
    const end = hasServerWindow ? serverEnd : Math.max(requestedAt, rows.at(-1)?.time ?? requestedAt);
    const windowStart = hasServerWindow ? serverStart : end - hours * 3_600_000;
    const firstBucket = Math.floor(windowStart / interval) * interval;
    const start = Math.min(firstBucket, rows[0]?.time ?? firstBucket);
    const expected = hasServerWindow ? Math.ceil((end - start) / interval) : Math.floor((end - start) / interval) + 1;
    historyData = {
      rows, hours, bucket, interval, start, end, windowStart, expected: Math.max(expected, rows.length),
      hasServerWindow,
      thresholds: result.advisory_thresholds, truncated: result.window?.truncated === true,
    };
    historyState = rows.length ? "ready" : "empty";
    renderHistory();
  } catch (error) {
    if (current()) {
      historyState = historyData ? "stale" : "failed";
      renderHistory();
    }
    throw error;
  }
}
$("historyRange").onchange = () => {
  historyData = null;
  historyState = "loading";
  renderHistory();
  refreshGroup("history", true);
};

function renderHistory() {
  const rows = historyData?.rows ?? [];
  const note = $("historyNote");
  const historyMessages = {
    waiting: "Checking recorded samples",
    loading: "Loading history…",
    empty: "No sensor samples in this time range.",
    failed: "Could not load history. Refresh data to retry.",
  };
  const received = rows.length ? historyData.bucket + "-minute averages · Philippine time" : "No sensor samples in this time range.";
  const message = historyState === "stale" ? "History could not refresh. Last received range · " + received : historyMessages[historyState] ?? received;
  if (note.textContent !== message) note.textContent = message;
  $("historyPlots").hidden = rows.length === 0;
  $("historyTable").hidden = rows.length === 0;
  const coverage = $("historyCoverage");
  coverage.hidden = !historyData;
  if (historyData) {
    const missing = historyData.expected - rows.length;
    const observed = rows.length + " observed " + (rows.length === 1 ? "interval" : "intervals");
    const samples = rows.every(row => Number.isSafeInteger(row.sample_count) && row.sample_count > 0)
      ? ` · ${rows.reduce((total, row) => total + row.sample_count, 0)} recorded samples` : "";
    const percentage = (rows.length / historyData.expected * 100).toFixed(1);
    const basis = historyData.hasServerWindow ? "observed interval coverage" : "estimated interval coverage";
    coverage.textContent = historyData.truncated
      ? `${observed} shown · Older intervals omitted by the response limit${samples}`
      : `${percentage}% ${basis} · ${observed} of ${historyData.expected}${missing ? ` · ${missing} without samples` : ""}${samples}`;
  } else {
    coverage.textContent = "";
  }
  if (!rows.length) {
    $("historyTable").open = false;
  }
  renderRows("historyRows", rows.slice().reverse().map(row => [
    fmt(row.recorded_at), row.temperature_c.toFixed(2), row.humidity.toFixed(2), row.sample_count ?? "Unavailable"
  ]));
  renderHistoryStats("temperature_c", "°C", "temperatureSummary", "temperatureReference");
  renderHistoryStats("humidity", "%", "humiditySummary", "humidityReference");
  drawCharts();
}

function referenceValue(field) {
  return historyData?.thresholds?.[field === "humidity" ? "humidity_percent" : field];
}

function plottedReference(field) {
  const limit = referenceValue(field);
  const [low, high] = field === "humidity" ? [0, 100] : [-20, 80];
  return Number.isFinite(limit) && limit >= low && limit <= high ? limit : null;
}

function intervalLabel(count) {
  return `${count} ${count === 1 ? "interval" : "intervals"}`;
}

function renderHistoryStats(field, unit, summaryId, referenceId) {
  const rows = historyData?.rows ?? [];
  const reference = $(referenceId);
  const limit = referenceValue(field);
  const label = historyState === "stale" ? "Advisory at last update" : "Current advisory";
  reference.textContent = Number.isFinite(limit)
    ? `${label} ${limit} ${unit}${plottedReference(field) === null ? " · Outside chart scale" : ""}`
    : "Advisory setting unavailable";
  reference.dataset.plotted = String(plottedReference(field) !== null);
  if (!rows.length) {
    $(summaryId).textContent = "";
    return;
  }
  const values = rows.map(row => row[field]);
  const low = Math.min(...values), high = Math.max(...values);
  const range = low === high ? low.toFixed(1) : low.toFixed(1) + "–" + high.toFixed(1);
  const weighted = rows.every(row => Number.isSafeInteger(row.sample_count) && row.sample_count > 0);
  const weight = row => weighted ? row.sample_count : 1;
  const mean = points => points.reduce((total, row) => total + row[field] * weight(row), 0) /
    points.reduce((total, row) => total + weight(row), 0);
  const midpoint = (historyData.windowStart + historyData.end) / 2;
  const earlier = rows.filter(row => row.time < midpoint);
  const later = rows.filter(row => row.time >= midpoint);
  const comparison = historyData.truncated ? "Comparison unavailable for a limited response."
    : earlier.length && later.length
    ? `Earlier half ${mean(earlier).toFixed(1)} ${unit} (${intervalLabel(earlier.length)}) · ` +
      `Later half ${mean(later).toFixed(1)} ${unit} (${intervalLabel(later.length)})`
    : "Comparison needs available intervals in both halves.";
  const basis = weighted ? "Recorded sample mean" : "Mean of observed intervals";
  const statistics = document.createElement("dl");
  for (const [label, value] of [
    ["Latest interval", `${values.at(-1).toFixed(1)} ${unit}`],
    ["Range of interval averages", `${range} ${unit}`],
    [basis, `${mean(rows).toFixed(1)} ${unit}`],
  ]) {
    const entry = document.createElement("div");
    const term = document.createElement("dt");
    const description = document.createElement("dd");
    term.textContent = label;
    description.textContent = value;
    entry.append(term, description);
    statistics.append(entry);
  }
  const comparisonNote = document.createElement("p");
  comparisonNote.className = "history-comparison muted";
  comparisonNote.textContent = comparison;
  $(summaryId).replaceChildren(statistics, comparisonNote);
}

const historyClock = new Intl.DateTimeFormat("en-PH", {
  timeZone, hour: "2-digit", minute: "2-digit", hourCycle: "h23",
});
const historyDay = new Intl.DateTimeFormat("en-PH", {timeZone, month: "short", day: "numeric"});

function drawCharts() {
  drawChart($("temperatureChart"), "temperature_c", "°C", "--ug-temperature");
  drawChart($("humidityChart"), "humidity", "%", "--ug-humidity");
}

function drawChart(canvas, field, unit, seriesColor) {
  const data = historyData?.rows ?? [];
  const values = data.map(point => point[field]);
  const limit = plottedReference(field);
  if (limit !== null) values.push(limit);
  const low = Math.min(...values), high = Math.max(...values);
  const width = canvas.clientWidth;
  const height = canvas.clientHeight;
  if (width < 88 || height < 88) return;
  const scale = window.devicePixelRatio || 1;
  canvas.width = Math.round(width * scale);
  canvas.height = Math.round(height * scale);
  const context = canvas.getContext("2d");
  if (!context || !data.length) return;
  context.scale(scale, scale);
  const colors = getComputedStyle(canvas);
  const fontSize = Math.max(12, Number.parseFloat(getComputedStyle(document.documentElement).fontSize) * 0.75);
  context.font = fontSize + "px " + (colors.getPropertyValue("--ug-font-body").trim() || "system-ui");
  context.fillStyle = colors.getPropertyValue("--ug-chart-axis").trim();
  context.strokeStyle = colors.getPropertyValue("--ug-chart-grid").trim();
  const relative = field === "humidity";
  const step = relative ? 25 : [1, 2, 5, 10, 20, 25, 50].find(value => value >= (high - low + 2) / 4);
  const floor = relative ? 0 : Math.floor((low - 1) / step) * step;
  const ceil = relative ? 100 : Math.ceil((high + 1) / step) * step;
  // Reserve the same gutter so the two plots share matching time ticks.
  const labelWidth = context.measureText("100°C").width;
  const {start, end, hours, interval} = historyData;
  const days = hours > 6;
  const left = Math.ceil(labelWidth + 9), right = width - 6;
  const top = fontSize + 2, bottom = height - (days ? fontSize * 3 + 4 : fontSize + 12);
  const x = time => left + (time - start) / Math.max(1, end - start) * (right - left);
  const y = value => bottom - (value - floor) / (ceil - floor) * (bottom - top);
  context.textAlign = "right";
  for (let value = floor; value <= ceil; value += step) {
    context.fillText(value + unit, left - 8, y(value) + fontSize / 3);
    context.beginPath();
    context.moveTo(left, y(value));
    context.lineTo(right, y(value));
    context.stroke();
  }
  const tickIntervals = Math.max(1, Math.min(5, Math.floor((right - left) / (fontSize * 8))));
  for (let tick = 0; tick <= tickIntervals; tick++) {
    const time = start + (end - start) * tick / tickIntervals;
    context.textAlign = tick === 0 ? "left" : tick === tickIntervals ? "right" : "center";
    if (days) context.fillText(historyDay.format(time), x(time), bottom + fontSize + 5);
    context.fillText(historyClock.format(time), x(time), bottom + (days ? fontSize * 2 + 9 : fontSize + 5));
  }
  if (limit !== null) {
    context.strokeStyle = colors.getPropertyValue("--ug-warning").trim();
    context.setLineDash([6, 4]);
    context.beginPath();
    context.moveTo(left, y(limit));
    context.lineTo(right, y(limit));
    context.stroke();
    context.setLineDash([]);
  }
  context.strokeStyle = context.fillStyle = colors.getPropertyValue(seriesColor).trim();
  context.lineWidth = 2;
  context.beginPath();
  data.forEach((point, index) => {
    if (!index || point.time - data[index - 1].time !== interval) {
      context.moveTo(x(point.time), y(point[field]));
    } else {
      context.lineTo(x(point.time), y(point[field]));
    }
  });
  context.stroke();
  for (const point of data) {
    context.beginPath();
    context.arc(x(point.time), y(point[field]), 2.5, 0, Math.PI * 2);
    context.fill();
  }
}
const chartResize = new ResizeObserver(drawCharts);
chartResize.observe($("temperatureChart"));
chartResize.observe($("humidityChart"));

$("bandForm").oninput = () => { bandsDirty = true; };
$("bandForm").onsubmit = async event => {
  event.preventDefault();
  $("saveBands").disabled = true;
  $("bandLow").disabled = $("bandMed").disabled = true;
  try {
    await api("/api/settings/crowd", {
      method: "PUT", body: JSON.stringify({low_max: Number($("bandLow").value), moderate_max: Number($("bandMed").value)}),
    });
    bandsDirty = false;
    $("bandStatus").textContent = "Advisory bands saved.";
    await refreshGroup("live", true);
  } catch (error) {
    $("bandStatus").textContent = error.message;
  } finally {
    $("saveBands").disabled = false;
    $("bandLow").disabled = $("bandMed").disabled = false;
  }
};

let reasonOperation = null;
function showReasonDialog(title, help, path, notice, success, refresh, fields = {}) {
  if ($("saveReason").disabled) return;
  reasonOperation = {path, notice, success, refresh, fields};
  $("reasonForm").reset();
  $("reasonTitle").textContent = title;
  $("reasonHelp").textContent = help;
  $("reasonError").textContent = "";
  $("reasonDialog").showModal();
}
$("reasonForm").onsubmit = async event => {
  event.preventDefault();
  const operation = reasonOperation;
  $("saveReason").disabled = true;
  $("reasonError").textContent = "";
  try {
    await api(operation.path, {
      method: "POST", body: JSON.stringify({...operation.fields, reason: $("operationReason").value})
    });
    $("reasonDialog").close();
    $(operation.notice).textContent = operation.success;
    await operation.refresh();
  } catch (error) {
    $("reasonError").textContent = error.message;
  } finally {
    $("saveReason").disabled = false;
  }
};
let editingMember = null, assigningMember = null, memberFormTrigger = null, memberSearchVersion = 0, renewing = false;
function showMemberForm(member=null, renew=false) {
  if ($("saveMember").disabled) return;
  editingMember = member;
  memberFormTrigger = document.activeElement;
  renewing = renew;
  $("memberForm").reset();
  $("memberIdentityFields").classList.toggle("hidden", renew);
  $("memberFormTitle").textContent = !member ? "Register member" :
    (renew ? "Renew membership for " : "Edit ") + member.full_name;
  $("mCode").readOnly = Boolean(member);
  $("mCode").value = member?.member_code ?? "";
  $("mName").value = member?.full_name ?? "";
  $("mStatus").value = member?.account_status ?? "ACTIVE";
  $("mContact").value = member?.contact_number ?? "";
  $("mNotes").value = member?.notes ?? "";
  $("mStart").value = member?.membership_start ?? "";
  $("mEnd").value = member?.membership_end ?? "";
  $("mEnd").required = renew;
  $("saveMember").textContent = renew ? "Save renewal" : "Save member";
  $("memberFormError").textContent = "";
  $("memberNotice").textContent = "";
  $("memberForm").classList.remove("hidden");
  $(renew ? "mEnd" : member ? "mName" : "mCode").focus();
}
function actionButton(label, action) {
  const button = document.createElement("button");
  button.type = "button";
  button.textContent = label;
  button.className = "secondary";
  button.onclick = action;
  return button;
}
function memberActions(member) {
  const actions = document.createElement("div");
  actions.className = "actions";
  actions.append(
    actionButton("Edit", () => showMemberForm(member)),
    actionButton("Renew", () => showMemberForm(member, true)),
    actionButton(member.rfid_uid ? "Replace card" : "Assign card", () => {
      assigningMember = member;
      $("cardForm").reset();
      $("cardDialogTitle").textContent = member.rfid_uid ? "Replace member card" : "Assign member card";
      $("cardHelp").textContent = member.rfid_uid
        ? "This deactivates " + member.rfid_uid + " for " + member.full_name + "."
        : "Assign a permanent card to " + member.full_name + ".";
      $("cardError").textContent = "";
      $("cardDialog").showModal();
    })
  );
  ["edit", "renew", "card"].forEach((action, index) => {
    actions.children[index].dataset.actionKey = action + "-member-" + member.id;
  });
  return actions;
}
async function loadMembers() {
  const version = ++memberSearchVersion;
  $("memberListStatus").textContent = "Loading members…";
  const params = new URLSearchParams({search: $("query").value, status: $("memberFilter").value});
  try {
    const {members} = await api("/api/members?" + params);
    if (version !== memberSearchVersion) return;
    renderRows("membersBody", members.map(member => [
      member.member_code, member.full_name, badge(member.effective_status),
      [member.membership_start || "No start date", member.membership_end || "No end date"].join(" to "),
      member.rfid_uid || "Unassigned", memberActions(member)
    ]));
    $("memberListStatus").textContent = members.length ? "" : "No members match this search.";
  } catch (error) {
    if (version === memberSearchVersion) $("memberListStatus").textContent = error.message;
  }
}
$("memberSearch").onsubmit = event => { event.preventDefault(); loadMembers(); };
$("memberFilter").onchange = loadMembers;
$("addMember").onclick = () => showMemberForm();

function closeMemberForm() {
  $("memberForm").classList.add("hidden");
  if (activeView === "members") {
    (memberFormTrigger?.isConnected ? memberFormTrigger : $("addMember")).focus();
  }
  memberFormTrigger = null;
}

function confirmInactivation(member) {
  const dialog = $("inactivateDialog");
  $("inactivateHelp").textContent = "Prevent new check-ins for " + member.full_name + ".";
  dialog.returnValue = "";
  const confirmation = new Promise(resolve => {
    dialog.addEventListener("close", () => {
      $("inactivateHelp").textContent = "";
      resolve(dialog.returnValue === "apply");
    }, {once: true});
  });
  dialog.showModal();
  return confirmation;
}

$("cancelMember").onclick = closeMemberForm;
$("memberForm").onsubmit = async event => {
  event.preventDefault();
  const member = editingMember;
  const renew = renewing;
  const dates = {membership_start: $("mStart").value || null, membership_end: $("mEnd").value || null};
  let data = renew ? dates : {
    ...dates, member_code: $("mCode").value.trim(), full_name: $("mName").value.trim(),
    account_status: $("mStatus").value, contact_number: $("mContact").value.trim() || null,
    notes: $("mNotes").value.trim() || null,
  };
  $("memberFormError").textContent = "";
  if (dates.membership_start && dates.membership_end && dates.membership_end < dates.membership_start) {
    $("memberFormError").textContent = "Membership end must be on or after the start.";
    return;
  }
  if (member) {
    data = Object.fromEntries(Object.entries(data).filter(([field, value]) => member[field] !== value));
    if (!Object.keys(data).length) {
      $("memberFormError").textContent = "Change a field before saving.";
      return;
    }
    if (data.account_status === "INACTIVE" && !await confirmInactivation(member)) return;
  }
  $("saveMember").disabled = true;
  try {
    await api(member ? "/api/members/" + member.id : "/api/members", {
      method: member ? "PUT" : "POST", body: JSON.stringify(data)
    });
    closeMemberForm();
    $("memberNotice").textContent = renew ? "Membership renewed." : member ? "Member updated." : "Member registered.";
    await loadMembers();
  } catch (error) {
    $("memberFormError").textContent = error.message;
  } finally {
    $("saveMember").disabled = false;
  }
};
$("cardForm").onsubmit = async event => {
  event.preventDefault();
  $("saveMemberCard").disabled = true;
  $("cardError").textContent = "";
  try {
    await api("/api/members/" + assigningMember.id + "/assign-rfid", {
      method: "POST", body: JSON.stringify({uid: $("memberCardUid").value})
    });
    $("cardDialog").close();
    $("memberNotice").textContent = "Member card assigned.";
    await loadMembers();
  } catch (error) {
    $("cardError").textContent = error.message;
  } finally {
    $("saveMemberCard").disabled = false;
  }
};
let walkinListVersion = 0;
async function loadWalkins() {
  const version = ++walkinListVersion;
  $("walkinListStatus").textContent = "Loading walk-ins and cards…";
  try {
    const [{cards}, {walkins}] = await Promise.all([api("/api/rfid/temp-cards"), api("/api/walkins")]);
    if (version !== walkinListVersion) return;
    const available = cards.filter(card => card.card_status === "AVAILABLE");
    const select = $("wUid");
    const previous = select.value;
    select.replaceChildren(new Option(available.length ? "Choose a card" : "No cards available", ""));
    for (const card of available) select.add(new Option(card.uid, card.uid));
    if (available.some(card => card.uid === previous)) select.value = previous;
    renderRows("tempCardsBody", cards.map(card => [
      card.uid, badge(card.card_status), card.assigned_to || "Unassigned",
      card.card_status === "ASSIGNED" && !card.checked_in
        ? actionButton("Release unused", () => showReasonDialog(
          "Release unused card", "Unassign " + card.uid + " from " + card.assigned_to + ".",
          "/api/rfid/temp-cards/" + card.id + "/release", "tempNotice", "Card released.", loadWalkins,
          {walkin_id: card.assigned_walkin_id}
        ))
        : card.checked_in ? "Checked in" : ""
    ]));
    renderRows("walkinsBody", walkins.map(walkin => [
      walkin.full_name, walkin.rfid_uid || "No card assigned", fmt(walkin.created_at)
    ]));
    $("walkinListStatus").textContent = cards.length ? "" : "No temporary cards registered.";
  } catch (error) {
    if (version === walkinListVersion) $("walkinListStatus").textContent = error.message;
  }
}
$("tempForm").onsubmit = async event => {
  event.preventDefault();
  $("saveTemp").disabled = true;
  $("tempNotice").textContent = "";
  try {
    await api("/api/rfid/temp-cards", {method: "POST", body: JSON.stringify({uid: $("tempUid").value})});
    $("tempForm").reset();
    $("tempNotice").textContent = "Temporary card registered.";
    await loadWalkins();
  } catch (error) {
    $("tempNotice").textContent = error.message;
  } finally {
    $("saveTemp").disabled = false;
  }
};
$("walkinForm").onsubmit = async event => {
  event.preventDefault();
  $("saveWalkin").disabled = true;
  $("walkinNotice").textContent = "";
  try {
    await api("/api/walkins", {method: "POST", body: JSON.stringify({
      full_name: $("wName").value, contact_number: $("wContact").value, temp_uid: $("wUid").value
    })});
    $("walkinForm").reset();
    $("walkinNotice").textContent = "Card assigned. Scan it to check in.";
    await loadWalkins();
  } catch (error) {
    $("walkinNotice").textContent = error.message;
  } finally {
    $("saveWalkin").disabled = false;
  }
};

$("cancelCard").onclick = () => $("cardDialog").close();
$("cancelReason").onclick = () => $("reasonDialog").close();

(async () => {
  try {
    const response = await api("/api/auth/me");
    if (!staffUser) showApp(response.user, response.csrf_token);
  } catch {
    if (!staffUser) $("loginBox").classList.remove("hidden");
  }
})();

for (const [name, group] of Object.entries(groups)) {
  setInterval(() => refreshGroup(name), group.interval);
}
document.addEventListener("visibilitychange", () => {
  renderConsoleStatus();
  if (canPoll()) refreshAll(true);
});

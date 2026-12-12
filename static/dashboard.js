"use strict";

const $ = id => document.getElementById(id);
const timeZone = "Asia/Manila";
const dateTime = new Intl.DateTimeFormat("en-PH", {
  timeZone, month: "short", day: "numeric", hour: "2-digit", minute: "2-digit", second: "2-digit",
});
const timeOnly = new Intl.DateTimeFormat("en-PH", {timeZone, timeStyle: "medium"});
const fmt = value => value ? dateTime.format(new Date(value)) : "—";
const groups = {
  live: {label: "Transactions", interval: 3000, run: refreshLive},
  facility: {label: "Facility", interval: 15000, run: refreshFacility},
  history: {label: "History", interval: 60000, run: refreshHistory},
};
const historyBuckets = {1: 1, 6: 5, 24: 15, 168: 60};
const requests = new Set();
let staffUser = null;
let csrfToken = null;
let sessionGeneration = 0;
let activeView = "monitor";
let historyData = null;
let sampleTime = null;
let bandsDirty = false;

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
    for (const id of ["checkoutNotice", "alertStatus", "bandStatus", "memberNotice", "tempNotice",
                      "walkinNotice", "sessionNotice", "reasonHelp", "cardHelp", "memberListStatus",
                      "walkinListStatus"]) $(id).textContent = "";
    for (const id of ["cardDialog", "reasonDialog"]) $(id).close();
    for (const id of ["memberSearch", "memberForm", "tempForm", "walkinForm", "cardForm", "reasonForm",
                      "bandForm"]) $(id).reset();
    $("memberForm").classList.add("hidden");
    $("memberFormTitle").textContent = "";
    $("wUid").replaceChildren();
    editingMember = assigningMember = reasonOperation = null;
    bandsDirty = false;
    memberSearchVersion++;
    walkinListVersion++;
    historyData = sampleTime = null;
  }
  staffUser = null;
  csrfToken = null;
  $("who").textContent = "";
  $("password").value = "";
  $("app").classList.add("hidden");
  $("loginBox").classList.remove("hidden");
  $("logoutBtn").classList.add("hidden");
  $("loginError").textContent = message;
}

function showApp(user, token) {
  sessionGeneration++;
  staffUser = user;
  csrfToken = token;
  $("bands").classList.toggle("hidden", user.role === "STAFF");
  $("loginBox").classList.add("hidden");
  $("app").classList.remove("hidden");
  $("logoutBtn").classList.remove("hidden");
  $("password").value = "";
  $("who").textContent = user.full_name + " · " + user.role;
  for (const id of ["occupancy", "tempC", "humidity", "crowd"]) $(id).textContent = "—";
  $("crowd").className = "badge";
  $("tempF").textContent = "";
  $("thresholds").textContent = "";
  $("historyNote").textContent = "Waiting for history";
  $("readingAt").classList.remove("stale-reading");
  $("readingAt").textContent = "Waiting for a sensor reading";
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
    $("username").focus();
  } catch (error) {
    $("sessionNotice").textContent = error.message;
  } finally {
    $("logoutBtn").disabled = false;
  }
};

function selectView(view) {
  activeView = view;
  for (const button of document.querySelectorAll("nav button")) {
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
}
for (const button of document.querySelectorAll("nav button")) {
  button.onclick = () => selectView(button.dataset.view);
}

function canPoll() {
  return staffUser && activeView === "monitor" && !document.hidden;
}

function renderSync() {
  $("sync").replaceChildren(...Object.values(groups).map(group => {
    const item = document.createElement("li");
    const stamp = group.lastSuccess ? timeOnly.format(group.lastSuccess) + " PHT" : "";
    item.classList.toggle("unavailable", Boolean(group.failed));
    item.textContent = group.label + " · " + (
      group.failed ? stamp ? "Stale since " + stamp : "Unavailable" : stamp ? "Updated " + stamp : "Waiting"
    );
    return item;
  }));
  if (sampleTime) {
    const stale = Date.now() - Date.parse(sampleTime) > 60_000;
    $("readingAt").classList.toggle("stale-reading", stale);
    $("readingAt").textContent = (stale ? "Stale sample · " : "Sample · ") + fmt(sampleTime) + " PHT";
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

async function refreshLive(current) {
  const snapshot = await api("/api/dashboard/live");
  if (!current()) return;
  $("occupancy").textContent = snapshot.occupancy;
  $("crowd").replaceWith(Object.assign(badge(snapshot.crowd_status), {id: "crowd"}));
  $("thresholds").textContent = "Low ≤ " + snapshot.thresholds.low_max + " · Moderate ≤ " + snapshot.thresholds.moderate_max;
  renderRows("occupantsBody", snapshot.occupants.map(visit => [
    visit.name, visit.type === "WALK_IN" ? "Walk-in" : "Member", fmt(visit.check_in_at), correctionButton(visit)
  ]), "No one is currently checked in.");
  renderRows("activityBody", snapshot.activity.map(event => [
    badge(event.result, event.result.replaceAll("_", " ")), event.message, fmt(event.scanned_at)
  ]), "No RFID activity recorded.");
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

async function refreshFacility(current) {
  const paths = ["/api/comfort/latest", "/api/nodes", "/api/alerts"];
  const results = await Promise.allSettled(paths.map(path => api(path)));
  if (!current()) return;
  const [comfort, devices, notices] = results.map(result => result.status === "fulfilled" ? result.value : null);
  if (comfort) {
    const available = comfort.reading !== null;
    $("tempC").textContent = available ? comfort.temperature_c.toFixed(1) + " °C" : "—";
    $("tempF").textContent = available ? comfort.temperature_f.toFixed(1) + " °F" : "No reading yet";
    $("humidity").textContent = available ? comfort.humidity.toFixed(1) + " %" : "—";
    sampleTime = comfort.recorded_at || null;
    if (!sampleTime) {
      $("readingAt").textContent = "No sensor sample";
      $("readingAt").classList.remove("stale-reading");
    }
  } else if (!sampleTime) {
    $("readingAt").textContent = "Sensor data unavailable";
  }
  if (devices) {
    renderRows("nodesBody", devices.nodes.map(node => [
      node.node_code, node.location, badge(node.node_status), fmt(node.last_seen_at)
    ]), "No devices configured.");
  } else if ($("nodesBody").querySelector(".empty-row")) {
    renderRows("nodesBody", [], "Device status unavailable.");
  }
  if (notices) {
    $("alertStatus").textContent = notices.alerts.length ? notices.alerts.length + " awaiting review" : "";
    renderRows("alertBody", notices.alerts.map(notice => {
      const message = document.createElement("span");
      message.append(badge(notice.severity), document.createTextNode(" " + notice.message));
      return [fmt(notice.created_at), message, alertAction(notice)];
    }), "No open alerts.");
  } else {
    $("alertStatus").textContent = "Could not refresh alerts.";
  }
  if (results.some(result => result.status === "rejected")) throw new Error("Facility refresh incomplete");
}

async function refreshHistory(current) {
  const hours = Number($("historyRange").value);
  const bucket = historyBuckets[hours];
  try {
    const result = await api("/api/comfort/history?hours=" + hours + "&limit=200&bucket_minutes=" + bucket);
    if (!current()) return;
    historyData = {rows: result.readings, hours, bucket, receivedAt: Date.now()};
    drawCharts();
    $("historyNote").textContent = result.readings.length
      ? bucket + "-minute averages · Philippine time · Gaps indicate intervals without samples"
      : "No sensor samples in this time range.";
  } catch (error) {
    if (current()) $("historyNote").textContent = historyData ? "History could not refresh. Showing the last received range." : error.message;
    throw error;
  }
}
$("historyRange").onchange = () => {
  historyData = null;
  drawCharts();
  $("historyNote").textContent = "Loading history…";
  refreshGroup("history", true);
};

function drawCharts() {
  drawChart($("temperatureChart"), "temperature_c", "°C", "temperatureSummary");
  drawChart($("humidityChart"), "humidity", "%", "humiditySummary");
}

function drawChart(canvas, field, unit, summaryId) {
  const width = canvas.clientWidth;
  const height = canvas.clientHeight;
  if (!width || !height) return;
  const scale = window.devicePixelRatio || 1;
  canvas.width = width * scale;
  canvas.height = height * scale;
  const context = canvas.getContext("2d");
  context.scale(scale, scale);
  context.font = "11px system-ui";
  const rows = historyData?.rows || [];
  const data = rows.filter(row => Number.isFinite(row[field]) && Number.isFinite(Date.parse(row.recorded_at)))
    .map(row => ({time: Date.parse(row.recorded_at), value: row[field]}));
  $(summaryId).textContent = "";
  if (!data.length) {
    context.fillStyle = "#52665e";
    context.fillText(historyData ? "No readings" : "Waiting for readings", 8, 27);
    return;
  }
  const values = data.map(point => point.value);
  const low = Math.min(...values), high = Math.max(...values);
  const floor = field === "humidity" ? 0 : Math.floor((low - 1) / 5) * 5;
  const ceil = field === "humidity" ? 100 : Math.ceil((high + 1) / 5) * 5;
  const left = 42, right = width - 12, top = 15, bottom = height - 28;
  const end = Math.max(historyData.receivedAt, data.at(-1).time);
  const start = Math.min(data[0].time, end - historyData.hours * 3_600_000);
  const x = time => left + (time - start) / Math.max(1, end - start) * (right - left);
  const y = value => bottom - (value - floor) / (ceil - floor) * (bottom - top);
  for (const value of [floor, (floor + ceil) / 2, ceil]) {
    context.fillStyle = "#52665e";
    context.fillText(value + unit, 0, y(value) + 4);
    context.strokeStyle = "#d5e0d8";
    context.beginPath();
    context.moveTo(left, y(value));
    context.lineTo(right, y(value));
    context.stroke();
  }
  const formatter = new Intl.DateTimeFormat("en-PH", historyData.hours > 6
    ? {timeZone, month: "short", day: "numeric", hour: "2-digit", minute: "2-digit"}
    : {timeZone, hour: "2-digit", minute: "2-digit"});
  context.fillText(formatter.format(new Date(start)), left, height - 6);
  context.textAlign = "right";
  context.fillText(formatter.format(new Date(end)), right, height - 6);
  context.strokeStyle = context.fillStyle = field === "humidity" ? "#1c6780" : "#126c54";
  context.lineWidth = 2;
  context.beginPath();
  data.forEach((point, index) => {
    if (!index || point.time - data[index - 1].time > historyData.bucket * 90_000) {
      context.moveTo(x(point.time), y(point.value));
    } else {
      context.lineTo(x(point.time), y(point.value));
    }
  });
  context.stroke();
  for (const point of data) {
    context.beginPath();
    context.arc(x(point.time), y(point.value), 2, 0, Math.PI * 2);
    context.fill();
  }
  const range = low === high ? low.toFixed(1) : low.toFixed(1) + "–" + high.toFixed(1);
  $(summaryId).textContent = range + " " + unit + " · " + data.length +
    (data.length === 1 ? " interval" : " intervals");
}
const chartResize = new ResizeObserver(drawCharts);
chartResize.observe($("temperatureChart"));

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
let editingMember = null, assigningMember = null, memberSearchVersion = 0, renewing = false;
function showMemberForm(member=null, renew=false) {
  if ($("saveMember").disabled) return;
  editingMember = member;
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
  const button=document.createElement("button");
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
$("cancelMember").onclick = () => $("memberForm").classList.add("hidden");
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
    if (data.account_status === "INACTIVE" && !confirm("Mark " + member.full_name + " inactive?")) return;
  }
  $("saveMember").disabled = true;
  try {
    await api(member ? "/api/members/" + member.id : "/api/members", {
      method: member ? "PUT" : "POST", body: JSON.stringify(data)
    });
    $("memberForm").classList.add("hidden");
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
      card.uid, badge(card.card_status), card.assigned_to || "—",
      card.card_status === "ASSIGNED" && !card.checked_in
        ? actionButton("Release unused", () => showReasonDialog(
          "Release unused card", "Unassign " + card.uid + " from " + card.assigned_to + ".",
          "/api/rfid/temp-cards/" + card.id + "/release", "tempNotice", "Card released.", loadWalkins,
          {walkin_id: card.assigned_walkin_id}
        ))
        : card.checked_in ? "Checked in" : ""
    ]));
    renderRows("walkinsBody", walkins.map(walkin => [
      walkin.full_name, walkin.rfid_uid || "—", fmt(walkin.created_at)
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
  if (canPoll()) refreshAll(true);
});

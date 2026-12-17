const assert = require("node:assert/strict");
const { spawn } = require("node:child_process");
const { once } = require("node:events");
const { mkdir } = require("node:fs/promises");
const path = require("node:path");
const { after, before, test } = require("node:test");
const { chromium } = require("playwright");

let server, browser, baseURL;
const password = "Synthetic Browser Password 27";
const deviceKeys = {
  "RFID-01": "synthetic-rfid-01-fixture-key-unused-outside-tests",
  "COMFORT-01": "synthetic-comfort-01-fixture-key-test-only",
};

before(async () => {
  server = spawn(process.env.UG_TEST_PYTHON || ".venv/bin/python", ["-u", "-m", "tests.web_fixture"],
    {stdio: ["ignore", "pipe", "pipe"]});
  let log = "";
  server.stderr.on("data", chunk => { log = (log + chunk).slice(-3500); });
  baseURL = await new Promise((resolve, reject) => {
    const timer = setTimeout(() => reject(new Error("Test server did not start. " + log)), 12000);
    let output = "";
    server.stdout.on("data", chunk => {
      output += chunk;
      const match = output.match(/^UG_TEST_URL (http:\/\/localhost:\d+)$/m);
      if (match) {
        clearTimeout(timer);
        resolve(match[1]);
      }
    });
    server.once("error", error => { clearTimeout(timer); reject(error); });
    server.once("exit", code => { clearTimeout(timer); reject(new Error("Test server exited " + code + ". " + log)); });
  });
  browser = await chromium.launch({
    executablePath: process.env.UG_TEST_CHROMIUM || "/usr/bin/chromium",
    headless: true,
  });
});

after(async () => {
  try {
    await browser?.close();
  } finally {
    if (server?.pid && server.exitCode === null) {
      const exited = once(server, "exit");
      server.kill();
      await exited;
    }
  }
});

async function signedIn(t, username = "staff", viewport = {width: 1350, height: 950}) {
  const context = await browser.newContext({baseURL, viewport});
  const page = await context.newPage();
  const errors = [];
  page.on("pageerror", error => errors.push(error.message));
  t.after(async () => {
    await page.unrouteAll({behavior: "ignoreErrors"});
    await context.close();
    assert.deepEqual(errors, []);
  });
  await page.goto("/");
  await page.getByLabel("Username").fill(username);
  await page.getByLabel("Password", {exact: true}).fill(password);
  await page.getByRole("button", {name: "Sign in", exact: true}).click();
  await page.getByRole("heading", {name: "Gym Overview"}).waitFor();
  return page;
}

async function waitText(page, selector, expected) {
  await page.waitForFunction(([id, text]) => document.querySelector(id)?.textContent.includes(text),
    [selector, expected], {timeout: 12000});
}

async function evidence(page, filename) {
  const directory = process.env.UG_TEST_EVIDENCE_DIR;
  if (!directory) return;
  await mkdir(directory, {recursive: true});
  await page.screenshot({path: path.join(directory, filename), fullPage: true});
}

async function device(page, apiPath, data) {
  return page.request.post(apiPath, {headers: {"X-Device-Key": deviceKeys[data.node_code]}, data});
}

test("staff sign-in displays the temporary limit and still accepts other credentials", async t => {
  const context = await browser.newContext({baseURL});
  t.after(() => context.close());
  const page = await context.newPage();
  const username = "synthetic-throttled-browser-account";
  for (let attempt = 0; attempt < 5; attempt++) {
    const response = await page.request.post("/api/auth/login", {data: {username, password}});
    assert.equal(response.status(), 401);
  }
  await page.goto("/");
  await page.getByLabel("Username").fill(username);
  await page.getByLabel("Password", {exact: true}).fill(password);
  await page.getByRole("button", {name: "Sign in", exact: true}).click();
  await waitText(page, "#loginError", "Too many sign-in attempts");
  await page.getByLabel("Username").fill("staff");
  await page.getByLabel("Password", {exact: true}).fill(password);
  await page.getByRole("button", {name: "Sign in", exact: true}).click();
  await page.getByRole("heading", {name: "Gym Overview"}).waitFor();
});

test("automatic polling preserves keyboard focus on a visit action", async t => {
  const page = await signedIn(t);
  const session = await (await page.request.get("/api/auth/me")).json();
  const headers = {"X-CSRF-Token": session.csrf_token};
  const uid = "FA:CE:50:01";
  assert.equal((await page.request.post("/api/rfid/temp-cards", {headers, data: {uid}})).status(), 201);
  assert.equal((await page.request.post("/api/walkins", {
    headers, data: {full_name: "Synthetic keyboard fixture", temp_uid: uid},
  })).status(), 201);
  assert.equal((await device(page, "/api/rfid-scan", {uid, node_code: "RFID-01"})).status(), 200);
  const checkout = page.getByRole("row", {name: /Synthetic keyboard fixture/}).getByRole("button", {name: "Manual checkout"});
  await checkout.focus();
  const focused = await checkout.elementHandle();
  await page.waitForFunction(element => !element.isConnected, focused);
  assert.equal(await checkout.evaluate(element => element === document.activeElement), true);
  await page.keyboard.press("Enter");
  await page.getByRole("dialog", {name: "Manual checkout"}).waitFor();
  await page.getByLabel("Reason", {exact: true}).fill("Synthetic keyboard checkout");
  await page.getByRole("button", {name: "Confirm", exact: true}).press("Enter");
  await waitText(page, "#occupancy", "0");
});

test("dashboard renders empty states, actual measurements and two responsive history charts", async t => {
  const page = await signedIn(t, "admin");
  await waitText(page, "#occupantsBody", "No one is currently checked in.");
  await waitText(page, "#historyNote", "No sensor samples");
  await waitText(page, "#alertBody", "No open alerts.");
  await waitText(page, "#alertSummary", "No open alerts");
  const reading = await device(page, "/api/comfort-reading", {
    node_code: "COMFORT-01", temperature_c: 28.4, humidity: 67.5,
  });
  assert.equal(reading.status(), 201);
  await page.getByRole("button", {name: "Refresh data"}).click();
  await waitText(page, "#tempC", "28.4 °C");
  await waitText(page, "#humidity", "67.5 %");
  await waitText(page, "#environmentInsight", "Temperature is at or above the 28 °C advisory");
  await waitText(page, "#alertBody", "configured temperature advisory");
  await waitText(page, "#temperatureSummary", "28.4");
  await page.getByLabel("Time range").selectOption("1");
  await waitText(page, "#historyNote", "1-minute averages");
  await waitText(page, "#humiditySummary", "67.5");
  await evidence(page, "dashboard-desktop.png");
  await page.getByRole("button", {name: "Acknowledge", exact: true}).click();
  await waitText(page, "#alertBody", "No open alerts.");
  await waitText(page, "#alertSummary", "No open alerts");
  await page.setViewportSize({width: 390, height: 844});
  assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true);
  assert.equal(await page.locator("#temperatureChart").evaluate(canvas => canvas.width > 120), true);
  const moderateLines = await page.locator("#thresholds .MODERATE span").evaluate(label => {
    const text = document.createRange();
    text.selectNodeContents(label);
    return text.getClientRects().length;
  });
  assert.equal(moderateLines, 1);
  await evidence(page, "dashboard-mobile.png");
  await page.setViewportSize({width: 320, height: 775});
  await page.evaluate(() => { document.documentElement.style.fontSize = "200%"; });
  await page.waitForFunction(() => document.querySelector("#temperatureChart").getContext("2d").font.startsWith("24px "));
  assert.equal(await page.locator("#environmentHistory").evaluate(card => card.scrollWidth <= card.clientWidth), true);
});

test("facility summaries stay visible and retained sensor values carry a stale label", async t => {
  const page = await signedIn(t, "staff", {width: 390, height: 844});
  let interrupted = false;
  let oldSample = false;
  let sensorStatus = "ONLINE";
  let secondReaderStatus = "ONLINE";
  const responses = {
    "/api/comfort/latest": () => ({
      temperature_c: 26.7, temperature_f: 80.06, humidity: 61,
      advisory_thresholds: {temperature_c: 26.7, humidity_percent: 62},
      recorded_at: new Date(Date.now() - (oldSample ? 120_000 : 1000)).toISOString(),
    }),
    "/api/nodes": () => ({nodes: [
      {node_code: "RFID-01", node_type: "RFID", node_status: "ONLINE", location: "Entrance",
        last_seen_at: new Date(Date.now() - 20_000).toISOString()},
      {node_code: "COMFORT-01", node_type: "COMFORT", node_status: sensorStatus, location: "Training floor",
        last_seen_at: new Date(Date.now() - (sensorStatus === "STALE" ? 120_000 : 20_000)).toISOString()},
      {node_code: "RFID-02", node_type: "RFID", node_status: secondReaderStatus},
      {node_code: "RFID-03", node_type: "RFID", node_status: "DISABLED"},
    ]}),
    "/api/alerts": () => ({alerts: [{id: 101, severity: "CRITICAL", message: "Synthetic alert", created_at: new Date().toISOString()}]}),
  };
  for (const [path, response] of Object.entries(responses)) {
    await page.route(`**${path}`, route => interrupted ? route.abort("failed") : route.fulfill({json: response()}));
  }
  const refresh = page.getByRole("button", {name: "Refresh data"});
  const stale = page.locator(".conditions-card .reading-stale:visible");
  await refresh.click();
  await waitText(page, "#deviceSummary", "3 of 3 online");
  await waitText(page, "#alertSummary", "1 open · 1 critical");
  await waitText(page, "#tempC", "26.7 °C");
  await waitText(page, "#humidity", "61.0 %");
  await waitText(page, "#environmentInsight", "Temperature is at or above the 26.7 °C advisory");
  assert.equal(await stale.count(), 0);
  const withinViewport = await page.locator(".feed-summary").evaluateAll(links => links.every(link => {
    const bounds = link.getBoundingClientRect();
    return bounds.top >= 0 && bounds.bottom <= innerHeight;
  }));
  assert.equal(withinViewport, true);
  await page.getByRole("link", {name: /Device Status/}).press("Enter");
  await page.waitForFunction(() => document.activeElement?.id === "nodesHeading");
  const reader = page.getByRole("row", {name: /RFID-01/});
  assert.match(await reader.innerText(), /Membership Card Reader/);
  assert.match(await reader.locator("time").innerText(), /\d+ sec ago/);
  assert.match(await reader.locator("time").getAttribute("title"), / PHT$/);
  const sensor = page.getByRole("row", {name: /COMFORT-01/});
  assert.match(await sensor.innerText(), /Environment Sensor/);

  sensorStatus = "STALE";
  secondReaderStatus = "OFFLINE";
  await refresh.click();
  await waitText(page, "#deviceSummary", "1 of 3 online");
  await waitText(page, "#consoleStatus", "Gym data up to date");
  await waitText(page, "#occupancyContext", "May be incomplete");
  await waitText(page, "#crowdInsight", "Card reader reporting is unconfirmed");
  await waitText(page, "#environmentInsight", "Current conditions unconfirmed");
  await waitText(page, "#deviceStatusNote", "Offline devices have stopped reporting");
  assert.deepEqual(await stale.allTextContents(), ["Unconfirmed", "Unconfirmed"]);
  assert.match(await sensor.locator("time").innerText(), /\d+ min ago/);
  assert.doesNotMatch(await page.locator("#environmentInsight").textContent(), /at or above/);
  await page.setViewportSize({width: 320, height: 775});
  assert.equal(await reader.locator(".device-location").isVisible(), true);
  assert.equal(await reader.locator("td:nth-child(2)").isVisible(), false);
  const badgesFit = await page.locator("#nodesBody .badge").evaluateAll(badges => badges.every(badge => {
    const text = document.createRange();
    text.selectNodeContents(badge);
    const bounds = badge.getBoundingClientRect();
    const fragments = text.getClientRects();
    return fragments.length === 1 && fragments[0].right <= bounds.right;
  }));
  assert.equal(badgesFit, true);
  await page.setViewportSize({width: 390, height: 844});

  interrupted = true;
  await refresh.click();
  await waitText(page, "#deviceSummary", "Unavailable");
  await waitText(page, "#alertSummary", "Unavailable");
  await waitText(page, "#readingAt", "Last reported sample");
  await waitText(page, "#environmentInsight", "Current conditions unconfirmed");
  assert.doesNotMatch(await page.locator("#environmentInsight").textContent(), /at or above/);
  assert.deepEqual(await stale.allTextContents(), ["Last reported", "Last reported"]);
  await waitText(page, "#deviceStatusNote", "Showing last reported device status");
  assert.equal(await reader.count(), 1);
  assert.equal(await page.locator("#tempC").textContent(), "26.7 °C");
  assert.equal(await page.locator("#humidity").textContent(), "61.0 %");

  interrupted = false;
  sensorStatus = "ONLINE";
  secondReaderStatus = "ONLINE";
  await refresh.click();
  await waitText(page, "#deviceSummary", "3 of 3 online");
  await waitText(page, "#readingAt", "Sample ·");
  assert.equal(await stale.count(), 0);
  await waitText(page, "#occupancyContext", "People checked in");
  oldSample = true;
  await refresh.click();
  await waitText(page, "#readingAt", "Stale sample");
  await waitText(page, "#environmentInsight", "Confirm a fresh sensor sample");
  assert.equal(await stale.count(), 2);
});

test("keyboard users can reveal the skip link and move focus into the workspace", async t => {
  const page = await signedIn(t, "staff", {width: 320, height: 775});
  await page.reload();
  await page.getByRole("heading", {name: "Gym Overview"}).waitFor();
  await page.evaluate(() => { document.documentElement.style.fontSize = "200%"; });
  await page.keyboard.press("Tab");
  const link = page.getByRole("link", {name: "Skip to workspace"});
  assert.equal(await link.evaluate(element => document.activeElement === element), true);
  const rect = await link.boundingBox();
  assert.ok(rect && rect.y >= 0 && rect.x >= 0 && rect.x + rect.width <= 320 && rect.y + rect.height <= 775);
  await page.keyboard.press("Enter");
  await page.waitForFunction(() => document.activeElement?.id === "workArea");
  await page.keyboard.press("Tab");
  assert.equal(await page.locator("#workArea").evaluate(element => element.contains(document.activeElement)), true);
});

test("history separates missing intervals and exposes exactly the observed averages", async t => {
  const page = await signedIn(t);
  const minute = 60_000;
  const origin = Math.floor(Date.now() / minute) * minute - 30 * minute;
  const readings = [0, 1, 3].map((offset, index) => ({
    recorded_at: new Date(origin + offset * minute).toISOString(),
    temperature_c: 25 + index,
    humidity: 65 + index,
  }));
  await page.route("**/api/comfort/history?**", route => {
    const query = new URL(route.request().url()).searchParams;
    return query.get("hours") === "1"
      ? route.fulfill({json: {status: "ok", readings}})
      : route.continue();
  });
  await page.getByLabel("Time range").selectOption("1");
  await waitText(page, "#temperatureSummary dd:nth-of-type(1)", "27.0 °C");
  await waitText(page, "#temperatureSummary", "25.0–27.0 °C");
  await waitText(page, "#historyCoverage", "3 observed intervals");
  assert.match(await page.locator("#historyCoverage").textContent(), /\d+ without samples/);
  const path = await page.locator("#temperatureChart").evaluate(canvas => {
    const context = canvas.getContext("2d");
    const moves = [];
    const {moveTo, lineTo} = context;
    context.moveTo = function (x, y) {
      if (this.lineWidth === 2) moves.push(["move", x]);
      return moveTo.call(this, x, y);
    };
    context.lineTo = function (x, y) {
      if (this.lineWidth === 2) moves.push(["line", x]);
      return lineTo.call(this, x, y);
    };
    try {
      drawCharts();
    } finally {
      context.moveTo = moveTo;
      context.lineTo = lineTo;
    }
    return moves;
  });
  assert.deepEqual(path.map(([command]) => command), ["move", "line", "move"]);
  const [first, second, third] = path.map(([, x]) => x);
  assert.ok(Math.abs((third - second) - 2 * (second - first)) < 0.01);
  await page.getByText("View recorded intervals", {exact: true}).press("Enter");
  assert.equal(await page.getByRole("region", {name: "Recorded environmental intervals"}).isVisible(), true);
  assert.equal(await page.locator("#historyRows tr").count(), 3);
  assert.match(await page.locator("#historyRows tr").first().innerText(), /27\.00\s+67\.00/);
  await page.getByRole("button", {name: "Sign out", exact: true}).click();
  await page.getByRole("heading", {name: "Staff sign in"}).waitFor();
  assert.equal(await page.locator("#historyRows").getByText("27.00", {exact: true}).count(), 0);
});

test("history preserves measurement precision and readable axes for dense, flat, extreme and stale data", async t => {
  const page = await signedIn(t);
  const end = Date.parse("2026-04-05T17:30:00Z");
  await page.clock.setFixedTime(end);
  const sample = (minutesAgo, temperature_c, humidity) => ({
    recorded_at: new Date(end - 60_000 * minutesAgo).toISOString(), temperature_c, humidity,
  });
  let readings = Array.from({length: 61}, (_, index) => sample(60 - index, 26.61, 46.98));
  const history = "**/api/comfort/history?**";
  let networkFailed = false;
  await page.route(history, route => networkFailed
    ? route.abort("failed") : route.fulfill({json: {status: "ok", readings}}));

  await page.getByLabel("Time range").selectOption("1");
  await waitText(page, "#historyCoverage", "61 observed intervals");
  assert.equal((await page.locator("#historyCoverage").innerText()).includes("without samples"), false);
  await waitText(page, "#temperatureSummary", "26.6 °C");
  await page.getByText("View recorded intervals", {exact: true}).press("Enter");
  const latest = page.locator("#historyRows tr").first().locator("td");
  assert.match(await latest.nth(0).innerText(), /Apr\s+6.*1:30:00/i);
  assert.deepEqual(await latest.allTextContents().then(cells => cells.slice(1)), ["26.61", "46.98", "Unavailable"]);

  readings = [sample(10, -20, 0), sample(0, 80, 100)];
  await page.getByRole("button", {name: "Refresh data"}).click();
  await waitText(page, "#temperatureSummary", "-20.0–80.0 °C");
  await waitText(page, "#humiditySummary", "0.0–100.0 %");
  const observed = await page.locator("#temperatureChart").evaluate(canvas => {
    const context = canvas.getContext("2d");
    const {arc} = context;
    const points = [];
    context.arc = function (x, y, ...args) {
      points.push({x, y});
      return arc.call(this, x, y, ...args);
    };
    try { drawCharts(); } finally { context.arc = arc; }
    return {points, width: canvas.clientWidth, height: canvas.clientHeight};
  });
  assert.equal(observed.points.length, 2);
  for (const {x, y} of observed.points) assert.ok(x >= 0 && x <= observed.width && y >= 0 && y <= observed.height);

  networkFailed = true;
  await page.getByRole("button", {name: "Refresh data"}).click();
  await waitText(page, "#historyNote", "History could not refresh");
  assert.equal(await page.locator("#historyRows tr").count(), 2);
  assert.deepEqual(await latest.allTextContents().then(cells => cells.slice(1)), ["80.00", "100.00", "Unavailable"]);
});

test("history uses observed samples and attendance keeps the partial day separate", async t => {
  const page = await signedIn(t);
  let unavailable = false;
  let truncated = false;
  await page.route("**/api/comfort/history?**", route => unavailable ? route.abort("failed") : route.fulfill({json: {
    window: {start: "2026-04-05T19:00:30Z", end: "2026-04-05T20:00:30Z", truncated},
    advisory_thresholds: {temperature_c: 29.5, humidity_percent: 68.5},
    readings: [
      {recorded_at: "2026-04-05T19:00:00Z", temperature_c: 25, humidity: 57, sample_count: 3},
      {recorded_at: "2026-04-05T19:01:00Z", temperature_c: 27, humidity: 61, sample_count: 1},
      {recorded_at: "2026-04-05T19:45:00Z", temperature_c: 31, humidity: 71, sample_count: 2},
    ],
  }}));
  await page.route("**/api/dashboard/attendance", route => unavailable ? route.abort("failed") : route.fulfill({json: {
    as_of: "2026-04-06T04:00:30+08:00",
    days: [0, 8, 7, 5, 2, 0, 11, 3].map((check_ins, index) => ({
      date: new Date(Date.UTC(2026, 2, 30 + index)).toISOString().slice(0, 10),
      check_ins,
      member_check_ins: Math.ceil(check_ins / 2),
      walkin_check_ins: Math.floor(check_ins / 2),
      complete: index !== 7,
    })),
  }}));
  await page.getByLabel("Time range").selectOption("1");
  await page.getByRole("button", {name: "Refresh data"}).click();
  await waitText(page, "#historyCoverage", "3 observed intervals of 61 · 58 without samples · 6 recorded samples");
  await waitText(page, "#historyCoverage", "4.9% observed interval coverage");
  await waitText(page, "#temperatureSummary", "Recorded sample mean");
  await waitText(page, "#temperatureSummary", "27.3 °C");
  await waitText(page, "#temperatureSummary", "Earlier half 25.5 °C (2 intervals) · Later half 31.0 °C (1 interval)");
  await waitText(page, "#temperatureReference", "Current advisory 29.5 °C");
  await waitText(page, "#humidityReference", "Current advisory 68.5 %");
  const drawnReferences = await page.evaluate(() => ["temperatureChart", "humidityChart"].map(id => {
    const canvas = document.getElementById(id);
    const context = canvas.getContext("2d");
    const dash = context.setLineDash;
    const trace = [];
    context.setLineDash = function (segments) { trace.push(segments); return dash.call(this, segments); };
    try { drawCharts(); } finally { context.setLineDash = dash; }
    return trace;
  }));
  assert.deepEqual(drawnReferences, [[[6, 4], []], [[6, 4], []]]);
  await waitText(page, "#attendanceSummary", "33 check-ins across 7 completed days · 4.7 per day");
  await waitText(page, "#attendanceBreakdown", "18 member · 15 walk-in");
  await waitText(page, "#attendancePeak", "Highest recorded completed day 11");
  await waitText(page, ".attendance-zero", "Zero means no check-ins were recorded");
  assert.equal(await page.locator("#attendanceDays .attendance-bar span").count(), 7);
  assert.equal(await page.locator("#attendanceDays .attendance-bar span").last().evaluate(bar => bar.style.inlineSize), "100%");
  const today = page.locator("#attendanceToday");
  assert.equal(await today.locator("strong").textContent(), "3 check-ins");
  assert.match(await today.innerText(), /Today so far/);
  assert.match(await today.innerText(), /2 member · 1 walk-in/);

  truncated = true;
  await page.getByRole("button", {name: "Refresh data"}).click();
  await waitText(page, "#historyCoverage", "Older intervals omitted by the response limit");
  assert.doesNotMatch(await page.locator("#historyCoverage").textContent(), /without samples/);
  await waitText(page, "#temperatureSummary", "Comparison unavailable for a limited response");

  unavailable = true;
  await page.getByRole("button", {name: "Refresh data"}).click();
  await waitText(page, "#attendanceNote", "Showing records as of");
  await waitText(page, "#temperatureReference", "Advisory at last update 29.5 °C");
  assert.equal(await today.locator("strong").textContent(), "3 check-ins");
  await page.getByRole("button", {name: "Sign out", exact: true}).click();
  await page.getByRole("heading", {name: "Staff sign in"}).waitFor();
  assert.equal(await page.locator("#attendanceDays li").count(), 0);
  assert.equal(await today.textContent(), "");
});

test("staff forms register, edit, renew, filter and assign member and walk-in cards", async t => {
  const page = await signedIn(t);
  await page.getByRole("button", {name: "Members", exact: true}).click();
  await waitText(page, "#memberListStatus", "No members");
  await page.getByRole("button", {name: "Add member"}).click();
  await page.getByLabel("Member code").fill("SYN-BROWSER");
  await page.locator("#memberForm").getByLabel("Full name", {exact: true}).fill("Synthetic Visitor");
  await page.getByLabel("Membership start").fill("2020-01-01");
  await page.getByLabel("Membership ends").fill("2020-01-02");
  await page.getByRole("button", {name: "Save member", exact: true}).click();
  await waitText(page, "#membersBody", "EXPIRED");
  await page.getByRole("button", {name: "Edit", exact: true}).click();
  await page.locator("#memberForm").getByLabel("Full name", {exact: true}).fill("Synthetic Browser Member");
  await page.getByRole("button", {name: "Save member", exact: true}).click();
  await waitText(page, "#membersBody", "Synthetic Browser Member");
  await page.getByRole("button", {name: "Renew", exact: true}).click();
  await page.getByLabel("Membership ends").fill("2099-01-01");
  await page.getByRole("button", {name: "Save renewal"}).click();
  await waitText(page, "#membersBody", "ACTIVE");
  await page.locator("#memberFilter").selectOption("EXPIRED");
  await waitText(page, "#memberListStatus", "No members");
  await page.locator("#memberFilter").selectOption("ACTIVE");
  await page.getByRole("button", {name: "Assign card", exact: true}).click();
  await page.getByLabel("Membership card UID").fill("FA:CE:22:01");
  await page.locator("#saveMemberCard").click();
  await waitText(page, "#membersBody", "FA:CE:22:01");

  await page.getByRole("button", {name: "Walk-ins", exact: true}).click();
  await page.locator("#tempUid").fill("FA:CE:22:02");
  await page.getByRole("button", {name: "Register reusable card"}).click();
  await waitText(page, "#tempCardsBody", "AVAILABLE");
  await page.locator("#wName").fill("Synthetic Browser Walk-in");
  await page.getByLabel("Available temporary card").selectOption("FA:CE:22:02");
  await page.locator("#saveWalkin").click();
  await waitText(page, "#tempCardsBody", "ASSIGNED");
  await page.getByRole("button", {name: "Release unused"}).click();
  await page.getByLabel("Reason", {exact: true}).fill("Synthetic missed arrival");
  await page.getByRole("button", {name: "Confirm", exact: true}).click();
  await waitText(page, "#tempCardsBody", "AVAILABLE");
});

test("advisory fields follow polling and preserve unsaved edits", async t => {
  const page = await signedIn(t, "admin");
  const {csrf_token: csrf} = await (await page.request.get("/api/auth/me")).json();
  const update = (low, moderate) => page.request.put("/api/settings/crowd", {
    headers: {"X-CSRF-Token": csrf}, data: {low_max: low, moderate_max: moderate},
  });
  await page.waitForFunction(() => document.querySelector("#bandLow").value !== "");
  assert.equal((await update(2, 7)).status(), 200);
  await waitText(page, "#thresholds", "Low ≤ 2");
  assert.match(await page.locator("#thresholds [aria-current='true']").textContent(), /^Low ≤ 2$/);
  assert.match(await page.locator("#thresholds .MODERATE").textContent(), /^Moderate 3–7$/);
  assert.match(await page.locator("#thresholds .HIGH").textContent(), /^High ≥ 8$/);
  assert.equal(await page.locator("#bandLow").inputValue(), "2");
  await page.locator("#bandLow").fill("3");
  try {
    assert.equal((await update(4, 9)).status(), 200);
    await waitText(page, "#thresholds", "Low ≤ 4");
    assert.equal(await page.locator("#bandLow").inputValue(), "3");
  } finally {
    assert.equal((await update(5, 10)).status(), 200);
  }
});

test("polling serializes delayed reads, recovers from network failure and clears expired sessions", {timeout: 35000}, async t => {
  const page = await signedIn(t);
  const {csrf_token: csrf} = await (await page.request.get("/api/auth/me")).json();
  const headers = {"X-CSRF-Token": csrf};
  const fixture = await page.request.post("/api/members", {headers, data: {
    member_code: "POLL-ONLY", full_name: "Synthetic Polling Member",
  }});
  assert.equal(fixture.status(), 201);
  const assignment = await page.request.post("/api/members/" + (await fixture.json()).id + "/assign-rfid",
    {headers, data: {uid: "FA:CE:22:03"}});
  assert.equal(assignment.status(), 200);
  const scan = await device(page, "/api/rfid-scan", {node_code: "RFID-01", uid: "FA:CE:22:03"});
  assert.equal((await scan.json()).result, "CHECK_IN");
  await waitText(page, "#occupancy", "1");
  let held, release, rejected = false, calls = 0, maximum = 0, inFlight = 0;
  const delayed = new Promise(resolve => { held = resolve; });
  const gate = new Promise(resolve => { release = resolve; });
  let holdNext = true;
  await page.route("**/api/dashboard/live", async route => {
    calls++;
    maximum = Math.max(maximum, ++inFlight);
    try {
      if (rejected) return await route.abort("failed");
      const response = await route.fetch();
      if (holdNext) {
        holdNext = false;
        held((await response.json()).occupancy);
        await gate;
      }
      await route.fulfill({response});
    } finally {
      inFlight--;
    }
  });
  try {
    assert.equal(await delayed, 1);
    await page.getByRole("button", {name: "Manual checkout"}).click();
    await page.getByLabel("Reason", {exact: true}).fill("Synthetic correction");
    await page.getByRole("button", {name: "Confirm", exact: true}).click();
    await waitText(page, "#checkoutNotice", "Checkout recorded.");
    await page.waitForTimeout(3200);
    assert.equal(maximum, 1);
  } finally {
    release();
  }
  await waitText(page, "#occupancy", "0");
  assert.equal((await (await page.request.get("/api/floor")).json()).people, 0);
  rejected = true;
  await waitText(page, "#sync li.unavailable", "Last reported");
  await waitText(page, "#occupancyContext", "Last reported count");
  assert.equal(await page.locator("#crowdRetained").isVisible(), true);
  assert.equal(await page.locator("#occupancy").textContent(), "0");
  const restored = performance.now();
  rejected = false;
  await page.waitForFunction(() => !document.querySelector("#sync li.unavailable"));
  t.diagnostic("Staff live recovery after route restore: " + Math.round(performance.now() - restored) + " ms");
  await page.getByRole("button", {name: "Members", exact: true}).click();
  const pausedCalls = calls;
  await page.waitForTimeout(3200);
  assert.equal(calls, pausedCalls);
  await page.context().clearCookies();
  await page.getByRole("button", {name: "Gym Overview", exact: true}).click();
  await page.getByRole("heading", {name: "Staff sign in"}).waitFor();
  await waitText(page, "#loginError", "session has ended");
  assert.equal(await page.locator("#membersBody").textContent(), "");
  await page.unrouteAll({behavior: "wait"});
});

test("public floor renders aggregate data and generic feedback through a connection interruption", async t => {
  const staff = await signedIn(t);
  const {csrf_token: csrf} = await (await staff.request.get("/api/auth/me")).json();
  const headers = {"X-CSRF-Token": csrf};
  const fixture = await staff.request.post("/api/members", {headers, data: {
    member_code: "FLOOR-ONLY", full_name: "Synthetic Private Floor Member",
  }});
  assert.equal(fixture.status(), 201);
  const assignment = await staff.request.post("/api/members/" + (await fixture.json()).id + "/assign-rfid",
    {headers, data: {uid: "FA:CE:22:04"}});
  assert.equal(assignment.status(), 200);
  assert.equal((await device(staff, "/api/comfort-reading", {
    node_code: "COMFORT-01", temperature_c: 27.4, humidity: 63,
  })).status(), 201);
  const scan = await device(staff, "/api/rfid-scan", {node_code: "RFID-01", uid: "FA:CE:22:04"});
  const {occupancy} = await scan.json();
  assert.ok(occupancy >= 1);
  const board = await browser.newPage({baseURL, viewport: {width: 1920, height: 1080}});
  t.after(async () => {
    await board.unrouteAll({behavior: "ignoreErrors"});
    await board.close();
  });
  let reject = false;
  let reportingInterrupted = false;
  await board.route("**/api/floor?context=1", async route => {
    if (reject) return route.abort("failed");
    if (!reportingInterrupted) return route.continue();
    const response = await route.fetch();
    assert.equal(response.status(), 200);
    const snapshot = await response.json();
    return route.fulfill({response, json: {...snapshot, reporting: {reader: false, sensor: false}}});
  });
  await board.goto("/floor");
  await board.getByRole("heading", {name: "Gym Overview"}).waitFor();
  assert.equal(await board.getByRole("heading", {name: "Membership Card Reader"}).count(), 1);
  assert.equal(await board.getByRole("heading", {name: "Indoor Conditions"}).count(), 1);
  await waitText(board, "#people", String(occupancy));
  await waitText(board, "#scan", "Check-in recorded");
  await waitText(board, "#temp", "27.4");
  await waitText(board, "#humidity", "63");
  await waitText(board, "#connection", "Live updates");
  assert.equal(await board.evaluate(() => document.documentElement.scrollHeight === innerHeight), true);
  assert.equal(await board.getByText("Synthetic Private Floor Member").count(), 0);
  assert.equal((await board.request.get("/api/dashboard/live")).status(), 401);
  assert.equal((await board.request.get("/api/dashboard/attendance")).status(), 401);
  reportingInterrupted = true;
  await waitText(board, "#occupancyNote", "Recorded count may be incomplete");
  await waitText(board, "#floorGuidance", "Ask the front desk for current availability");
  await waitText(board, "#reading", "Current conditions unconfirmed");
  await waitText(board, "#connection", "Live updates");
  assert.equal(await board.locator("#people").textContent(), String(occupancy));
  reject = true;
  await waitText(board, "#sync", "Last reported");
  await waitText(board, "#connection", "Connection interrupted");
  await waitText(board, "#reading", "Last reported readings");
  await waitText(board, "#occupancyNote", "Last reported count");
  await waitText(board, "#floorGuidance", "Ask the front desk for current information");
  assert.equal(await board.locator("#people").textContent(), String(occupancy));
  const restored = performance.now();
  reportingInterrupted = false;
  reject = false;
  await waitText(board, "#sync", "Updated");
  await waitText(board, "#occupancyNote", "People inside");
  t.diagnostic("Floor recovery after route restore: " + Math.round(performance.now() - restored) + " ms");
  await evidence(board, "floor-display.png");
  await board.setViewportSize({width: 1280, height: 720});
  assert.equal(await board.evaluate(() => document.documentElement.scrollHeight === innerHeight), true);
  await board.setViewportSize({width: 390, height: 844});
  assert.equal(await board.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true);
});

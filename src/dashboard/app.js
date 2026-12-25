const $ = (selector) => document.querySelector(selector);
const buttons = [...document.querySelectorAll("button[data-action]")];
const log = $("#log");
const labels = { start: "Apply workers", stop: "Stop cluster", demo: "Sample demo", correctness: "100K correctness", crossover: "Benchmark" };
let config;
let status;
let submitting = false;
let checking = false;

function element(tag, value, className) {
  const node = document.createElement(tag);
  if (value !== undefined) node.textContent = value;
  if (className) node.className = className;
  return node;
}

function showResults({ crossover, scaling, followup }) {
  const max = Math.max(...crossover.flatMap(({ local, cluster }) => [local, cluster]));
  for (const row of crossover) {
    const group = element("div", undefined, "bar-row");
    group.append(element("strong", row.dataset.toUpperCase()));
    const bars = element("div");
    for (const mode of ["local", "cluster"]) {
      const line = element("div", undefined, "bar-line");
      const track = element("div", undefined, "bar-track");
      const bar = element("div", undefined, `bar-fill ${mode}`);
      bar.style.width = `${100 * row[mode] / max}%`;
      track.setAttribute("aria-hidden", "true");
      track.append(bar);
      const units = element("span", `${row[mode].toFixed(2)} s`);
      units.setAttribute("aria-label", `${row.dataset}, ${mode}, ${row[mode].toFixed(2)} seconds`);
      line.append(track, units);
      bars.append(line);
    }
    group.append(bars);
    $("#crossover").append(group);
  }
  const baseline = scaling.find((row) => row.workers === 1).seconds;
  for (const row of scaling) {
    const tr = element("tr");
    tr.append(element("td", row.workers), element("td", `${row.seconds.toFixed(2)} s`), element("td", `${(baseline / row.seconds).toFixed(2)}×`));
    $("#scaling").append(tr);
  }
  $("#comparison-note").textContent = "Speedup uses the one-worker Spark median as its baseline. The 2M comparison uses a separate local Spark baseline.";
  ["Local Spark · one core", "Five workers · default wait", "Five workers · zero wait"].forEach((label, index) => {
    const row = element("tr");
    row.append(element("td", label), element("td", `${followup[index].toFixed(2)} s`));
    $("#followup").append(row);
  });
}

function showMeasurement(measurement) {
  $("#latest").hidden = !measurement;
  if (!measurement) return;
  const rows = measurement.results.map((row) => {
    const name = row.mode === "local" ? "Local Spark · 1 core" : `Cluster · ${row.workers} ${row.workers === 1 ? "worker" : "workers"}`;
    const tr = element("tr");
    tr.append(...[name, row.runs, `${row.seconds.toFixed(2)} s`, row.rmse.toFixed(6), row.scored.toLocaleString()].map((value) => element("td", value)));
    return tr;
  });
  const tuning = measurement.zero_locality_wait ? " · Cluster locality wait: 0 s" : "";
  $("#latest-note").textContent = `MovieLens ${measurement.dataset.toUpperCase()} · Lower fit time is faster${tuning}`;
  $("#latest-rows").replaceChildren(...rows);
}

function renderStatus() {
  const ready = status?.master === "ALIVE";
  const busy = status?.job.state === "running";
  $("#master").textContent = ready ? "Master online" : "Master unreachable";
  $("#master").dataset.state = ready ? "alive" : "offline";
  $("#count").textContent = status ? status.workers.length : "–";
  const workers = Array.from({ length: 5 }, (_, i) => {
    const name = `node${i + 1}`;
    const running = status?.workers.includes(name);
    return element("li", `${name} · ${running ? "online" : "offline"}`, running ? "online" : "");
  });
  $("#workers").replaceChildren(...workers);
  const state = status?.job.state || "idle";
  $("#job").dataset.state = state;
  const outcome = state === "finished" && status.job.action === "correctness" ? "passed" : state;
  $("#job").textContent = state === "idle" ? "Idle" : `${labels[status.job.action]} · ${outcome}`;
  for (const button of buttons) {
    const action = button.dataset.action;
    const needsWorkers = ["demo", "correctness"].includes(action);
    button.disabled = !config || !status || submitting || busy || (needsWorkers && !status.workers.length);
  }
  const content = status?.log.length ? status.log.join("\n") : "Choose an action to see its output here.";
  if (log.textContent !== content) {
    const follow = log.scrollHeight - log.clientHeight - log.scrollTop < 30;
    log.textContent = content;
    if (follow) log.scrollTop = log.scrollHeight;
  }
  showMeasurement(status?.measurement);
}

function showModeNote() {
  const workers = Number($("#worker-target").value);
  const local = $("#mode").value === "local";
  $("#zero-locality-wait").disabled = local;
  $("#mode-note").textContent = local
    ? "Uses one local Spark core. No worker processes are required."
    : `Uses ${workers} cluster ${workers === 1 ? "worker" : "workers"}. The cluster adjusts automatically.`;
}

$("#worker-target").addEventListener("change", showModeNote);
$("#mode").addEventListener("change", showModeNote);
showModeNote();

function error(message) {
  $("#error").textContent = message;
  $("#error").hidden = !message;
}

async function refresh() {
  if (checking) return;
  checking = true;
  try {
    const response = await fetch("/api/status");
    if (!response.ok) throw new Error("The dashboard connection was interrupted.");
    status = await response.json();
  } catch (problem) {
    status = undefined;
    error(problem.message);
  } finally {
    checking = false;
    renderStatus();
  }
}

for (const button of buttons) button.addEventListener("click", async () => {
  if (submitting) return;
  const action = button.dataset.action;
  if (action === "stop" && !window.confirm("Stop the CineScale containers?")) return;
  submitting = true;
  error("");
  renderStatus();
  try {
    const response = await fetch("/api/jobs", {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-CineScale-Token": config.token },
      body: JSON.stringify({ action, dataset: $("#dataset").value, mode: $("#mode").value,
        workers: Number($("#worker-target").value), repeats: Number($("#repeats").value),
        zero_locality_wait: action === "crossover" && $("#mode").value !== "local" && $("#zero-locality-wait").checked }),
    });
    if (!response.ok) throw new Error((await response.json()).error);
    if (status) {
      status.job = { state: "running", action };
      status.log = [];
      if (action === "crossover") status.measurement = null;
    }
  } catch (problem) {
    error(problem.message);
  } finally {
    submitting = false;
    renderStatus();
    await refresh();
  }
});

async function init() {
  try {
    const response = await fetch("/api/config");
    if (!response.ok) throw new Error("Could not load the dashboard configuration.");
    config = await response.json();
    $("#spark-link").href = config.spark_url;
    showResults(config.results);
    await refresh();
    setInterval(refresh, 2000);
  } catch (problem) {
    error(problem.message);
  }
}

init();

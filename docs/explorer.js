"use strict";

document.getElementById("capture").addEventListener("change", async event => {
  const file = event.target.files[0];
  if (!file) return;
  const main = document.querySelector("main");
  try {
    const data = JSON.parse(await file.text());
    if (data.environment.provider !== "CPUExecutionProvider" || data.recordings.length !== 6) {
      throw Error("Choose a CPU benchmark report");
    }
    for (const load of ["burst", "waves"]) {
      for (const policy of ["single", "immediate", "window"]) {
        const run = data.recordings.find(r => r.load.name === load && r.policy.name === policy);
        if (!run?.runs[run.selected] || !run.rows.length || !run.spans.length) throw Error();
      }
    }
    main.hidden = false;
    inspect(data);
    document.getElementById("local-run").hidden = true;
  } catch {
    main.hidden = true;
    document.getElementById("bad-file").hidden = false;
    event.target.value = "";
  }
});

function inspect(data) {
const $ = id => document.getElementById(id);
const names = { single: "One by one", immediate: "Pack now", window: "Wait 8 ms" };
const pretty = value => Math.round(value).toLocaleString("en-US");
const ms = value => value.toFixed(3) + " ms";
const policyStats = trace => trace.runs[trace.selected];
let load = "burst";
let policy = "immediate";
let rowIndex = 0;
let set, trace;

function node(tag, text = "", css = "") {
  const el = document.createElement(tag);
  el.textContent = text;
  el.className = css;
  return el;
}

function fillPolicies() {
  $("policies").replaceChildren(...set.map(entry => {
    const key = entry.policy.name;
    const stats = policyStats(entry);
    const button = node("button", "", "policy");
    button.dataset.policy = key;
    button.setAttribute("aria-pressed", String(key === policy));
    button.title = "Up to " + entry.policy.size + " rows per call, " + entry.policy.wait_ms + " ms wait";
    const rate = node("span", pretty(stats.rowsPerSecond), "rate");
    rate.append(node("span", "rows/s"));
    const detail = node("small", "p95 " + stats.p95Ms.toFixed(2) + " ms ");
    detail.append(node("span", "· " + stats.calls + " calls"));
    button.append(node("b", names[key]), rate, detail);
    button.addEventListener("click", () => {
      policy = key;
      selectTrace();
    });
    return button;
  }));
}

function describe() {
  const stat = policyStats(trace);
  const baseline = policyStats(set.find(r => r.policy.name === "single"));
  const immediate = policyStats(set.find(r => r.policy.name === "immediate"));
  if (policy === "single") {
    $("headline").textContent = "One call per row";
    $("insight").textContent = "Every request runs alone. This is the baseline for the same workload, with no padding and " + stat.calls + " CPU calls.";
  } else if (load === "burst") {
    $("headline").textContent = (stat.rowsPerSecond / baseline.rowsPerSecond).toFixed(2) + "× baseline throughput";
    $("insight").textContent = "All rows arrived together, so the scheduler could fill 16-row batches immediately. Padding occupied " + stat.paddingPct.toFixed(1) + "% of input slots.";
  } else {
    $("headline").textContent = stat.calls + " calls for " + trace.rows.length + " rows";
    $("insight").textContent = policy === "window"
      ? "The 8 ms window changed the call count from " + immediate.calls + " to " + stat.calls + " and p95 from " + immediate.p95Ms.toFixed(2) + " to " + stat.p95Ms.toFixed(2) + " ms. Wakeups can run late."
      : "Rows already waiting when the worker became available shared a call. The scheduler added no deliberate wait. Padding occupied " + stat.paddingPct.toFixed(1) + "% of input slots.";
  }
}

function rowDetails() {
  const row = trace.rows[rowIndex];
  const span = trace.spans[row.call];
  $("rowName").textContent = "Row " + (rowIndex + 1);
  $("selector").value = rowIndex + 1;
  $("latency").textContent = ms(row.received - row.submitted);
  $("wait").textContent = ms(span.start - row.submitted);
  $("run").textContent = ms(span.end - span.start);
  $("delivery").textContent = ms(row.received - span.end);
  $("membership").textContent = "Call " + (row.call + 1) + " · " + span.size + (span.size === 1 ? " row" : " rows") +
    " · " + row.tokens + " values padded to " + span.width + ".";
}

function plot() {
  const shared = $("shared").checked;
  const origin = trace.rows[0].submitted;
  const duration = Math.max(...(shared ? set : [trace]).map(entry =>
    Math.max(...entry.rows.map(r => r.received)) - entry.rows[0].submitted));
  $("axis").replaceChildren(...Array.from({length:6}, (_, i) =>
    node("span", (duration * i / 5).toFixed(1) + (i === 5 ? " ms" : ""))));
  const N = 15;
  const last = trace.rows.length - 1;
  const sample = Array.from({length:N}, (_, i) => Math.round(i * last / (N - 1)));
  sample[Math.round(rowIndex * (N - 1) / last)] = rowIndex;
  $("sample").textContent = N + " of " + trace.rows.length + " rows · " + trace.policy.size +
    (trace.policy.size === 1 ? " row" : " rows") + " max · " + trace.policy.wait_ms + " ms window";
  $("lanes").replaceChildren(...sample.map(index => {
    const row = trace.rows[index];
    const span = trace.spans[row.call];
    const lane = node("button", "", "lane");
    const label = "Row " + (index + 1) + ", call " + (row.call + 1) + ", " + ms(row.received - row.submitted);
    lane.setAttribute("aria-label", label);
    lane.title = label;
    lane.setAttribute("aria-pressed", String(index === rowIndex));
    const times = [row.submitted, span.start, span.end, row.received];
    const track = node("span", "", "track");
    for (let i = 0; i < 3; i++) {
      const part = node("i");
      part.style.left = (times[i] - origin) / duration * 100 + "%";
      part.style.width = (times[i + 1] - times[i]) / duration * 100 + "%";
      track.append(part);
    }
    lane.append(node("span", "#" + String(index + 1).padStart(3, "0")), track);
    lane.addEventListener("click", event => {
      selectRow(index);
      if (event.detail === 0) $("lanes").querySelector("[aria-pressed=true]").focus({preventScroll:true});
    });
    return lane;
  }));
  rowDetails();
}

function selectRow(index) {
  rowIndex = (index + trace.rows.length) % trace.rows.length;
  plot();
}

function fillTrials() {
  const rows = [];
  for (const item of set) {
    item.runs.forEach((stats, i) => {
      const tr = node("tr", "", i === item.selected ? "selected" : "");
      const values = [names[item.policy.name], i + 1, stats.rowsPerSecond.toFixed(1),
        stats.p50Ms.toFixed(3), stats.p95Ms.toFixed(3), stats.calls, stats.paddingPct.toFixed(2) + "%"];
      for (const value of values) tr.append(node("td", value));
      rows.push(tr);
    });
  }
  $("trials").replaceChildren(...rows);
}

function selectTrace() {
  trace = set.find(entry => entry.policy.name === policy);
  document.querySelectorAll(".policy").forEach(b => {
    b.setAttribute("aria-pressed", String(b.dataset.policy === policy));
  });
  $("selector").max = trace.rows.length;
  describe();
  selectRow(rowIndex);
}

function selectLoad(pattern) {
  load = pattern;
  rowIndex = 0;
  set = data.recordings.filter(entry => entry.load.name === pattern);
  document.querySelectorAll("[data-load]").forEach(b => {
    b.setAttribute("aria-pressed", String(b.dataset.load === load));
  });
  fillPolicies();
  fillTrials();
  selectTrace();
}

document.querySelectorAll("[data-load]").forEach(b => b.addEventListener("click", () => selectLoad(b.dataset.load)));
$("selector").addEventListener("input", () => selectRow(Number($("selector").value) - 1));
$("prev").addEventListener("click", () => selectRow(rowIndex - 1));
$("next").addEventListener("click", () => selectRow(rowIndex + 1));
$("shared").addEventListener("change", plot);
const env = data.environment;
$("environment").textContent = [env.os + " " + env.machine, "Python " + env.python,
  "ONNX Runtime " + env.runtime, env.threads + " CPU thread", "seed " + data.seed].join(" · ");
selectLoad(load);
}

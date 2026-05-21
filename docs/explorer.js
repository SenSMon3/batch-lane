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
const labels = () => locale.zh
  ? {single:"逐行调用", immediate:"立即组批", window:"等 8 毫秒"}
  : {single:"One by one", immediate:"Pack now", window:"Wait 8 ms"};
let names = labels();
const pretty = value => Math.round(value).toLocaleString("en-US");
const ms = value => value.toFixed(3) + " ms";
const policyStats = trace => trace.runs[trace.selected];
let load = "burst";
let policy = "immediate";
let rowIndex = 0;
let set, trace;

const t = locale.text;
let members = [], groupKey = "";
const board = illustration($("motion"), animateBatch, 5600);
function shape(parent, tag, attrs = {}) {
  const element = document.createElementNS("http://www.w3.org/2000/svg",tag);
  for (const [k,v] of Object.entries(attrs)) element.setAttribute(k,v);
  parent.append(element);
  return element;
}

// Each leg of a route starts and ends at a relay. The drawing shows the scheduler,
// not an ONNX graph. The lane widths and call membership come from the recording.
function circuit(batch, span) {
  for (const id of ["matrix","queueRows","signal","wires","relays"]) $(id).replaceChildren();
  const cells = Array.from({length:16}, (_,i) => shape($("matrix"),"rect",{
    x:-25+(i%4)*13, y:-31+Math.floor(i/4)*13, width:10, height:10, rx:2, fill:"#383052"
  }));
  const junctions = new Map(), tracks = new Map();
  function route(points, color) {
    const path = [];
    for (let j=1; j<points.length; j++) {
      const [x,y] = points[j-1], [end,h] = points[j];
      const mid = (x+end)/2;
      const d = `M${x} ${y}C${mid} ${y} ${mid} ${h} ${end} ${h}`;
      path.push({x,y,end,h,mid});
      if (!tracks.has(d)) {
        tracks.set(d, shape($("wires"),"path",{d,stroke:color,"stroke-width":1.7,opacity:.46}));
      }
      if (j < points.length-1 && !junctions.has(end+"/"+h)) {
        junctions.set(end+"/"+h,shape($("relays"),"use",{href:"#socket",x:end,y:h,color}));
      }
    }
    return path;
  }
  const total = batch.length;
  const spacing = Math.min(38,244/total);
  return batch.map((row,i) => {
    const active = row.index === rowIndex;
    const y = 141 + (i-(total-1)/2)*spacing;
    const height = Math.min(17,spacing-5);
    const width = row.tokens/span.width * 134;
    const color = active ? "#ffc16e" : "#b6a1ff";
    const destination = active ? "#ffc16e" : "#72d4f8";
    const lane = shape($("queueRows"),"g",{"data-row":row.index+1});
    const start = shape(lane,"g");
    shape(start,"rect",{x:12,y:y-height/2,width:134,height,rx:3,fill:"#28213d"});
    shape(start,"rect",{x:12,y:y-height/2,width,height,rx:3,fill:color});
    const pad = shape(start,"rect",{x:12+width,y:y-height/2,width:134-width,height,fill:"url(#pads)"});
    const output = shape(lane,"g");
    shape(output,"rect",{x:806,y:y-height/2,width:134,height,rx:3,fill:destination,opacity:.2});
    shape(output,"rect",{x:806,y:y-height/2,width:94,height,rx:3,fill:destination});
    shape(output,"path",{d:"M918 "+y+"l4 4 8-8",stroke:destination,"stroke-width":2.5});
    for(const x of [3,801]) shape(lane,"rect",{x,y:y-spacing/2,width:148,height:spacing,fill:"transparent"});
    lane.addEventListener("click",()=>selectRow(row.index));

    // Fan in pairs of neighbouring lanes. A single row always travels alone.
    function level(n,gap) {
      const count = Math.ceil(total/n);
      return 141 + (Math.floor(i/n) - (count-1)/2) * Math.min(gap,235/count);
    }
    const py = level(2,50), qy = level(4,55);
    const pin = 141 + (Math.floor(i/4) - (Math.ceil(total/4)-1)/2) * 14;
    const inputRoute = route([[152,y],[228,py],[321,qy],[415,pin]],"#a28bea");
    const outputRoute = route([[537,pin],[631,qy],[724,py],[800,y]],"#65c4e7");
    const light = shape($("signal"),"g");
    const tail = shape(light,"path",{stroke:color,"stroke-width":active?3:2});
    const dot = shape(light,"use",{href:"#flash"});
    return {i,active,color,destination,start,pad,cell:cells[i],output,light,dot,tail,inputRoute,outputRoute};
  });
}

function pack() {
  const call = trace.rows[rowIndex].call;
  const span = trace.spans[call];
  const batch = trace.rows.map((row,i)=>({...row,index:i})).filter(row=>row.call===call);
  const nextKey = [load,policy,call,rowIndex].join("/");
  const n = batch.length;
  $("batchTitle").textContent = t(n + (n===1?" request.":" requests."), n + " 个请求，");
  $("batchEnd").textContent = t("One CPU call.", "一次调用。");
  $("rowsTitle").textContent = t("Input × " + n, "输入 × " + n);
  $("callTitle").textContent = t("Call ","调用 ") + (call+1) + " / " + trace.spans.length;
  $("outsTitle").textContent = t("Result × " + n, "输出 × " + n);
  const padded = batch.reduce((sum,r)=>sum+span.width-r.tokens,0);
  $("padCaption").textContent = t("Padding ","填充 ") + padded;
  $("sizeCaption").textContent = t("Batch ","批次 ") + span.size + " × " + span.width;
  $("follow").max = trace.rows.length;
  $("follow").value = rowIndex + 1;
  $("targetRow").textContent = t("Trace #","追踪 #") + String(rowIndex+1).padStart(3,"0");
  if (nextKey===groupKey) { board.refresh(); return; }
  groupKey = nextKey;
  members = circuit(batch,span);
  board.start();
}

function point(path,p) {
  const f = Math.min(path.length,Math.max(0,p*path.length));
  const i = Math.min(path.length-1,Math.floor(f));
  const {x,y,end,h,mid} = path[i], u=f-i, v=1-u;
  return [v*v*v*x+3*u*v*mid+u*u*u*end, y+(h-y)*u*u*(3-2*u)];
}

function animateBatch(p) {
  const bound = x=>Math.min(1,Math.max(0,x));
  const pulse = Math.exp(-(((p-.49)/.09)**2));
  $("orbit").setAttribute("transform","rotate("+(360*p)+" 476 141)");
  $("energy").style.opacity = .52+.48*pulse;
  $("plugs").setAttribute("transform","translate(476 141) scale("+(1+.055*pulse)+")");
  members.forEach(({i,active,color,destination,start,pad,cell,output,dot,light,tail,inputRoute,outputRoute})=>{
    const lag = .14*i/members.length;
    start.style.opacity = .42+.58*bound((p-lag)/.09);
    pad.style.opacity = .25+.75*bound((p-.05-lag)/.09);
    const left=bound((p-.08-lag)/.23), right=bound((p-.53-lag)/.23);
    const pos=right>0?right:left;
    const moving=pos>0 && pos<1;
    light.style.opacity = moving ? 1 : 0;
    if(moving) {
      const path=right>0?outputRoute:inputRoute, ink=right>0?destination:color;
      const [x,y]=point(path,pos);
      dot.setAttribute("transform","translate("+x+" "+y+") scale("+(active?1.45:.87)+")");
      dot.style.color=ink;
      tail.setAttribute("stroke",ink);
      tail.setAttribute("d","M"+Array.from({length:8},(_,j)=>point(path,pos-(7-j)*.02).join(" ")).join("L"));
    }
    cell.setAttribute("fill", left<1 ? "#383052" : right===0?"#ffe4a9":color);
    output.style.opacity=.12+.88*bound((right-.92)/.08);
  });
  const caption = p<.08 ? t("Align inputs","补齐输入")
    : p<.46 ? (members.length===1?t("Send one request","单条送入"):t("Batch requests","合并请求"))
    : p<.58 ? t("One CPU call","调用一次 CPU") : t("Return results","逐一返回结果");
  if ($("action").textContent!==caption) $("action").textContent=caption;
}

$("follow").oninput = () => selectRow(Number($("follow").value)-1);
$("how").onclick = () => { $("notes").open = true; };
$("advance").onclick = () => {
  const next=(trace.rows[rowIndex].call+1)%trace.spans.length;
  selectRow(trace.rows.findIndex(row=>row.call===next));
};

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
    button.title = locale.zh ? "每次最多 " + entry.policy.size + " 行，等待 " + entry.policy.wait_ms + " 毫秒" : "Up to " + entry.policy.size + " rows per call, " + entry.policy.wait_ms + " ms wait";
    const rate = node("span", pretty(stats.rowsPerSecond), "rate");
    rate.append(node("span", t("rows/s","行/秒")));
    const detail = node("small", "p95 " + stats.p95Ms.toFixed(2) + " ms ");
    detail.append(node("span", "· " + stats.calls + t(" calls"," 次调用")));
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
  if (locale.zh) {
    const padding = stat.paddingPct.toFixed(1) + "% 的输入位置用于补齐长度。";
    const paired = policy === "window";
    let title, tip;
    if (policy === "single") {
      title="每行单独调用";
      tip="共调用 CPU " + stat.calls + " 次，不需要填充。其他策略都和同一组请求的这个结果比较。";
    } else if (load === "burst") {
      title="吞吐量是逐行调用的 " + (stat.rowsPerSecond / baseline.rowsPerSecond).toFixed(2) + " 倍";
      tip="请求同时到达，每批可以直接凑齐 16 行。" + padding;
    } else {
      title=trace.rows.length + " 行，调用 " + stat.calls + " 次";
      tip=paired ? "等待窗口设为 8 毫秒后，调用次数从 " + immediate.calls + " 变为 " + stat.calls + "，p95 延迟从 " + immediate.p95Ms.toFixed(2) + " 毫秒变为 " + stat.p95Ms.toFixed(2) + " 毫秒。调度器有时会晚于设定时间唤醒。"
        : "工作线程一空闲，就把队列里已有的请求合成一批。" + padding;
    }
    $("headline").textContent=title;
    $("insight").textContent=tip;
    return;
  }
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
  $("rowName").textContent = t("Row " + (rowIndex + 1),"第 " + (rowIndex+1) + " 行");
  $("selector").value = rowIndex + 1;
  $("latency").textContent = ms(row.received - row.submitted);
  $("wait").textContent = ms(span.start - row.submitted);
  $("run").textContent = ms(span.end - span.start);
  $("delivery").textContent = ms(row.received - span.end);
  const siblings = trace.rows.flatMap((r,i)=>r.call===row.call?[i+1]:[]);
  $("membership").textContent = locale.zh ? "第 " + (row.call + 1) + " 次调用 · 共 " + span.size + " 行 · 本行 " + row.tokens + " 个值，补齐至 " + span.width + " 个。" : "Call " + (row.call + 1) + " · " + span.size + (span.size === 1 ? " row" : " rows") +
    " · " + row.tokens + " values padded to " + span.width + ".";
  if(siblings.length > 1) $("membership").append(node("span",t("Rows ","同批行号 ")+siblings.join(", "),"siblings"));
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
  $("sample").textContent = locale.zh ? "显示 " + N + " / " + trace.rows.length + " 行 · 每批最多 " + trace.policy.size + " 行 · 等待窗口 " + trace.policy.wait_ms + " ms" : N + " of " + trace.rows.length + " rows · " + trace.policy.size +
    (trace.policy.size === 1 ? " row" : " rows") + " max · " + trace.policy.wait_ms + " ms window";
  $("lanes").replaceChildren(...sample.map(index => {
    const row = trace.rows[index];
    const span = trace.spans[row.call];
    const lane = node("button", "", "lane");
    const label = locale.zh ? "第 " + (index+1) + " 行，第 " + (row.call+1) + " 次调用，" + ms(row.received-row.submitted) : "Row " + (index + 1) + ", call " + (row.call + 1) + ", " + ms(row.received - row.submitted);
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
  pack();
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
function describeEnvironment() {
  const env = data.environment;
$("environment").textContent = [env.os + " " + env.machine, "Python " + env.python,
  "ONNX Runtime " + env.runtime, env.threads + t(" CPU thread"," 个 CPU 线程"), t("seed ","随机种子 ") + data.seed].join(" · ");
}
document.addEventListener("languagechange",()=>{
  names=labels();
  fillPolicies();
  fillTrials();
  selectTrace();
  describeEnvironment();
});
describeEnvironment();
selectLoad(load);
}

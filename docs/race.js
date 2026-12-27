"use strict";

// Align the three recordings at their first submission. Timing comes from
// results.js. Playback only slows down the clock, never re-runs an inference.
(() => {
  const params = new URL(location.href).searchParams;
  const reduce = matchMedia("(prefers-reduced-motion: reduce)");
  const seek = $("raceSeek");
  const playback = 8700;
  let active = false, lanes = [], horizon = 0;
  let running = false, fraction = 0, frame = 0, origin = 0;

  function createLane(entry) {
    const key = entry.policy.name;
    const zero = Math.min(...entry.rows.map(r => r.submitted));
    const end = Math.max(...entry.rows.map(r => r.received)) - zero;
    const lane = node("button", "", "runner");
    lane.type = "button";
    lane.dataset.method = key;
    const header = node("span", "", "lane-name");
    const flag = node("span", "", "winner");
    const total = node("span", "", "total");
    header.append(node("b", names[key]), flag, total);
    const board = node("span", "", "packets");
    board.setAttribute("aria-hidden", "true");
    const cells = entry.rows.map((r, i) => {
      const cpu = entry.spans[r.call];
      const pixel = node("i");
      pixel.dataset.row = i;
      board.append(pixel);
      return { submit: r.submitted-zero, cpu: cpu.start-zero, received: r.received-zero, pixel };
    });
    const caption = node("span", "", "race-meta");
    const clock = node("b");
    const calls = node("span");
    caption.append(clock, calls);
    lane.append(header, board, caption);
    lane.title = t("Inspect this run", "查看这组请求");
    lane.setAttribute("aria-label", lane.title + " · " + names[key]);
    lane.addEventListener("click", e => {
      // Open the same request in the circuit inspector when a pixel was clicked.
      const row = e.target.dataset.row;
      policy = key;
      rowIndex = row === undefined ? Math.max(0, cells.findLastIndex(c => c.received <= horizon * fraction)) : Number(row);
      selectTrace();
      changeView(false);
      $("follow").focus({preventScroll:true});
    });
    return { lane, cells, zero, end, entry, calls, total, flag, clock, key };
  }

  function makeLanes() {
    lanes = set.map(createLane);
    horizon = Math.max(...lanes.map(l => l.end));
    $("runners").replaceChildren(...lanes.map(l => l.lane));
    $("runners").dataset.load = load;
    $("sizeTitle").textContent = trace.rows.length + t(" requests.", " 个请求，");
  }

  function clockLabel() {
    $("racePlay").textContent = running ? t("Pause","暂停") : fraction >= 1 ? t("Replay","重播") : t("Play","播放");
    $("racePlay").setAttribute("aria-pressed",String(running));
    $("finish").disabled = fraction >= 1;
  }

  function resultText() {
    const chosen = key => policyStats(set.find(e => e.policy.name === key));
    const now = chosen("immediate");
    const wait = chosen("window");
    const single = chosen("single");
    const ratio = (now.rowsPerSecond / single.rowsPerSecond).toFixed(2);
    if (load === "burst") {
      return t("Packing now used " + now.calls + " calls instead of " + single.calls + ". Throughput was " + ratio + "× the single-row rate.",
               "立即组批把调用从 " + single.calls + " 次降到 " + now.calls + " 次。这轮吞吐量是逐行调用的 " + ratio + " 倍。");
    }
    const delay = now.p95Ms.toFixed(2) + " → " + wait.p95Ms.toFixed(2) + " ms";
    return t("Waiting saved " + (now.calls - wait.calls) + " calls, but p95 latency rose. " + delay,
             "等 8 毫秒，少调了 " + (now.calls - wait.calls) + " 次模型，p95 延迟却从 " + now.p95Ms.toFixed(2) + " 升到 " + wait.p95Ms.toFixed(2) + " 毫秒。");
  }

  function draw() {
    const elapsed = horizon * fraction;
    const fastest = Math.min(...lanes.map(l => l.end));
    for (const l of lanes) {
      const done = elapsed >= l.end;
      let count = 0;
      for (const c of l.cells) {
        const kind = elapsed >= c.received ? "done" : elapsed >= c.cpu ? "work" : elapsed >= c.submit ? "queued" : "idle";
        if (kind === "done") count++;
        if (c.pixel.dataset.kind !== kind) c.pixel.dataset.kind = kind;
      }
      const calls = l.entry.spans.filter(x => x.start-l.zero <= elapsed).length;
      l.total.textContent = count + " / " + l.cells.length;
      l.clock.textContent = done ? l.end.toFixed(2) + " ms" : Math.round(100 * count / l.cells.length) + "%";
      l.calls.textContent = t(calls + (calls===1 ? " call" : " calls"), calls + " 次调用");
      l.flag.textContent = done && l.end === fastest ? t("First","最先完成") : "";
      l.lane.classList.toggle("finished", done);
      l.lane.setAttribute("aria-description", l.total.textContent + " " + t("returned","已返回") + ", " + l.calls.textContent + (done ? ", " + l.clock.textContent : ""));
    }
    $("raceClock").textContent = elapsed.toFixed(2) + " ms";
    seek.value = Math.round(fraction * Number(seek.max));
    seek.setAttribute("aria-valuetext", elapsed.toFixed(2) + " / " + horizon.toFixed(2) + " ms");
    const note = fraction===1 ? resultText() : t(
      "One square per request. Pick a square to trace its batch.",
      "一格代表一个请求。点任意一格，看它跟谁一起跑。");
    if ($("raceNote").textContent !== note) $("raceNote").textContent = note;
  }

  function tick(time) {
    if (!active || !running) return;
    fraction = Math.max(0,Math.min(1,(time-origin)/playback));
    draw();
    if (fraction >= 1) {
      running = false;
      clockLabel();
    } else frame = requestAnimationFrame(tick);
  }
  function play(yes) {
    cancelAnimationFrame(frame);
    running = yes && active;
    if (running && fraction === 1) fraction = 0;
    origin = performance.now()-fraction*playback;
    clockLabel();
    draw();
    if (running && !document.hidden) frame = requestAnimationFrame(tick);
  }
  function summary() {
    const actual = policyStats(trace);
    const count = actual.calls;
    $("quickStat").textContent = active ? t("Recorded · slowed down","实测回放 · 慢放") :
      t(trace.rows.length + " rows · " + count + " calls", trace.rows.length + " 行 · " + count + " 次调用");
  }
  function resetRace() {
    makeLanes();
    fraction = reduce.matches ? 1 : 0;
    play(!reduce.matches);
  }
  function changeView(compare) {
    if (active === compare) return;
    active = compare;
    $("solo").setAttribute("aria-pressed", String(!active));
    $("compare").setAttribute("aria-pressed", String(active));
    $("race").hidden = $("raceTitle").hidden = !active;
    $("oneTitle").hidden = $("circuit").hidden = active;
    board.setVisible(!active);
    if (active) resetRace();
    else play(false);
    summary();
  }
  $("compare").addEventListener("click", () => changeView(true));
  $("solo").addEventListener("click", () => changeView(false));
  $("racePlay").addEventListener("click", () => play(!running));
  seek.addEventListener("input", () => {
    fraction = Number(seek.value) / Number(seek.max);
    play(false);
  });
  $("finish").addEventListener("click", () => { fraction = 1; play(false); });
  $("policies").addEventListener("click", e => {
    if (active && e.target.closest(".policy")) changeView(false);
  });
  document.addEventListener("workloadchange", () => { if (active) resetRace(); });
  document.addEventListener("languagechange", () => {
    if (active) {
      makeLanes();
      play(running);
    }
    summary();
  });
  document.addEventListener("policychange", summary);
  document.addEventListener("visibilitychange", () => { if (active) play(running); });
  reduce.addEventListener("change", () => { if (active && reduce.matches) play(false); });
  if (params.get("load")==="waves") selectLoad("waves");
  summary();
  if (params.get("play")==="1" || params.get("view")==="race") changeView(true);
})();

(() => {
  "use strict";
  const DATA = JSON.parse(document.getElementById("pymap-data").textContent);
  const REC = DATA.records;
  const FONT = '-apple-system, BlinkMacSystemFont, "Apple SD Gothic Neo", sans-serif';
  // graph colours come from the same CSS tokens as the panel, so both themes stay in step
  function palette() {
    const cs = getComputedStyle(document.documentElement);
    const v = (n) => cs.getPropertyValue(n).trim();
    return {
      canvas: v("--canvas"), ink: v("--ink"), muted: v("--ink-muted"), primary: v("--primary"),
      primaryHi: v("--primary-ink"), warn: v("--warn"), hair: v("--g-edge"), test: v("--g-test"),
      testLine: v("--g-test-line"), other: v("--g-other"),
    };
  }

  const $ = (s, el = document) => el.querySelector(s);
  const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const base = (p) => p.split("/").pop();

  const files = new Map(DATA.files.map((f) => [f.id, f]));
  const outAdj = new Map(), inAdj = new Map();
  for (const f of DATA.files) { outAdj.set(f.id, []); inAdj.set(f.id, []); }
  for (const e of DATA.edges) { outAdj.get(e.source).push(e.target); inAdj.get(e.target).push(e.source); }
  const degree = (id) => outAdj.get(id).length + inAdj.get(id).length;

  function impactOf(id) {
    const direct = new Set(inAdj.get(id).filter((x) => x !== id));
    const all = new Set(direct), queue = [...direct];
    while (queue.length) {
      for (const up of inAdj.get(queue.shift())) {
        if (up !== id && !all.has(up)) { all.add(up); queue.push(up); }
      }
    }
    const indirect = new Set([...all].filter((x) => !direct.has(x)));
    return { direct, indirect };
  }

  const state = { file: null, sel: null, anchor: null, relatedOnly: false, showAll: false };

  // ---------- graph ----------
  const elements = [];
  for (const f of DATA.files) {
    const p = DATA.positions[f.id] || [0, 0];
    elements.push({
      group: "nodes",
      data: { id: f.id, label: f.label, group: f.group, size: 18 + Math.min(26, degree(f.id) * 2.2), err: f.parseError ? 1 : 0 },
      position: { x: p[0], y: p[1] },
    });
  }
  DATA.edges.forEach((e, i) => elements.push({ group: "edges", data: { id: "e" + i, source: e.source, target: e.target } }));

  const graphStyle = (C) => [
      { selector: "node", style: {
        width: "data(size)", height: "data(size)", "background-color": C.primary, "border-width": 0,
        label: "data(label)", color: C.muted, "font-size": 11, "font-family": FONT,
        "text-valign": "bottom", "text-halign": "center", "text-margin-y": 5,
        "text-outline-color": C.canvas, "text-outline-width": 2.5, "min-zoomed-font-size": 7,
      } },
      { selector: 'node[group = "test"]', style: { "background-color": C.test, "border-width": 1.5, "border-color": C.testLine } },
      { selector: 'node[group = "other"]', style: { "background-color": C.other } },
      { selector: "node[err = 1]", style: { "border-width": 2, "border-color": C.warn, "border-style": "dashed" } },
      { selector: "edge", style: {
        width: 1.1, "line-color": C.hair, "target-arrow-color": C.hair, "target-arrow-shape": "triangle",
        "arrow-scale": 0.8, "curve-style": "bezier",
      } },
      { selector: ".faded", style: { opacity: 0.12 } },
      { selector: "node.dep", style: { "border-width": 2.5, "border-color": C.primaryHi, "border-style": "solid", color: C.ink } },
      { selector: "node.impact", style: { "border-width": 2.5, "border-color": C.warn, "border-style": "solid", color: C.ink } },
      { selector: "node.impact-indirect", style: { "border-width": 2, "border-color": C.warn, "border-style": "dashed", color: C.ink } },
      { selector: "node.focus", style: { "border-width": 3.5, "border-color": C.ink, "border-style": "solid", color: C.ink, "font-weight": 700, "z-index": 10 } },
      { selector: "edge.out", style: { "line-color": C.primaryHi, "target-arrow-color": C.primaryHi, width: 2.2, "z-index": 5 } },
      { selector: "edge.in", style: { "line-color": C.warn, "target-arrow-color": C.warn, width: 2.2, "z-index": 5 } },
      { selector: "edge.in-indirect", style: { "line-color": C.warn, "target-arrow-color": C.warn, width: 1.4, "line-style": "dashed", "z-index": 4 } },
      { selector: "node.match", style: { "underlay-color": C.primaryHi, "underlay-opacity": 0.35, "underlay-padding": 7, "underlay-shape": "ellipse" } },
      { selector: ".hidden", style: { display: "none" } },
      { selector: "node.nolabel", style: { label: "" } },
      { selector: "node.lab-top", style: { "text-valign": "top", "text-margin-y": -5 } },
      { selector: "node.lab-right", style: { "text-valign": "center", "text-halign": "right", "text-margin-x": 6, "text-margin-y": 0 } },
      { selector: "node.lab-left", style: { "text-valign": "center", "text-halign": "left", "text-margin-x": -6, "text-margin-y": 0 } },
  ];

  const cy = cytoscape({
    container: $("#cy"), elements, layout: { name: "preset" },
    minZoom: 0.15, maxZoom: 3, wheelSensitivity: 0.25, boxSelectionEnabled: false, autounselectify: true,
    style: graphStyle(palette()),
  });

  const themeBtn = $("#theme");
  function syncThemeButton() {
    const light = document.documentElement.dataset.theme === "light";
    themeBtn.querySelector(".sun").hidden = light;
    themeBtn.querySelector(".moon").hidden = !light;
    themeBtn.setAttribute("aria-label", light ? "어두운 화면으로 전환" : "밝은 화면으로 전환");
    themeBtn.title = light ? "어두운 화면" : "밝은 화면 (발표용)";
  }
  themeBtn.addEventListener("click", () => {
    const light = document.documentElement.dataset.theme !== "light";
    if (light) document.documentElement.dataset.theme = "light";
    else delete document.documentElement.dataset.theme;
    try { localStorage.setItem("pymap-theme", light ? "light" : "dark"); } catch (_) {}
    cy.style(graphStyle(palette()));
    syncThemeButton();
  });
  syncThemeButton();

  // Labels: try below, above, right, left of the circle; if every spot hits another
  // circle or an already placed label, hide it. Model coordinates, so zoom does not matter.
  const measure = (() => {
    const ctx = document.createElement("canvas").getContext("2d");
    ctx.font = `11px ${FONT}`;
    return (t) => ctx.measureText(t).width;
  })();
  const hit = (a, b) => a.x1 < b.x2 && b.x1 < a.x2 && a.y1 < b.y2 && b.y1 < a.y2;
  function rectCircle(b, c) {
    const nx = Math.max(b.x1, Math.min(c.x, b.x2)), ny = Math.max(b.y1, Math.min(c.y, b.y2));
    return (nx - c.x) ** 2 + (ny - c.y) ** 2 < c.r * c.r;
  }
  function placeLabels() {
    const visible = cy.nodes().filter((n) => !n.hasClass("hidden"));
    const prio = (n) => (n.hasClass("focus") ? 1e4 : 0)
      + (n.hasClass("dep") || n.hasClass("impact") || n.hasClass("impact-indirect") ? 5e3 : 0)
      + (n.hasClass("faded") ? -5e3 : 0) + degree(n.id());
    const order = visible.toArray().sort((a, b) => prio(b) - prio(a));
    const circles = order.map((n) => ({ id: n.id(), x: n.position("x"), y: n.position("y"), r: n.data("size") / 2 + 2 }));
    const placed = [];
    cy.batch(() => {
      for (const n of order) {
        n.removeClass("nolabel lab-top lab-right lab-left");
        const { x, y } = n.position();
        const r = n.data("size") / 2, w = measure(n.data("label")) + 6, h = 15;
        const spots = [
          ["", { x1: x - w / 2, x2: x + w / 2, y1: y + r + 4, y2: y + r + 4 + h }],
          ["lab-top", { x1: x - w / 2, x2: x + w / 2, y1: y - r - 4 - h, y2: y - r - 4 }],
          ["lab-right", { x1: x + r + 5, x2: x + r + 5 + w, y1: y - h / 2, y2: y + h / 2 }],
          ["lab-left", { x1: x - r - 5 - w, x2: x - r - 5, y1: y - h / 2, y2: y + h / 2 }],
        ];
        const spot = spots.find(([, b]) => !placed.some((p) => hit(p, b)) && !circles.some((c) => c.id !== n.id() && rectCircle(b, c)));
        if (spot) { if (spot[0]) n.addClass(spot[0]); placed.push(spot[1]); }
        else n.addClass("nolabel");
      }
    });
  }

  function applyHighlight() {
    const sel = state.file;
    cy.batch(() => {
      cy.elements().removeClass("faded focus dep impact impact-indirect out in in-indirect hidden");
      if (!sel) return;
      const deps = new Set(outAdj.get(sel));
      const { direct, indirect } = impactOf(sel);
      const impact = new Set([...direct, ...indirect]);
      cy.nodes().forEach((n) => {
        const id = n.id();
        if (id === sel) n.addClass("focus");
        else if (direct.has(id)) n.addClass("impact");
        else if (indirect.has(id)) n.addClass("impact-indirect");
        else if (deps.has(id)) n.addClass("dep");
        else n.addClass(state.relatedOnly ? "hidden" : "faded");
      });
      cy.edges().forEach((e) => {
        const s = e.source().id(), t = e.target().id();
        if (s === sel) e.addClass("out");
        else if (t === sel && direct.has(s)) e.addClass("in");
        else if (indirect.has(s) && (impact.has(t) || t === sel)) e.addClass("in-indirect");
        else e.addClass("faded");
      });
    });
    placeLabels();
  }

  function selectFile(id, { center = false } = {}) {
    if (!files.has(id)) return;
    state.file = id; state.sel = null; state.anchor = null; state.showAll = false;
    applyHighlight();
    if (center) cy.animate({ center: { eles: cy.$id(id) }, duration: 250 });
    renderPanel();
    $("#panel").scrollTop = 0;
  }
  function clearFile() {
    state.file = null; state.sel = null;
    applyHighlight();
    renderPanel();
  }

  cy.on("tap", "node", (e) => selectFile(e.target.id()));
  cy.on("tap", (e) => { if (e.target === cy) clearFile(); });
  cy.on("dragfree", "node", placeLabels);

  $("#related-only").addEventListener("change", (e) => {
    state.relatedOnly = e.target.checked;
    const hint = $("#hint");
    if (state.relatedOnly && !state.file) {
      hint.textContent = "‘관련 파일만’을 쓰려면 먼저 파일을 고르세요.";
      hint.classList.add("alert");
    } else {
      hint.textContent = "원을 눌러 파일 선택 · 끌어서 옮기기 · 스크롤로 확대 · A → B 는 A가 B를 가져온다는 뜻";
      hint.classList.remove("alert");
    }
    applyHighlight(); // only toggles display; positions and zoom are not touched
  });
  $("#fit").addEventListener("click", () => cy.animate({ fit: { eles: cy.nodes().not(".hidden"), padding: 50 }, duration: 250 }));

  const search = $("#search");
  search.addEventListener("input", () => {
    const q = search.value.trim().toLowerCase();
    cy.batch(() => cy.nodes().forEach((n) => n.toggleClass("match", !!q && n.id().toLowerCase().includes(q))));
  });
  search.addEventListener("keydown", (e) => {
    if (e.key !== "Enter") return;
    const m = cy.nodes(".match").toArray().sort((a, b) => degree(b.id()) - degree(a.id()))[0];
    if (m) { selectFile(m.id(), { center: true }); search.blur(); }
  });
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && document.activeElement !== search) {
      if (state.sel) { state.sel = null; renderPanel(); } else clearFile();
    }
  });

  // ---------- recommendation (same rule as pymap/evidence.py: tests_for_lines) ----------
  function testsForLines(path, lines) {
    const entry = REC && REC.files[path];
    if (!entry || entry.status !== "ok") return { status: entry ? entry.status : "no-records", tests: new Map() };
    const found = new Map();
    for (const ln of [...lines].sort((a, b) => a - b)) {
      for (const idx of entry.lines[String(ln)] || []) {
        const id = REC.tests[idx];
        if (!found.has(id)) found.set(id, []);
        found.get(id).push(ln);
      }
    }
    if (found.size) return { status: "recorded", tests: found };
    const stmts = new Set(entry.statements);
    if (![...lines].some((l) => stmts.has(l))) return { status: "not-code", tests: found };
    const imp = new Set(entry.importTime);
    if ([...lines].some((l) => imp.has(l))) {
      for (const [ln, idxs] of Object.entries(entry.lines)) {
        for (const idx of idxs) {
          const id = REC.tests[idx];
          if (!found.has(id)) found.set(id, []);
          found.get(id).push(Number(ln));
        }
      }
      for (const [k, v] of found) found.set(k, v.sort((a, b) => a - b).slice(0, 5));
      return { status: "file-fallback", tests: found };
    }
    return { status: "never-run", tests: found };
  }

  const readable = (nodeid) => {
    const parts = nodeid.split("::");
    return [base(parts[0]), ...parts.slice(1)].join(" › ");
  };
  const fmtLines = (ls) => {
    const u = [...new Set(ls)];
    return u.slice(0, 6).join(", ") + (u.length > 6 ? ` 외 ${u.length - 6}개` : "") + "행";
  };
  const shellQuote = (s) => `'${s.replace(/'/g, `'\\''`)}'`;

  function copy(text) {
    const done = () => toast("명령을 복사했어요");
    if (navigator.clipboard && window.isSecureContext) {
      navigator.clipboard.writeText(text).then(done, () => fallback());
    } else fallback();
    function fallback() {
      const ta = document.createElement("textarea");
      ta.value = text; document.body.appendChild(ta); ta.select();
      try { document.execCommand("copy"); done(); } catch (_) { toast("복사하지 못했어요"); }
      ta.remove();
    }
  }
  let toastTimer;
  function toast(msg) {
    let t = $(".toast");
    if (!t) { t = document.createElement("div"); t.className = "toast"; document.body.appendChild(t); }
    t.textContent = msg; t.classList.add("show");
    clearTimeout(toastTimer); toastTimer = setTimeout(() => t.classList.remove("show"), 1600);
  }

  const CAVEAT = "과거 실행 기록이에요. 이 테스트들이 예전에 이 줄을 실행했다는 뜻이지, 수정 후 생긴 버그를 잡는다는 보장은 아니에요. "
    + "먼저 이 테스트로 빠르게 확인하고, 마지막에는 전체 테스트를 돌리세요.";

  function recHtml(f) {
    if (!REC) {
      return `<div class="rec"><div class="title">추천 테스트</div>
        <p class="state">테스트별 실행 기록이 없어 추천할 수 없어요. 아래 ‘실행 기록 만들기’ 방법으로 기록을 만든 뒤 지도를 다시 생성하세요.</p></div>`;
    }
    const entry = REC.files[f.id];
    if (entry.status === "version-mismatch") {
      return `<div class="rec alert"><div class="title">이 파일의 실행 기록은 쓰지 않았어요</div>
        <p class="state">기록은 다른 버전의 소스에서 만들어졌어요 (기록 <code>${esc(entry.recordedSha)}</code> ≠ 현재 <code>${esc(entry.currentSha)}</code>).
        줄 번호가 어긋날 수 있어 근거로 쓰지 않아요. 지금 소스로 기록을 다시 만드세요.</p></div>`;
    }
    if (entry.status === "no-record") {
      return `<div class="rec"><div class="title">추천 테스트</div>
        <p class="state">이 파일의 줄을 실행한 테스트 기록이 없어요. 테스트가 이 파일을 쓰지 않았거나, 기록 범위 밖의 파일일 수 있어요.</p></div>`;
    }
    if (!state.sel) {
      const ids = new Set(Object.values(entry.lines).flat());
      return `<div class="rec"><div class="title">추천 테스트</div>
        <p class="state">기록된 테스트 ${REC.tests.length}개 중 <b>${ids.size}개</b>가 이 파일의 줄을 실행했어요.
        <b>아래 코드에서 고칠 줄을 누르거나 함수를 고르면</b> 그 범위를 실행한 테스트만 추려 드려요.</p></div>`;
    }
    const r = testsForLines(f.id, state.sel.lines);
    const label = `<span class="pill">${esc(f.label)} ${esc(state.sel.label)}</span>`;
    if (r.status === "not-code") {
      return `<div class="rec"><div class="rec-head">${label}</div>
        <p class="state">실행되는 코드가 아닌 줄이에요 (빈 줄, 주석, 문서 문자열 등). 다른 줄을 고르세요.</p></div>`;
    }
    if (r.status === "never-run") {
      return `<div class="rec alert"><div class="rec-head">${label}<span class="title">을 실행한 테스트가 없어요</span></div>
        <p class="state">기록상 어떤 테스트도 이 줄을 실행하지 않았어요. 여기를 고치면 먼저 돌릴 테스트가 없으니 전체 테스트를 돌리고,
        이 줄을 검사하는 테스트를 추가하는 것도 고려하세요.</p></div>`;
    }
    const tests = [...r.tests.entries()].sort((a, b) => b[1].length - a[1].length || a[0].localeCompare(b[0]));
    const shown = state.showAll ? tests : tests.slice(0, 25);
    const fallbackNote = r.status === "file-fallback"
      ? `<p class="caveat">이 줄은 모듈을 가져올 때만 실행돼요 (def·class 줄, 상수 등). 그래서 이 파일의 줄을 실행한 테스트 전체로 보완했어요.</p>` : "";
    return `<div class="rec">
      <div class="rec-head">${label}<span>을(를) 과거에 실행한 테스트</span><span class="big">${tests.length}개</span>
        <span class="muted small">/ 기록된 전체 ${REC.tests.length}개</span></div>
      ${fallbackNote}
      <p class="caveat">${CAVEAT}</p>
      <div class="rec-actions"><button class="primary" id="copy-cmd" type="button">추천 테스트 실행 명령 복사</button>
        <span class="muted small">pytest로 이 ${tests.length}개만 실행</span></div>
      <ol class="tests">${shown.map(([id, ls]) => `<li>
        <div class="tname" title="${esc(id)}">${esc(readable(id))}</div>
        <div class="ev">근거: ${esc(f.label)} ${fmtLines(ls)} 실행</div>
        <details><summary>전체 테스트 ID</summary><pre>${esc(id)}</pre></details></li>`).join("")}</ol>
      ${tests.length > shown.length ? `<button class="link" id="show-all" type="button">${tests.length - shown.length}개 더 보기</button>` : ""}
    </div>`;
  }

  function codeHtml(f) {
    const entry = REC && REC.files[f.id] && REC.files[f.id].status === "ok" ? REC.files[f.id] : null;
    const ran = new Set(entry ? Object.keys(entry.lines).map(Number) : []);
    const imp = new Set(entry ? entry.importTime : []);
    const stmts = new Set(entry ? entry.statements : []);
    const importLines = new Set();
    for (const i of f.imports) for (let l = i.lineno; l <= i.end_lineno; l++) importLines.add(l);
    const sel = state.sel ? state.sel.lines : new Set();
    const lines = f.source.split("\n");
    if (lines.length && lines[lines.length - 1] === "") lines.pop();
    return lines.map((t, i) => {
      const n = i + 1;
      const cls = ["ln", ran.has(n) ? "ran" : imp.has(n) ? "imp" : entry && stmts.has(n) ? "miss" : "",
        importLines.has(n) ? "import" : "", sel.has(n) ? "sel" : ""].filter(Boolean).join(" ");
      return `<div class="${cls}" data-ln="${n}"><span class="no">${n}</span><span class="mk"></span><code>${esc(t) || " "}</code></div>`;
    }).join("");
  }

  function importBlock(imp, showTargets = true) {
    const tg = showTargets && imp.targets.length
      ? imp.targets.map((t) => `<button class="chip dep" data-file="${esc(t)}" type="button">${esc(base(t))}</button>`).join(" ") : "";
    const tags = (imp.conditional ? `<span class="tag">함수·조건문 안</span>` : "")
      + (imp.kind === "unresolved" ? `<span class="tag warn">해석 못 함</span>` : "");
    const lno = imp.lineno === imp.end_lineno ? `${imp.lineno}행` : `${imp.lineno}–${imp.end_lineno}행`;
    return `<div class="imp-row">${tg}<span class="lno">${lno}</span>${tags}<pre class="imp">${esc(imp.text)}</pre></div>`;
  }

  function filePanel(f) {
    const deps = outAdj.get(f.id);
    const { direct, indirect } = impactOf(f.id);
    const sortByDeg = (a, b) => degree(b) - degree(a) || a.localeCompare(b);
    const chip = (id, cls) => `<button class="chip ${cls}" data-file="${esc(id)}" type="button" title="${esc(id)}">${esc(base(id))}</button>`;
    const symbols = f.symbols;
    const internal = f.imports.filter((i) => i.kind === "internal");
    const unresolved = f.imports.filter((i) => i.kind === "unresolved");
    const external = f.imports.filter((i) => i.kind === "external");
    const importers = [...direct].sort(sortByDeg).map((id) => {
      const stmts = files.get(id).imports.filter((i) => i.targets.includes(f.id));
      return `<div class="imp-row">${chip(id, "impact")}${stmts.map((s) => importBlock(s, false)).join("")}</div>`;
    });
    const selSymbol = state.sel && state.sel.symbol;
    return `
      <h2>${esc(f.label)}</h2>
      <div class="path">${esc(f.id)} · 모듈 <code>${esc(f.module)}</code> · ${f.source.split("\n").length}줄</div>
      ${f.parseError ? `<div class="section alert"><div class="title">문법 오류로 읽지 못했어요</div><div class="small">${esc(f.parseError)}</div></div>` : ""}
      <div class="section">
        <div class="figure"><span>이 파일을 고치면 영향받을 수 있는 파일</span><span class="big">${direct.size + indirect.size}개</span>
          <span class="muted small num">직접 ${direct.size} · 간접 ${indirect.size}</span></div>
        ${direct.size + indirect.size ? `<div class="chips">${[...direct].sort(sortByDeg).map((id) => chip(id, "impact")).join("")}${[...indirect].sort(sortByDeg).map((id) => chip(id, "indirect")).join("")}</div>`
          : `<p class="state small">이 파일을 가져오는 프로젝트 파일이 없어요.</p>`}
        ${deps.length ? `<div class="sub">이 파일이 가져오는 프로젝트 파일 <span class="num">${deps.length}</span>개</div>
        <div class="chips">${[...deps].sort(sortByDeg).map((id) => chip(id, "dep")).join("")}</div>` : ""}
      </div>
      <div id="rec-slot">${recHtml(f)}</div>
      <h3>고칠 곳 고르기 <span class="muted small" style="font-weight:400">함수를 고르거나 아래 코드의 줄을 누르세요</span></h3>
      ${symbols.length ? `<div class="outline" id="symbols">${symbols.map((s, i) => {
        const member = s.name.includes(".");
        const short = s.name.split(".").pop();
        return `<button class="sym ${s.kind === "class" ? "class" : ""} ${member ? "member" : ""} ${selSymbol === i ? "on" : ""}" data-sym="${i}" type="button" title="${esc(s.name)} · ${s.lineno}–${s.end_lineno}행">
          <span class="k">${s.kind === "class" ? "class" : "def"}</span><span class="n">${esc(short)}</span><span class="l">${s.lineno}</span></button>`;
      }).join("")}</div>` : ""}
      <div class="code-legend">
        <span><i style="background:var(--ok)"></i>테스트가 실행한 줄</span>
        <span><i style="background:var(--ink-tertiary)"></i>가져올 때만 실행</span>
        <span><i style="background:var(--warn)"></i>어떤 테스트도 실행 안 함</span>
        <span class="muted">Shift+클릭으로 여러 줄</span>
      </div>
      <div class="code-view" id="code">${codeHtml(f)}</div>
      <details class="block" ${internal.length ? "open" : ""}><summary>이 파일의 import (${internal.length + unresolved.length})</summary>
        ${internal.map((i) => importBlock(i)).join("")}${unresolved.map((i) => importBlock(i)).join("")}
        ${!internal.length && !unresolved.length ? `<p class="muted small">프로젝트 안의 파일을 가져오지 않아요.</p>` : ""}</details>
      <details class="block"><summary>이 파일을 직접 가져오는 파일 (${direct.size})</summary>${importers.join("") || `<p class="muted small">없어요.</p>`}</details>
      <details class="block"><summary>외부 라이브러리·표준 라이브러리 import (${external.length})</summary>
        ${external.map((i) => importBlock(i)).join("") || `<p class="muted small">없어요.</p>`}</details>`;
  }

  function overviewPanel() {
    const unresolved = [];
    for (const f of DATA.files) for (const i of f.imports) if (i.kind === "unresolved") unresolved.push([f, i]);
    const errors = DATA.files.filter((f) => f.parseError);
    const top = DATA.files.filter((f) => f.group !== "test").sort((a, b) => inAdj.get(b.id).length - inAdj.get(a.id).length).slice(0, 6);
    let recBlock;
    if (REC) {
      const c = REC.counts;
      const mismatched = Object.entries(REC.files).filter(([, v]) => v.status === "version-mismatch").map(([k]) => k);
      recBlock = `<div class="section"><div class="title">테스트별 실행 기록</div>
        <div class="small" style="margin-top:4px">테스트 <b>${REC.tests.length}개</b> · ${esc(REC.created)} 생성 · <code>${esc(REC.command)}</code>
        ${REC.pytestExitCode ? ` · <span style="color:var(--warn)">pytest 종료 코드 ${REC.pytestExitCode} (실패한 테스트 있음)</span>` : ""}</div>
        <div class="small muted">현재 소스와 일치 ${c.ok} · 버전 다름 ${c["version-mismatch"]} · 기록 없음 ${c["no-record"]}</div>
        ${mismatched.length ? `<div class="small" style="color:var(--warn);margin-top:6px">버전이 달라 쓰지 않는 기록: ${mismatched.map(esc).join(", ")}</div>` : ""}</div>`;
    } else {
      recBlock = `<div class="section alert"><div class="title">테스트별 실행 기록이 없어요</div>
        <div class="small">그래프와 영향 범위는 볼 수 있지만, 추천 테스트를 보려면 기록이 필요해요. 아래 방법을 보세요.</div></div>`;
    }
    return `
      <h2>${esc(DATA.title)}</h2>
      <div class="path">고칠 파일을 고르면, 영향받는 파일과 먼저 돌릴 테스트를 근거와 함께 보여 줘요.</div>
      <div class="section"><div class="title">사용 순서</div><ol class="steps">
        <li>그래프에서 고칠 파일을 누르거나 위에서 검색해요.</li>
        <li>주황색은 그 파일을 가져오는 파일, 즉 고치면 영향받을 수 있는 파일이에요.</li>
        <li>코드에서 고칠 줄이나 함수를 고르면, 그 줄을 과거에 실행한 테스트가 근거와 함께 나와요.</li>
      </ol></div>
      ${recBlock}
      <h3>많이 쓰이는 파일부터 보기</h3>
      <div class="chips">${top.map((f) => `<button class="chip" data-file="${esc(f.id)}" type="button">${esc(f.label)} <span class="muted">← ${inAdj.get(f.id).length}</span></button>`).join("")}</div>
      ${unresolved.length || errors.length ? `<h3>해석하지 못한 입력</h3><ul class="plain small">
        ${errors.map((f) => `<li><button class="link" data-file="${esc(f.id)}" type="button">${esc(f.id)}</button> 문법 오류: ${esc(f.parseError)}</li>`).join("")}
        ${unresolved.map(([f, i]) => `<li><button class="link" data-file="${esc(f.id)}" type="button">${esc(f.id)}</button> ${i.lineno}행 <code>${esc(i.module)}</code>: 프로젝트 안에서 찾지 못했어요</li>`).join("")}</ul>` : ""}
      <details class="block"><summary>실행 기록 만들기 (지도 앱은 코드를 실행하지 않아요)</summary>
        <p class="small muted">테스트 실행은 분석 대상 프로젝트의 환경에서 직접 하세요. pytest와 pytest-cov가 필요해요.</p>
        <pre class="imp">python pymap/collect.py 프로젝트폴더 -o records.json
python -m pymap 프로젝트폴더 -r records.json -o map.html</pre>
        <p class="small muted">기록에는 파일마다 SHA-256이 들어가요. 소스가 바뀌면 그 파일의 기록은 자동으로 쓰지 않아요.</p></details>
      <p class="foot">생성 ${esc(DATA.generated)} · 파일 ${DATA.files.length}개 · 연결 ${DATA.edges.length}개</p>`;
  }

  function renderPanel() {
    const panel = $("#panel");
    panel.innerHTML = state.file ? filePanel(files.get(state.file)) : overviewPanel();
  }
  function renderRecOnly() {
    const f = files.get(state.file);
    $("#rec-slot").innerHTML = recHtml(f);
    const sel = state.sel ? state.sel.lines : new Set();
    for (const el of document.querySelectorAll("#code .ln")) el.classList.toggle("sel", sel.has(Number(el.dataset.ln)));
    for (const el of document.querySelectorAll("#symbols .sym")) {
      el.classList.toggle("on", !!state.sel && state.sel.symbol === Number(el.dataset.sym));
    }
  }

  function selectLines(lines, label, symbol = null) {
    state.sel = { lines, label, symbol };
    state.showAll = false;
    renderRecOnly();
  }

  $("#panel").addEventListener("click", (e) => {
    const fileBtn = e.target.closest("[data-file]");
    if (fileBtn) { selectFile(fileBtn.dataset.file, { center: true }); return; }
    if (e.target.closest("#copy-cmd")) {
      const r = testsForLines(state.file, state.sel.lines);
      copy("python -m pytest " + [...r.tests.keys()].map(shellQuote).join(" "));
      return;
    }
    if (e.target.closest("#show-all")) { state.showAll = true; renderRecOnly(); return; }
    const sym = e.target.closest("[data-sym]");
    if (sym) {
      const f = files.get(state.file);
      const i = Number(sym.dataset.sym);
      const s = f.symbols[i];
      const lines = new Set();
      for (let l = s.body_start; l <= s.end_lineno; l++) lines.add(l);
      selectLines(lines, `${s.name.split(".").pop()} ${s.body_start}–${s.end_lineno}행`, i);
      const row = $(`#code .ln[data-ln="${s.lineno}"]`);
      const code = $("#code");
      if (row && code) code.scrollTop = row.offsetTop - code.offsetTop - 8; // scroll the code box only
      return;
    }
    const row = e.target.closest("#code .ln");
    if (row) {
      const n = Number(row.dataset.ln);
      if (e.shiftKey && state.anchor) {
        const [a, b] = [Math.min(state.anchor, n), Math.max(state.anchor, n)];
        const lines = new Set();
        for (let l = a; l <= b; l++) lines.add(l);
        selectLines(lines, `${a}–${b}행`);
      } else {
        state.anchor = n;
        selectLines(new Set([n]), `${n}행`);
      }
      $("#rec-slot").scrollIntoView({ block: "nearest", behavior: "smooth" });
    }
  });

  // ---------- header ----------
  const nUnres = DATA.files.reduce((s, f) => s + f.imports.filter((i) => i.kind === "unresolved").length, 0)
    + DATA.files.filter((f) => f.parseError).length;
  $("#subtitle").textContent = DATA.title;
  $("#stats").innerHTML = `<span>파일 <b>${DATA.files.length}</b></span><span>import 연결 <b>${DATA.edges.length}</b></span>`
    + `<span class="${nUnres ? "bad" : ""}">해석 못 한 입력 <b>${nUnres}</b></span>`
    + `<span>실행 기록 <b>${REC ? REC.tests.length + "개 테스트" : "없음"}</b></span>`;

  cy.ready(() => {
    cy.fit(undefined, 50);
    placeLabels();
  });
  renderPanel();
  window.__pymap = { cy, state, selectFile, selectLines, testsForLines, placeLabels };
})();

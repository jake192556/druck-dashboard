/* 유동성 나침반 — 정적 PWA. data/latest.json 하나만 읽는다. */
(() => {
  const $ = (id) => document.getElementById(id);
  const NS = "http://www.w3.org/2000/svg";
  const css = (v) => getComputedStyle(document.documentElement).getPropertyValue(v).trim();
  const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  const tone = (v) => (v == null ? "neutral" : v >= 15 ? "good" : v <= -15 ? "bad" : "neutral");
  const toneColor = (v) => css(`--${tone(v)}`);
  const signed = (v) => (v == null ? "–" : (v > 0 ? "+" : "") + v);

  function svg(tag, attrs = {}, parent) {
    const el = document.createElementNS(NS, tag);
    for (const [k, v] of Object.entries(attrs)) el.setAttribute(k, v);
    if (parent) parent.appendChild(el);
    return el;
  }

  // ------------------------------------------------------------ gauge
  function drawGauge(score) {
    const g = $("gauge");
    g.innerHTML = "";
    const cx = 100, cy = 100, r = 80;
    const pt = (s) => {
      const a = Math.PI * (1 - (s + 100) / 200);
      return [cx + r * Math.cos(a), cy - r * Math.sin(a)];
    };
    const arc = (a, b, color, w = 14) => {
      const [x1, y1] = pt(a), [x2, y2] = pt(b);
      svg("path", { d: `M${x1} ${y1} A${r} ${r} 0 0 1 ${x2} ${y2}`, stroke: color, "stroke-width": w, fill: "none", "stroke-linecap": "butt" }, g);
    };
    arc(-100, -15, css("--bad"));
    arc(-15, 15, css("--neutral"));
    arc(15, 100, css("--good"));
    const s = Math.max(-100, Math.min(100, score));
    const [nx, ny] = pt(s);
    svg("line", { x1: cx, y1: cy, x2: nx, y2: ny, stroke: css("--text"), "stroke-width": 3, "stroke-linecap": "round" }, g);
    svg("circle", { cx, cy, r: 6, fill: css("--text") }, g);
    [["-100", 18], ["0", 100], ["+100", 182]].forEach(([lab, x]) => {
      const tt = svg("text", { x, y: x === 100 ? 12 : 116, "text-anchor": "middle", fill: css("--muted"), "font-size": 9 }, g);
      tt.textContent = lab;
    });
  }

  // ------------------------------------------------------------ line charts
  function scale(vals, h, pad) {
    let lo = Math.min(...vals), hi = Math.max(...vals);
    if (lo === hi) { lo -= 1; hi += 1; }
    return { lo, hi, y: (v) => pad + (h - 2 * pad) * (1 - (v - lo) / (hi - lo)) };
  }

  function scoreChart(el, pts) {
    el.innerHTML = "";
    if (!pts || pts.length < 2) { el.textContent = "데이터 없음"; return; }
    const W = 340, H = 150, P = 14;
    const s = svg("svg", { viewBox: `0 0 ${W} ${H}` }, el);
    const x = (i) => 28 + (W - 36) * (i / (pts.length - 1));
    const y = (v) => P + (H - 2 * P) * (1 - (v + 100) / 200);
    // 구간 배경
    [[100, 15, "--good"], [15, -15, "--neutral"], [-15, -100, "--bad"]].forEach(([a, b, c]) => {
      svg("rect", { x: 28, y: y(a), width: W - 36, height: y(b) - y(a), fill: css(c), opacity: 0.07 }, s);
    });
    [100, 50, 0, -50, -100].forEach((v) => {
      svg("line", { x1: 28, x2: W - 8, y1: y(v), y2: y(v), stroke: css("--line"), "stroke-width": v === 0 ? 1.2 : 0.6 }, s);
      const t = svg("text", { x: 22, y: y(v) + 3, "text-anchor": "end", fill: css("--muted"), "font-size": 9 }, s);
      t.textContent = v;
    });
    const d = pts.map((p, i) => `${i ? "L" : "M"}${x(i).toFixed(1)} ${y(p[1]).toFixed(1)}`).join("");
    svg("path", { d, fill: "none", stroke: css("--accent"), "stroke-width": 2, "stroke-linejoin": "round" }, s);
    const last = pts[pts.length - 1];
    svg("circle", { cx: x(pts.length - 1), cy: y(last[1]), r: 4, fill: toneColor(last[1]) }, s);
    dateTicks(s, pts, x, H);
  }

  function stressChart(el, pts) {
    el.innerHTML = "";
    if (!pts || pts.length < 2) { el.textContent = "데이터 없음"; return; }
    const W = 340, H = 130, P = 10;
    const s = svg("svg", { viewBox: `0 0 ${W} ${H}` }, el);
    const x = (i) => 24 + (W - 32) * (i / (pts.length - 1));
    const y = (v) => P + (H - 14 - 2 * P) * (1 - v / 100);
    [[100, 80, "rgba(239,93,93,.12)"], [80, 60, "rgba(239,140,93,.09)"], [60, 40, "rgba(217,164,65,.07)"], [40, 0, "rgba(63,182,139,.06)"]].forEach(([a, b, c]) =>
      svg("rect", { x: 24, y: y(a), width: W - 32, height: y(b) - y(a), fill: c }, s));
    [0, 40, 60, 80, 100].forEach((v) => {
      const t = svg("text", { x: 20, y: y(v) + 3, "text-anchor": "end", fill: css("--muted"), "font-size": 9 }, s);
      t.textContent = v;
    });
    const d = pts.map((p, i) => `${i ? "L" : "M"}${x(i).toFixed(1)} ${y(p[1]).toFixed(1)}`).join("");
    svg("path", { d, fill: "none", stroke: css("--text"), "stroke-width": 1.8, opacity: 0.9 }, s);
    svg("circle", { cx: x(pts.length - 1), cy: y(pts[pts.length - 1][1]), r: 3.5, fill: css("--bad") }, s);
    dateTicks(s, pts, x, H);
  }

  function fmtStress(c) {
    switch (c.id) {
      case "spy_dd": return `−${(c.value * 100).toFixed(1)}%`;
      case "vix_term": return c.value.toFixed(2);
      case "baa10y": return `${c.value.toFixed(2)}%p`;
      case "vix": return c.value.toFixed(1);
      default: return c.value.toFixed(2);
    }
  }

  function renderStress(st, ctx) {
    if (!st) { $("stressCard").hidden = true; return; }
    const colorOf = (v) => (v >= 80 ? css("--bad") : v >= 60 ? "#ef8c5d" : v >= 40 ? css("--neutral") : css("--good"));
    $("stressScore").textContent = st.score;
    $("stressScore").style.color = colorOf(st.score);
    $("stressZone").textContent = st.zone.label;
    $("stressZone").className = `pill ${st.zone.key}`;
    const chg = st.change_4w == null ? "–" : (st.change_4w > 0 ? "+" : "") + st.change_4w;
    $("stressMeta").textContent = `4주 변화 ${chg} · 최근 8주 최고 ${st.peak_8w}`;
    $("stressMarker").style.left = `${Math.max(0, Math.min(100, st.score))}%`;
    $("stressComponents").innerHTML = st.components.map((c) => `<li>
      <div class="ind-head"><span class="ind-name">${esc(c.name)}</span><span class="ind-val">${esc(fmtStress(c))}</span></div>
      <div class="ind-note">과거 대비 ${c.percentile}% 위치</div>
      <div class="pbar"><span style="width:${c.percentile}%;background:${colorOf(c.percentile)}"></span></div></li>`).join("");
    stressChart($("stressChart"), st.history);
    let html = "점수 = 지표 6개가 각각 과거 전체 기록 중 어디쯤인지(백분위)의 평균입니다. 높을수록 시장이 불안합니다.";
    if (ctx) {
      const e1 = ctx.zones_train["극단"], e2 = ctx.zones_test["극단"];
      const f = (z) => z && z.weeks ? `6개월 뒤 SPY 평균 ${z.mean_6m > 0 ? "+" : ""}${z.mean_6m}%, 3개월 안 −10% 하락 ${z.dd10_rate}% (${z.weeks}주)` : "표본 없음";
      html += `<br><br><b>과거 '극단'(80 이상) 구간 이후</b><br>· ${ctx.train[0].slice(0, 4)}~${ctx.train[1].slice(0, 4)}: ${f(e1)}<br>· ${ctx.test_start.slice(0, 4)}~${ctx.last.slice(0, 4)}: ${f(e2)}` +
        `<br><br>스트레스가 높을 때 이후 방향은 시기마다 반대였습니다. 매수·매도 신호가 아니라 지금 시장이 얼마나 불안한지 보여주는 지표로 보세요.`;
      if (!ctx.signal_shown && ctx.signal_note) html += ` 공포 후 반전 신호도 검증했지만 ${esc(ctx.signal_note)}`;
      html += ` <a class="link" href="${ctx.report_url}" target="_blank" rel="noopener">검증 보고서 →</a>`;
    }
    $("stressContext").innerHTML = html;
    $("stressCard").hidden = false;
  }

  // 한눈에 보기: 축마다 막대 하나. 가운데가 중립, 흐린 세로선이 4주 전 위치.
  function renderSummary(d) {
    const s = d.summary;
    $("decideCard").hidden = !s;
    if (!s) {  // 예전 데이터(오프라인 저장본 등)
      $("sumHead").textContent = d.regime.label;
      $("sumSub").textContent = d.regime.desc;
      $("axes").innerHTML = $("axNote").textContent = "";
      return;
    }
    $("sumHead").textContent = s.headline;
    $("sumSub").textContent = s.sub;
    const word = { good: "순풍", bad: "역풍", neutral: "중립", na: "–" };
    const clamp = (v) => Math.max(-100, Math.min(100, v));
    $("axes").innerHTML = s.axes.map((a) => {
      const cls = a.state === "na" ? "neutral" : a.state;
      const v = a.pos == null ? 0 : clamp(a.pos), w = Math.max(Math.abs(v) / 2, 1.5);
      const left = v >= 0 ? 50 : 50 - w;
      const lab = a.id === "stress" ? { good: "안정", bad: "불안", neutral: "보통", na: "–" }[a.state] : word[a.state];
      const old = a.prev == null ? "" : `<i style="left:${50 + clamp(a.prev) / 2}%"></i>`;
      return `<div class="ax"><div class="ax-head"><b>${esc(a.name)}</b><span class="ax-state t-${cls}">${lab}</span></div>
        <div class="ax-track"><span class="mid"></span><span class="ax-bar b-${cls}" style="left:${left}%;width:${w}%"></span>${old}</div>
        <div class="ax-why">${esc(a.why)}</div></div>`;
    }).join("");
    $("axNote").textContent = s.prev_asof ? "흰 세로선은 4주 전 위치입니다. 시장 불안과 한국 시장은 종합 점수에 들어가지 않습니다." : "";
    $("questions").innerHTML = s.questions.map((q) => `<li>${esc(q)}</li>`).join("");
    $("flips").innerHTML = s.flips.map((f) => `<li><div class="ind-head"><b>${esc(f.name)}</b><span class="flip-now">${esc(f.now)}</span></div><div class="ax-why">${esc(f.cond)}</div></li>`).join("");
  }

  // 참고 카드: 우호/비우호 색을 쓰지 않고 상태만 적는다
  function renderOutlook(o) {
    const items = o?.items || [];
    $("outlookCard").hidden = !items.length;
    $("outlookList").innerHTML = items.map((i) => `<li>
      <div class="ind-head"><span class="ind-name">${esc(i.name)}</span><span class="ind-val">${esc(fmtVal(i))}</span></div>
      <div class="ind-change">${esc(i.change_label)} <span class="muted small">· ${esc(i.date.slice(5).replace("-", "/"))} 기준</span></div>
      <div class="ind-note">${esc(i.note)}</div></li>`).join("");
    $("outlookMissing").textContent = o?.missing?.length ? `받지 못한 항목: ${o.missing.join(", ")}` : "";
  }

  function dualChart(el, pts) {
    el.innerHTML = "";
    if (!pts || pts.length < 2) { el.textContent = "데이터 없음"; return; }
    const W = 340, H = 160, P = 16;
    const s = svg("svg", { viewBox: `0 0 ${W} ${H}` }, el);
    const x = (i) => 8 + (W - 16) * (i / (pts.length - 1));
    const a = scale(pts.map((p) => p[1]), H - 14, P);
    const b = scale(pts.map((p) => p[2]), H - 14, P);
    [0.25, 0.5, 0.75].forEach((f) => svg("line", { x1: 8, x2: W - 8, y1: P + (H - 14 - 2 * P) * f, y2: P + (H - 14 - 2 * P) * f, stroke: css("--line"), "stroke-width": 0.6 }, s));
    const path = (sc, k) => pts.map((p, i) => `${i ? "L" : "M"}${x(i).toFixed(1)} ${sc.y(p[k]).toFixed(1)}`).join("");
    svg("path", { d: path(b, 2), fill: "none", stroke: css("--accent2"), "stroke-width": 1.6, opacity: 0.85 }, s);
    svg("path", { d: path(a, 1), fill: "none", stroke: css("--accent"), "stroke-width": 2 }, s);
    const last = pts[pts.length - 1];
    const t1 = svg("text", { x: W - 8, y: 12, "text-anchor": "end", fill: css("--accent"), "font-size": 10 }, s);
    t1.textContent = `$${(last[1] / 1000).toFixed(2)}T`;
    const t2 = svg("text", { x: 8, y: 12, fill: css("--accent2"), "font-size": 10 }, s);
    t2.textContent = `SPY ${last[2]}`;
    dateTicks(s, pts, x, H);
  }

  function dateTicks(s, pts, x, H) {
    const n = pts.length;
    [0, Math.floor(n / 2), n - 1].forEach((i, k) => {
      const t = svg("text", { x: x(i), y: H - 2, "text-anchor": ["start", "middle", "end"][k], fill: css("--muted"), "font-size": 9 }, s);
      t.textContent = pts[i][0].slice(0, 7);
    });
  }

  function rsChart(el, rows) {
    el.innerHTML = "";
    if (!rows || !rows.length) { el.textContent = "데이터 없음"; return; }
    const m = Math.max(5, ...rows.map((r) => Math.abs(r.rel)));
    for (const r of rows) {
      const w = (Math.abs(r.rel) / m) * 50;
      const left = r.rel >= 0 ? 50 : 50 - w;
      const color = r.rel >= 2 ? css("--good") : r.rel <= -2 ? css("--bad") : css("--neutral");
      el.insertAdjacentHTML("beforeend", `
        <div class="rs-row">
          <div>${esc(r.name)} <span class="muted small">${esc(r.ticker)}</span></div>
          <div class="rs-track"><span class="mid"></span><span class="rs-bar" style="left:${left}%;width:${w}%;background:${color}"></span></div>
          <div class="rs-val" style="color:${color}">${r.rel > 0 ? "+" : ""}${r.rel.toFixed(1)}</div>
        </div>`);
    }
  }

  // ------------------------------------------------------------ lists
  function fmtVal(i) {
    if (i.value == null) return "";
    const v = Math.abs(i.value) >= 1000 ? i.value.toLocaleString("ko-KR", { maximumFractionDigits: 0 }) : i.value.toLocaleString("ko-KR", { maximumFractionDigits: 2 });
    return `${v}${i.unit ? " " + i.unit : ""}`;
  }

  function indItem(i) {
    const cls = i.info ? "info" : i.signal == null ? "info" : `s${i.signal}`;
    return `<li>
      <div class="ind-head"><span class="ind-name"><span class="dot ${cls}"></span>${esc(i.name)}</span><span class="ind-val">${esc(fmtVal(i))}</span></div>
      <div class="ind-change">${esc(i.change_label)}${i.info ? ' <span class="muted small">(참고)</span>' : ""}</div>
      <div class="ind-note">${esc(i.note)}</div>
    </li>`;
  }

  function list(el, items) {
    el.innerHTML = items && items.length ? items.map((t) => `<li>${esc(t)}</li>`).join("") : `<li class="empty">없음</li>`;
  }

  function pillars(el, ps) {
    el.innerHTML = "";
    for (const p of ps) {
      const sc = p.score;
      const w = sc == null ? 0 : Math.abs(sc) / 2;
      const left = sc == null ? 50 : sc >= 0 ? 50 : 50 - w;
      el.insertAdjacentHTML("beforeend", `
        <details class="card pillar">
          <summary>
            <span class="p-name">${esc(p.name)}<span class="p-weight">가중치 ${Math.round(p.weight * 100)}%</span></span>
            <span class="pill ${tone(sc)}">${signed(sc)}</span>
            <div class="p-bar"><span class="mid"></span><span style="left:${left}%;width:${w}%;background:${toneColor(sc)}"></span></div>
          </summary>
          <ul class="ind-list">${p.indicators.map(indItem).join("") || '<li class="muted">데이터 없음</li>'}</ul>
        </details>`);
    }
  }

  // ------------------------------------------------------------ render
  function render(d) {
    const gen = d.generated_at ? new Date(d.generated_at).toLocaleString("ko-KR", { dateStyle: "medium", timeStyle: "short" }) : "";
    $("asof").textContent = `기준일 ${d.asof} · 갱신 ${gen}`;

    document.querySelectorAll(".banner").forEach((b) => b.remove());
    if (d.sample) banner("샘플(가짜) 데이터입니다. GitHub Actions가 처음 실행되면 실제 데이터로 바뀝니다.");
    if (d.missing && d.missing.length) banner(`일부 데이터 누락: ${d.missing.join(", ")}`);

    drawGauge(d.score);
    $("regime").textContent = `종합 ${signed(d.score)}점 · ${d.regime.label}`;
    $("regime").style.color = css({ strong_on: "--good", on: "--good", off: "--bad", strong_off: "--bad" }[d.regime.key] || "--neutral");
    renderSummary(d);

    $("stance").textContent = d.brief.stance;
    $("leadership").textContent = d.brief.leadership ? "🏁 " + d.brief.leadership : "";
    $("koreaLine").textContent = d.brief.korea ? "🇰🇷 " + d.brief.korea : "";
    list($("supports"), d.brief.supports);
    list($("risks"), d.brief.risks);
    list($("watch"), d.brief.watch);

    scoreChart($("scoreChart"), d.charts?.score_history);
    dualChart($("liqChart"), d.charts?.liquidity);
    rsChart($("rsChart"), d.charts?.relative);
    pillars($("pillars"), d.pillars);
    renderStress(d.stress, stressCtx);
    renderOutlook(d.outlook);

    const ks = d.korea?.score;
    $("koreaScore").textContent = signed(ks);
    $("koreaScore").className = `pill ${tone(ks)}`;
    $("koreaList").innerHTML = (d.korea?.indicators || []).map(indItem).join("") || '<li class="muted">데이터 없음</li>';
  }

  function banner(text, err) {
    const b = document.createElement("div");
    b.className = "banner" + (err ? " err" : "");
    b.textContent = text;
    $("app").prepend(b);
  }

  let stressCtx = null;
  async function loadStressContext() {
    try {
      const r = await fetch(`data/stress_context.json?t=${Date.now()}`, { cache: "no-store" });
      if (r.ok) stressCtx = await r.json();
    } catch (_) {}
  }

  async function loadValidation() {
    try {
      const r = await fetch(`data/validation.json?t=${Date.now()}`, { cache: "no-store" });
      if (!r.ok) return;
      const v = await r.json();
      const pct = (x) => (x == null ? "–" : `${x > 0 ? "+" : ""}${x}%`);
      const head = v.predictive
        ? `${v.period} 주간 백테스트(${v.weeks}주)에서 점수와 이후 3개월 SPY 수익률 사이에 통계적으로 의미 있는 관계가 있었습니다.`
        : `${v.period} 주간 백테스트(${v.weeks}주)에서 이 점수는 이후 1~6개월 SPY 수익률을 예측하지 못했습니다 (순위상관 ${v.rho_3m}).`;
      $("validationText").textContent = head +
        ` 매매 신호가 아니라 지금 지표들이 어떤 상태인지 요약한 것입니다.` +
        ` 참고로 '점수 15 이상일 때만 보유'는 연 ${pct(v.score_on.cagr)}·최대낙폭 ${pct(v.score_on.mdd)}, 그냥 보유는 연 ${pct(v.bh.cagr)}·최대낙폭 ${pct(v.bh.mdd)}였고, 낙폭 감소는 대부분 2008년 구간에서 나왔습니다.`;
      $("validationLink").href = v.report_url;
      $("validationCard").hidden = false;
      $("limitLine").hidden = !!v.predictive;
    } catch (_) {}
  }

  async function load() {
    $("refreshBtn").disabled = true;
    try {
      const r = await fetch(`data/latest.json?t=${Date.now()}`, { cache: "no-store" });
      if (!r.ok) throw new Error(r.status);
      const d = await r.json();
      render(d);
      try { localStorage.setItem("lc_last", JSON.stringify(d)); } catch (_) {}
    } catch (e) {
      let cached = null;
      try { cached = JSON.parse(localStorage.getItem("lc_last")); } catch (_) {}
      if (cached) { render(cached); banner("오프라인 — 마지막으로 받은 데이터를 표시합니다."); }
      else banner("데이터를 불러오지 못했습니다. 잠시 후 다시 시도하세요.", true);
    } finally {
      $("refreshBtn").disabled = false;
    }
  }

  // ------------------------------------------------------------ PWA
  let deferred;
  window.addEventListener("beforeinstallprompt", (e) => {
    e.preventDefault();
    deferred = e;
    $("installBtn").hidden = false;
  });
  $("installBtn").addEventListener("click", async () => {
    if (!deferred) return;
    deferred.prompt();
    await deferred.userChoice;
    deferred = null;
    $("installBtn").hidden = true;
  });
  $("refreshBtn").addEventListener("click", load);
  document.addEventListener("visibilitychange", () => { if (!document.hidden) load(); });

  if ("serviceWorker" in navigator) {
    window.addEventListener("load", () => navigator.serviceWorker.register("sw.js").catch(() => {}));
  }

  loadStressContext().finally(load);
  loadValidation();
})();

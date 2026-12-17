"use strict";

const $ = selector => document.querySelector(selector);
const esc = v => String(v ?? "").replace(/[&<>"']/g, c => ({
  "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"
})[c]);
const icon = name => `<svg class="icon" aria-hidden="true"><use href="#${name}"/></svg>`;
const unique = values => [...new Set(values.filter(v => v != null && v !== ""))];
const text = value => esc(value === "" || value == null ? "未报告" : value);
const reported = fact => text(typeof fact.raw === "string" && fact.raw.trim() ? fact.raw : fact.value);
const count = (n, label) => `<span><b>${n}</b> ${label}</span>`;
const badge = (label, theme = "") => `<span class="tag ${theme}">${esc(label)}</span>`;
const empty = message => `<div class="empty">${esc(message)}</div>`;
const title = (heading, sub) => `<h1>${heading}</h1><p class="subtitle">${sub}</p>`;
const select = (id, label, values) => `<select id="${id}" aria-label="${label}">
  <option value="">${label}</option>${values.map(v => `<option value="${esc(v)}">${esc(v)}</option>`).join("")}
</select>`;
const matches = (id, value) => !$(id).value || $(id).value === String(value);
const hasTerm = (id, values) => values.join(" ").toLowerCase().includes($(id).value.trim().toLowerCase());
const row = (key, value) => `<dt>${key}</dt><dd>${text(value)}</dd>`;

let state, papers, result, pending, logPage = 0, callsChanged = false;
const dialog = $("dialog");
const buildModes = { rule: "规则构建", llm: "智谱构建", replay: "回放构建" };
const queryModes = { rule: "本地规则查询", llm: "智谱在线规划", replay: "本地规划回放" };
const liveQuery = () => state.query_mode === "llm";
const conflictIds = event => event.detail.split(" · ", 1)[0].split(" ↔ ");
const decisions = { accept: "通过", retry: "要求重试", review: "待复核", incomparable: "不可直接比较", conflict: "冲突候选" };
const decisionLabel = status => decisions[status] || status;

async function getJSON(url, options = {}) {
  const response = await fetch(url, { cache: "no-store", ...options });
  if (response.status === 403 && options.method === "POST") {
    throw new Error("请从服务启动时显示的 127.0.0.1 地址打开页面后重试。");
  }
  const data = await response.json().catch(() => { throw new Error("本地服务响应异常，请刷新页面。"); });
  if (!response.ok || data.error) throw new Error(data.error || "服务返回 " + response.status);
  return data;
}

function sourceLink(paper) {
  if (!paper) return "";
  const url = /^https?:\/\//i.test(paper.url) ? paper.url :
    paper.doi ? "https://doi.org/" + encodeURI(paper.doi) : "";
  return url ? `<a class="link" href="${esc(url)}" target="_blank" rel="noopener noreferrer">查看原文 ${icon("link")}</a>` : "";
}

function paperButton(id, label = id) {
  return `<button class="link" data-paper="${esc(id)}">${esc(label)}</button>`;
}

function showDialog(heading, content) {
  $("#dialog-title").textContent = heading;
  $("#dialog-body").innerHTML = content;
  dialog.showModal();
  dialog.scrollTop = 0;
}

function evidence(fact, secondary) {
  const p = papers.get(String(fact.paper));
  const facts = secondary ? [fact, secondary] : [fact];
  const comp = fact.composition;
  const grade = comp?.grade || p?.material;
  const powder = comp?.Al != null && comp?.V != null ? ` · 粉末 Al ${comp.Al}%、V ${comp.V}%` : "";
  const locations = new Map(facts.flatMap(f => f.evidence).map(e => [JSON.stringify([e.location, e.quote]), e]));
  const snippets = [...locations.values()].map(e => `
    <blockquote><cite>${icon("file")}${text(e.location)}</cite>${text(e.quote)}</blockquote>`).join("");
  const confidence = !secondary && fact.confidence != null && fact.confidence !== "" && Number.isFinite(+fact.confidence)
    ? `规则评分 ${(+fact.confidence * 100).toFixed(0)}%` : "";
  const checks = state.events.filter(e => e.agent === "SemanticVerifier" && e.detail.startsWith(fact.sid + " · "));
  const conflicts = state.events.filter(e => e.agent === "ConflictArbiter" &&
    facts.some(f => conflictIds(e).includes(f.id)));
  return `
    <div class="line"><strong>${text(fact.sample)}</strong><small>${confidence}</small></div>
    <dl class="chain">
      ${row("材料", grade ? grade + powder : grade)}
      ${row("工艺", fact.process)}
      ${row("结构", fact.structure)}
      <dt>性能</dt><dd>${facts.map(f => `${text(f.metric)} <b>${reported(f)} ${esc(f.unit)}</b>`).join("<br>")}</dd>
      ${row("条件", fact.condition)}
      ${fact.agent ? row("抽取来源", fact.agent) : ""}
    </dl>
    ${checks.length || conflicts.length ? `<details class="evidence-notes">
      <summary>${icon("right")}模型复核与差异说明 · ${checks.length + conflicts.length}</summary>
      ${[...checks, ...conflicts].map(e => `<p>${badge(decisionLabel(e.status))} ${esc(e.detail)}</p>`).join("")}
    </details>` : ""}
    <div class="line"><h3>原文证据</h3>${sourceLink(p)}</div>
    <p class="ref">${esc(fact.paper)} · ${esc(p?.title)}</p>
    ${snippets || empty("缺少证据片段")}
    <small>记录 ID　${facts.map(f => esc(f.id)).join("、")}</small>`;
}

function abstractCues(cues) {
  if (!cues?.length) return "";
  const topics = new Map([["material", "材料"], ["process", "工艺"], ["structure", "结构"], ["property", "性能"],
    ["method", "研究方法"], ["signal", "量纲线索"]]);
  return `<details>
    <summary>${icon("right")}摘要词项定位 · ${cues.length}</summary>
    <small>按规范化摘要的 Unicode 码点计数，从 0 开始。区间包含起点，不含终点。</small>
    <dl class="metadata">
      ${cues.map(c => `<dt>${text(topics.get(c.topic) ?? c.topic)}</dt>
        <dd>${text(c.term)}　<small>[${esc(c.start)}, ${esc(c.end)})</small></dd>`).join("")}
    </dl>
  </details>`;
}

function showPaper(id) {
  const p = papers.get(id);
  if (!p) return;
  const facts = state.facts.filter(f => String(f.paper) === id);
  showDialog(`文献详情 · ${id}`, `
    <div class="line"><div>${badge(p.year)} ${badge(p.type)} ${badge(p.deep ? "深度抽取" : "摘要级", p.deep ? "blue" : "")}</div>
      ${sourceLink(p)}</div>
    <h3 class="paper-name">${esc(p.title)}</h3><small>DOI　${text(p.doi)}</small>
    <dl class="metadata">
      ${row("材料体系", p.material)}${row("性能表格", p.table)}
      ${row("判定依据", p.table_basis)}${row("抽取难度", p.difficulty)}
      ${p.focus ? row("模型复核重点", p.focus) : ""}
      ${p.priority != null ? row("复核优先级", p.priority + "（1 最高）") : ""}
    </dl>
    <h3>摘要提及的概念</h3>
    <dl class="metadata">
      ${row("工艺", p.process)}${row("结构", p.structure)}${row("性能", p.property)}
      ${row("研究方法", p.method)}${row("量纲线索", p.signal)}
    </dl>
    ${abstractCues(p.cues)}
    <h3>已入库关系 · ${facts.length}</h3>
    ${facts.map(f => `
      <details><summary>${icon("right")}${esc(f.sample)} · ${esc(f.metric)}　${reported(f)} ${esc(f.unit)}</summary>
        ${evidence(f)}</details>`).join("") || empty("该文献暂未进行深度关系抽取。")}`);
}

// Query results and the evidence panel share the same returned fact object.
function focusFact(index, scroll = false) {
  const f = result.facts[index];
  if (!f) return;
  document.querySelectorAll("[data-fact]").forEach(el =>
    el.setAttribute("aria-pressed", String(+el.dataset.fact === index)));
  const rail = $("#evidence");
  rail.innerHTML = `
    <div class="head"><h2>${icon("layers")}证据链</h2>
      <span class="verified">${icon("check")}规则验证通过</span></div>
    <div class="pad">${evidence(f)}<p>${paperButton(f.paper, "查看文献详情与关联记录 →")}</p></div>`;
  rail.scrollTop = 0;
  if (scroll && window.matchMedia("(max-width: 900px)").matches) rail.scrollIntoView();
}

function renderResult(question) {
  const { facts, answer, steps } = result;
  const ids = unique([...result.papers, ...facts.map(f => f.paper)].map(String));
  const records = facts.map((f, i) => `
    <button class="fact" data-fact="${i}" aria-controls="evidence">
      <span>${paperTag(f.paper)}<strong>${text(f.sample)}</strong></span>
      <span>${text(f.process)}<small>${text(f.structure)}</small></span>
      <span><small>${text(f.metric)}</small><b>${reported(f)} <em>${esc(f.unit)}</em></b></span>
      ${icon("right")}
    </button>`).join("");
  const citations = ids.map(id => `<div class="citation">${paperButton(id)}${esc(papers.get(id)?.title)}</div>`).join("");
  $("#response").innerHTML = `<div class="${facts.length ? "split" : ""}">
    <section class="card">
      <div class="head"><h2>${icon("branch")}查询结果</h2>
        <span class="counts">${count(ids.length, "篇文献")}${count(facts.length, "条关系")}</span>
      </div>
      <div class="pad">
        ${liveQuery() ? `<p class="ref">已提交的问题　${esc(question)}</p>` : ""}
        <div class="answer">${esc(answer)}</div>
        ${steps.length ? `<details class="path" ${state.query_mode === "rule" ? "" : "open"}><summary>${icon("right")}查询路径 · ${steps.length} 步</summary>
          <ol>${steps.map(step => `<li>${esc(step)}</li>`).join("")}</ol></details>` : ""}
      </div>
      ${records ? `<div class="fact labels"><span>文献 / 试样</span><span>工艺 / 结构</span><span>性能报告值</span></div>${records}` : ""}
      ${citations ? `<details class="pad citations" ${records ? "" : "open"}>
        <summary>${icon("right")}关联文献 · ${ids.length}</summary>${citations}</details>` : ""}
    </section>
    ${records ? `<aside class="card" id="evidence"></aside>` : ""}
  </div>`;
  focusFact(0);
}

function paperTag(id) {
  return `<span class="paper-id">${esc(id)}</span>`;
}

// Only the form submission can opt in to sending a question to the remote planner.
async function ask(q, submitted = false) {
  if (!q || !state) return;
  const live = liveQuery();
  if (live && !submitted) {
    $("#question").value = q;
    $("#question").focus();
    return;
  }
  if (live && pending) return;
  pending?.abort();
  const request = new AbortController();
  pending = request;
  $("#question").value = q;
  $("#submit").disabled = live;
  $("#response").innerHTML = empty(live ? "正在请求智谱规划查询，随后将核对本地证据…" : "正在查询本地证据…");
  try {
    const next = live
      ? await getJSON("/api/query", { signal: request.signal, method: "POST",
          headers: { "Content-Type": "application/json" }, body: JSON.stringify({ q }) })
      : await getJSON("/api/query?q=" + encodeURIComponent(q), { signal: request.signal });
    if (request.signal.aborted) return;
    result = next;
    renderResult(q);
  } catch (err) {
    if (!request.signal.aborted) $("#response").innerHTML = empty("查询失败　" + err.message);
  } finally {
    if (pending === request) {
      pending = null;
      $("#submit").disabled = false;
      if (state.query_mode !== "rule") {
        callsChanged = true;
        if (location.hash === "#pipeline") refreshCalls();
      }
    }
  }
}

function exampleButton(q, i) {
  return `<button data-example="${i}" title="${esc(q)}">${esc(q)}</button>`;
}

function queryHeader() {
  const { papers: list, facts, examples } = state;
  $("#build-mode").textContent = buildModes[state.mode];
  $("#submit").textContent = liveQuery() ? "发送至智谱" : "查询";
  $("#submit").disabled = false;
  const notice = liveQuery()
    ? "提交后将问题和查询术语发送给智谱，答案取自本地证据。请勿在网页中输入密钥或敏感信息。"
    : state.query_mode === "replay" ? "在本地匹配已记录的查询计划。未匹配时尝试规则查询，无法完整识别条件时拒答。"
      : "按试样关联工艺、组织和性能，问题仅在本机处理。";
  $("#query-mode").innerHTML = badge(queryModes[state.query_mode], liveQuery() ? "orange" : "blue") + `<span>${notice}</span>`;
  $("#counts").innerHTML = `<span>激光粉末床熔融</span>${count(list.length, "篇文献")}
    ${count(list.filter(p => p.deep).length, "篇深度抽取")}${count(facts.length, "条关系")}`;
  $("#examples").innerHTML = examples.length ? `<span>${liveQuery() ? "填入示例" : "示例"}</span>
    ${examples.slice(0, 2).map(exampleButton).join("")}
    <button class="link" id="all-examples">全部示例 ${icon("right")}</button>` : "";
}


function strengthPairs(facts) {
  const bySample = new Map();
  for (const f of facts) {
    if (f.sid !== `${f.paper}/${f.sample}` || !Number.isFinite(f.value)) continue;
    if (!(f.metric === "UTS" && f.unit === "MPa" || f.metric === "EL" && f.unit === "%")) continue;
    if (!bySample.has(f.sid)) bySample.set(f.sid, {});
    bySample.get(f.sid)[f.metric] = f;
  }
  return [...bySample.values()].filter(pair => pair.UTS && pair.EL);
}

// Keep both axes fixed across paper filters so the same point never moves.
function strengthPlot() {
  const panel = $("#strength");
  const pairs = strengthPairs(state.facts);
  panel.innerHTML = title("强塑性图", "仅绘制同一试样同时报告抗拉强度与延伸率的中心值。跨文献的试验条件不能默认等价，比较前请核对取向、温度与试验方法。");
  if (!pairs.length) {
    panel.innerHTML += empty("当前快照未找到两项性能齐全的试样。");
    return;
  }
  const paperIds = unique(pairs.map(p => p.UTS.paper));
  const palette = ["#225bd7", "#00806b", "#ce5919", "#9151bb", "#b12c62", "#0183ad", "#827214", "#455570"];
  const color = id => palette[paperIds.indexOf(id) % palette.length];
  const strengths = pairs.map(p => p.UTS.value);
  const low = Math.max(0, Math.floor((Math.min(...strengths) - 20) / 100) * 100);
  const high = Math.ceil((Math.max(...strengths) + 20) / 100) * 100;
  const limit = Math.ceil((Math.max(...pairs.map(p => p.EL.value)) + 0.5) / 5) * 5;
  const x = v => 64 + 472 * v / limit;
  const y = v => 282 - 242 * (v - low) / (high - low);
  const ticks = [0, .25, .5, .75, 1].map(t => {
    const xx = x(t * limit);
    const value = low + t * (high - low);
    const yy = y(value);
    return `<path d="M${xx} 40V282M64 ${yy}H536"/>
      <text x="${xx}" y="306" text-anchor="middle">${t * limit}</text>
      <text x="54" y="${yy + 5}" text-anchor="end">${value}</text>`;
  }).join("");
  panel.innerHTML += `
    <div class="split">
      <section class="card">
        <div class="head"><h2>${icon("scatter")}试样分布</h2><small id="plot-count"></small></div>
        <div class="pad">
          <div class="legend" role="group" aria-label="按文献筛选">
            <button data-legend="">全部文献</button>
            ${paperIds.map(id => `<button data-legend="${esc(id)}" title="${esc(papers.get(id)?.title)}">
              <svg width="11" height="11" aria-hidden="true"><circle cx="5.5" cy="5.5" r="5" fill="${color(id)}"/></svg>
              ${esc(id)}</button>`).join("")}
          </div>
          <svg class="plot" viewBox="0 0 560 350" role="group" aria-label="延伸率与抗拉强度散点图">
            <text x="12" y="22">抗拉强度 UTS（MPa）</text>
            <text x="300" y="340" text-anchor="middle">延伸率 EL（%）</text>
            ${ticks}<path class="axes" d="M64 40V282H536"/>
            <g id="dots"></g>
          </svg>
          <label class="pick">选中试样 <select id="sample-choice"></select></label>
        </div>
      </section>
      <aside class="card" id="sample-evidence" aria-live="polite"></aside>
    </div>`;

  const choice = $("#sample-choice");
  function show(index) {
    const { UTS, EL } = pairs[index];
    choice.value = String(index);
    document.querySelectorAll("[data-dot]").forEach(dot =>
      dot.setAttribute("aria-pressed", String(+dot.dataset.dot === index)));
    const detail = $("#sample-evidence");
    detail.innerHTML = `<div class="head"><h2>${icon("layers")}同一试样的证据</h2>${paperButton(UTS.paper)}</div>
      <div class="pad">${evidence(UTS, EL)}</div>`;
    detail.scrollTop = 0;
  }
  function filter(id) {
    document.querySelectorAll("[data-legend]").forEach(button =>
      button.setAttribute("aria-pressed", String(button.dataset.legend === id)));
    const indices = pairs.map((_, i) => i).filter(i => !id || pairs[i].UTS.paper === id);
    $("#plot-count").textContent = `${indices.length} / ${pairs.length} 个试样`;
    choice.innerHTML = indices.map(i => `<option value="${i}">${esc(pairs[i].UTS.sid)}</option>`).join("");
    $("#dots").innerHTML = indices.map(i => {
      const { UTS, EL } = pairs[i];
      const label = `${esc(UTS.sid)} · UTS ${reported(UTS)} MPa · EL ${reported(EL)}%`;
      return `<g data-dot="${i}" transform="translate(${x(EL.value)} ${y(UTS.value)})"
        role="button" tabindex="0" aria-label="${label}">
        <title>${label}</title><circle class="ring" r="10"/>
        <circle class="marker" fill="${color(UTS.paper)}" r="6"/>
      </g>`;
    }).join("");
    show(indices[0]);
  }
  panel.onclick = event => {
    const legend = event.target.closest("[data-legend]");
    const dot = event.target.closest("[data-dot]");
    if (legend) filter(legend.dataset.legend);
    if (dot) show(+dot.dataset.dot);
  };
  panel.onkeydown = event => {
    if (event.target.dataset.dot !== undefined && ["Enter", " "].includes(event.key)) {
      event.preventDefault();
      show(+event.target.dataset.dot);
    }
  };
  choice.onchange = () => show(+choice.value);
  filter("");
}

function library() {
  const values = key => unique(state.papers.map(p => p[key]));
  $("#papers").innerHTML = title("文献库", "按题名、标识符或摘要标签筛选。点击题名查看证据和来源。") + `
    <div class="filters">
      <input id="find" type="search" aria-label="检索文献" placeholder="题名、DOI、工艺、结构、性能、研究方法或量纲">
      ${select("year", "全部年份", values("year").sort((a, b) => b - a))}
      ${select("depth", "抽取层级", ["深度抽取", "摘要级"])}
      ${select("difficulty", "抽取难度", values("difficulty"))}
      ${select("tables", "性能表格", values("table"))}
      <button class="link" id="reset">重置</button>
    </div>
    <section class="card"><div class="head"><h2>${icon("docs")}文献列表</h2><span id="num-papers"></span></div>
      <div id="library-rows"></div></section>`;
  $("#papers .filters").oninput = filterPapers;
  $("#reset").onclick = () => {
    document.querySelectorAll("#papers input, #papers select").forEach(control => control.value = "");
    filterPapers();
  };
  filterPapers();
}

function filterPapers() {
  const filtered = state.papers.filter(p =>
    matches("#year", p.year) && matches("#depth", p.deep ? "深度抽取" : "摘要级") &&
    matches("#difficulty", p.difficulty) && matches("#tables", p.table) &&
    hasTerm("#find", [p.id, p.title, p.doi, p.type, p.material, p.process, p.structure, p.property, p.method, p.signal])
  ).sort((a, b) => b.deep - a.deep || b.year - a.year);
  $("#num-papers").textContent = `${filtered.length} / ${state.papers.length} 篇`;
  $("#library-rows").innerHTML = filtered.length ? `
    <div class="paper labels"><span>年份 / 编号</span><span>题名 / DOI</span><span>抽取层级</span><span>性能表格</span><span>难度</span></div>
    ${filtered.map(p => `
      <button class="paper" data-paper="${esc(p.id)}">
        <span>${esc(p.year)}${paperTag(p.id)}</span>
        <span class="paper-text">${esc(p.title)}<small>${esc(p.type)} · ${text(p.doi)}</small></span>
        ${p.deep ? badge("深度抽取", "blue") : badge("摘要级")}
        <span><i>表格　</i>${text(p.table)}</span><span><i>难度　</i>${text(p.difficulty)}</span>
      </button>`).join("")}` : empty("没有符合条件的文献，请调整筛选项。");
}

const roleLabels = {
  Supervisor: "文献分流", GLMExtractAgent: "性能抽取", SemanticVerifier: "语义复核",
  ConflictArbiter: "差异仲裁", QueryPlanner: "查询规划"
};
const number = n => Number(n).toLocaleString("zh-CN");
const sum = (rows, key) => rows.reduce((total, item) => total + (item[key] ?? 0), 0);
const tokenCount = rows => rows.some(r => r.tokens != null) ? number(sum(rows, "tokens")) : "未报告";
const duration = ms => ms < 1000 ? Number(ms) + " ms" : (ms / 1000).toFixed(2) + " s";

function callGroup(role, rows) {
  const errors = rows.filter(r => r.status === "error").length;
  const taskLabel = task => role === "QueryPlanner" && !/^q-[0-9a-f]{8,64}$/i.test(task)
    ? "问题标识已隐藏" : task;
  return `<details class="role">
    <summary>${icon("right")}<strong>${esc(roleLabels[role] || role)}</strong>
      <small>${esc(role)}</small>
      <span>${rows.length} 次 · ${tokenCount(rows)} Token · ${duration(sum(rows, "elapsed_ms"))}</span>
      ${errors ? badge(errors + " 次失败", "orange") : ""}
    </summary>
    ${role === "QueryPlanner" ? "<small>查询任务仅显示问题哈希，重复问题可按同一标识核对。</small>" : ""}
    ${rows.map(c => `<div class="attempt">
      ${c.status === "ok" ? badge(c.cached ? "回放命中" : "在线成功", c.cached ? "blue" : "verified")
        : badge(c.error === "replay_miss" ? "回放未命中" : "失败", "orange")}
      <span>${esc(taskLabel(c.task))}${c.error ? `<strong> · ${esc(c.error)}</strong>` : ""}</span>
      <small>第 ${esc(c.attempt)} 次 · ${esc(c.model)} · ${duration(c.elapsed_ms)} · ${c.tokens == null ? "未报告" : number(c.tokens)} Token</small>
    </div>`).join("")}
  </details>`;
}

function callOutcomes(rows) {
  const errors = rows.filter(c => c.status === "error").length;
  const cached = rows.filter(c => c.cached && c.status === "ok").length;
  return { online: rows.length - errors - cached, cached, errors };
}

function modelBreakdown(calls, primary) {
  const groups = new Map();
  for (const c of calls) {
    if (!groups.has(c.model)) groups.set(c.model, []);
    groups.get(c.model).push(c);
  }
  return `<div class="breakdown">${[...groups].map(([model, rows]) => {
    const { online, cached, errors } = callOutcomes(rows);
    const label = !model ? "未知来源" : model === primary ? "主模型" : "备用模型";
    return `<div>
      <strong>${badge(label, model === primary ? "blue" : "")} ${text(model)}</strong>
      <span>${rows.length} 次尝试 · 在线成功 ${online} · 回放命中 ${cached} · 失败 ${errors}</span>
      <span>${tokenCount(rows)} Token</span>
    </div>`;
  }).join("")}</div>`;
}

function modelCalls() {
  const { calls, run, total_usage } = state;
  const primary = run?.model || "glm-4.7-flash";
  const header = `<div class="head"><h2>${icon("chart")}模型调用记录</h2>
    ${badge("智谱 · 按实际调用统计", "blue")}</div>`;
  if (!calls.length) return header + empty("还没有模型调用记录。");
  const { online, cached, errors } = callOutcomes(calls);
  const missing = calls.filter(c => c.tokens == null).length;
  const retries = calls.filter(c => c.attempt > 1).length;
  const session = calls.length - total_usage?.attempts;
  return `${header}
    <div class="pad">
      <div class="call-totals">
        <span>尝试次数<b>${calls.length}</b></span>
        <span>接口重试<b>${retries}</b></span>
        <span>已报告 Token<b>${tokenCount(calls)}</b></span>
        <span>累计调用耗时<b>${duration(sum(calls, "elapsed_ms"))}</b></span>
      </div>
      <svg class="bar calls" viewBox="0 0 ${calls.length} 1" preserveAspectRatio="none" aria-hidden="true">
        <rect width="${online}" height="1"/><rect x="${online}" width="${cached}" height="1"/>
        <rect x="${online + cached}" width="${errors}" height="1"/>
      </svg>
      <div class="outcomes"><span>在线成功 ${online}</span><span>本地回放 ${cached}</span><span>失败 ${errors}</span></div>
      ${modelBreakdown(calls, primary)}
      <small>${session >= 0 ? `构建和规划评测 ${number(total_usage.attempts)} 次，本次服务查询 ${session} 次，均含重试。` : "按每次尝试计数，含重试。"}
        ${cached ? "本地回放复用已有响应，不产生新的模型用量。" : ""}
        ${missing ? `有 ${missing} 次未报告 Token，合计仅含已报告用量。` : ""}展开角色查看任务明细。</small>
    </div>
    ${unique(calls.map(c => c.role)).map(role => callGroup(role, calls.filter(c => c.role === role))).join("")}`;
}

// A planner request adds attempts to the local service log, outside the frozen benchmark.
async function refreshCalls() {
  const current = state;
  callsChanged = false;
  try {
    const data = await getJSON("/api/overview");
    if (current !== state) return;
    if (data.run?.version !== state.run?.version || data.query_mode !== state.query_mode) {
      throw new Error("快照或查询模式已更改");
    }
    if (data.calls.length >= state.calls.length) {
      state.calls = data.calls;
      state.total_usage = data.total_usage;
      $("#model-calls").innerHTML = modelCalls();
    }
  } catch {
    if (current === state) $("#model-calls").innerHTML = empty("调用统计未更新，请点击右上角刷新。");
  }
}

function modelNotes(events) {
  const checks = events.filter(e => e.agent === "SemanticVerifier");
  const conflicts = events.filter(e => e.agent === "ConflictArbiter");
  if (!checks.length && !conflicts.length) return "";
  return `<section class="card decisions">
    <div class="head"><h2>${icon("layers")}模型复核与冲突说明</h2>${badge("数值由规则校验")}</div>
    ${checks.length ? `<details><summary>${icon("right")}试样语义复核 · ${checks.length} 条</summary>
      ${checks.map(eventRow).join("")}</details>` : ""}
    ${conflicts.length ? `<p class="pad">仲裁意见是待核查的模型建议。试样数、取向与可比性请对照下方条件及论文原文。</p><details open><summary>${icon("right")}跨文献差异仲裁 · ${conflicts.length} 条</summary>
      ${conflicts.map(e => {
        const facts = conflictIds(e).map(id => state.facts.find(f => f.id === id)).filter(Boolean);
        return `<div class="decision">
          <p>${badge(decisionLabel(e.status), "orange")} ${esc(e.detail)}</p>
          ${facts.length === 2 ? `<div class="answers">${facts.map(f => `<div><h3>${paperButton(f.paper)} · ${esc(f.sample)}</h3><b>${esc(f.metric)} ${reported(f)} ${esc(f.unit)}</b><br>${text(f.condition)}</div>`).join("")}</div>` : ""}
        </div>`;
      }).join("")}</details>` : ""}
  </section>`;
}

function pastExperiment() {
  const archive = state.experiment_archive;
  if (!archive) return "";
  const { all_online: net, first_pass_audit: rows, successful_responses_used: used } = archive;
  return `<section class="card decisions">
    <div class="head"><h2>${icon("branch")}随包实测 · 首轮到发布</h2>${badge("历史记录", "blue")}</div>
    <div class="pad">
      <div class="call-totals">
        <span>试样总数<b>${number(rows.total)}</b></span>
        <span>首次直接通过<b>${number(rows.raw_valid)}</b></span>
        <span>列序与单位规范后<b>${number(rows.canonical_valid)}</b></span>
        <span>重抽并复核后<b>${number(rows.published)}</b></span>
      </div>
      <p>最终使用的 ${number(used.build.ok)} 份构建响应共报告 ${number(used.build.reported_tokens)} Token。包括调试和失败重试在内，
         六轮在线实验共发出 ${number(net.attempts)} 次请求，其中 ${number(net.errors["HTTP 429 / 1305"])} 次返回模型繁忙。</p>
      <small>此处为随包实验记录。上方统计当前快照及本次查询，重放不会重复计费。</small>
    </div>
  </section>`;
}

function pipeline() {
  const { events, reviews } = state;
  const agents = unique(events.map(e => e.agent));
  const statuses = unique(events.map(e => e.status));
  const byAgent = agents.map(agent => `<div>${esc(agent)} <b>${events.filter(e => e.agent === agent).length}</b></div>`);
  const review = reviews.map(r => `
    <details>
      <summary>${icon("right")}#${esc(r.id)} · ${esc(r.paper)} ${badge(r.status)}<span>${esc(r.reason)}</span></summary>
      <p>通过本地命令处理后，请刷新页面。以下是驳回示例，可将 reject 替换为 reopen 重新打开。</p>
      <code>python -B -X utf8 demo.py --db "${esc(state.review_db || "请填写服务启动时指定的数据库路径")}" review --id ${esc(r.id)} --decision reject --note "原文不支持该数值" --actor reviewer</code>
    </details>`).join("");
  $("#pipeline").innerHTML = title("Agent 流水线", `${badge(buildModes[state.mode], "blue")}　${badge(queryModes[state.query_mode])}　
    ${state.mode === "rule" ? "快照由本地规则生成。" : ""}各 Agent 按事件计数，同一篇文献可对应多次操作。`) + `
    <div class="agents">${byAgent.join("")}</div>
    ${state.mode !== "rule" || state.query_mode !== "rule" || state.calls.length ?
      `<section id="model-calls" class="card">${modelCalls()}</section>` : ""}
    ${pastExperiment()}
    ${modelNotes(events)}
    <div class="card reviews">
      <div class="head"><h2>${icon("check")}拦截与复核 · ${reviews.length}</h2>${badge("只读", "orange")}</div>
      ${review || empty("暂无复核记录。")}
    </div>
    <div class="filters">
      <input id="log-term" type="search" placeholder="文献编号或日志内容" aria-label="搜索日志">
      ${select("agent", "全部 Agent", agents)}${select("event-status", "全部状态", statuses)}
    </div>
    <div class="card"><div class="head"><h2>${icon("branch")}运行日志</h2><div id="pager"></div></div>
      <div id="events"></div></div>`;
  $("#pipeline .filters").oninput = () => { logPage = 0; filterEvents(); };
  filterEvents();
}

function eventRow(e) {
  return `<div class="event">
    <strong>${esc(e.agent)}</strong>
    ${papers.has(String(e.paper)) ? paperButton(e.paper) : `<span>${esc(e.paper)}</span>`}
    ${badge(e.agent === "SemanticVerifier" || e.agent === "ConflictArbiter" ? decisionLabel(e.status) : e.status,
      /reject|block|error|fail|review|retry|quarantin|拦截|拒绝|失败/i.test(e.status) ? "orange" : "")}
    <span>${esc(e.detail)}</span>
  </div>`;
}

function filterEvents() {
  const pageSize = 25;
  const rows = state.events.filter(e => matches("#agent", e.agent) && matches("#event-status", e.status)
    && hasTerm("#log-term", [e.paper, e.detail]));
  const maxPage = Math.max(1, Math.ceil(rows.length / pageSize));
  logPage = Math.min(logPage, maxPage - 1);
  $("#pager").innerHTML = `${rows.length} 条
    <button class="link" data-offset="-1" ${logPage ? "" : "disabled"}>上一页</button>
    ${logPage + 1} / ${maxPage}
    <button class="link" data-offset="1" ${logPage + 1 < maxPage ? "" : "disabled"}>下一页</button>`;
  $("#events").innerHTML = rows.slice(logPage * pageSize, (logPage + 1) * pageSize)
    .map(eventRow).join("") || empty("未找到匹配的日志。");
}

function plannerPath(row) {
  const step = row.steps?.[0] || "";
  if (step.includes("保守拒答")) return "保守拒答";
  if (step.includes("规则回退")) return "规则回退";
  if (step.includes("GLM 查询规划")) return "GLM 查询规划";
  return "未标明途径";
}

function plannerScore(rows) {
  const correct = rows.filter(r => r.ok).length;
  const paths = unique(["GLM 查询规划", "规则回退", "保守拒答", ...rows.map(plannerPath)]);
  return `<div class="head">
      <h2>${icon("branch")}混合规划 · ${rows.length} 题</h2>
      ${badge(`答对 ${correct} / ${rows.length}`, correct === rows.length ? "verified" : "orange")}
    </div>
    <div class="pad">
      <div class="paths">${paths.map(path => {
        const subset = rows.filter(r => plannerPath(r) === path);
        return `<div><strong>${path}</strong><span>${subset.length} 题 · 答对 ${subset.filter(r => r.ok).length} 题</span></div>`;
      }).join("")}</div>
      <small>总分按最终答案计。每题只归入一条路径，模型主动拒答也归入保守拒答。</small>
    </div>`;
}

function plannerResults(rows, scored) {
  if (!rows?.length) return "";
  return `<section class="card scores">
    ${scored ? plannerScore(rows) : ""}
    <details>
      <summary>${icon("right")}<strong>${scored ? "逐题查看混合规划路径与判定依据" : `补充示例与同义改写 · ${rows.length} 题`}</strong>
        ${scored ? "" : badge("不计分")}</summary>
      ${rows.map((r, i) => `<details class="pair">
        <summary>${icon("right")}<small>${String(i + 1).padStart(2, "0")}</small>
          <strong>${esc(r.question)}</strong>${scored ? badge(plannerPath(r) + (r.ok ? " · 答对" : " · 未答对"), r.ok ? "verified" : "orange") : ""}
        </summary>
        <div class="answer">${esc(r.answer)}</div>
        ${r.reason ? `<p>判定依据　${esc(r.reason)}</p>` : ""}
        <ol>${(r.steps || []).map(step => `<li>${esc(step)}</li>`).join("")}</ol>
        <button class="link" data-planner="${scored ? "planner_bench" : "planner_examples"}" data-index="${i}">
          ${liveQuery() ? "填入查询框" : "用此问题查询"} →</button>
      </details>`).join("")}
    </details>
  </section>`;
}

function comparison() {
  const { bench, metrics } = state;
  const labels = ["知识体", "平局", "RAG"];
  const totals = labels.map(label => bench.filter(row => row.winner === label).length);
  const stats = Object.entries(metrics).map(([key, value]) => `<div>${esc(key)} <b>${esc(value)}</b></div>`).join("");
  $("#compare").innerHTML = title("知识体与朴素 RAG", "成对评测统一使用本地规则解析问题。逐题展开可查看双方的回答及判定理由。结果仅适用于当前问题集。") + `
    ${plannerResults(state.planner_bench, true)}
    ${plannerResults(state.planner_examples, false)}
    <div class="card pad scores"><h2>${icon("chart")}本地规则成对评测 · ${bench.length} 题</h2>
      <div class="score">
        ${labels.map((label, i) => `<span>${label}${i === 1 ? "" : "胜"} <b>${totals[i]}</b></span>`).join("")}
      </div>
      <svg class="bar" viewBox="0 0 ${bench.length || 1} 1" preserveAspectRatio="none" aria-hidden="true">
        ${totals.map((n, i) => `<rect x="${totals.slice(0, i).reduce((a, b) => a + b, 0)}" width="${n}" height="1"/>`).join("")}
      </svg>
    </div>
    <div class="agents">${stats}</div>
    <section class="card" id="pairs"></section>`;
  $("#pairs").innerHTML = bench.map((b, i) => `
    <details class="pair" ${i ? "" : "open"}>
      <summary>${icon("right")}<small>${String(i + 1).padStart(2, "0")}</small>
        <strong>${esc(b.question)}</strong>${badge(b.winner === "平局" ? b.winner : b.winner + "胜",
          b.winner === "知识体" ? "blue" : b.winner === "RAG" ? "orange" : "")}
      </summary>
      <div class="answers"><div><h3>知识体</h3>${esc(b.kg)}</div><div><h3>朴素 RAG</h3>${esc(b.rag)}</div></div>
      <p>判定依据　${esc(b.reason)}</p>
      <button class="link" data-replay="${i}">${liveQuery() ? "填入查询框" : "用此问题查询"} →</button>
    </details>`).join("") || empty("暂无成对评测数据。");
}

function route() {
  if (!state) return;
  const hash = location.hash;
  const active = [...document.querySelectorAll("nav a")].find(a => a.hash === hash) || $("nav a");
  document.querySelectorAll("nav a").forEach(a => a.setAttribute("aria-current", a === active ? "page" : "false"));
  document.querySelectorAll("main > section").forEach(el => el.hidden = "#" + el.id !== active.hash);
  window.scrollTo(0, 0);
  if (active.hash === "#pipeline" && callsChanged) refreshCalls();
  if (active.hash === "#query" && !liveQuery() && !$("#response").innerHTML) {
    ask($("#question").value || state.examples[0]);
  }
}

async function load() {
  $("#reload").disabled = true;
  $("#status").textContent = "正在读取本地知识体…";
  try {
    const data = await getJSON("/api/overview");
    state = { mode: "rule", query_mode: "rule", calls: [], ...data };
    papers = new Map(data.papers.map(p => [String(p.id), p]));
    pending?.abort();
    pending = null;
    callsChanged = false;
    $("#response").replaceChildren();
    queryHeader();
    $("#snapshot").textContent = state.run?.version ? "· 快照 v" + state.run.version : "";
    strengthPlot();
    library();
    pipeline();
    comparison();
    $("#status").textContent = "";
    route();
  } catch (err) {
    $("#status").textContent = "无法加载知识体，请确认本地服务已运行，然后点击右上角刷新。 " + err.message;
  } finally {
    $("#reload").disabled = false;
  }
}

$("#ask").onsubmit = event => { event.preventDefault(); ask($("#question").value.trim(), true); };
$("#reload").onclick = load;
$("#dismiss").onclick = () => dialog.close();
dialog.onclick = event => { if (event.target === dialog) dialog.close(); };
window.onhashchange = route;
document.addEventListener("click", event => {
  const button = event.target.closest("button");
  if (!button || !state) return;
  const { example, paper, fact, offset, replay, planner, index } = button.dataset;
  if (button.id === "all-examples") {
    showDialog("示例问题", `<div class="options">${state.examples.map(exampleButton).join("")}</div>`);
  } else if (example !== undefined) {
    dialog.close();
    ask(state.examples[example]);
  } else if (paper !== undefined) {
    showPaper(paper);
  } else if (fact !== undefined) {
    focusFact(+fact, true);
  } else if (offset !== undefined) {
    logPage += +offset;
    filterEvents();
  } else if (replay !== undefined || planner) {
    location.hash = "#query";
    ask((planner ? state[planner][index] : state.bench[replay]).question);
  }
});
load();

/*
 * AIDEA fixed 10-page deck renderer (template "aidea-10p-v1").
 * Input: deck JSON validated against schema/aidea_deck_v1.schema.json. Output: PPTX buffer.
 * Page order (v0.6_draft): 封面｜网站诊断摘要｜现状与假设｜Top3｜首选场景目标与做法｜首选场景流程与数据｜
 *   实施路线｜验收指标方向｜另外两个场景｜风险前提与免责. No Index page, no Thank You/contact page (no CTA).
 * Uses the vendored + modified ME2026 helpers (third-party icon set removed). Internal PoC only.
 */
const fs = require("fs");
const path = require("path");
const H = require("./vendor/me2026/scripts/brand_ppt_helpers.cjs");
const { C, ME2026, FONT, FONT_FALLBACK, addText, card, pill } = H;

const SCHEMA = JSON.parse(fs.readFileSync(path.join(__dirname, "schema", "aidea_deck_v1.schema.json"), "utf8"));
const PLAN_SCHEMA = JSON.parse(fs.readFileSync(path.join(__dirname, "schema", "aidea_plan_deck_v1.schema.json"), "utf8"));
const TEMPLATE_ID = "aidea-10p-v1";
const PLAN_TEMPLATE_ID = "aidea-plan-v1";
const PAGE_TAG = "方向性初步方案｜Workshop 体验版";
const PLAN_PAGE_TAG = "已确认落地规划｜内部测试版";
const X0 = 0.72;
const CW = 11.9; // content width
const ICON_KEYS = ["insight", "strategy", "automation", "review", "operations", "data", "growth", "compliance",
  "conversion", "retention", "journey", "capability", "globalization", "publish", "message", "crm", "service", "company"];

// ---------- minimal JSON-schema validator (subset used by our schema) ----------
function validate(node, schema, at = "$", errs = []) {
  if (schema.const !== undefined && node !== schema.const) errs.push(`${at}: must be ${schema.const}`);
  if (schema.enum && !schema.enum.includes(node)) errs.push(`${at}: '${node}' not in [${schema.enum.join(",")}]`);
  if (schema.type === "string") {
    if (typeof node !== "string") { errs.push(`${at}: expected string`); return errs; }
    const n = [...node].length;
    if (schema.minLength !== undefined && n < schema.minLength) errs.push(`${at}: empty`);
    if (schema.maxLength !== undefined && n > schema.maxLength) errs.push(`${at}: length ${n} > ${schema.maxLength}`);
  } else if (schema.type === "array") {
    if (!Array.isArray(node)) { errs.push(`${at}: expected array`); return errs; }
    if (schema.minItems !== undefined && node.length < schema.minItems) errs.push(`${at}: needs >= ${schema.minItems} items`);
    if (schema.maxItems !== undefined && node.length > schema.maxItems) errs.push(`${at}: needs <= ${schema.maxItems} items`);
    node.forEach((v, i) => validate(v, schema.items, `${at}[${i}]`, errs));
  } else if (schema.type === "object") {
    if (!node || typeof node !== "object" || Array.isArray(node)) { errs.push(`${at}: expected object`); return errs; }
    for (const k of schema.required || []) if (!(k in node)) errs.push(`${at}.${k}: required`);
    for (const [k, v] of Object.entries(node)) {
      if (!schema.properties[k]) { if (schema.additionalProperties === false) errs.push(`${at}.${k}: not allowed`); continue; }
      validate(v, schema.properties[k], `${at}.${k}`, errs);
    }
  }
  return errs;
}

// ---------- small layout & plain-text defense helpers ----------
function stripNoteMarkdownLine(rawLine) {
  let line = String(rawLine || "").trim();
  if (!line) return "";
  let prev = null;
  while (line && line !== prev) {
    prev = line;
    line = line.replace(/^(?:\s*(?:>+\s*|[-*+]\s+|\*{2,}\s*))+/, "");
    line = line.replace(/(?:\s*\*{2,})+\s*$/, "");
    line = line.trim();
  }
  if (!line) return "";
  if (/^#{1,6}(?:\s|$)|^#{2,6}\S/.test(line)) return "";
  if (/^\|.*\|\s*$/.test(line) || /^\|?(?:\s*:?-{2,}:?\s*\|)+\s*:?-{2,}:?\s*\|?\s*$/.test(line)) return "";
  line = line.replace(/\s*#{2,6}\s*[^\n]*$/, "").trim();
  line = line.replace(/\s*\|[^|\n]+\|[^|\n]+\|.*$/, "").trim();
  line = line.replace(/>+\s*\*{2,}/g, "").replace(/\*{2,}/g, "");
  prev = null;
  while (line && line !== prev) {
    prev = line;
    line = line.replace(/^(?:\s*(?:>+\s*|[-*+]\s+|\*{2,}\s*))+/, "");
    line = line.replace(/(?:\s*\*{2,})+\s*$/, "");
    line = line.trim();
  }
  if (!line || /^#{1,6}(?:\s|$)|^#{2,6}\S/.test(line) || /^\|.*\|\s*$/.test(line)) return "";
  return line;
}

function cleanNoteBarText(raw, fallback = "") {
  const kept = [];
  for (const ln of String(raw || "").split(/\r?\n/)) {
    const cleaned = stripNoteMarkdownLine(ln);
    if (cleaned && !kept.includes(cleaned)) kept.push(cleaned);
  }
  const out = kept.join(" ").trim();
  if (out) return out;
  if (!fallback) return "";
  return String(fallback).split(/\r?\n/).map(stripNoteMarkdownLine).filter(Boolean).join(" ").trim();
}

function headerLayoutForDeck(deck) {
  const hasBadge = Boolean(deck && deck.meta && String(deck.meta.sample_label || "").trim());
  const titleX = 0.62;
  const badge = hasBadge ? { x: 10.0, y: 0.36, w: 2.7, h: 0.3 } : null;
  // Reserve [10.0, 12.7] plus a 0.22" horizontal gap when sample_label is present; keep full 12.0" width otherwise.
  const titleW = hasBadge ? Number((badge.x - 0.22 - titleX).toFixed(2)) : 12.0;
  return {
    hasBadge,
    titleX,
    titleW,
    subtitleX: titleX,
    subtitleW: titleW,
    badge,
  };
}

function txt(slide, text, x, y, w, h, o = {}) {
  addText(slide, text, x, y, w, h, { autoShrink: false, valign: o.valign || "top", ...o });
}

function pageBase(slide, pptx, title, pageNum, deck, subtitle) {
  const hdr = headerLayoutForDeck(deck);
  H.addME2026WhiteBase(slide, pptx, title, pageNum, { titleSize: 22, titleW: hdr.titleW, autoShrink: false });
  if (subtitle) txt(slide, subtitle, hdr.subtitleX, 0.92, hdr.subtitleW, 0.3, { size: 12, color: C.textMuted, valign: "mid" });
  txt(slide, PAGE_TAG, 8.2, 7.02, 4.2, 0.22, { size: 9, color: "8C8C8C", align: "right", valign: "mid" });
  if (hdr.hasBadge) {
    pill(slide, pptx, deck.meta.sample_label, hdr.badge.x, hdr.badge.y, hdr.badge.w, { h: hdr.badge.h, size: 9, color: ME2026.secondaryPurple, fill: "F6EDFF", line: ME2026.secondaryPurple, autoShrink: false });
  }
}

function table(slide, rows, x, y, colW, o = {}) {
  const head = rows[0].map((t) => ({
    text: t,
    options: { bold: true, color: C.white, fill: { color: ME2026.primaryBlue }, fontSize: o.headSize || 11, align: "left", valign: "middle" },
  }));
  const body = rows.slice(1).map((r, ri) => r.map((cell, ci) => {
    const c = typeof cell === "object" && cell !== null ? cell : { text: String(cell) };
    return {
      text: c.text,
      options: {
        color: c.color || C.text, bold: Boolean(c.bold), fontSize: o.size || 10, valign: "middle",
        fill: { color: ri % 2 === 0 ? "FFFFFF" : "F6F8FF" },
      },
    };
  }));
  slide.addTable([head, ...body], {
    x, y, w: colW.reduce((a, b) => a + b, 0), colW,
    rowH: o.rowH, fontFace: FONT, margin: [0.05, 0.08, 0.05, 0.08],
    border: { type: "solid", pt: 0.75, color: "D9DEEA" }, autoPage: false,
  });
}

function statusColor(s) {
  return { 来自官网: ME2026.primaryBlue, 网站观察: ME2026.primaryBlue, 客户提供: ME2026.tertiaryDeepTeal, 需客户确认: "B45309", 待核实: "B45309", 未获取到: "8C8C8C", 未获取: "8C8C8C", 推断: ME2026.secondaryPurple, 缺省假设: "8C8C8C",
    已具备: ME2026.tertiaryDeepTeal, 需补充: "B45309", 待确认: ME2026.secondaryPurple }[s] || C.text;
}

function quadColor(q) {
  return { 快赢: ME2026.primaryBlue, 战略项: ME2026.secondaryPurple, 顺手提效: ME2026.tertiaryDeepTeal, 暂缓: "8C8C8C" }[q] || C.text;
}

function levelPill(slide, pptx, label, level, x, y, w, risk = false) {
  // risk dimension (Experience): high risk must stand out (orange), low risk is calm (teal)
  const col = (risk ? { 高: "B45309", 中: ME2026.secondaryPurple, 低: ME2026.tertiaryDeepTeal }
                    : { 高: ME2026.primaryBlue, 中: ME2026.secondaryPurple, 低: "8C8C8C" })[level] || C.text;
  card(slide, pptx, x, y, w, 0.46, { fill: "FFFFFF", line: col, shadow: false, radius: 0.08 });
  txt(slide, label, x + 0.16, y + 0.08, w - 0.9, 0.3, { size: 11, color: C.text, valign: "mid" });
  pill(slide, pptx, level, x + w - 0.68, y + 0.08, 0.52, { h: 0.3, size: 11, color: "FFFFFF", fill: col, line: col, autoShrink: false });
}

function sectionLabel(slide, pptx, label, body, x, y, w, o = {}) {
  H.addME2026LabelTextRow(slide, pptx, { x, y, label, body, labelW: o.labelW ?? 1.7, bodyW: w - (o.labelW ?? 1.7) - 0.24, rowH: o.rowH ?? 0.42, bodySize: o.bodySize ?? 11, labelSize: 10, autoShrink: false, bodyH: o.bodyH });
}

// ---------- pages ----------
function p1Cover(pptx, d) {
  const s = pptx.addSlide();
  const long = [...d.cover.title].length > 18;
  H.addME2026Cover(s, pptx, { title: d.cover.title, titleSize: long ? 30 : 36, titleW: 10.4, titleH: 1.4, titleY: 2.35 });
  txt(s, d.cover.subtitle, 1.0, 3.95, 10.4, 0.7, { size: 16, bold: true, color: C.ink, valign: "top" });
  txt(s, d.cover.basis, 1.0, 4.8, 10.4, 0.3, { size: 12, color: C.textMid, valign: "mid" });
  txt(s, d.cover.org, 1.0, 5.2, 10.4, 0.3, { size: 12, color: C.textMid, valign: "mid" });
  txt(s, `${PAGE_TAG}｜${d.meta.version_label}`, 1.0, 6.7, 9.6, 0.26, { size: 10, color: "8C8C8C", valign: "mid" });
  if (d.meta.sample_label) pill(s, pptx, d.meta.sample_label, 10.0, 0.8, 2.7, { h: 0.32, size: 10, color: ME2026.secondaryPurple, fill: "F6EDFF", line: ME2026.secondaryPurple, autoShrink: false });
}

function p2Diagnosis(pptx, d) {
  const s = pptx.addSlide();
  pageBase(s, pptx, "网站诊断摘要", 2, d, d.diagnosis.note);
  const rows = [["诊断项", "观察（一句话）", "状态", "来源页面"]];
  d.diagnosis.rows.forEach((r) => rows.push([{ text: r.item, bold: true }, r.observation, { text: r.status, color: statusColor(r.status), bold: true }, { text: r.source, color: C.textMuted }]));
  const rowH = d.diagnosis.rows.length > 5 ? 0.66 : 0.74;
  table(s, rows, X0, 1.45, [1.75, 6.25, 1.2, 2.7], { rowH: [0.42, ...d.diagnosis.rows.map(() => rowH)], size: 10.5 });
  sectionLabel(s, pptx, "与 AI 化相关的方向", d.diagnosis.ai_direction, X0, 6.22, CW, { labelW: 2.0, rowH: 0.5 });
}

function p3Context(pptx, d) {
  const s = pptx.addSlide();
  pageBase(s, pptx, "你的现状与本次假设", 3, d, "依据：网站诊断与你在本次对话中的回答；括号内为信息来源");
  const icons = ["company", "globalization", "insight", "strategy", "data"];
  const n = d.context.bullets.length;
  const gap = 0.16;
  const avail = d.context.assumption_note ? 4.25 : 4.95;
  const h = Math.min(0.86, (avail - gap * (n - 1)) / n);
  d.context.bullets.forEach((b, i) => {
    const y = 1.5 + i * (h + gap);
    card(s, pptx, X0, y, CW, h, { fill: "FFFFFF", line: "D9DEEA", shadow: false });
    H.addME2026IconBadge(s, pptx, icons[i % icons.length], X0 + 0.45, y + h / 2, 0.5, {});
    txt(s, b.label, X0 + 0.9, y + 0.1, 1.6, h - 0.2, { size: 12, bold: true, color: ME2026.primaryBlue, valign: "mid" });
    txt(s, b.text, X0 + 2.55, y + 0.08, 7.55, h - 0.16, { size: 11.5, color: C.text, valign: "mid" });
    pill(s, pptx, b.tag, X0 + CW - 1.55, y + h / 2 - 0.16, 1.35, { h: 0.32, size: 10, color: statusColor(b.tag), fill: "FFFFFF", line: statusColor(b.tag), autoShrink: false });
  });
  if (d.context.assumption_note) {
    card(s, pptx, X0, 5.95, CW, 0.62, { fill: "F4F4F4", line: "F4F4F4", shadow: false });
    txt(s, d.context.assumption_note, X0 + 0.25, 6.0, CW - 0.5, 0.52, { size: 10.5, color: C.textMid, valign: "mid" });
  }
}

function p4Top3(pptx, d) {
  const s = pptx.addSlide();
  pageBase(s, pptx, "Top 3 优先场景", 4, d, "按价值与可行性综合排序");
  const rows = [["", "场景｜对应你的痛点", "象限", "准备度", "为什么适合你"]];
  d.top3.rows.forEach((r, i) => rows.push([{ text: "①②③"[i], bold: true, color: ME2026.primaryBlue },
    { text: r.name, bold: true }, { text: r.quad, color: quadColor(r.quad), bold: true }, r.readiness, r.reason]));
  const hasOpts = d.top3.rows.some((r) => r.options);
  const rh = hasOpts ? 0.6 : 0.72;
  table(s, rows, X0, 1.45, [0.45, 4.6, 1.05, 1.25, 4.55], { rowH: [0.42, rh, rh, rh], size: 10.5 });
  let y = 1.45 + 0.42 + rh * 3 + 0.12;
  if (hasOpts) {
    const lines = d.top3.rows.map((r, i) => (r.options ? `${"①②③"[i]} 可选做法：${r.options}` : null)).filter(Boolean);
    txt(s, lines.join("\n"), X0, y, CW, 0.26 * lines.length + 0.06, { size: 9.5, color: C.textMid, breakLine: true });
    y += 0.26 * lines.length + 0.14;
  }
  y = Math.max(y, 4.45);
  txt(s, "首选项 AIDEA 四维等级", X0, y, 4, 0.3, { size: 12, bold: true, color: C.ink, valign: "mid" });
  const lv = d.top3.aidea;
  const items = [["Achievement 价值紧迫度", lv.achievement], ["AI 任务适配", lv.ai], ["Data 数据就绪", lv.data], ["Experience 体验风险", lv.experience]];
  items.forEach(([label, level], i) => levelPill(s, pptx, label, level, X0 + i * 3.0, y + 0.4, 2.85, i === 3));
  sectionLabel(s, pptx, "为什么排第一", d.top3.why_first, X0, 6.2, CW, { labelW: 1.6, rowH: 0.5 });
}

function p5Primary(pptx, d) {
  const s = pptx.addSlide();
  const p = d.primary;
  pageBase(s, pptx, "首选场景：目标与做法", 5, d, p.title);
  sectionLabel(s, pptx, "目标", p.goal, X0, 1.45, CW, { labelW: 1.2, rowH: 0.5 });
  if (p.alternatives) {
    p.alternatives.forEach((a, i) => {
      const w = (CW - 0.3 * (p.alternatives.length - 1)) / p.alternatives.length;
      H.addME2026IconTitleCard(s, pptx, { x: X0 + i * (w + 0.3), y: 2.25, w, h: 2.5, icon: ["insight", "automation", "operations"][i], title: `${"①②③"[i]} ${a.name}`, body: a.text, bodySize: 11.5, titleSize: 14, autoShrink: false, iconD: 0.6 });
    });
  } else {
    const cards = [
      { icon: "automation", title: "AI 做什么", body: p.ai_does.map((t) => `• ${t}`).join("\n") },
      { icon: "review", title: "人做什么", body: p.human_does },
      { icon: "operations", title: "规则或系统做什么", body: p.rules_do },
    ];
    const w = (CW - 0.6) / 3;
    cards.forEach((c, i) => H.addME2026IconTitleCard(s, pptx, { x: X0 + i * (w + 0.3), y: 2.25, w, h: 2.5, icon: c.icon, title: c.title, body: c.body, bodySize: 12, titleSize: 15, autoShrink: false, iconD: 0.6, bodyBreakLine: true, color: i === 0 ? ME2026.secondaryPurple : undefined }));
  }
  card(s, pptx, X0, 5.1, CW, 0.62, { fill: "EAF2FF", line: "EAF2FF", shadow: false });
  H.addME2026IconBadge(s, pptx, "compliance", X0 + 0.42, 5.41, 0.42, {});
  txt(s, p.fixed_note, X0 + 0.8, 5.15, CW - 1.0, 0.52, { size: 12, bold: true, color: ME2026.primaryDarkBlue, valign: "mid" });
}

function p6Flow(pptx, d) {
  const s = pptx.addSlide();
  pageBase(s, pptx, "首选场景：业务流程与所需数据", 6, d, null);
  txt(s, "业务流程（含人工审核点）", X0, 1.25, 6, 0.3, { size: 13, bold: true, color: C.ink, valign: "mid" });
  const steps = d.flow.steps;
  const gap = 0.32;
  const w = (CW - gap * (steps.length - 1)) / steps.length;
  steps.forEach((st, i) => {
    const x = X0 + i * (w + gap);
    const y = 1.65;
    card(s, pptx, x, y, w, 1.85, { fill: "FFFFFF", line: ME2026.primaryBlue, shadow: false });
    H.numberedCircle(s, pptx, i + 1, x + 0.15, y + 0.15, 0.4, ME2026.primaryBlue, 13);
    txt(s, st.name, x + 0.62, y + 0.12, w - 0.72, 0.46, { size: 12, bold: true, color: C.ink, valign: "mid" });
    txt(s, `负责：${st.role}`, x + 0.15, y + 0.72, w - 0.3, 0.42, { size: 10, color: C.textMid });
    txt(s, `审核点：${st.review}`, x + 0.15, y + 1.16, w - 0.3, 0.6, { size: 10, color: ME2026.secondaryPurple });
    if (i < steps.length - 1) {
      s.addShape(pptx.ShapeType.rightArrow, { x: x + w + 0.05, y: y + 0.78, w: gap - 0.1, h: 0.28, fill: { color: "B9C7F7" }, line: { color: "B9C7F7" } });
    }
  });
  txt(s, "所需数据或资料", X0, 3.78, 6, 0.3, { size: 13, bold: true, color: C.ink, valign: "mid" });
  const rows = [["所需数据或资料", "来源类型", "状态"]];
  d.flow.data_rows.forEach((r) => rows.push([r.item, r.source, { text: r.status, color: statusColor(r.status), bold: true }]));
  table(s, rows, X0, 4.15, [5.4, 4.3, 2.2], { rowH: [0.38, ...d.flow.data_rows.map(() => 0.4)], size: 10.5 });
  const yy = 4.15 + 0.38 + 0.4 * d.flow.data_rows.length + 0.18;
  sectionLabel(s, pptx, "系统类别与对接方式", d.flow.systems, X0, Math.min(yy, 6.25), CW, { labelW: 2.0, rowH: 0.48 });
}

function p7Roadmap(pptx, d) {
  const s = pptx.addSlide();
  pageBase(s, pptx, "实施路线", 7, d, "分阶段推进；每阶段通过定性条件后进入下一阶段");
  const ph = d.roadmap.phases;
  const gap = 0.3;
  const w = (CW - gap * 2) / 3;
  const colors = [ME2026.primaryBlue, ME2026.secondaryPurple, ME2026.tertiaryDeepTeal];
  ph.forEach((p, i) => {
    const x = X0 + i * (w + gap);
    const y = 1.45;
    card(s, pptx, x, y, w, 5.2, { fill: "FFFFFF", line: colors[i], shadow: false });
    s.addShape(pptx.ShapeType.rect, { x, y, w, h: 0.62, fill: { color: colors[i] }, line: { color: colors[i] } });
    txt(s, `${i + 1}  ${p.name}`, x + 0.2, y + 0.1, w - 1.7, 0.42, { size: 14, bold: true, color: "FFFFFF", valign: "mid" });
    txt(s, p.period, x + w - 1.5, y + 0.1, 1.3, 0.42, { size: 11, bold: true, color: "FFFFFF", align: "right", valign: "mid" });
    const blocks = [["目标", p.goal, 0.5], ["关键动作", p.actions.map((a) => `• ${a}`).join("\n"), 1.2], ["交付物", p.deliverable, 0.5], ["进入下一阶段的条件", p.exit, 0.5]];
    let yy = y + 0.82;
    blocks.forEach(([label, body, bh]) => {
      txt(s, label, x + 0.22, yy, w - 0.44, 0.26, { size: 10, bold: true, color: colors[i], valign: "mid" });
      txt(s, body, x + 0.22, yy + 0.28, w - 0.44, bh, { size: 11, color: C.text, breakLine: true });
      yy += 0.28 + bh + 0.12;
    });
  });
  txt(s, d.roadmap.footnote, X0, 6.72, CW, 0.24, { size: 9.5, color: C.textMuted, valign: "mid" });
}

function p8Metrics(pptx, d) {
  const s = pptx.addSlide();
  pageBase(s, pptx, "验收指标方向", 8, d, "只写指标、方向和对比方式");
  const rows = [["指标名", "期望方向", "对比方式", "为什么看这个指标"]];
  d.metrics.rows.forEach((r) => rows.push([{ text: r.name, bold: true }, { text: r.direction === "上升" ? "↑ 上升" : "↓ 下降", color: ME2026.primaryBlue, bold: true }, r.compare, r.why]));
  table(s, rows, X0, 1.5, [3.0, 1.4, 2.9, 4.6], { rowH: [0.44, ...d.metrics.rows.map(() => 0.7)], size: 11 });
  card(s, pptx, X0, 5.75, CW, 0.62, { fill: "F4F4F4", line: "F4F4F4", shadow: false });
  H.addME2026IconBadge(s, pptx, "insight", X0 + 0.42, 6.06, 0.42, {});
  txt(s, d.metrics.footnote, X0 + 0.8, 5.8, CW - 1.0, 0.52, { size: 12, bold: true, color: C.textMid, valign: "mid" });
}

function p9Others(pptx, d) {
  const s = pptx.addSlide();
  pageBase(s, pptx, "另外两个场景", 9, d, "排名第二、第三的方向，可在首选场景试点后评估");
  const w = (CW - 0.4) / 2;
  d.others.items.forEach((it, i) => {
    const x = X0 + i * (w + 0.4);
    const y = 1.45;
    card(s, pptx, x, y, w, 5.0, { fill: "FFFFFF", line: i === 0 ? ME2026.primaryBlue : ME2026.secondaryPurple, shadow: false });
    H.addME2026IconBadge(s, pptx, i === 0 ? "growth" : "capability", x + 0.55, y + 0.55, 0.62, {});
    txt(s, `${"②③"[i]} ${it.name}`, x + 1.05, y + 0.22, w - 1.3, 0.7, { size: 14, bold: true, color: C.ink, valign: "mid" });
    pill(s, pptx, `${it.quad}｜${it.readiness}`, x + 1.05, y + 0.95, 2.2, { h: 0.3, size: 10, color: quadColor(it.quad), fill: "FFFFFF", line: quadColor(it.quad), autoShrink: false });
    const rows = [["方向", it.direction], ["AI 做什么", it.ai_does], ["所需数据", it.data], ["第一步", it.first_step]];
    rows.forEach(([label, body], j) => {
      const yy = y + 1.5 + j * 0.86;
      txt(s, label, x + 0.3, yy, 1.3, 0.3, { size: 10.5, bold: true, color: i === 0 ? ME2026.primaryBlue : ME2026.secondaryPurple, valign: "mid" });
      txt(s, body, x + 1.6, yy, w - 1.9, 0.74, { size: 11, color: C.text });
    });
  });
}

function p10Risks(pptx, d) {
  const s = pptx.addSlide();
  pageBase(s, pptx, "风险、前提与免责说明", 10, d, null);
  txt(s, "风险与前提", X0, 1.2, 6, 0.32, { size: 14, bold: true, color: C.ink, valign: "mid" });
  d.risks.bullets.forEach((b, i) => {
    const y = 1.62 + i * 0.6;
    H.addME2026IconBadge(s, pptx, "compliance", X0 + 0.2, y + 0.24, 0.36, {});
    txt(s, b, X0 + 0.55, y, CW - 0.6, 0.48, { size: 12, color: C.text, valign: "mid" });
  });
  card(s, pptx, X0, 4.85, CW, 1.6, { fill: "F4F4F4", line: "E7E5E5", shadow: false });
  txt(s, "免责说明", X0 + 0.3, 4.97, 3, 0.3, { size: 12, bold: true, color: C.textMid, valign: "mid" });
  txt(s, d.risks.disclaimer, X0 + 0.3, 5.33, CW - 0.6, 1.05, { size: 10.5, color: C.textMid, lineSpacingMultiple: 1.1 });
}

function planStatusLabel(deck) {
  if (deck && deck.meta && deck.meta.plan_status) return deck.meta.plan_status;
  const sub = (deck && deck.cover && deck.cover.subtitle) || "";
  return /待确认草稿/.test(sub) ? "待确认草稿" : "已确认";
}

function planFooterTag(deck) {
  return planStatusLabel(deck) === "待确认草稿"
    ? "落地规划（待确认草稿）｜Workshop 体验版"
    : PLAN_PAGE_TAG;
}

function chunkArray(arr, size) {
  const out = [];
  const list = Array.isArray(arr) ? arr : [];
  const step = Math.max(1, size);
  for (let i = 0; i < list.length; i += step) out.push(list.slice(i, i + step));
  return out.length ? out : [[]];
}

function avgChars(items) {
  if (!items || !items.length) return 0;
  const total = items.reduce((acc, s) => acc + [...String(s || "")].length, 0);
  return total / items.length;
}

function adaptiveBulletSize(items, w, h) {
  const n = (items || []).length;
  const totalChars = (items || []).reduce((acc, s) => acc + [...String(s || "")].length, 0);
  const area = Math.max(1, (w - 0.44) * (h - 0.8));
  const density = (totalChars + n * 14) / area;
  if (n <= 3 && density < 16) return 12.5;
  if (n <= 4 && density < 24) return 11.5;
  if (density < 32) return 11;
  return 10.5;
}

function nextPlanSlide(pptx, d, ctx, title, subtitle) {
  ctx.page += 1;
  const s = pptx.addSlide();
  planPageBase(s, pptx, title, ctx.page, d, subtitle);
  return s;
}

function planPageBase(slide, pptx, title, pageNum, deck, subtitle) {
  const hdr = headerLayoutForDeck(deck);
  H.addME2026WhiteBase(slide, pptx, title, pageNum, { titleSize: 21, titleW: hdr.titleW, autoShrink: false });
  if (subtitle) txt(slide, subtitle, hdr.subtitleX, 0.92, hdr.subtitleW, 0.3, { size: 11.5, color: C.textMuted, valign: "mid" });
  const tag = `${planFooterTag(deck)}｜${deck.meta.plan_version}`;
  txt(slide, tag, 7.2, 7.02, 5.2, 0.22, { size: 9.5, color: "8C8C8C", align: "right", valign: "mid" });
  if (hdr.hasBadge) {
    pill(slide, pptx, deck.meta.sample_label, hdr.badge.x, hdr.badge.y, hdr.badge.w, { h: hdr.badge.h, size: 9, color: ME2026.secondaryPurple, fill: "F6EDFF", line: ME2026.secondaryPurple, autoShrink: false });
  }
}

function bulletBox(slide, pptx, title, items, x, y, w, h, color, icon, fontSize) {
  card(slide, pptx, x, y, w, h, { fill: "FFFFFF", line: color, shadow: false });
  if (icon) H.addME2026IconBadge(slide, pptx, icon, x + 0.38, y + 0.38, 0.42, {});
  txt(slide, title, x + (icon ? 0.72 : 0.22), y + 0.16, w - (icon ? 0.9 : 0.44), 0.36, { size: 13.5, bold: true, color, valign: "mid" });
  const body = (items || []).map((t) => `• ${t}`).join("\n");
  const sz = fontSize || adaptiveBulletSize(items, w, h);
  txt(slide, body, x + 0.22, y + 0.64, w - 0.44, h - 0.78, { size: sz, color: C.text, breakLine: true, lineSpacingMultiple: 1.18 });
}

function pPlan1Cover(pptx, d, ctx) {
  ctx.page += 1;
  const s = pptx.addSlide();
  const long = [...d.cover.title].length > 20;
  H.addME2026Cover(s, pptx, { title: d.cover.title, titleSize: long ? 28 : 34, titleW: 10.6, titleH: 1.45, titleY: 2.3 });
  txt(s, d.cover.subtitle, 1.0, 3.95, 10.6, 0.7, { size: 15, bold: true, color: C.ink, valign: "top" });
  txt(s, d.cover.basis, 1.0, 4.8, 10.6, 0.34, { size: 12, color: C.textMid, valign: "mid" });
  txt(s, d.cover.org, 1.0, 5.22, 10.6, 0.34, { size: 12, color: C.textMid, valign: "mid" });
  txt(s, `${planFooterTag(d)}｜规划版本 ${d.meta.plan_version}｜${d.meta.version_label}`, 1.0, 6.7, 10.6, 0.26, { size: 10.5, color: "666666", valign: "mid" });
  if (d.meta.sample_label) {
    pill(s, pptx, d.meta.sample_label, 10.0, 0.8, 2.7, { h: 0.32, size: 10, color: ME2026.secondaryPurple, fill: "F6EDFF", line: ME2026.secondaryPurple, autoShrink: false });
  }
}

function pPlan2GoalsScope(pptx, d, ctx) {
  const goalCap = avgChars(d.goals_scope.goals) > 64 ? 3 : 4;
  const scopeCap = Math.max(avgChars(d.goals_scope.in_scope), avgChars(d.goals_scope.out_of_scope)) > 58 ? 4 : 5;
  const goalChunks = chunkArray(d.goals_scope.goals, goalCap);
  const inChunks = chunkArray(d.goals_scope.in_scope, scopeCap);
  const outChunks = chunkArray(d.goals_scope.out_of_scope, scopeCap);
  const pages = Math.max(goalChunks.length, inChunks.length, outChunks.length);
  const w = (CW - 0.34) / 2;

  for (let p = 0; p < pages; p++) {
    const isCont = p > 0;
    const s = nextPlanSlide(
      pptx,
      d,
      ctx,
      isCont ? "1. 目标与 2. 试点范围（续）" : "1. 目标与 2. 试点范围",
      `选定场景：${d.meta.scenario_name}（版本 ${d.meta.plan_version}｜${planStatusLabel(d)}）`,
    );
    const gSlice = goalChunks[p] || [];
    const iSlice = inChunks[p] || [];
    const oSlice = outChunks[p] || [];
    if (gSlice.length) {
      bulletBox(s, pptx, isCont ? "1. 落地目标（续）" : "1. 落地目标", gSlice, X0, 1.4, CW, iSlice.length || oSlice.length ? 1.85 : 5.2, ME2026.primaryBlue, "strategy");
    }
    const scopeY = gSlice.length ? 3.42 : 1.45;
    const scopeH = gSlice.length ? 3.35 : 5.25;
    if (iSlice.length || !isCont) {
      bulletBox(s, pptx, isCont ? "2.1 本期纳入范围（续）" : "2.1 本期纳入范围（In Scope）", iSlice.length ? iSlice : ["（见前页纳入范围）"], X0, scopeY, w, scopeH, ME2026.tertiaryDeepTeal, "growth");
    }
    if (oSlice.length || !isCont) {
      bulletBox(s, pptx, isCont ? "2.2 暂不纳入与客户约束（续）" : "2.2 暂不纳入与客户约束（Out of Scope）", oSlice.length ? oSlice : ["（见前页边界约束）"], X0 + w + 0.34, scopeY, w, scopeH, ME2026.secondaryPurple, "compliance");
    }
  }
}

function pPlan3StateAssumptions(pptx, d, ctx) {
  const maxAvg = Math.max(avgChars(d.state_assumptions.facts), avgChars(d.state_assumptions.assumptions), avgChars(d.state_assumptions.unknowns));
  const perCol = maxAvg > 54 ? 4 : 5;
  const fChunks = chunkArray(d.state_assumptions.facts, perCol);
  const aChunks = chunkArray(d.state_assumptions.assumptions, perCol);
  const uChunks = chunkArray(d.state_assumptions.unknowns, perCol);
  const pages = Math.max(fChunks.length, aChunks.length, uChunks.length);
  const gap = 0.28;
  const w = (CW - gap * 2) / 3;

  for (let p = 0; p < pages; p++) {
    const isCont = p > 0;
    const s = nextPlanSlide(
      pptx,
      d,
      ctx,
      isCont ? "3. 现状与假设（续）" : "3. 现状与假设（事实 / 假设 / 未知分离）",
      "严格区分已确认事实、工作假设与待核实未知项",
    );
    bulletBox(s, pptx, isCont ? "已确认事实（续）" : "已确认事实（Facts）", fChunks[p] || ["（同前页已确认事实）"], X0, 1.45, w, 5.25, ME2026.primaryBlue, "company");
    bulletBox(s, pptx, isCont ? "工作假设（续）" : "工作假设（Assumptions）", aChunks[p] || ["（同前页工作假设）"], X0 + w + gap, 1.45, w, 5.25, ME2026.secondaryPurple, "insight");
    bulletBox(s, pptx, isCont ? "待核实未知项（续）" : "待核实未知项（Unknowns）", uChunks[p] || ["（同前页待核实项）"], X0 + (w + gap) * 2, 1.45, w, 5.25, "B45309", "review");
  }
}

function pPlan4Process(pptx, d, ctx) {
  const hasLongInput = d.process.steps.some((st) => [...st.trigger_input].length > 56 || [...st.review_gate].length > 48);
  const perPage = hasLongInput && d.process.steps.length > 5 ? 4 : 5;
  const chunks = chunkArray(d.process.steps, perPage);
  let stepOffset = 0;

  chunks.forEach((stepsSlice, p) => {
    const isCont = p > 0;
    const s = nextPlanSlide(
      pptx,
      d,
      ctx,
      isCont ? "4. 端到端业务流程设计（续）" : "4. 端到端业务流程设计",
      "全链路保留人工审核门禁，不在无复核条件下直接对外触发",
    );
    const rows = [["步骤", "触发与输入", "负责角色", "人工审核与控制点"]];
    const rowHeights = [0.44];
    const availH = 5.1;
    const baseRh = Math.min(1.02, availH / Math.max(1, stepsSlice.length));
    stepsSlice.forEach((st, i) => {
      rows.push([
        { text: `${stepOffset + i + 1}. ${st.name}`, bold: true, color: ME2026.primaryBlue },
        st.trigger_input,
        { text: st.role, bold: true },
        { text: st.review_gate, color: ME2026.secondaryPurple },
      ]);
      rowHeights.push(baseRh);
    });
    stepOffset += stepsSlice.length;
    table(s, rows, X0, 1.48, [2.05, 4.65, 1.8, 3.4], { rowH: rowHeights, size: stepsSlice.length <= 4 ? 11 : 10.5 });
  });
}

function pPlan5HumanAi(pptx, d, ctx) {
  const maxAvg = Math.max(avgChars(d.human_ai.ai_does), avgChars(d.human_ai.human_does), avgChars(d.human_ai.rules_do));
  const perCol = maxAvg > 54 ? 4 : 5;
  const aiChunks = chunkArray(d.human_ai.ai_does, perCol);
  const huChunks = chunkArray(d.human_ai.human_does, perCol);
  const ruChunks = chunkArray(d.human_ai.rules_do, perCol);
  const pages = Math.max(aiChunks.length, huChunks.length, ruChunks.length);
  const gap = 0.28;
  const w = (CW - gap * 2) / 3;

  for (let p = 0; p < pages; p++) {
    const isCont = p > 0;
    const s = nextPlanSlide(pptx, d, ctx, isCont ? "5. 人机分工与控制边界（续）" : "5. 人机分工与控制边界", d.meta.scenario_name);
    bulletBox(s, pptx, isCont ? "AI 负责（续）" : "AI 负责（初稿与辅助）", aiChunks[p] || ["（见前页 AI 职责）"], X0, 1.45, w, 4.35, ME2026.secondaryPurple, "automation");
    bulletBox(s, pptx, isCont ? "人工负责（续）" : "人工负责（审核与决策）", huChunks[p] || ["（见前页人工职责）"], X0 + w + gap, 1.45, w, 4.35, ME2026.primaryBlue, "review");
    bulletBox(s, pptx, isCont ? "系统与规则负责（续）" : "系统与规则负责", ruChunks[p] || ["（见前页规则职责）"], X0 + (w + gap) * 2, 1.45, w, 4.35, ME2026.tertiaryDeepTeal, "operations");
    card(s, pptx, X0, 6.0, CW, 0.72, { fill: "EAF2FF", line: "EAF2FF", shadow: false });
    H.addME2026IconBadge(s, pptx, "compliance", X0 + 0.42, 6.36, 0.4, {});
    const guardrailText = cleanNoteBarText(
      d.human_ai.guardrail_note,
      "控制底线：AI 只给初稿与建议，人工审核后才对外使用，投放与预算类绝不自动执行",
    );
    txt(s, guardrailText, X0 + 0.8, 6.06, CW - 1.0, 0.6, { size: 11, bold: true, color: ME2026.primaryDarkBlue, valign: "mid" });
  }
}

function pPlan6DataSystems(pptx, d, ctx) {
  const longFooter = [...(d.data_systems.integration || "")].length > 85 || [...(d.data_systems.systems || "")].length > 85;
  const perPage = longFooter ? 4 : 5;
  const chunks = chunkArray(d.data_systems.data_rows, perPage);

  chunks.forEach((rowsSlice, p) => {
    const isCont = p > 0;
    const s = nextPlanSlide(
      pptx,
      d,
      ctx,
      isCont ? "6. 数据、系统与集成方案（续）" : "6. 数据、系统与集成方案",
      "优先采用手工导出或轻量文件交换验证，再按需评估接口集成",
    );
    const rows = [["所需数据或资料", "来源类型", "状态", "落地说明"]];
    rowsSlice.forEach((r) => rows.push([
      { text: r.item, bold: true },
      r.source,
      { text: r.status, color: statusColor(r.status), bold: true },
      r.note,
    ]));
    const tableMaxH = p === chunks.length - 1 ? 3.2 : 5.0;
    const rh = Math.min(0.72, (tableMaxH - 0.42) / Math.max(1, rowsSlice.length));
    table(s, rows, X0, 1.42, [3.1, 2.5, 1.3, 5.0], { rowH: [0.42, ...rowsSlice.map(() => rh)], size: 10.5 });

    if (p === chunks.length - 1) {
      const sysH = [...(d.data_systems.systems || "")].length > 75 ? 0.68 : 0.56;
      const intH = [...(d.data_systems.integration || "")].length > 90 ? 0.88 : 0.68;
      const sysY = 4.92;
      const intY = sysY + sysH + 0.14;
      sectionLabel(s, pptx, "涉及系统类别", d.data_systems.systems, X0, sysY, CW, { labelW: 1.9, rowH: sysH, bodyH: sysH, bodySize: 10.5 });
      sectionLabel(s, pptx, "集成方式", d.data_systems.integration, X0, intY, CW, { labelW: 1.9, rowH: intH, bodyH: intH, bodySize: 10.5 });
    }
  });
}

function pPlan7Security(pptx, d, ctx) {
  const chunks = chunkArray(d.security.items, 5);
  chunks.forEach((itemsSlice, p) => {
    const isCont = p > 0;
    const s = nextPlanSlide(
      pptx,
      d,
      ctx,
      isCont ? "7. 安全、合规与权限管控（续）" : "7. 安全、合规与权限管控",
      "遵循数据最小化、敏感信息脱敏、授权访问控制与操作留痕",
    );
    const n = itemsSlice.length;
    const gap = 0.18;
    const h = Math.min(1.02, (5.2 - gap * Math.max(0, n - 1)) / Math.max(1, n));
    itemsSlice.forEach((it, i) => {
      const y = 1.48 + i * (h + gap);
      card(s, pptx, X0, y, CW, h, { fill: "FFFFFF", line: "D9DEEA", shadow: false });
      H.addME2026IconBadge(s, pptx, "compliance", X0 + 0.42, y + h / 2, 0.42, {});
      txt(s, it.topic, X0 + 0.85, y + 0.08, 2.3, h - 0.16, { size: 12.5, bold: true, color: ME2026.primaryBlue, valign: "mid" });
      txt(s, it.control, X0 + 3.25, y + 0.08, CW - 3.5, h - 0.16, { size: 11.5, color: C.text, valign: "mid" });
    });
  });
}

function pPlan8Phases(pptx, d, ctx) {
  const chunks = chunkArray(d.phases.items, 3);
  const colors = [ME2026.primaryBlue, ME2026.secondaryPurple, ME2026.tertiaryDeepTeal];
  let phaseIdxOffset = 0;

  chunks.forEach((phaseSlice, pIdx) => {
    const isCont = pIdx > 0;
    const s = nextPlanSlide(
      pptx,
      d,
      ctx,
      isCont ? "8. 实施阶段与前置依赖（续）" : "8. 实施阶段与前置依赖",
      "阶段间按定性准出条件推进；工期排期保持待确认占位",
    );
    const gap = 0.28;
    const cols = Math.max(1, phaseSlice.length);
    const w = (CW - gap * (cols - 1)) / cols;
    phaseSlice.forEach((p, i) => {
      const colColor = colors[(phaseIdxOffset + i) % colors.length];
      const x = X0 + i * (w + gap);
      const y = 1.4;
      card(s, pptx, x, y, w, 4.68, { fill: "FFFFFF", line: colColor, shadow: false });
      s.addShape(pptx.ShapeType.rect, { x, y, w, h: 0.52, fill: { color: colColor }, line: { color: colColor } });
      txt(s, `${phaseIdxOffset + i + 1}  ${p.name}`, x + 0.18, y + 0.07, w - 0.36, 0.38, { size: 13, bold: true, color: "FFFFFF", valign: "mid" });
      const blocks = [
        ["阶段目标", p.goal, 0.62],
        ["前置依赖", p.dependency, 0.58],
        ["关键动作", p.actions.map((a) => `• ${a}`).join("\n"), 1.38],
        ["准出条件", p.exit, 0.62],
      ];
      let yy = y + 0.62;
      blocks.forEach(([label, body, bh]) => {
        txt(s, label, x + 0.18, yy, w - 0.36, 0.22, { size: 10, bold: true, color: colColor, valign: "mid" });
        txt(s, body, x + 0.18, yy + 0.22, w - 0.36, bh, { size: 10.5, color: C.text, breakLine: true });
        yy += 0.22 + bh + 0.06;
      });
    });
    phaseIdxOffset += phaseSlice.length;
    card(s, pptx, X0, 6.22, CW, 0.56, { fill: "F4F4F4", line: "F4F4F4", shadow: false });
    const timelineText = cleanNoteBarText(d.phases.timeline_note, "排期与工期：待确认");
    txt(s, timelineText, X0 + 0.24, 6.26, CW - 0.48, 0.48, { size: 10.5, bold: true, color: "B45309", valign: "mid" });
  });
}

function pPlan9Roles(pptx, d, ctx) {
  const chunks = chunkArray(d.roles.rows, 5);
  chunks.forEach((rowsSlice, p) => {
    const isCont = p > 0;
    const s = nextPlanSlide(
      pptx,
      d,
      ctx,
      isCont ? "9. 角色职责分工（续）" : "9. 角色职责分工",
      "明确业务负责人、运营执行、内容审核与数据技术协同职责",
    );
    const rows = [["角色", "核心职责", "主要参与阶段"]];
    rowsSlice.forEach((r) => rows.push([{ text: r.role, bold: true, color: ME2026.primaryBlue }, r.responsibility, r.stage_focus]));
    const rh = Math.min(0.96, 4.6 / Math.max(1, rowsSlice.length));
    table(s, rows, X0, 1.48, [2.4, 6.4, 3.1], { rowH: [0.44, ...rowsSlice.map(() => rh)], size: 11.5 });
  });
}

function pPlan10DeliveryAcceptance(pptx, d, ctx) {
  const perCol = Math.max(avgChars(d.delivery_acceptance.deliverables), avgChars(d.delivery_acceptance.acceptance)) > 56 ? 4 : 5;
  const delChunks = chunkArray(d.delivery_acceptance.deliverables, perCol);
  const accChunks = chunkArray(d.delivery_acceptance.acceptance, perCol);
  const pages = Math.max(delChunks.length, accChunks.length);
  const w = (CW - 0.34) / 2;

  for (let p = 0; p < pages; p++) {
    const isCont = p > 0;
    const s = nextPlanSlide(
      pptx,
      d,
      ctx,
      isCont ? "10. 交付物与验收标准（续）" : "10. 交付物与验收标准",
      "采用定性可核查标准验收；预算与外部投入保留待确认占位",
    );
    bulletBox(s, pptx, isCont ? "核心交付物清单（续）" : "核心交付物清单", delChunks[p] || ["（见前页核心交付物）"], X0, 1.45, w, 4.5, ME2026.primaryBlue, "publish");
    bulletBox(s, pptx, isCont ? "定性验收准则（续）" : "定性验收准则", accChunks[p] || ["（见前页验收准则）"], X0 + w + 0.34, 1.45, w, 4.5, ME2026.tertiaryDeepTeal, "review");
    card(s, pptx, X0, 6.14, CW, 0.58, { fill: "F4F4F4", line: "F4F4F4", shadow: false });
    const budgetText = cleanNoteBarText(d.delivery_acceptance.budget_note, "预算与资源投入：待确认");
    txt(s, budgetText, X0 + 0.24, 6.19, CW - 0.48, 0.48, { size: 10.5, bold: true, color: "B45309", valign: "mid" });
  }
}

function pPlan11Measurement(pptx, d, ctx) {
  const expText = (d.measurement.experiment_design || "").trim();
  const metricChunks = chunkArray(d.measurement.metrics, 4);

  metricChunks.forEach((mSlice, p) => {
    const isCont = p > 0;
    const s = nextPlanSlide(
      pptx,
      d,
      ctx,
      isCont ? "11. 测量指标与实验设计（续）" : "11. 测量指标与实验设计",
      "仅列观察方向与对照设计；具体 KPI 目标值待读取历史基线后核定",
    );
    let tableY = 1.48;
    let tableAvailH = 4.2;
    if (expText && p === 0) {
      card(s, pptx, X0, 1.38, CW, 0.94, { fill: "EAF2FF", line: ME2026.primaryBlue, shadow: false });
      txt(s, "实验与对照设计", X0 + 0.22, 1.44, 2.2, 0.28, { size: 11.5, bold: true, color: ME2026.primaryBlue, valign: "mid" });
      txt(s, expText, X0 + 0.22, 1.72, CW - 0.44, 0.54, { size: 10.5, color: C.text, breakLine: true, valign: "mid" });
      tableY = 2.44;
      tableAvailH = 3.32;
    }
    const rows = [["观察指标", "期望方向", "实验与对照方式", "业务解释"]];
    mSlice.forEach((m) => rows.push([
      { text: m.name, bold: true },
      { text: m.direction === "上升" ? "↑ 上升" : "↓ 下降", color: ME2026.primaryBlue, bold: true },
      m.experiment,
      m.why,
    ]));
    const rh = Math.min(0.76, (tableAvailH - 0.42) / Math.max(1, mSlice.length));
    table(s, rows, X0, tableY, [2.7, 1.25, 3.35, 4.6], { rowH: [0.42, ...mSlice.map(() => rh)], size: 10.5 });
    card(s, pptx, X0, 5.92, CW, 0.68, { fill: "F4F4F4", line: "F4F4F4", shadow: false });
    H.addME2026IconBadge(s, pptx, "insight", X0 + 0.42, 6.26, 0.4, {});
    const kpiText = cleanNoteBarText(d.measurement.kpi_note, "具体 KPI 目标值：待确认");
    txt(s, kpiText, X0 + 0.8, 5.97, CW - 1.0, 0.58, { size: 10.5, bold: true, color: "B45309", valign: "mid" });
  });
}

function formatRollbackLabel(raw) {
  const t = String(raw || "").trim();
  if (/^(?:回滚(?:与(?:应急)?兜底)?机制|应急回滚(?:与兜底)?(?:机制)?)\s*[:：]/.test(t)) return t;
  return `回滚与兜底机制：${t}`;
}

function pPlan12RisksOpen(pptx, d, ctx) {
  const allRisks = d.risks_open.risks || [];
  const allOpen = d.risks_open.open_questions || [];
  const totalOpenChars = allOpen.reduce((acc, q) => acc + [...String(q || "")].length, 0);
  const openNeedsCont = allOpen.length > 5 || (allOpen.length === 5 && totalOpenChars > 240);
  const firstOpenCap = openNeedsCont ? 4 : 5;

  const firstRisks = allRisks.slice(0, 4);
  const restRisks = allRisks.slice(4);
  const firstOpen = allOpen.slice(0, firstOpenCap);
  const restOpen = allOpen.slice(firstOpenCap);

  const s = nextPlanSlide(pptx, d, ctx, "12. 风险回滚与 13. 待确认事项", null);
  const w = (CW - 0.34) / 2;
  bulletBox(s, pptx, "12. 主要风险与应对", firstRisks, X0, 1.32, w, 2.86, ME2026.secondaryPurple, "compliance");
  bulletBox(
    s,
    pptx,
    restOpen.length ? "13. 待客户确认事项（第一部分）" : "13. 待客户确认事项",
    firstOpen,
    X0 + w + 0.34,
    1.32,
    w,
    3.92,
    "B45309",
    "message",
  );
  card(s, pptx, X0, 4.3, w, 0.94, { fill: "EAF2FF", line: "EAF2FF", shadow: false });
  txt(s, formatRollbackLabel(d.risks_open.rollback), X0 + 0.18, 4.36, w - 0.36, 0.82, { size: 10.5, bold: true, color: ME2026.primaryDarkBlue, valign: "mid", breakLine: true });
  card(s, pptx, X0, 5.4, CW, 1.38, { fill: "F4F4F4", line: "E7E5E5", shadow: false });
  txt(s, "免责说明", X0 + 0.24, 5.48, 3, 0.26, { size: 11, bold: true, color: C.textMid, valign: "mid" });
  txt(s, d.risks_open.disclaimer, X0 + 0.24, 5.76, CW - 0.48, 0.94, { size: 10, color: C.textMid, lineSpacingMultiple: 1.1 });

  if (restRisks.length || restOpen.length) {
    const riskChunks = restRisks.length ? chunkArray(restRisks, 6) : [];
    const openChunks = restOpen.length ? chunkArray(restOpen, 6) : [];
    const extraPages = Math.max(riskChunks.length, openChunks.length);
    for (let i = 0; i < extraPages; i++) {
      const rSlice = riskChunks[i] || [];
      const oSlice = openChunks[i] || [];
      const contTitle = rSlice.length ? "12. 风险应对与 13. 待确认事项（续）" : "13. 待客户确认事项（续）";
      const sCont = nextPlanSlide(pptx, d, ctx, contTitle, "保留完整待客户决策事项与合规/扩展预期，不作静默截断");
      if (rSlice.length && oSlice.length) {
        bulletBox(sCont, pptx, "12. 主要风险与应对（续）", rSlice, X0, 1.45, w, 5.2, ME2026.secondaryPurple, "compliance");
        bulletBox(sCont, pptx, "13. 待客户确认事项（续）", oSlice, X0 + w + 0.34, 1.45, w, 5.2, "B45309", "message");
      } else if (oSlice.length) {
        bulletBox(sCont, pptx, "13. 待客户确认事项（续）", oSlice, X0, 1.45, CW, 5.2, "B45309", "message", 12);
      } else if (rSlice.length) {
        bulletBox(sCont, pptx, "12. 主要风险与应对（续）", rSlice, X0, 1.45, CW, 5.2, ME2026.secondaryPurple, "compliance", 12);
      }
    }
  }
}

async function renderDeck(deck) {
  const isPlan = deck && deck.meta && deck.meta.template === PLAN_TEMPLATE_ID;
  const targetSchema = isPlan ? PLAN_SCHEMA : SCHEMA;
  const errs = validate(deck, targetSchema);
  if (errs.length) {
    const e = new Error(`deck JSON invalid: ${errs.slice(0, 20).join("; ")}`);
    e.status = 422;
    e.details = errs;
    throw e;
  }
  await H.prepareME2026IconCache(ICON_KEYS);
  const pptx = H.createPresentation({ title: deck.cover.title, author: "AIDEA Scenario Agent (PoC)" });
  if (isPlan) {
    pptx.subject = `${PLAN_TEMPLATE_ID}｜${deck.meta.plan_version}｜${planStatusLabel(deck)}｜${deck.meta.version_label}`;
    const ctx = { page: 0 };
    [
      pPlan1Cover, pPlan2GoalsScope, pPlan3StateAssumptions, pPlan4Process,
      pPlan5HumanAi, pPlan6DataSystems, pPlan7Security, pPlan8Phases,
      pPlan9Roles, pPlan10DeliveryAcceptance, pPlan11Measurement, pPlan12RisksOpen,
    ].forEach((fn) => fn(pptx, deck, ctx));
  } else {
    pptx.subject = `${TEMPLATE_ID}｜${deck.meta.version_label}`;
    [p1Cover, p2Diagnosis, p3Context, p4Top3, p5Primary, p6Flow, p7Roadmap, p8Metrics, p9Others, p10Risks].forEach((fn) => fn(pptx, deck));
  }
  return pptx.write({ outputType: "nodebuffer", compression: true }); // DEFLATE (default is STORE)
}

module.exports = {
  renderDeck,
  validate,
  cleanNoteBarText,
  headerLayoutForDeck,
  SCHEMA,
  PLAN_SCHEMA,
  TEMPLATE_ID,
  PLAN_TEMPLATE_ID,
};

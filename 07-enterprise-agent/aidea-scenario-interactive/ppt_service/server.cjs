#!/usr/bin/env node
/*
 * Minimal HTTP renderer for Cloud Run (private service; auth is enforced by Cloud Run IAM, not here).
 *   GET  /healthz            -> 200 {"ok":true}
 *   POST /render  (JSON)     -> 200 PPTX bytes | 422 schema errors | 413 too large | 500
 * Only accepts the schema-validated deck JSON; never fetches URLs or reads client files.
 */
const http = require("http");
const { renderDeck, TEMPLATE_ID, PLAN_TEMPLATE_ID } = require("./render.cjs");
const PORT = Number(process.env.PORT || 8081);
const MAX_BODY = 256 * 1024;
const PPTX_MIME = "application/vnd.openxmlformats-officedocument.presentationml.presentation";

function send(res, code, body, headers = {}) {
  res.writeHead(code, { "Content-Type": "application/json; charset=utf-8", ...headers });
  res.end(typeof body === "string" || Buffer.isBuffer(body) ? body : JSON.stringify(body));
}

const server = http.createServer((req, res) => {
  if (req.method === "GET" && req.url === "/healthz") return send(res, 200, { ok: true, template: TEMPLATE_ID, templates: [TEMPLATE_ID, PLAN_TEMPLATE_ID] });
  if (req.method !== "POST" || req.url !== "/render") return send(res, 404, { error: "not found" });
  const chunks = [];
  let size = 0;
  req.on("data", (c) => {
    size += c.length;
    if (size > MAX_BODY) { send(res, 413, { error: "body too large" }); req.destroy(); return; }
    chunks.push(c);
  });
  req.on("end", async () => {
    if (res.writableEnded) return;
    const t0 = Date.now();
    let deck;
    try { deck = JSON.parse(Buffer.concat(chunks).toString("utf8")); } catch { return send(res, 400, { error: "invalid JSON" }); }
    try {
      const buf = await renderDeck(deck);
      const ms = Date.now() - t0;
      const tpl = (deck && deck.meta && deck.meta.template) || TEMPLATE_ID;
      console.log(JSON.stringify({ severity: "INFO", msg: "rendered", bytes: buf.length, ms, template: tpl }));
      send(res, 200, buf, { "Content-Type": PPTX_MIME, "X-Render-Ms": String(ms), "Content-Disposition": 'attachment; filename="aidea_plan.pptx"' });
    } catch (e) {
      const code = e.status || 500;
      console.error(JSON.stringify({ severity: code === 422 ? "WARNING" : "ERROR", msg: e.message }));
      send(res, code, { error: e.message, details: e.details || null });
    }
  });
});
server.listen(PORT, () => console.log(JSON.stringify({ severity: "INFO", msg: `aidea-ppt-renderer listening on ${PORT}` })));

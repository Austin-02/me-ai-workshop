#!/usr/bin/env node
// Usage: node render_cli.cjs <deck.json> <out.pptx>
const fs = require("fs");
const path = require("path");
const { renderDeck } = require("./render.cjs");
(async () => {
  const [inp, out] = process.argv.slice(2);
  if (!inp || !out) { console.error("usage: render_cli.cjs <deck.json> <out.pptx>"); process.exit(2); }
  const t0 = Date.now();
  const deck = JSON.parse(fs.readFileSync(inp, "utf8"));
  try {
    const buf = await renderDeck(deck);
    fs.mkdirSync(path.dirname(path.resolve(out)), { recursive: true });
    fs.writeFileSync(out, buf);
    console.log(JSON.stringify({ ok: true, out, bytes: buf.length, ms: Date.now() - t0 }));
  } catch (e) {
    console.error(JSON.stringify({ ok: false, error: e.message, details: e.details || null }));
    process.exit(1);
  }
})();

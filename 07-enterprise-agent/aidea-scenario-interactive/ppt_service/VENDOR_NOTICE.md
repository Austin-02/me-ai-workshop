# Vendored code and assets — internal PoC only

- Source: https://github.com/stephenzzf/skill_aidea-ppt-mebrand (aidea-ppt-me 0.2.2), commit `bf5437ef7766675689be6a35deb22aca1f6d639d` (2026-10-25 21:39 SGT). License: **UNLICENSED** (no open-source license).
- Status: **the author's written authorization for server-side use has NOT been obtained yet.** This copy is for internal workshop teaching. Each customer deploys it into their own GCP project as a private service. Do not treat the assets as open-source, and do not expose the renderer publicly until that authorization is confirmed.
- Copied files:
  - `vendor/me2026/scripts/brand_ppt_helpers.cjs` (modified, see header comment)
  - `vendor/me2026/scripts/pptx_compatibility.cjs` (unchanged)
  - `vendor/me2026/assets/me-2026-app/`: `cover-glass-bg.png`, `meet-experience-bilingual.png`, `meet-experience-footer-logo.png`, `meetsocial-footer-logo.png` (unchanged ME2026 brand assets)
- Deliberately NOT copied: the third-party white icon set directory and its catalog, the icon-extraction script, the Thank You page assets (background, logo, QR code), the Index background, all generator/test/QA scripts.
- Modifications to `brand_ppt_helpers.cjs`: removed the third-party icon loader/constant/export; replaced `addME2026ThankYou` and `addME2026Index` with stubs that throw. Icons used by the AIDEA template come only from `lucide` (ISC license).
- Verification: `bash scripts/check_no_thirdparty_assets.sh` (source tree) and the PPTX media check in `test/test_render.cjs`.

## 2026-11-13 体积优化
- `cover-glass-bg.png`（8000×4500 RGBA，3,155,363 B，alpha 全为 255，即完全不透明）→ `cover-glass-bg.jpg`（2400×1350，质量 86，117,886 B）。
- 其他三个 logo 保持原文件不变。
- pptxgenjs 输出改用 DEFLATE 压缩（`compression: true`；默认是 STORE，不压缩）。

#!/usr/bin/env bash
# Render a PPTX to PDF + per-slide PNG previews with LibreOffice (QA only; not used in the hot path).
# Maps the deck font "Source Han Sans CN" to the installed Noto Sans CJK SC (same glyph design) via a
# process-local fontconfig file, so no system font config is changed.
set -euo pipefail
PPTX="$1"; OUTDIR="$2"; mkdir -p "$OUTDIR"
FC="$(mktemp -d)"; cat > "$FC/fonts.conf" <<XML
<?xml version="1.0"?><!DOCTYPE fontconfig SYSTEM "fonts.dtd">
<fontconfig><include ignore_missing="yes">/etc/fonts/fonts.conf</include>
<alias binding="same"><family>Source Han Sans CN</family><prefer><family>Noto Sans CJK SC</family></prefer></alias>
<alias binding="same"><family>思源黑体 CN</family><prefer><family>Noto Sans CJK SC</family></prefer></alias>
</fontconfig>
XML
export FONTCONFIG_FILE="$FC/fonts.conf"
PROFILE="$(mktemp -d)"
soffice -env:UserInstallation=file://$PROFILE --headless --convert-to pdf --outdir "$OUTDIR" "$PPTX" >/dev/null 2>&1
PDF="$OUTDIR/$(basename "${PPTX%.*}").pdf"
pdftoppm -r 80 -png "$PDF" "$OUTDIR/slide"
rm -rf "$PROFILE" "$FC"
ls "$OUTDIR"

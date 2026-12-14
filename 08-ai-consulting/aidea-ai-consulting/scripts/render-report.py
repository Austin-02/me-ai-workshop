#!/usr/bin/env python3
"""Render a consulting plan to an offline HTML file. Python standard library only."""
import argparse
import html
import json
from pathlib import Path
import re
import sys
from urllib.parse import urlsplit


TEMPLATE = Path(__file__).resolve().parents[1] / "assets" / "report-template.html"


def text(value, field):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field} 必须是非空文本")
    return value


def escape(value):
    return html.escape(value, quote=True)


def object_value(value, field):
    if not isinstance(value, dict):
        raise ValueError(f"{field} 必须是对象")
    return value


def text_list(value, field):
    if not isinstance(value, list) or not value:
        raise ValueError(f"{field} 必须是非空文本列表")
    return [text(item, field) for item in value]


def render_block(raw):
    block = object_value(raw, "block")
    kind = block.get("type")
    if kind in ("paragraph", "note", "code"):
        value = escape(text(block.get("text"), f"{kind}.text"))
        if kind == "note":
            return f'<aside class="note">{value}</aside>'
        if kind == "code":
            return f"<pre><code>{value}</code></pre>"
        return f"<p>{value}</p>"
    if kind == "list":
        items = text_list(block.get("items"), "list.items")
        ordered = block.get("ordered", False)
        if not isinstance(ordered, bool):
            raise ValueError("list.ordered 必须是布尔值")
        tag = "ol" if ordered else "ul"
        return f"<{tag}>" + "".join(f"<li>{escape(item)}</li>" for item in items) + f"</{tag}>"
    if kind == "table":
        headers = text_list(block.get("headers"), "table.headers")
        rows = block.get("rows")
        if not isinstance(rows, list) or not rows:
            raise ValueError("table.rows 必须是非空行列表")
        body = []
        for row in rows:
            if not isinstance(row, list) or len(row) != len(headers):
                raise ValueError("表格每行列数必须与表头一致")
            if not all(isinstance(cell, str) for cell in row):
                raise ValueError("表格单元格必须是文本；未知值请明确写待确认")
            body.append("<tr>" + "".join(f"<td>{escape(cell)}</td>" for cell in row) + "</tr>")
        head = "".join(f'<th scope="col">{escape(cell)}</th>' for cell in headers)
        return '<div class="table-scroll"><table><thead><tr>' + head + "</tr></thead><tbody>" + "".join(body) + "</tbody></table></div>"
    raise ValueError(f"不支持的内容类型：{kind!r}")


def render_plan(raw):
    plan = object_value(raw, "plan")
    title = text(plan.get("title"), "title")
    customer = text(plan.get("customer"), "customer")
    version = text(plan.get("version"), "version")
    status = plan.get("status", "draft")
    if status not in ("draft", "confirmed"):
        raise ValueError("status 仅支持 draft 或 confirmed")
    status_label = "建议草稿" if status == "draft" else "客户已确认方案内容"
    meta = f"<span>{escape(customer)}</span><span>{escape(version)}</span><span>{status_label}</span>"
    if "date" in plan:
        meta += f'<span>{escape(text(plan["date"], "date"))}</span>'
    summary = escape(text(plan.get("summary"), "summary"))
    sections = plan.get("sections")
    if not isinstance(sections, list) or not sections:
        raise ValueError("sections 必须至少包含一个方案章节")
    contents, toc = [], []
    for index, raw_section in enumerate(sections, 1):
        section = object_value(raw_section, "section")
        heading = escape(text(section.get("title"), "section.title"))
        blocks = section.get("blocks")
        if not isinstance(blocks, list) or not blocks:
            raise ValueError("每个章节至少包含一个内容块；信息缺失时写待确认")
        section_id = f"section-{index}"
        toc.append(f'<li><a href="#{section_id}">{heading}</a></li>')
        contents.append(f'<section id="{section_id}"><h2>{heading}</h2>' + "".join(render_block(block) for block in blocks) + "</section>")
    sources = plan.get("sources", [])
    if not isinstance(sources, list):
        raise ValueError("sources 必须是列表")
    source_items = []
    for raw_source in sources:
        source = object_value(raw_source, "source")
        label = escape(text(source.get("title"), "source.title"))
        if "url" in source:
            url = text(source["url"], "source.url")
            parsed = urlsplit(url)
            if parsed.scheme not in ("http", "https") or not parsed.hostname or parsed.username or parsed.password or any(char.isspace() for char in url):
                raise ValueError("来源 URL 必须是无凭据的有效 HTTP(S) 地址")
            label = f'<a href="{escape(url)}" target="_blank" rel="noopener noreferrer">{label}</a>'
        if "note" in source:
            label += f' — {escape(text(source["note"], "source.note"))}'
        source_items.append(f"<li>{label}</li>")
    source_html = "<ul>" + "".join(source_items) + "</ul>" if source_items else "<p>本方案依据当前咨询记录；未列出的外部来源未作为已核实依据。</p>"
    tokens = {
        "TITLE": escape(title), "META": meta, "SUMMARY": summary,
        "TOC": "".join(toc), "SECTIONS": "".join(contents), "SOURCES": source_html,
    }
    template = TEMPLATE.read_text(encoding="utf-8")
    return re.sub(r"\{\{([A-Z]+)\}\}", lambda match: tokens[match.group(1)], template)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, type=Path)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--check", action="store_true", help="校验并渲染到内存，不写文件")
    parser.add_argument("--overwrite", action="store_true", help="更新当前已知报告文件")
    args = parser.parse_args()
    if not args.check and not args.out:
        parser.error("生成文件时需要 --out")
    if not args.check and args.input.resolve() == args.out.resolve():
        parser.error("输出不能覆盖输入方案")
    try:
        report = render_plan(json.loads(args.input.read_text(encoding="utf-8-sig")))
        if args.check:
            print("HTML 内容与结构校验通过；未写文件。")
            return 0
        args.out.parent.mkdir(parents=True, exist_ok=True)
        with args.out.open("w" if args.overwrite else "x", encoding="utf-8", newline="\n") as handle:
            handle.write(report)
        print(f"已生成 HTML：{args.out.resolve()}")
        return 0
    except (ValueError, OSError, KeyError) as error:
        print(f"HTML 未生成：{error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

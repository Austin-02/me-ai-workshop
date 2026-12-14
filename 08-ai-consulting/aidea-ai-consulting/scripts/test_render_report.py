"""Behavioral checks for offline rendering and preserving the customer's plan."""
import copy
from html.parser import HTMLParser
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


SCRIPT = Path(__file__).with_name("render-report.py")
spec = importlib.util.spec_from_file_location("report_renderer", SCRIPT)
renderer = importlib.util.module_from_spec(spec)
spec.loader.exec_module(renderer)


def sample():
    return {
        "title": "客服提效建议方案", "customer": "合成教学客户", "version": "v1", "status": "draft",
        "summary": "基于虚构场景展示格式，不代表真实客户诊断。",
        "sections": [{"title": "目标与待确认事项", "blocks": [
            {"type": "paragraph", "text": "先整理已有 FAQ，具体业务量待确认。"},
            {"type": "table", "headers": ["角色", "职责"], "rows": [["业务负责人", "审核"]]},
        ]}],
    }


class Page(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tags, self.attributes, self.content = [], [], []

    def handle_starttag(self, tag, attrs):
        self.tags.append(tag)
        self.attributes.extend(attrs)

    def handle_data(self, data):
        self.content.append(data)


class RendererTests(unittest.TestCase):
    def test_literal_customer_text_and_long_content_are_preserved(self):
        plan = sample()
        payload = '<script>alert("客户")</script> & {{SECTIONS}}'
        plan["title"] = payload
        plan["sections"][0]["blocks"][0]["text"] = ("完整方案内容。" * 3000) + payload
        page = Page()
        page.feed(renderer.render_plan(plan))
        self.assertNotIn("script", page.tags)
        self.assertIn(plan["sections"][0]["blocks"][0]["text"], "".join(page.content))
        self.assertIn(payload, "".join(page.content))
        self.assertNotIn("已实施", "".join(page.content))

    def test_html_is_offline_and_source_links_are_explicit(self):
        plan = sample()
        plan["sources"] = [{"title": "客户指定公开页", "url": "https://example.com/?a=1&b=2", "note": "仅用于格式测试，未访问"}]
        page = Page()
        page.feed(renderer.render_plan(plan))
        self.assertNotIn("script", page.tags)
        self.assertNotIn("link", page.tags)
        self.assertFalse(any(key in ("src", "srcset") for key, value in page.attributes))
        self.assertIn(("href", plan["sources"][0]["url"]), page.attributes)
        ids = {value for key, value in page.attributes if key == "id"}
        for key, value in page.attributes:
            if key == "href" and value.startswith("#"):
                self.assertIn(value[1:], ids)

    def test_rejects_unsafe_sources_and_misaligned_tables(self):
        for url in ("javascript:alert(1)", "data:text/html,x", "https://user:secret@example.com", "https://example.com/ a"):
            plan = sample()
            plan["sources"] = [{"title": "来源", "url": url}]
            with self.assertRaises(ValueError):
                renderer.render_plan(plan)
        plan = sample()
        plan["sections"][0]["blocks"][1]["rows"] = [["缺失一列"]]
        with self.assertRaises(ValueError):
            renderer.render_plan(plan)

    def test_every_block_and_status_are_rendered_without_mutating_input(self):
        plan = sample()
        plan["status"] = "confirmed"
        plan["sections"][0]["blocks"] += [
            {"type": "list", "ordered": True, "items": ["人工审核", "回读结果"]},
            {"type": "note", "text": "仍需验证实际业务效果。"},
            {"type": "code", "text": "输入 < 输出"},
        ]
        original = copy.deepcopy(plan)
        page = Page()
        page.feed(renderer.render_plan(plan))
        self.assertIn("人工审核", "".join(page.content))
        self.assertIn("仍需验证实际业务效果。", "".join(page.content))
        self.assertIn("输入 < 输出", "".join(page.content))
        self.assertIn("客户已确认方案内容", "".join(page.content))
        self.assertEqual(plan, original)

    def test_cli_check_overwrite_and_invalid_input_preserve_files(self):
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / "plan.json"
            output = Path(folder) / "report.html"
            source.write_text(json.dumps(sample(), ensure_ascii=False), encoding="utf-8-sig")
            def run(*args):
                return subprocess.run([sys.executable, str(SCRIPT), "--input", str(source), *args], capture_output=True, text=True)
            self.assertEqual(run("--check").returncode, 0)
            self.assertFalse(output.exists())
            self.assertEqual(run("--out", str(output)).returncode, 0)
            first = output.read_bytes()
            self.assertNotEqual(run("--out", str(output)).returncode, 0)
            self.assertEqual(output.read_bytes(), first)
            changed = sample()
            changed["summary"] = "更新后的客户决定。"
            source.write_text(json.dumps(changed, ensure_ascii=False), encoding="utf-8")
            self.assertEqual(run("--out", str(output), "--overwrite").returncode, 0)
            updated = output.read_bytes()
            self.assertNotEqual(updated, first)
            source.write_text("{}", encoding="utf-8")
            self.assertNotEqual(run("--out", str(output), "--overwrite").returncode, 0)
            self.assertEqual(output.read_bytes(), updated)
            self.assertNotEqual(run("--out", str(source), "--overwrite").returncode, 0)
            self.assertEqual(source.read_text(), "{}")


if __name__ == "__main__":
    unittest.main()

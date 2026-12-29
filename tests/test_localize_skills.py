"""Tests for scripts/localize_skills.py (stdlib unittest; also runs under pytest)."""

from __future__ import annotations

import json
import shutil
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import localize_skills as L  # noqa: E402
import yaml  # noqa: E402

FOLDED = textwrap.dedent(
    """\
    ---
    name: folded
    description: >
      English line one,
      line two: with colon.
    metadata:
      version: "1.0"
    ---

    # Body
    Keep $folded and `description:` here untouched.
    """
)
QUOTED = '---\r\nname: quoted\r\ndescription: "Say \\"hi\\" since X."\r\nlicense: MIT\r\n---\r\nBody\r\n'
LITERAL = "\ufeff---\nname: literal\ndescription: |\n  first\n  second\n---\nBody\n"
PLAIN = "---\nname: plain\ndescription: Plain words\n  continued here\nallowed-tools: [Read]\n---\n"

OPENAI = textwrap.dedent(
    """\
    interface:
      display_name: "Folded"
      short_description: "Old"
      default_prompt: "Use $folded now."
      brand_color: "#123456"
    dependencies:
      tools:
        - type: "mcp"
          value: "x"
    """
)


class Base(unittest.TestCase):
    def setUp(self) -> None:
        self.root = Path(tempfile.mkdtemp())
        (self.root / "localization").mkdir()
        self.skills = {"folded": FOLDED, "quoted": QUOTED, "literal": LITERAL, "plain": PLAIN}
        self.write_upstream()
        (self.root / "folded" / "agents").mkdir()
        (self.root / "folded" / "agents" / "openai.yaml").write_bytes(OPENAI.encode())
        self.cfg_path = self.root / "localization" / "zh-CN.yml"
        self.set_cfg(
            {
                "version": 1,
                "defaults": {"description_mode": "prepend"},
                "skills": {
                    "folded": {"name": "folded", "description_zh": "折叠：说明", "display_name": "折叠", "short_description": "短说明"},
                    "quoted": {"description_zh": "引号", "description_mode": "append"},
                    "literal": {"description_zh": "字面", "description_mode": "replace", "display_name": "字面技能", "create_openai_yaml": True},
                    "plain": {"description_mode": "keep", "display_name": "普通"},
                },
            }
        )

    def tearDown(self) -> None:
        shutil.rmtree(self.root)

    def write_upstream(self, only: str | None = None) -> None:
        for name, text in self.skills.items():
            if only and name != only:
                continue
            d = self.root / name
            d.mkdir(exist_ok=True)
            (d / "SKILL.md").write_bytes(text.encode("utf-8"))

    def set_cfg(self, cfg: dict) -> None:
        self.cfg_path.write_text(yaml.safe_dump(cfg, allow_unicode=True), encoding="utf-8")

    def run_main(self, *extra: str) -> int:
        return L.main(["--root", str(self.root), "--config", str(self.cfg_path), *extra])

    def read(self, rel: str) -> str | None:
        p = self.root / rel
        return p.read_bytes().decode("utf-8") if p.exists() else None

    def fm(self, rel: str) -> dict:
        return L.parse_fm(self.read(rel))

    def tree(self) -> dict:
        return {
            p.relative_to(self.root).as_posix(): p.read_bytes()
            for p in sorted(self.root.rglob("*"))
            if p.is_file()
        }


class ApplyTests(Base):
    def test_modes_and_preservation(self) -> None:
        self.assertEqual(self.run_main(), 0)
        self.assertEqual(self.fm("folded/SKILL.md")["description"], "折叠：说明 English line one, line two: with colon.")
        self.assertEqual(self.fm("folded/SKILL.md")["metadata"], {"version": "1.0"})
        self.assertEqual(self.fm("quoted/SKILL.md")["description"], 'Say "hi" since X. 引号')
        self.assertEqual(self.fm("literal/SKILL.md")["description"], "字面")
        self.assertEqual(self.read("plain/SKILL.md"), PLAIN)  # keep -> untouched

    def test_body_bytes_crlf_and_bom_preserved(self) -> None:
        self.run_main()
        q = self.read("quoted/SKILL.md")
        self.assertNotIn("\n", q.replace("\r\n", ""))  # still pure CRLF
        self.assertTrue(q.endswith("---\r\nBody\r\n"))
        self.assertTrue(self.read("literal/SKILL.md").startswith("\ufeff---\n"))
        self.assertTrue(self.read("folded/SKILL.md").endswith("# Body\nKeep $folded and `description:` here untouched.\n"))

    def test_openai_only_display_fields_change(self) -> None:
        self.run_main()
        data = yaml.safe_load(self.read("folded/agents/openai.yaml"))
        self.assertEqual(data["interface"]["display_name"], "折叠")
        self.assertEqual(data["interface"]["short_description"], "短说明")
        self.assertEqual(data["interface"]["default_prompt"], "Use $folded now.")
        self.assertEqual(data["interface"]["brand_color"], "#123456")
        self.assertEqual(data["dependencies"], {"tools": [{"type": "mcp", "value": "x"}]})

    def test_openai_created_only_when_allowed(self) -> None:
        self.run_main()
        self.assertEqual(yaml.safe_load(self.read("literal/agents/openai.yaml")), {"interface": {"display_name": "字面技能"}})
        self.assertIsNone(self.read("plain/agents/openai.yaml"))

    def test_idempotent(self) -> None:
        self.run_main()
        before = self.tree()
        self.assertEqual(self.run_main("--check"), 0)
        self.run_main()
        self.assertEqual(before, self.tree())

    def test_regenerates_same_output_after_upstream_resync(self) -> None:
        self.run_main()
        localized = self.tree()
        # simulate sync_upstreams.py: wipe and recopy upstream directories
        for name in self.skills:
            shutil.rmtree(self.root / name)
        self.write_upstream()
        (self.root / "folded" / "agents").mkdir()
        (self.root / "folded" / "agents" / "openai.yaml").write_bytes(OPENAI.encode())
        self.run_main()
        self.assertEqual(localized, self.tree())

    def test_table_only_change(self) -> None:
        self.run_main()
        cfg = yaml.safe_load(self.cfg_path.read_text(encoding="utf-8"))
        cfg["skills"]["folded"]["short_description"] = "新说明"
        self.set_cfg(cfg)
        before = self.tree()
        self.run_main()
        after = self.tree()
        changed = {k for k in after if before.get(k) != after[k]}
        self.assertEqual(changed, {"folded/agents/openai.yaml", "localization/upstream-snapshot.json"})
        self.assertEqual(yaml.safe_load(self.read("folded/agents/openai.yaml"))["interface"]["short_description"], "新说明")
        self.assertEqual(self.fm("folded/SKILL.md")["description"], "折叠：说明 English line one, line two: with colon.")

    def test_removing_entry_restores_upstream_bytes(self) -> None:
        self.run_main()
        cfg = yaml.safe_load(self.cfg_path.read_text(encoding="utf-8"))
        del cfg["skills"]["folded"]
        del cfg["skills"]["literal"]
        self.set_cfg(cfg)
        self.run_main()
        self.assertEqual(self.read("folded/SKILL.md"), FOLDED)
        self.assertEqual(self.read("folded/agents/openai.yaml"), OPENAI)
        self.assertEqual(self.read("literal/SKILL.md"), LITERAL)
        self.assertIsNone(self.read("literal/agents/openai.yaml"))
        self.assertNotIn("folded", json.loads(self.read("localization/upstream-snapshot.json")))

    def test_upstream_description_change_is_picked_up_and_warned(self) -> None:
        self.run_main()
        self.skills["folded"] = FOLDED.replace("line two", "line TWO")
        self.write_upstream(only="folded")
        res, _, _ = L.process(self.root, self.cfg_path)
        self.assertTrue(any("folded" in w for w in res.warnings))
        self.run_main()
        self.assertEqual(self.fm("folded/SKILL.md")["description"], "折叠：说明 English line one, line TWO: with colon.")

    def test_unquoted_colon_in_upstream_description(self) -> None:
        colon_md = "---\nname: colon\ndescription: Tool (v1): does A: B.\n---\nBody\n"
        (self.root / "colon").mkdir()
        (self.root / "colon" / "SKILL.md").write_bytes(colon_md.encode("utf-8"))
        cfg = yaml.safe_load(self.cfg_path.read_text(encoding="utf-8"))
        cfg["skills"]["colon"] = {"name": "colon", "description_zh": "冒号测试。"}
        self.set_cfg(cfg)
        self.assertEqual(self.run_main(), 0)
        self.assertEqual(self.fm("colon/SKILL.md")["description"], "冒号测试。 Tool (v1): does A: B.")
        self.assertEqual(self.run_main("--check"), 0)


class ValidationTests(Base):
    def expect_error(self) -> None:
        self.assertEqual(self.run_main(), 2)

    def test_unknown_key(self) -> None:
        cfg = yaml.safe_load(self.cfg_path.read_text(encoding="utf-8"))
        cfg["skills"]["folded"]["dispaly_name"] = "typo"
        self.set_cfg(cfg)
        self.expect_error()

    def test_missing_dir(self) -> None:
        cfg = yaml.safe_load(self.cfg_path.read_text(encoding="utf-8"))
        cfg["skills"]["nope"] = {"description_mode": "keep"}
        self.set_cfg(cfg)
        self.expect_error()

    def test_name_mismatch(self) -> None:
        cfg = yaml.safe_load(self.cfg_path.read_text(encoding="utf-8"))
        cfg["skills"]["folded"]["name"] = "other"
        self.set_cfg(cfg)
        self.expect_error()

    def test_default_prompt_must_keep_invocation(self) -> None:
        cfg = yaml.safe_load(self.cfg_path.read_text(encoding="utf-8"))
        cfg["skills"]["folded"]["default_prompt"] = "用这个技能"
        self.set_cfg(cfg)
        self.expect_error()

    def test_description_length_limit(self) -> None:
        cfg = yaml.safe_load(self.cfg_path.read_text(encoding="utf-8"))
        cfg["skills"]["folded"]["description_zh"] = "长" * 1100
        self.set_cfg(cfg)
        self.expect_error()

    def test_errors_write_nothing(self) -> None:
        cfg = yaml.safe_load(self.cfg_path.read_text(encoding="utf-8"))
        cfg["skills"]["quoted"]["description_mode"] = "bogus"
        self.set_cfg(cfg)
        before = self.tree()
        self.expect_error()
        self.assertEqual(before, self.tree())


if __name__ == "__main__":
    unittest.main()

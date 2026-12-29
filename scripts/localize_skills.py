#!/usr/bin/env python3
"""Apply zh-CN localization overlay to skills.

Reads localization/zh-CN.yml and rewrites, for each listed skill directory:
  * the `description` field in SKILL.md frontmatter (only that block), and
  * `interface.display_name` / `interface.short_description` / `interface.default_prompt`
    in agents/openai.yaml.

Everything else (skill name, directory, body, scripts, other metadata) is left
byte-for-byte untouched.  Output is always regenerated from the *upstream
original* recorded in localization/upstream-snapshot.json, so the script is
idempotent and can run either right after an upstream sync or on its own.

Usage:
  python scripts/localize_skills.py                # apply
  python scripts/localize_skills.py --check        # exit 1 if apply would change anything
  python scripts/localize_skills.py --dry-run      # print unified diff, write nothing
"""

from __future__ import annotations

import argparse
import difflib
import hashlib
import json
import os
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CONFIG = REPO_ROOT / "localization" / "zh-CN.yml"
SNAPSHOT_NAME = "upstream-snapshot.json"

MODES = {"prepend", "append", "replace", "keep"}
ENTRY_KEYS = {
    "name",
    "description_mode",
    "description_zh",
    "separator",
    "display_name",
    "short_description",
    "default_prompt",
    "create_openai_yaml",
    "reviewed_sha256",
}
DEFAULT_KEYS = {"description_mode", "separator"}
TOP_KEYS = {"version", "defaults", "limits", "skills"}
DEFAULT_LIMITS = {"description": 1024, "display_name": 64, "short_description": 120}
OPENAI_FIELDS = ("display_name", "short_description", "default_prompt")
BOM = "\ufeff"


class LocalizeError(Exception):
    pass


def sha(text: str | None) -> str | None:
    if text is None:
        return None
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def yq(value: str) -> str:
    """Quote a string as a YAML double-quoted scalar (JSON escaping is valid YAML)."""
    return json.dumps(value, ensure_ascii=False)


def detect_nl(text: str) -> str:
    return "\r\n" if "\r\n" in text else "\n"


# --------------------------------------------------------------------------- IO

def read_text(path: Path) -> str | None:
    if not path.exists():
        return None
    return path.read_bytes().decode("utf-8")


def write_text(path: Path, text: str | None) -> None:
    if text is None:
        if path.exists():
            path.unlink()
            try:
                path.parent.rmdir()  # remove agents/ if we emptied it
            except OSError:
                pass
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text.encode("utf-8"))


# ------------------------------------------------------------ SKILL.md handling

@dataclass
class Frontmatter:
    bom: str
    lines: list[str]  # all lines of file (without BOM), keepends
    fm_start: int  # index of first frontmatter content line
    fm_end: int  # index of closing '---' line

    @property
    def fm_text(self) -> str:
        return "".join(self.lines[self.fm_start : self.fm_end])

    @property
    def body(self) -> str:
        return "".join(self.lines[self.fm_end :])


def split_frontmatter(text: str) -> Frontmatter:
    bom = BOM if text.startswith(BOM) else ""
    lines = text[len(bom) :].splitlines(keepends=True)
    if not lines or lines[0].rstrip("\r\n") != "---":
        raise LocalizeError("SKILL.md has no YAML frontmatter")
    for i in range(1, len(lines)):
        if lines[i].rstrip("\r\n") in ("---", "..."):
            return Frontmatter(bom, lines, 1, i)
    raise LocalizeError("SKILL.md frontmatter is not closed")


def find_key_block(lines: list[str], start: int, end: int, key: str, indent: str = "") -> tuple[int, int] | None:
    """Return [i, j) line range of `key:` at `indent` including its continuation lines."""
    pat = re.compile(rf"^{re.escape(indent)}{re.escape(key)}\s*:(\s|$)")
    for i in range(start, end):
        if pat.match(lines[i]):
            j = i + 1
            while j < end:
                ln = lines[j]
                stripped = ln.strip()
                if stripped == "":
                    j += 1
                    continue
                lead = len(ln) - len(ln.lstrip(" \t"))
                if lead > len(indent):
                    j += 1
                    continue
                break
            while j > i + 1 and lines[j - 1].strip() == "":  # trailing blanks stay outside
                j -= 1
            return i, j
    return None


def get_description_raw(text: str) -> str:
    fm = split_frontmatter(text)
    rng = find_key_block(fm.lines, fm.fm_start, fm.fm_end, "description")
    if rng is None:
        raise LocalizeError("SKILL.md frontmatter has no description")
    return "".join(fm.lines[rng[0] : rng[1]])


def replace_description_raw(text: str, new_raw: str) -> str:
    fm = split_frontmatter(text)
    rng = find_key_block(fm.lines, fm.fm_start, fm.fm_end, "description")
    if rng is None:
        raise LocalizeError("SKILL.md frontmatter has no description")
    lines = fm.lines[: rng[0]] + [new_raw] + fm.lines[rng[1] :]
    return fm.bom + "".join(lines)


def _safe_load_fm_yaml(raw_yaml: str):
    try:
        return yaml.safe_load(raw_yaml)
    except yaml.YAMLError:
        # Fallback for upstream SKILL.md frontmatter where an unquoted
        # single-line scalar contains ": " (e.g. `description: Foo (v1): bar`).
        fixed: list[str] = []
        for ln in raw_yaml.splitlines(keepends=True):
            m = re.match(r"^([A-Za-z0-9_-]+:)([ \t]+)(.+?)(\r?\n?)$", ln)
            if m and not m.group(3).startswith(('"', "'", "|", ">", "[", "{")) and ": " in m.group(3):
                fixed.append(f"{m.group(1)}{m.group(2)}{yq(m.group(3))}{m.group(4)}")
            else:
                fixed.append(ln)
        return yaml.safe_load("".join(fixed))


def parse_fm(text: str) -> dict:
    data = _safe_load_fm_yaml(split_frontmatter(text).fm_text) or {}
    if not isinstance(data, dict):
        raise LocalizeError("frontmatter is not a mapping")
    return data


def raw_value(raw_block: str) -> str:
    data = _safe_load_fm_yaml(raw_block)
    value = data.get("description") if isinstance(data, dict) else None
    if not isinstance(value, str):
        raise LocalizeError("description is not a string")
    return value


# --------------------------------------------------------- openai.yaml handling

def set_interface_fields(text: str | None, values: dict[str, str]) -> str:
    if text is None:
        out = ["interface:\n"] + [f"  {k}: {yq(values[k])}\n" for k in OPENAI_FIELDS if k in values]
        return "".join(out)
    nl = detect_nl(text)
    bom = BOM if text.startswith(BOM) else ""
    lines = text[len(bom) :].splitlines(keepends=True)
    if lines and not lines[-1].endswith(("\n", "\r")):
        lines[-1] += nl
    rng = find_key_block(lines, 0, len(lines), "interface")
    if rng is None:
        lines += [f"interface:{nl}"] + [f"  {k}: {yq(values[k])}{nl}" for k in OPENAI_FIELDS if k in values]
        return bom + "".join(lines)
    i, j = rng
    indent = "  "
    for ln in lines[i + 1 : j]:
        if ln.strip() and not ln.lstrip().startswith("#"):
            indent = ln[: len(ln) - len(ln.lstrip(" \t"))]
            break
    for k in OPENAI_FIELDS:
        if k not in values:
            continue
        new_line = f"{indent}{k}: {yq(values[k])}{nl}"
        sub = find_key_block(lines, i + 1, j, k, indent)
        if sub is None:
            lines.insert(j, new_line)
            j += 1
        else:
            a, b = sub
            lines[a:b] = [new_line]
            j -= (b - a) - 1
    return bom + "".join(lines)


def load_yaml_mapping(text: str | None) -> dict:
    if text is None:
        return {}
    data = yaml.safe_load(text) or {}
    if not isinstance(data, dict):
        raise LocalizeError("openai.yaml is not a mapping")
    return data


# ------------------------------------------------------------------- config

def load_config(path: Path) -> dict:
    cfg = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    if not isinstance(cfg, dict):
        raise LocalizeError(f"{path}: top level must be a mapping")
    unknown = set(cfg) - TOP_KEYS
    if unknown:
        raise LocalizeError(f"{path}: unknown top-level keys {sorted(unknown)}")
    defaults = cfg.get("defaults") or {}
    if set(defaults) - DEFAULT_KEYS:
        raise LocalizeError(f"defaults: unknown keys {sorted(set(defaults) - DEFAULT_KEYS)}")
    skills = cfg.get("skills") or {}
    if not isinstance(skills, dict):
        raise LocalizeError("skills must be a mapping of <skill dir> -> entry")
    for key, entry in skills.items():
        if not isinstance(entry, dict):
            raise LocalizeError(f"skills.{key}: entry must be a mapping")
        unknown = set(entry) - ENTRY_KEYS
        if unknown:
            raise LocalizeError(f"skills.{key}: unknown keys {sorted(unknown)}")
        norm = key.strip("/")
        if norm != key or ".." in Path(key).parts or Path(key).is_absolute():
            raise LocalizeError(f"skills.{key}: must be a relative path without '..' or slashes at ends")
        mode = entry.get("description_mode", defaults.get("description_mode", "prepend"))
        if mode not in MODES:
            raise LocalizeError(f"skills.{key}: description_mode must be one of {sorted(MODES)}")
        if mode != "keep" and not entry.get("description_zh"):
            raise LocalizeError(f"skills.{key}: description_zh is required for mode '{mode}'")
        for f in ("description_zh", "display_name", "short_description", "default_prompt", "separator", "name"):
            if f in entry and not isinstance(entry[f], str):
                raise LocalizeError(f"skills.{key}.{f}: must be a string")
    limits = dict(DEFAULT_LIMITS)
    limits.update(cfg.get("limits") or {})
    cfg["limits"] = limits
    cfg["defaults"] = defaults
    cfg["skills"] = skills
    return cfg


# ------------------------------------------------------------------- engine

@dataclass
class Result:
    writes: dict[Path, tuple[str | None, str | None]] = field(default_factory=dict)  # path -> (old, new)
    warnings: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)

    def put(self, path: Path, old: str | None, new: str | None) -> None:
        if old != new:
            self.writes[path] = (old, new)


def original_state(current: str | None, snap_original: str | None, snap_generated_sha: str | None, has_snap: bool) -> str | None:
    """Current content is our own previous output -> use recorded original; otherwise it *is* the original."""
    if has_snap and sha(current) == snap_generated_sha:
        return snap_original
    return current


def build_description(original_raw: str, entry: dict, defaults: dict) -> tuple[str, str]:
    """Return (new_raw_block, new_value)."""
    original = raw_value(original_raw)
    mode = entry.get("description_mode", defaults.get("description_mode", "prepend"))
    if mode == "keep":
        return original_raw, original
    nl = "\r\n" if original_raw.endswith("\r\n") else "\n"
    sep = entry.get("separator", defaults.get("separator", " "))
    zh = entry["description_zh"].strip()
    base = original.strip()
    if mode == "replace":
        value = zh
    elif mode == "prepend":
        value = f"{zh}{sep}{base}"
    else:
        value = f"{base}{sep}{zh}"
    return f"description: {yq(value)}{nl}", value


def verify_skill(key: str, before: str, after: str, expected_desc: str, limits: dict) -> None:
    fb, fa = split_frontmatter(before), split_frontmatter(after)
    if fb.body != fa.body:
        raise LocalizeError(f"{key}: SKILL.md body changed")
    db, da = parse_fm(before), parse_fm(after)
    if set(db) != set(da):
        raise LocalizeError(f"{key}: frontmatter keys changed {sorted(set(db) ^ set(da))}")
    for k in db:
        if k != "description" and db[k] != da[k]:
            raise LocalizeError(f"{key}: frontmatter field '{k}' changed")
    if da.get("description") != expected_desc:
        raise LocalizeError(f"{key}: description did not round-trip through YAML")
    if len(expected_desc) > limits["description"]:
        raise LocalizeError(f"{key}: description is {len(expected_desc)} chars (> {limits['description']})")


def verify_openai(key: str, name: str, before: str | None, after: str | None, values: dict, limits: dict) -> None:
    b, a = load_yaml_mapping(before), load_yaml_mapping(after)
    def strip(d: dict) -> dict:
        out = dict(d)
        rest = {k: v for k, v in (d.get("interface") or {}).items() if k not in OPENAI_FIELDS}
        out.pop("interface", None)
        if rest:
            out["interface"] = rest
        return out

    if strip(b) != strip(a):
        raise LocalizeError(f"{key}: openai.yaml fields outside interface.{OPENAI_FIELDS} changed")
    iface = a.get("interface") or {}
    for k, v in values.items():
        if iface.get(k) != v:
            raise LocalizeError(f"{key}: openai.yaml interface.{k} did not round-trip")
        if k in limits and len(v) > limits[k]:
            raise LocalizeError(f"{key}: interface.{k} is {len(v)} chars (> {limits[k]})")
    if "default_prompt" in values and f"${name}" not in values["default_prompt"]:
        raise LocalizeError(f"{key}: default_prompt must contain ${name}")


def process(root: Path, config_path: Path) -> tuple[Result, dict, dict]:
    cfg = load_config(config_path)
    snap_path = config_path.parent / SNAPSHOT_NAME
    old_snap_text = read_text(snap_path)
    snapshot: dict = json.loads(old_snap_text) if old_snap_text else {}
    new_snapshot: dict = {}
    res = Result()
    limits, defaults = cfg["limits"], cfg["defaults"]

    for key, entry in sorted(cfg["skills"].items()):
        skill_dir = root / key
        skill_md = skill_dir / "SKILL.md"
        openai_path = skill_dir / "agents" / "openai.yaml"
        if not skill_md.exists():
            raise LocalizeError(f"{key}: {skill_md.relative_to(root).as_posix()} not found")
        snap = snapshot.get(key, {})
        has_snap = bool(snap)

        # ---- SKILL.md description
        text = read_text(skill_md)
        cur_raw = get_description_raw(text)
        orig_raw = original_state(cur_raw, snap.get("description_raw"), snap.get("generated_description_sha"), has_snap)
        name = parse_fm(text).get("name")
        if entry.get("name") and entry["name"] != name:
            raise LocalizeError(f"{key}: frontmatter name is '{name}', table expects '{entry['name']}'")
        new_raw, new_desc = build_description(orig_raw, entry, defaults)
        new_text = replace_description_raw(text, new_raw)
        verify_skill(key, text, new_text, new_desc, limits)
        res.put(skill_md, text, new_text)

        source_sha = sha(raw_value(orig_raw))
        if entry.get("reviewed_sha256") and entry["reviewed_sha256"] != source_sha:
            res.warnings.append(
                f"{key}: upstream description changed since translation was reviewed "
                f"(reviewed_sha256={entry['reviewed_sha256']}, current={source_sha})"
            )
        elif has_snap and snap.get("source_sha256") and snap["source_sha256"] != source_sha:
            res.warnings.append(f"{key}: upstream description changed ({snap['source_sha256']} -> {source_sha}); check translation")

        # ---- agents/openai.yaml
        cur_oa = read_text(openai_path)
        orig_oa = original_state(cur_oa, snap.get("openai_raw"), snap.get("generated_openai_sha"), has_snap)
        values = {k: entry[k] for k in OPENAI_FIELDS if entry.get(k)}
        if values and (orig_oa is not None or entry.get("create_openai_yaml")):
            new_oa = set_interface_fields(orig_oa, values)
            verify_openai(key, name, orig_oa, new_oa, values, limits)
        else:
            if values:
                res.warnings.append(f"{key}: no agents/openai.yaml upstream and create_openai_yaml is false; display fields skipped")
            new_oa = orig_oa
        res.put(openai_path, cur_oa, new_oa)

        new_snapshot[key] = {
            "name": name,
            "source_sha256": source_sha,
            "description_raw": orig_raw,
            "generated_description_sha": sha(new_raw),
            "openai_raw": orig_oa,
            "generated_openai_sha": sha(new_oa),
        }

    # ---- entries removed from the table -> restore upstream originals
    for key in sorted(set(snapshot) - set(cfg["skills"])):
        snap = snapshot[key]
        skill_md = root / key / "SKILL.md"
        openai_path = root / key / "agents" / "openai.yaml"
        if not skill_md.exists():
            res.notes.append(f"{key}: removed from table and directory no longer exists; dropping snapshot")
            continue
        text = read_text(skill_md)
        cur_raw = get_description_raw(text)
        if sha(cur_raw) == snap.get("generated_description_sha"):
            res.put(skill_md, text, replace_description_raw(text, snap["description_raw"]))
        cur_oa = read_text(openai_path)
        if sha(cur_oa) == snap.get("generated_openai_sha"):
            res.put(openai_path, cur_oa, snap.get("openai_raw"))
        res.notes.append(f"{key}: removed from table; restored upstream text")

    new_snap_text = json.dumps(new_snapshot, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    if old_snap_text != new_snap_text:
        res.put(snap_path, old_snap_text, new_snap_text)
    return res, cfg, new_snapshot


def write_summary(res: Result, root: Path) -> None:
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if not summary:
        return
    with open(summary, "a", encoding="utf-8") as fh:
        fh.write("## zh-CN Localization\n\n")
        if res.writes:
            for p in sorted(res.writes):
                fh.write(f"- updated `{p.relative_to(root).as_posix()}`\n")
        else:
            fh.write("- no changes\n")
        for w in res.warnings:
            fh.write(f"- ⚠️ {w}\n")
        for n in res.notes:
            fh.write(f"- ℹ️ {n}\n")
        fh.write("\n")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    ap.add_argument("--root", type=Path, default=REPO_ROOT)
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--check", action="store_true", help="exit 1 if applying would change files")
    g.add_argument("--dry-run", action="store_true", help="print diff without writing")
    args = ap.parse_args(argv)
    root = args.root.resolve()
    config = args.config if args.config.is_absolute() else (Path.cwd() / args.config)

    try:
        res, _, _ = process(root, config.resolve())
    except LocalizeError as exc:
        print(f"[ERR] {exc}", file=sys.stderr)
        return 2

    for w in res.warnings:
        print(f"[WARN] {w}", file=sys.stderr)
        if os.environ.get("GITHUB_ACTIONS"):
            print(f"::warning::{w}")
    for n in res.notes:
        print(f"[INFO] {n}")

    rels = {p: p.relative_to(root).as_posix() for p in res.writes}
    if args.check:
        for p in sorted(res.writes):
            print(f"[CHECK] would change {rels[p]}")
        return 1 if res.writes else 0
    if args.dry_run:
        for p in sorted(res.writes):
            old, new = res.writes[p]
            sys.stdout.writelines(
                difflib.unified_diff(
                    (old or "").splitlines(keepends=True),
                    (new or "").splitlines(keepends=True),
                    f"a/{rels[p]}",
                    f"b/{rels[p]}",
                )
            )
        return 0
    for p in sorted(res.writes):
        write_text(p, res.writes[p][1])
        print(f"[OK] updated {rels[p]}")
    if not res.writes:
        print("[OK] localization already up to date")
    write_summary(res, root)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

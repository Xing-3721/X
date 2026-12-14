#!/usr/bin/env python3
"""Sync upstream GitHub skill repositories defined in upstream-sources.json."""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
CONFIG_PATH = REPO_ROOT / "upstream-sources.json"

GLOBAL_EXCLUDE_DIRS = {
    ".git",
    ".github",
    "__pycache__",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    ".venv",
    "node_modules",
}
GLOBAL_EXCLUDE_FILES = {".DS_Store", "Thumbs.db", ".env", ".env.local"}


def run(cmd: list[str], cwd: Path | None = None) -> None:
    print(f"$ {' '.join(cmd)}", flush=True)
    subprocess.run(cmd, cwd=str(cwd) if cwd else None, check=True)


def normalize_rel(p: str) -> str:
    return p.strip().strip("/\\").replace("\\", "/")


def is_excluded(rel_posix: str, exclude_prefixes: list[str]) -> bool:
    for prefix in exclude_prefixes:
        if rel_posix == prefix or rel_posix.startswith(prefix + "/"):
            return True
    return False


def copy_clean_tree(
    src: Path, dst: Path, exclude_prefixes: list[str], include_files: list[str] | None = None
) -> int:
    """Replace dst with a clean copy of src, applying global, include_files, and custom exclusions."""
    norm_excludes = [normalize_rel(e) for e in exclude_prefixes if normalize_rel(e)]
    norm_includes = {normalize_rel(i) for i in (include_files or []) if normalize_rel(i)}
    staging = dst.parent / f".sync-tmp-{dst.name}"
    if staging.exists():
        shutil.rmtree(staging)
    staging.mkdir(parents=True, exist_ok=True)

    copied = 0
    if norm_includes:
        for rel in sorted(norm_includes):
            src_file = src / rel
            if not src_file.is_file() or src_file.is_symlink():
                raise FileNotFoundError(f"include_files entry '{rel}' not found in {src}")
            dst_file = staging / rel
            dst_file.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src_file, dst_file)
            copied += 1
    else:
        for dirpath, dirnames, filenames in os.walk(src):
            rel_dir = Path(dirpath).relative_to(src).as_posix()
            rel_dir = "" if rel_dir == "." else rel_dir

            kept_dirs = []
            for d in dirnames:
                child_rel = f"{rel_dir}/{d}" if rel_dir else d
                if d in GLOBAL_EXCLUDE_DIRS or is_excluded(child_rel, norm_excludes):
                    continue
                kept_dirs.append(d)
            dirnames[:] = kept_dirs

            target_dir = staging / rel_dir if rel_dir else staging
            target_dir.mkdir(parents=True, exist_ok=True)

            for fname in filenames:
                if fname in GLOBAL_EXCLUDE_FILES or fname.endswith((".pyc", ".pyo")):
                    continue
                child_rel = f"{rel_dir}/{fname}" if rel_dir else fname
                if is_excluded(child_rel, norm_excludes):
                    continue
                src_file = Path(dirpath) / fname
                if src_file.is_symlink():
                    continue
                shutil.copy2(src_file, target_dir / fname)
                copied += 1

    if dst.exists():
        shutil.rmtree(dst)
    staging.rename(dst)
    return copied


def clone_upstream(
    sid: str,
    repo: str,
    branch: str,
    source_path: str,
    exclude: list[str],
    workdir: Path,
    include_files: list[str] | None = None,
) -> Path:
    url = f"https://github.com/{repo}.git"
    clone_dir = workdir / f"{sid}__{repo.replace('/', '__')}"
    norm_src = normalize_rel(source_path)
    norm_includes = [normalize_rel(i) for i in (include_files or []) if normalize_rel(i)]

    use_sparse = norm_src not in ("", ".") or bool(exclude) or bool(norm_includes)
    if use_sparse:
        run(
            [
                "git",
                "clone",
                "--depth",
                "1",
                "--filter=blob:none",
                "--no-checkout",
                "--branch",
                branch,
                url,
                str(clone_dir),
            ]
        )
        run(["git", "sparse-checkout", "init", "--no-cone"], cwd=clone_dir)
        if norm_includes:
            patterns = [
                f"/{inc}" if norm_src in ("", ".") else f"/{norm_src}/{inc}"
                for inc in norm_includes
            ]
        else:
            patterns = ["/*"] if norm_src in ("", ".") else [f"/{norm_src}/"]
            for ex in exclude:
                ex_norm = normalize_rel(ex)
                if not ex_norm:
                    continue
                full_ex = ex_norm if norm_src in ("", ".") else f"{norm_src}/{ex_norm}"
                patterns.append(f"!/{full_ex}/")
                patterns.append(f"!/{full_ex}")
        run(["git", "sparse-checkout", "set", "--no-cone", *patterns], cwd=clone_dir)
        run(["git", "checkout", branch], cwd=clone_dir)
    else:
        run(["git", "clone", "--depth", "1", "--branch", branch, url, str(clone_dir)])

    return clone_dir if norm_src in ("", ".") else clone_dir / norm_src


def sync_source(source: dict, workdir: Path) -> tuple[str, str]:
    sid = source["id"]
    repo = source["repo"]
    branch = source.get("branch", "main")
    mode = source.get("mode", "single_skill")
    source_path = source.get("source_path", ".")
    exclude = source.get("exclude", [])
    include_files = source.get("include_files", [])

    src_root = clone_upstream(sid, repo, branch, source_path, exclude, workdir, include_files)
    if not src_root.exists():
        raise FileNotFoundError(f"source_path '{source_path}' not found in {repo}@{branch}")

    if mode == "single_skill":
        target_name = normalize_rel(source["target"])
        dst = REPO_ROOT / target_name
        count = copy_clean_tree(src_root, dst, exclude, include_files)
        return sid, f"synced `{target_name}` ({count} files) from `{repo}@{branch}`"

    if mode == "directory_children":
        target_base = REPO_ROOT / normalize_rel(source.get("target_dir", "."))
        only = set(source.get("only", []))
        exclude_children = set(source.get("exclude_children", []))
        synced_children = []
        for child in sorted(src_root.iterdir()):
            if not child.is_dir() or child.name.startswith("."):
                continue
            if only and child.name not in only:
                continue
            if child.name in exclude_children:
                continue
            if not (child / "SKILL.md").exists():
                continue
            dst = target_base / child.name
            copy_clean_tree(child, dst, exclude)
            synced_children.append(child.name)
        return sid, f"synced {len(synced_children)} skills from `{repo}@{branch}/{source_path}`"

    raise ValueError(f"Unsupported mode: {mode}")


def check_repo_limits(max_total_mb: float, max_file_mb: float) -> tuple[float, float, str]:
    total_bytes = 0
    largest_bytes = 0
    largest_rel = ""
    for dirpath, dirnames, filenames in os.walk(REPO_ROOT):
        dirnames[:] = [d for d in dirnames if d not in (".git",)]
        for fname in filenames:
            p = Path(dirpath) / fname
            sz = p.stat().st_size
            total_bytes += sz
            if sz > largest_bytes:
                largest_bytes = sz
                largest_rel = p.relative_to(REPO_ROOT).as_posix()

    total_mb = total_bytes / (1024 * 1024)
    largest_mb = largest_bytes / (1024 * 1024)
    if total_mb > max_total_mb:
        raise RuntimeError(
            f"Repository size {total_mb:.2f} MB exceeds limit {max_total_mb:.2f} MB (CC Switch 512 MB cap)"
        )
    if largest_mb > max_file_mb:
        raise RuntimeError(
            f"File '{largest_rel}' ({largest_mb:.2f} MB) exceeds single-file limit {max_file_mb:.2f} MB"
        )
    return total_mb, largest_mb, largest_rel


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", default="", help="Optional source id filter")
    args = parser.parse_args()

    cfg = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    sources = [s for s in cfg.get("sources", []) if s.get("enabled", True)]
    if args.source:
        sources = [s for s in sources if s["id"] == args.source]
        if not sources:
            print(f"No enabled source matched id '{args.source}'", file=sys.stderr)
            return 1

    ok_lines: list[str] = []
    err_lines: list[str] = []

    with tempfile.TemporaryDirectory(prefix="skills-sync-") as tmp:
        workdir = Path(tmp)
        for src in sources:
            try:
                sid, msg = sync_source(src, workdir)
                print(f"[OK] {sid}: {msg}", flush=True)
                ok_lines.append(f"- ✅ **{sid}**: {msg}")
            except Exception as exc:
                print(f"[ERR] {src.get('id')}: {exc}", file=sys.stderr, flush=True)
                err_lines.append(f"- ❌ **{src.get('id')}**: {exc}")

    total_mb, largest_mb, largest_rel = check_repo_limits(
        float(cfg.get("max_total_mb", 480)),
        float(cfg.get("max_file_mb", 50)),
    )
    print(
        f"Size check OK: total={total_mb:.2f} MB, largest={largest_mb:.2f} MB ({largest_rel})",
        flush=True,
    )

    summary_file = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary_file:
        with open(summary_file, "a", encoding="utf-8") as fh:
            fh.write("## Upstream Skills Sync Summary\n\n")
            fh.write(f"- Total repo size: **{total_mb:.2f} MB** (largest file: `{largest_rel}`, {largest_mb:.2f} MB)\n\n")
            for line in ok_lines + err_lines:
                fh.write(line + "\n")

    if not ok_lines and err_lines:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

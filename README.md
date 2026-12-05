# Agent Skills Repository (`X`)

Personal collection of Agent Skills synced via [CC Switch](https://github.com/farion1231/cc-switch) across AI coding clients (Codex, Antigravity, Claude, etc.), with automated upstream syncing via GitHub Actions.

## Usage in CC Switch

1. Open **CC Switch → Skills → 仓库 (Repositories)**.
2. Add repository: `Xing-3721/X` (branch: `main`).
3. Refresh and install/update skills as needed.

## Automated Upstream Sync (GitHub Actions)

- **Config**: [`upstream-sources.json`](./upstream-sources.json)
- **Sync Script**: [`scripts/sync_upstreams.py`](./scripts/sync_upstreams.py)
- **Workflow**: [`.github/workflows/sync-upstreams.yml`](./.github/workflows/sync-upstreams.yml)
- **Schedule**: Automatically runs every Monday at 10:00 (UTC+8), and can be triggered manually anytime under **GitHub → Actions → Sync Upstream Skills → Run workflow**.
- **Safety Guarantees**:
  - Local/custom skills not listed in `upstream-sources.json` are never touched or overwritten.
  - `comsol-multiphysics/scripts/comsol_mcp_runtime/pdf/` (535 MB of third-party COMSOL PDF manuals) is automatically excluded during sync.
  - Total repository size is verified to stay below 480 MB (safely under CC Switch's 512 MB unzipped archive limit).

### Adding More Upstream Repositories

Edit `upstream-sources.json` and append an entry under `"sources"`:
- Use `"mode": "single_skill"` to sync one skill directory (`source_path` -> `target`).
- Use `"mode": "directory_children"` to sync all skill subdirectories inside a monorepo folder (e.g., `skills/`).
- Set `"enabled": false` to pause syncing a specific source without removing it.

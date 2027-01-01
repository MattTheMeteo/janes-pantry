# janes-pantry

Local OCR for handwritten recipe cards and recipe clippings using
[PaddleOCR-VL](https://github.com/PaddlePaddle/PaddleOCR).

## Family web app

The `web/` folder contains the SvelteKit + Cloudflare family recipe site (D1 + R2).
OCR still runs on the local GPU via the `janes-pantry-worker` poller. Recipes and author
labels are public to read; comments, edit history, and original source filenames are
gated to signed-in family members, and admin routes require the admin role.

Family sign-in uses Clerk: accounts are invite-only, and admin access is granted by Clerk
`publicMetadata.role: "admin"` or by an email listed in `ADMIN_EMAILS`. Cloudflare Access
is not the family login allowlist; it is narrowed to `/api/worker/*` with a Service Token
so `janes-pantry-worker` can call the worker API.

See [`web/README.md`](web/README.md) for local setup and deployment notes, and
[`infra/README.md`](infra/README.md) for the OpenTofu-managed Cloudflare resources.

## Features

- Runs locally on a CUDA GPU; no hosted OCR API calls.
- Accepts JPG, PNG, TIFF, WebP, BMP, HEIC/HEIF, and PDF inputs.
- Supports single images, multiple files, and recursive directories.
- Saves normalized JSON, full PaddleOCR-VL JSON, Markdown, and SQLite results.
- Writes timestamped run logs to `output/ocr_log_*.log`.
- Handles multi-column/tilted pages with layout block merging disabled.

## Usage

```bash
uv run janes-pantry sample.jpg --output-dir output
uv run janes-pantry photos/ --output-dir output
uv run janes-pantry cards/ --no-save
```

Results are written to the output directory:

- `<stem>.md`
- `<stem>_ocr.json`
- `<stem>_res.json`
- `ocr_results.db`
- `ocr_log_<timestamp>.log`

Multi-page PDFs use `<stem>_page_<n>` prefixes.

## Batch seed to the website backend

Process a directory locally with PaddleOCR-VL, upload originals to R2, and upsert
recipes/blocks into the production D1 database. Prefer environment variables injected by
1Password over command-line flags; `.env.worker.op` maps `CLOUDFLARE_API_TOKEN`,
`CLOUDFLARE_ACCOUNT_ID`, `CLOUDFLARE_D1_DATABASE_ID`, and `CLOUDFLARE_R2_BUCKET` to
1Password items:

```bash
op run --env-file=.env.worker.op -- env LD_LIBRARY_PATH=/usr/lib/wsl/lib \
  uv run janes-pantry-seed /path/to/photos \
  --box brown --meal-type Appetizers
```

On WSL2, `env LD_LIBRARY_PATH=/usr/lib/wsl/lib` is passed after `--` so PaddlePaddle can
find `libcuda.so` (the setgid `op` binary strips `LD_LIBRARY_PATH` from the outer
environment); omit `env LD_LIBRARY_PATH=/usr/lib/wsl/lib` on native Linux.

Optional `--box` (`brown` or `green`) and `--meal-type` (any category name, such as
`Appetizers` or `Desserts`) flags tag every seeded recipe in the batch.

## Optional post-OCR local LLM structuring

PaddleOCR-VL preserves raw layout blocks (including HTML `<table>`s for two-column
ingredient lists and multi-line ingredient blocks). Both `janes-pantry-seed` and
`janes-pantry-worker` accept `--llm-url` / `--llm-model` (or `LLM_BASE_URL` /
`LLM_MODEL`) pointing at any OpenAI-compatible local server (such as Ollama at
`http://localhost:11434/v1` or `llama-server`):

```bash
op run --env-file=.env.worker.op -- env LD_LIBRARY_PATH=/usr/lib/wsl/lib \
  uv run janes-pantry-seed /path/to/photos \
  --box brown --meal-type Appetizers \
  --llm-url http://localhost:11434/v1 --llm-model qwen2.5:7b
```

To backfill existing unedited recipes already in D1 (skipping any recipe in
`recipe_edits` by default), preview with `--dry-run` first and then run:

```bash
op run --env-file=.env.worker.op -- uv run janes-pantry-structure \
  --llm-url http://localhost:11434/v1 --llm-model qwen2.5:7b \
  --only-unstructured --dry-run --limit 3
```

Seeding is safe by default: files whose deterministic `seed-*` recipe IDs already exist
in D1 are skipped. To refresh existing recipes, pass `--overwrite-existing`; it updates
existing recipes that have not been edited, but still refuses to overwrite recipes that
have human edits recorded in `recipe_edits`. Pass `--force-overwrite-edited` together
with `--overwrite-existing` only when you intentionally want to replace family-edited
recipes. `--skip-existing` is retained for backwards compatibility (it is the default)
and cannot be combined with `--overwrite-existing`.

The Cloudflare API token comes from `CLOUDFLARE_API_TOKEN`; no credentials are stored in
the repo. If you are not using `op run`, export the same environment variables rather
than passing secrets on the command line. Seeded recipes use deterministic IDs and
upsert via `ON CONFLICT` so re-seeding preserves comments and edit records.

## Run the local OCR worker

Prefer environment variables injected by 1Password over passing secrets on CLI flags
(`--token` and `--cf-access-client-secret` are visible in process listings and emit a
warning):

```bash
op run --env-file=.env.worker.op -- env LD_LIBRARY_PATH=/usr/lib/wsl/lib \
  uv run janes-pantry-worker \
  --url https://pantry.yourdomain.com
```

`.env.worker.op` supplies `WORKER_TOKEN`, `CF_ACCESS_CLIENT_ID`, and
`CF_ACCESS_CLIENT_SECRET` from 1Password. Use `--once` to process at most one queued job
and exit. Non-local URLs must use `https://`; plain `http://` is only allowed for
`localhost`, `127.0.0.1`, and `::1` (`--allow-insecure-http` is for local development
only). The worker handles `SIGTERM`/`SIGINT` gracefully, so it is suitable for systemd.

## Development

```bash
uv sync
uv run pytest
uv run ruff check src tests
uv run ty check src
```

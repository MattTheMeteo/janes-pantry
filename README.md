# janes-pantry

Local OCR for handwritten recipe cards and recipe clippings using
[PaddleOCR-VL](https://github.com/PaddlePaddle/PaddleOCR).

## Family web app

The `web/` folder contains the SvelteKit + Cloudflare family recipe site (D1 + R2).
OCR still runs on the local GPU via the `janes-pantry-worker` poller.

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
recipes/blocks into the production D1 database:

```bash
set -a; . ~/.config/cloudflare/janes-pantry-opentofu.env; set +a
uv run janes-pantry-seed /path/to/photos \
  --account-id <account-id> \
  --database-id <d1-database-id> \
  --bucket janes-pantry-uploads \
  --skip-existing
```

The Cloudflare API token comes from `CLOUDFLARE_API_TOKEN`; no credentials are stored in
the repo. Seeded recipes use deterministic IDs and upsert via `ON CONFLICT` so rerunning
updates OCR text without wiping family edits or comments (pass `--skip-existing` to skip
already-seeded files entirely).

## Development

```bash
uv sync
uv run pytest
uv run ruff check src tests
uv run ty check src
```

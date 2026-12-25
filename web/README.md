# Jane's Pantry web app

Family-first SvelteKit app deployed on Cloudflare Workers, using D1 for recipes/jobs
and R2 for uploaded files. OCR runs locally through the local AI model and a Python worker.

## Local development

Requires Node.js 22.17 or newer and the Python project environment at the repository root.

```bash
cd web
npm install
```

Set a local worker token. The Cloudflare Vite plugin reads secrets from the process
environment, `.env`, or `.dev.vars`:

```bash
export WORKER_TOKEN=local-dev-token
```

Build once to generate `.svelte-kit/cloudflare/wrangler.json` and Cloudflare types, then
apply the local D1 schema and optional sample recipe:

```bash
npm run build
npm run db:migrate:local
npm run db:seed:local
```

Start the site:

```bash
WORKER_TOKEN=local-dev-token npm run dev -- --host 127.0.0.1 --port 5173
```

In another terminal, start the local OCR worker (from the repository root):

```bash
uv run janes-pantry-worker --url http://127.0.0.1:5173 --token local-dev-token
# or process one queued job and exit:
uv run janes-pantry-worker --url http://127.0.0.1:5173 --token local-dev-token --once
```

The local state (D1 SQLite, R2 files) lives in `web/.cloudflare/state/` and is ignored by
Git.

## Routes

- `/` — recipe box, full-text search, recently uploaded recipes
- `/recipes/[id]` — recipe detail with original card image and OCR blocks
- `/recipes/[id]/edit` — proofreading editor for title and text blocks
- `/upload` — single-file recipe upload for family use (one file per submission)
- `/activity` — upload queue and job status
- `/api/recipes/[id]/image` — original image from R2
- `/api/recipes/[id]/markdown` — downloadable Markdown
- `/api/worker/*` — bearer-token endpoints used by the local OCR worker

## Cloudflare deployment

The bindings are declared in `cloudflare.config.ts`:

- `DB` — D1 database `janes-pantry-db`
- `BUCKET` — R2 bucket `janes-pantry-uploads`
- `WORKER_TOKEN` — worker API secret

After authenticating with Cloudflare and provisioning those resources:

```bash
npm run build
npm run db:migrate:remote
cf deploy
```

Set `WORKER_TOKEN` as a Worker secret, and protect the site with Cloudflare Access
(see [`infra/README.md`](../infra/README.md) to manage the Access application, family email
allowlist, and worker Service Token in OpenTofu).

For periodic backups of the production D1 database:

```bash
npm run db:export:remote
```

For production worker runs on the machine running the local AI model (include
`CF_ACCESS_CLIENT_ID` / `CF_ACCESS_CLIENT_SECRET` when Cloudflare Access is enabled):

```bash
uv run janes-pantry-worker \
  --url https://pantry.example.com \
  --token "$WORKER_TOKEN"
```

# Jane's Pantry web app

Family-first SvelteKit app deployed on Cloudflare Workers, using D1 for recipes/jobs
and R2 for uploaded files. OCR runs locally through the local AI model and a Python worker.

## Local development

Requires Node.js 22.17 or newer and the Python project environment at the repository root.

```bash
cd web
npm install
cp .dev.vars.example .dev.vars
```

Fill in `web/.dev.vars` (gitignored):

- `WORKER_TOKEN` — shared secret used by the local OCR worker for `/api/worker/*`; must be
  at least 16 characters.
- `CLERK_PUBLISHABLE_KEY` and `CLERK_SECRET_KEY` — Clerk Development API keys
  (`pk_test_...` / `sk_test_...`) from `dashboard.clerk.com` → API keys, or run
  `npx clerk env pull`.
- `ALLOWED_ORIGINS` (optional) — comma-separated origins passed to Clerk as
  `authorizedParties` for API requests (for example, a separate admin origin).
- `ADMIN_EMAILS` (optional) — comma-separated Clerk account emails granted admin access,
  in addition to Clerk `publicMetadata.role: "admin"`.
- `CLERK_JWT_KEY` (optional) — Clerk JWT verification key passed to `@clerk/backend`.
- `CLERK_FRONTEND_API` (optional) — Clerk frontend API host used to build the Content
  Security Policy; otherwise it is derived from `CLERK_PUBLISHABLE_KEY` (falling back to
  `https://*.clerk.accounts.dev`).

`npm run dev` loads `.dev.vars` automatically via `node --env-file-if-exists=.dev.vars`.
Build once to generate `.svelte-kit/cloudflare/wrangler.json` and Cloudflare types, then
apply the local D1 schema and optional sample recipe:

```bash
npm run build
npm run db:migrate:local
npm run db:seed:local
```

Start the site:

```bash
npm run dev -- --host 127.0.0.1 --port 5173
```

In another terminal, from the repository root, start the local OCR worker using the
`WORKER_TOKEN` from `web/.dev.vars`:

```bash
set -a; . web/.dev.vars; set +a
uv run janes-pantry-worker --url http://127.0.0.1:5173
# or process one queued job and exit:
uv run janes-pantry-worker --url http://127.0.0.1:5173 --once
```

The local state (D1 SQLite, R2 files) lives in `web/.cloudflare/state/` and is ignored by
Git.

## Routes and access boundaries

Public read boundary: `/` and `/recipes/[id]` expose recipes and author labels to anyone.
Comments, edit history, original source filenames, upload/queue pages, and all mutation
actions require a signed-in family member. Admin routes (`/manage`, `/manage/export`)
require the `admin` role (Clerk `publicMetadata.role: "admin"` or `ADMIN_EMAILS`).

| Route                        | Access                         | Purpose                                                                                                                                                                                                                                                                   |
| ---------------------------- | ------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `/`                          | Public                         | Recipe box, full-text search, author filters, recent recipes; signed-in users also see job counts.                                                                                                                                                                        |
| `/recipes/[id]`              | Public (family-only details)   | Recipe detail with original card image and OCR blocks; signed-in family also see comments, edit history, and source filenames, and can comment.                                                                                                                           |
| `/recipes/[id]/edit`         | Signed-in family               | Proofreading editor for title and text blocks; redirects to `/login` when signed out.                                                                                                                                                                                     |
| `/login`                     | Public                         | Clerk sign-in/sign-up for invited family accounts; redirects signed-in users to a safe local `next` URL.                                                                                                                                                                  |
| `/upload`                    | Signed-in family               | Single-file recipe upload (one file per submission); redirects to `/login` when signed out.                                                                                                                                                                               |
| `/activity`                  | Signed-in family               | Upload queue and job status with retry/delete; redirects to `/login` when signed out.                                                                                                                                                                                     |
| `/manage`                    | Admin (`role: "admin"`)        | Admin dashboard for author rename/merge, overview counts, and backup link; signed-out users redirect to `/login`, non-admins get 403.                                                                                                                                     |
| `/manage/export`             | Admin (`role: "admin"`)        | Downloads a JSON backup of pantry data; signed-out requests get 401, non-admins get 403.                                                                                                                                                                                  |
| `/api/health`                | Public                         | Database health check returning `{"ok": true}` (200) or `{"ok": false}` (503).                                                                                                                                                                                            |
| `/api/recipes/[id]/image`    | Public                         | Original/display image from R2.                                                                                                                                                                                                                                           |
| `/api/recipes/[id]/markdown` | Public                         | Downloadable Markdown for a recipe.                                                                                                                                                                                                                                       |
| `/api/worker/*`              | Worker token + optional Access | `/api/worker/claim`, `/api/worker/jobs/[id]/source`, `/complete`, and `/fail` use `Authorization: Bearer $WORKER_TOKEN`; when Cloudflare Access protects `/api/worker/*`, requests also need the Service Token headers `CF-Access-Client-Id` / `CF-Access-Client-Secret`. |

## Clerk authentication setup

Family authentication is handled by Clerk, not Cloudflare Access:

- Use a Clerk Development instance (`pk_test_...` / `sk_test_...`) for local development
  and a Production instance (`pk_live_...` / `sk_live_...`) for deployment.
- In the Production instance, configure the Clerk custom domain and add the DNS records
  Clerk provides in Cloudflare DNS.
- Set sign-up mode to **Restricted** (invite-only) and invite family accounts from the
  Clerk Dashboard.
- Grant admin access by setting a user's Clerk public metadata to
  `{"role": "admin"}` (Clerk Dashboard → Users → Metadata, or the Clerk Backend API), or
  by adding their email to the optional `ADMIN_EMAILS` variable.
- Set `CLERK_PUBLISHABLE_KEY` and `CLERK_SECRET_KEY` (and any optional `ALLOWED_ORIGINS`,
  `ADMIN_EMAILS`, `CLERK_JWT_KEY`, `CLERK_FRONTEND_API`) as Worker secrets/variables.

## Cloudflare deployment

The bindings are declared in `cloudflare.config.ts`:

- `DB` — D1 database `janes-pantry-db`
- `BUCKET` — R2 bucket `janes-pantry-uploads`
- `WORKER_TOKEN` — worker API secret
- `CLERK_PUBLISHABLE_KEY` and `CLERK_SECRET_KEY` — Clerk API keys

Optional variables not declared in `cloudflare.config.ts` (`ALLOWED_ORIGINS`,
`ADMIN_EMAILS`, `CLERK_JWT_KEY`, `CLERK_FRONTEND_API`) can be added as Worker variables or
secrets in Cloudflare when needed.

Deploy commands use the `cf` CLI (not `wrangler`):

```bash
cd web
npm run db:migrate:remote
npm run deploy:op
```

- `npm run db:migrate:remote` looks up the single `janes-pantry-db` database with
  `cf d1 list` and applies `migrations/*.sql` with `cf d1 migrations apply --dir
  ./migrations`, including `0005_audit_and_indexes.sql`.
- `npm run deploy:op` builds the app, injects `web/.env.prod.op.tpl` with `op inject`
  into a temporary mode-0600 secrets file, and runs
  `npx cf deploy --prebuilt --secrets-file "$tmp"` (the temp file is removed on exit).
  Sign in to the 1Password CLI and ensure the referenced items contain `WORKER_TOKEN`,
  `CLERK_PUBLISHABLE_KEY`, and `CLERK_SECRET_KEY` first.
- For a manual deploy without 1Password, run `npm run build` followed by `cf deploy` from
  `web/`.

Cloudflare Access is only used for the worker API: `infra/access.tf` protects
`/api/worker/*` with a Service Token (see [`infra/README.md`](../infra/README.md)). It is
not the family login allowlist.

## Backups

Export the production D1 schema and rows:

```bash
cd web
npm run db:export:remote
```

The script reads production data via `cf d1 query` and writes `backup.sql` (mode 0600) by
default. Set `BACKUP_OUT=/path/to/backup.sql` to choose another destination.

## Running the production OCR worker

Prefer environment variables injected by 1Password over passing secrets as CLI flags:

```bash
op run --env-file=.env.worker.op -- uv run janes-pantry-worker \
  --url https://pantry.yourdomain.com
```

`.env.worker.op` supplies `WORKER_TOKEN`, `CF_ACCESS_CLIENT_ID`, and
`CF_ACCESS_CLIENT_SECRET` from 1Password for the worker API and Cloudflare Access Service
Token. Use `--once` to process one queued job and exit. Non-local URLs must use
`https://`; plain `http://` is only allowed for `localhost`, `127.0.0.1`, and `::1`
(`--allow-insecure-http` is for local development only). See
[`NEXT_STEPS.md`](../NEXT_STEPS.md) for a systemd unit.

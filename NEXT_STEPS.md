# Next Steps: Deploying Jane's Pantry to Cloudflare

Your production D1 database (`janes-pantry-db`) and R2 bucket (`janes-pantry-uploads`) are
already provisioned, migrations `0001`–`0004` are applied in production, and the `cf` CLI
is authenticated. Migration `0005_audit_and_indexes.sql` is in the repo and still needs to
be applied remotely. Family sign-in is handled by **Clerk**; Cloudflare Access only gates
`/api/worker/*` with a Service Token.

Follow these steps to bring the site live and lock it down for family.

## 1. Configure Clerk production authentication

1. In the Clerk Dashboard, create/configure the Production instance for the family app
   and use its live keys (`pk_live_...` / `sk_live_...`). Keep the Development instance
   (`pk_test_...` / `sk_test_...`) for local work.
2. In Clerk's Production instance, set sign-up mode to **Restricted** (invite-only) and
   invite family members from the Dashboard. Only invited/approved accounts should be able
   to sign in or create sessions.
3. Grant admin access to your admin account(s). In Clerk Dashboard → **Users** → select
   the user → **Metadata** → **Public metadata**, set:

   ```json
   { "role": "admin" }
   ```

   (Alternatively, set `ADMIN_EMAILS=you@example.com,family@example.com` as a Worker
   secret/variable.) Admin access gates `/manage` and `/manage/export`.
4. Add the live `CLERK_PUBLISHABLE_KEY` and `CLERK_SECRET_KEY` to the 1Password item
   referenced by `web/.env.prod.op.tpl`
   (`op://Green Shoots/janes-pantry-prod-clerk/...`). The template also references
   `WORKER_TOKEN` at `op://Green Shoots/janes-pantry-ocr-worker/worker_token`; generate a
   strong value if needed (for example `openssl rand -hex 32`) and store it there.
5. Configure the Clerk Production custom domain and add the DNS records Clerk shows in
   Cloudflare DNS (Clerk frontend API CNAME records, etc.). Wait until Clerk reports the
   domain as verified.

Optional Worker variables can be set as needed: `ALLOWED_ORIGINS` (comma-separated
`authorizedParties` origins), `ADMIN_EMAILS` (comma-separated admin emails), `CLERK_JWT_KEY`,
and `CLERK_FRONTEND_API` (CSP origin override).

## 2. Attach the site custom domain (recommended)

In the Cloudflare Dashboard → **Workers & Pages** → **`janes-pantry`** → **Settings** →
**Domains & Routes** → **Add Custom Domain**, attach a family-friendly hostname on a
domain you own in Cloudflare (e.g. `pantry.yourdomain.com`). Cloudflare creates the
proxied DNS record and handles TLS automatically. This hostname must match the Clerk
redirect/origin setup and OpenTofu's `site_domain`.

## 3. Apply the remote D1 migration

From `web/`, apply pending migrations (using `cf`, which applies
`0005_audit_and_indexes.sql` along with the earlier migrations):

```bash
cd web
npm run db:migrate:remote
```

This runs `cf d1 list --name janes-pantry-db` and
`cf d1 migrations apply <db-id> --dir ./migrations`, adding the audit attribution columns
(`user_id`), `upload_jobs.claim_token`, and lookup indexes. Optionally take a backup first
with `npm run db:export:remote` (writes `backup.sql`, mode 0600).

## 4. Deploy the Worker with `npm run deploy:op`

With the 1Password CLI signed in and the items referenced by `web/.env.prod.op.tpl`
populated (worker token and live Clerk keys):

```bash
cd web
npm run deploy:op
```

`deploy:op` runs `npm run build`, injects `.env.prod.op.tpl` into a temporary mode-0600
secrets file via `op inject`, and runs `npx cf deploy --prebuilt --secrets-file "$tmp"`
(deleting the temp file on exit). This sets `WORKER_TOKEN`, `CLERK_PUBLISHABLE_KEY`, and
`CLERK_SECRET_KEY` as Worker secrets. Use `npm run deploy:op` for future deploys too, or
`npm run deploy` (`npm run build && cf deploy`) when only code changed.

## 5. OpenTofu: R2 state, state encryption, and Access Service Token

[`infra/access.tf`](infra/access.tf) manages only the Cloudflare Access application,
non-identity policy, and Service Token for `janes-pantry-worker` on `/api/worker/*`. It is
not the family login. Read [`infra/README.md`](infra/README.md) for the full details.

> **Important:** Set `TF_VAR_site_domain` (or `site_domain` in `infra/terraform.tfvars`)
> on every machine. If it is empty, `local.enable_access` is false and a fresh
> `tofu apply` would try to destroy the Access application, policy, and Service Token.

1. Ensure `infra/.env.op` provides 1Password references for `CLOUDFLARE_API_TOKEN`,
   `TF_VAR_account_id`, `TF_VAR_site_domain`, `TF_VAR_state_encryption_passphrase` (at
   least 16 characters; back it up in 1Password), and the R2 state bucket credentials
   `AWS_ACCESS_KEY_ID` / `AWS_SECRET_ACCESS_KEY`. Never put the passphrase or credentials
   in `.tf`/`.tfvars` files.

2. Create an R2 bucket named `janes-pantry-tfstate` and an R2 API token with Object Read &
   Write for it. Copy [`infra/backend-r2.hcl.example`](infra/backend-r2.hcl.example) to
   `infra/backend-r2.hcl` (gitignored) and fill in the endpoint/account placeholder.
   Migrate state to R2:

   ```bash
   cd infra
   op run --env-file=.env.op -- tofu init -migrate-state -backend-config=backend-r2.hcl
   ```

3. Enable state encryption. `infra/backend.tf` defines `encryption {}` with a temporary
   unencrypted `fallback` so the existing state can migrate. With
   `TF_VAR_state_encryption_passphrase` set, apply once to write encrypted state back to
   R2 and create/update the Access resources:

   ```bash
   op run --env-file=.env.op -- tofu apply
   ```

4. Verify the remote R2 state is intact before deleting local state files:

   ```bash
   op run --env-file=.env.op -- tofu state list
   ```

   Confirm the D1, R2, and Access resources are listed. Only after that succeeds, delete
   `infra/terraform.tfstate` and `infra/terraform.tfstate.backup` (all local
   `terraform.tfstate*` files).

5. Once encrypted remote state is verified, remove the temporary `fallback` blocks from
   both `state` and `plan` in `infra/backend.tf` (keep `method = method.aes_gcm.state_method`),
   then confirm encrypted reads/writes still work:

   ```bash
   op run --env-file=.env.op -- tofu validate
   op run --env-file=.env.op -- tofu plan
   ```

6. Store the Access Service Token outputs in the 1Password item referenced by
   `.env.worker.op` (`janes-pantry-ocr-worker` fields `access_client_id` and
   `access_client_secret`):

   ```bash
   op run --env-file=.env.op -- tofu output -raw worker_access_client_id
   op run --env-file=.env.op -- tofu output -raw worker_access_client_secret
   ```

   If you are not using `op run`, place the same values in a mode-0600 env file outside the
   repo so the worker can send `CF-Access-Client-Id` / `CF-Access-Client-Secret` to
   `/api/worker/*`.

## 6. Batch-seed Grandma's existing recipe photos (optional)

From the repository root on your GPU machine:

```bash
op run --env-file=.env.worker.op -- uv run janes-pantry-seed /path/to/recipe-photos
```

This runs local PaddleOCR-VL, uploads originals (and browser-friendly JPEGs for HEIC/PDFs)
to R2, and upserts into production D1. Seeding is safe by default: already-seeded
deterministic recipe IDs are skipped, comments are preserved, and human-edited recipes in
`recipe_edits` are protected. Use `--overwrite-existing` to refresh unedited recipes;
`--force-overwrite-edited` (with `--overwrite-existing`) is only for intentionally
overwriting family-edited recipes.

## 7. Run the local OCR worker as a systemd user service

The worker reads `WORKER_TOKEN`, `CF_ACCESS_CLIENT_ID`, and `CF_ACCESS_CLIENT_SECRET`
from the environment; prefer 1Password-injected env over CLI flags. Use
`.env.worker.op` with `op run` (for example with a 1Password service account token stored
in a mode-0600 env file), or an equivalent mode-0600 env file outside the repo. Create
`~/.config/systemd/user/janes-pantry-worker.service`:

```ini
[Unit]
Description=Jane's Pantry local OCR worker
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
WorkingDirectory=%h/janes_pantry
# ~/.config/op/janes-pantry.env (chmod 600) contains OP_SERVICE_ACCOUNT_TOKEN=...
EnvironmentFile=%h/.config/op/janes-pantry.env
ExecStart=/usr/bin/op run --env-file=%h/janes_pantry/.env.worker.op -- %h/janes_pantry/.venv/bin/janes-pantry-worker --url https://pantry.yourdomain.com
Restart=on-failure
RestartSec=10
KillSignal=SIGTERM
TimeoutStopSec=300

[Install]
WantedBy=default.target
```

Enable and start it:

```bash
systemctl --user daemon-reload
systemctl --user enable --now janes-pantry-worker.service
loginctl enable-linger "$USER"   # start at boot without an interactive login
journalctl --user -u janes-pantry-worker -f
```

The production `--url` must use `https://`; the worker refuses plain `http://` for
non-local hosts (http is allowed only for `localhost`, `127.0.0.1`, and `::1`, and
`--allow-insecure-http` is for local development only). The worker handles `SIGTERM` and
`SIGINT` gracefully: it stops claiming new jobs, tries to finish or leave the current job
for retry, releases VRAM, and exits; keep `TimeoutStopSec` generous enough for a large OCR
job. Use `--once` manually if you prefer one-shot runs instead of a long-running service.

## 8. Smoke test

- Open `https://pantry.yourdomain.com` signed out: recipes and author labels are visible,
  but comments, edit history, and source filenames are hidden. `/manage` redirects to
  `/login`, and `/login` shows the Clerk sign-in form.
- Confirm `/api/health` returns `{"ok":true}`.
- Sign in with an invited family account through Clerk (a non-invited email cannot sign up
  in Restricted mode). Browse/search a recipe, leave a test comment, and make an edit.
- Sign in as an admin (public metadata `role: "admin"` or `ADMIN_EMAILS`): the Manage link
  appears, `/manage` loads, and `/manage/export` downloads a JSON backup. A non-admin
  account gets 403 on `/manage` and `/manage/export`.
- Upload one photo on `/upload`, watch it appear on `/activity`, and confirm
  `janes-pantry-worker` claims and transcribes it.
- Confirm Cloudflare Access challenges only `/api/worker/*` (not the site pages) and that
  the worker can authenticate using the Service Token from `env.worker.op`.

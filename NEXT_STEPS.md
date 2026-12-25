# Next Steps: Deploying Jane's Pantry to Cloudflare

Your production D1 database (`janes-pantry-db`) and R2 bucket (`janes-pantry-uploads`) are already provisioned, all 4 SQL migrations (`0001`–`0004`) are applied in production, and the `cf` CLI is authenticated.

Follow these steps to bring the site live and lock it down for family.

## 1. Create `WORKER_TOKEN` and deploy the Worker

Generate a strong shared secret outside the repo and run the first deploy:

```bash
umask 077
printf 'WORKER_TOKEN=%s\n' "$(openssl rand -hex 32)" > ~/.config/cloudflare/janes-pantry-worker.env
cd web
npx cf deploy --secrets-file ~/.config/cloudflare/janes-pantry-worker.env
```

This deploys the site right away (Cloudflare will print your live `*.workers.dev` URL). Future deploys only need `cd web && npm run deploy`.

## 2. Attach a custom domain (recommended)

In the Cloudflare Dashboard → **Workers & Pages** → **`janes-pantry`** → **Settings** → **Domains & Routes** → **Add Custom Domain**, attach a family-friendly hostname on a domain you own in Cloudflare (e.g. `pantry.yourdomain.com`). Cloudflare handles DNS and TLS automatically.

## 3. Protect the site with Cloudflare Access

[`infra/access.tf`](infra/access.tf) manages the Access application, family email allowlist, and a Service Token for `janes-pantry-worker`.

1. *(Optional, recommended)* Migrate OpenTofu state to R2 first: create an R2 bucket named `janes-pantry-tfstate` and an R2 API token (Object Read & Write), copy [`infra/backend-r2.hcl.example`](infra/backend-r2.hcl.example) to `infra/backend-r2.hcl`, and run:

   ```bash
   cd infra
   export AWS_ACCESS_KEY_ID="<r2-access-key-id>"
   export AWS_SECRET_ACCESS_KEY="<r2-secret-access-key>"
   tofu init -migrate-state -backend-config=backend-r2.hcl
   ```

   Once `tofu plan` succeeds against R2, delete the local `infra/terraform.tfstate` and `infra/terraform.tfstate.backup` files.

2. Create `infra/terraform.tfvars` (gitignored) from [`infra/terraform.tfvars.example`](infra/terraform.tfvars.example):

   ```hcl
   account_id    = "<your-cloudflare-account-id>"
   site_domain   = "pantry.yourdomain.com"
   family_emails = [
     "you@example.com",
     "family@example.com",
   ]
   ```

3. Apply OpenTofu:

   ```bash
   set -a; . ~/.config/cloudflare/janes-pantry-opentofu.env; set +a
   cd infra
   tofu apply
   ```

4. Append the Access Service Token outputs to your worker env file so the local GPU worker can authenticate past Cloudflare Access:

   ```bash
   {
     printf 'CF_ACCESS_CLIENT_ID=%s\n' "$(tofu output -raw worker_access_client_id)"
     printf 'CF_ACCESS_CLIENT_SECRET=%s\n' "$(tofu output -raw worker_access_client_secret)"
   } >> ~/.config/cloudflare/janes-pantry-worker.env
   ```

*(If you'd rather not use a custom domain yet, you can enable Cloudflare Access on your `*.workers.dev` subdomain directly in the Cloudflare Zero Trust dashboard.)*

## 4. Batch-seed Grandma's existing recipe photos (optional)

From the repository root on your GPU machine:

```bash
set -a; . ~/.config/cloudflare/janes-pantry-opentofu.env; set +a
uv run janes-pantry-seed /path/to/recipe-photos --skip-existing
```

This runs local PaddleOCR-VL, uploads originals (and browser-friendly JPEGs for HEIC/PDFs) to R2, and upserts into production D1 without touching any family edits or comments.

## 5. Run the local OCR worker for new family uploads

Whenever you want queued uploads from `/upload` processed on your GPU:

```bash
set -a; . ~/.config/cloudflare/janes-pantry-worker.env; set +a
uv run janes-pantry-worker --url https://pantry.yourdomain.com
```

Pass `--once` to drain one job on demand (or run it on a systemd user timer instead of polling continuously).

## 6. Smoke test

- Open `https://pantry.yourdomain.com` and confirm Cloudflare Access sends a one-time login code.
- Browse/search a recipe, try Cook Mode + Print, and leave a test comment or edit.
- Upload one photo on `/upload`, watch it appear on `/activity`, and confirm `janes-pantry-worker` claims and transcribes it.

# Cloudflare infrastructure

OpenTofu manages the durable Cloudflare resources for Jane's Pantry:

- `cloudflare_d1_database.pantry` → D1 database `janes-pantry-db`
- `cloudflare_r2_bucket.uploads` → R2 bucket `janes-pantry-uploads`
- Optional Cloudflare Access (`access.tf`, enabled when `site_domain` is set):
  - `cloudflare_zero_trust_access_application.pantry` → protects only `/api/worker/*`
  - `cloudflare_zero_trust_access_service_token.ocr_worker` + `non_identity` policy so
    `janes-pantry-worker` can authenticate cleanly past Cloudflare Access

Family/user sign-in is handled by **Clerk** in the app. Cloudflare Access is **not** the
family login allowlist; it only gates the local OCR worker API (`/api/worker/*`) with a
Service Token.

Worker code/bindings still deploy through `web/cloudflare.config.ts` and `cf deploy`.

## Authentication and variables (no secrets in OpenTofu files)

Do not put `CLOUDFLARE_API_TOKEN`, R2 credentials, or the state encryption passphrase in
`.tf`, `.tfvars`, or this repository. The provider and backend read them from the
environment. In this repo, 1Password can inject them from `infra/.env.op` references:

```bash
cd infra
op run --env-file=.env.op -- tofu plan
```

`infra/.env.op` is safe to commit and should reference 1Password items for:

- `CLOUDFLARE_API_TOKEN` — scoped to the account with D1 Write, R2 Storage Read/Write,
  and Access Apps/Policies/Service Tokens Write
- `TF_VAR_account_id` — Cloudflare account ID (not a secret)
- `TF_VAR_site_domain` — custom hostname, e.g. `pantry.example.com` (not a secret)
- `TF_VAR_state_encryption_passphrase` — state/plan encryption passphrase, at least 16
  characters (secret; keep a backup in 1Password)
- `AWS_ACCESS_KEY_ID` / `AWS_SECRET_ACCESS_KEY` — R2 API credentials for the remote state
  bucket (separate from `CLOUDFLARE_API_TOKEN`)

> **Important:** Set `TF_VAR_site_domain` (or `site_domain` in `terraform.tfvars`) on every
> machine. If it is empty, `local.enable_access` is false, the Access resource counts drop
> to `0`, and a fresh-machine `tofu apply` would try to destroy the Access application,
> policy, and Service Token. `terraform.tfvars` is ignored if you prefer keeping the
> non-secret `account_id`/`site_domain` there.

## Usage

```bash
cd infra
cp backend-r2.hcl.example backend-r2.hcl   # or backend-local.hcl for MinIO
# edit endpoint / account placeholder if needed
op run --env-file=.env.op -- tofu init -backend-config=backend-r2.hcl
op run --env-file=.env.op -- tofu validate
op run --env-file=.env.op -- tofu plan
op run --env-file=.env.op -- tofu apply
```

If 1Password is not configured, export the same `TF_VAR_*` and AWS/Cloudflare
environment variables in your shell before running OpenTofu.

## Remote state backend

`backend.tf` declares the S3-compatible backend. Backend settings live in an ignored
`backend-local.hcl` or `backend-r2.hcl`; credentials stay in environment variables or an
AWS credentials profile outside the repository.

### Local MinIO smoke test

```bash
# 1. Start an S3-compatible server and create bucket janes-pantry-tfstate.
# 2. Copy the example and start using it:
cp backend-local.hcl.example backend-local.hcl

export AWS_ACCESS_KEY_ID=minioadmin
export AWS_SECRET_ACCESS_KEY=minioadmin
tofu init -migrate-state -backend-config=backend-local.hcl
tofu plan
```

### Cloudflare R2

Create an R2 bucket named `janes-pantry-tfstate`, then create an R2 API token with Object
Read & Write for it. Copy `backend-r2.hcl.example` to `backend-r2.hcl`, replace
`<ACCOUNT_ID>`, and migrate the state:

```bash
export AWS_ACCESS_KEY_ID="<r2-access-key-id>"
export AWS_SECRET_ACCESS_KEY="<r2-secret-access-key>"
tofu init -migrate-state -backend-config=backend-r2.hcl
```

Verify the remote state is intact before deleting any local `terraform.tfstate*` files:

```bash
op run --env-file=.env.op -- tofu state list
```

R2 API credentials are separate from the Cloudflare API token used by the provider. Never
commit state files, backend credential values, or API tokens.

## State and plan encryption

OpenTofu `>= 1.8.0` natively encrypts state and plan files using `encryption {}` in
`backend.tf`:

- `key_provider "pbkdf2" "state_passphrase"` derives a key from
  `var.state_encryption_passphrase` (`TF_VAR_state_encryption_passphrase`)
- `method "aes_gcm" "state_method"` encrypts both `state` and `plan` data

The passphrase must be at least 16 characters and must be identical on every machine that
reads/writes this state. Store it in 1Password and inject it via `.env.op`; if it is lost,
the encrypted state cannot be recovered.

### One-time migration from unencrypted state

`backend.tf` includes a temporary fallback on both `state` and `plan`:

```hcl
fallback {
  method = method.unencrypted.migrate
}
```

This lets OpenTofu read the existing unencrypted R2 state and transparently migrate it to
encrypted state:

1. Ensure `TF_VAR_state_encryption_passphrase` (or `.env.op` reference) provides the
   16+ character passphrase, and backend credentials are available.
2. Apply once so OpenTofu writes encrypted state back to R2:

   ```bash
   op run --env-file=.env.op -- tofu apply
   ```

3. Confirm the remote state still lists the expected resources:

   ```bash
   op run --env-file=.env.op -- tofu state list
   ```

4. Once the encrypted state is verified, remove the `fallback` blocks from both `state`
   and `plan` in `backend.tf` (keeping only `method = method.aes_gcm.state_method`), then
   run `tofu validate` and `tofu plan` to confirm everything reads/writes encrypted state
   without the unencrypted fallback.

# Cloudflare infrastructure

OpenTofu manages the durable Cloudflare resources for Jane's Pantry:

- `cloudflare_d1_database.pantry` → D1 database `janes-pantry-db`
- `cloudflare_r2_bucket.uploads` → R2 bucket `janes-pantry-uploads`
- Optional Cloudflare Access (`access.tf`, enabled when `site_domain` is set):
  - `cloudflare_zero_trust_access_application.pantry`
  - `cloudflare_zero_trust_access_policy.family` (family email allowlist)
  - `cloudflare_zero_trust_access_service_token.ocr_worker` + `non_identity` policy so `janes-pantry-worker` can authenticate cleanly past Cloudflare Access

Worker code/bindings still deploy through `web/cloudflare.config.ts` and `cf deploy`.

## Authentication (no keys in OpenTofu)

Do not put `CLOUDFLARE_API_TOKEN` in `.tf`, `.tfvars`, or this repository. The provider reads
it from the environment:

```bash
# Example: load from a local file kept outside the repo.
set -a
. ~/.config/cloudflare/janes-pantry-opentofu.env
set +a

export TF_VAR_account_id="<your-cloudflare-account-id>"
```

The API token is scoped to the account with D1 Write, R2 Storage Read/Write, and Access
Apps and Policies Write. `terraform.tfvars` is ignored if you prefer keeping `account_id`
there; `account_id` is not a secret.

## Usage

```bash
cd infra
cp backend-r2.hcl.example backend-r2.hcl   # or backend-local.hcl for MinIO
# edit endpoint / account placeholder if needed
tofu init -backend-config=backend-r2.hcl
tofu validate
tofu plan
tofu apply
```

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

R2 API credentials are separate from the Cloudflare API token used by the provider. Never
commit state files, backend credential values, or API tokens.

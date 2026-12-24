# Cloudflare infrastructure

OpenTofu manages the durable Cloudflare resources for Jane's Pantry:

- `cloudflare_d1_database.pantry` → D1 database `janes-pantry-db`
- `cloudflare_r2_bucket.uploads` → R2 bucket `janes-pantry-uploads`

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
tofu init
tofu validate
tofu plan
tofu apply
```

The current state is local (`terraform.tfstate`, ignored by Git). Before relying on this
as a long-term setup, add a remote state backend and lock the account ID in your normal
environment setup; never commit state or credentials.

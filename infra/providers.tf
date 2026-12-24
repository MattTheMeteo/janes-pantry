# Authentication is supplied through the environment:
#   CLOUDFLARE_API_TOKEN  - scoped API token, never stored in repo/state
#   TF_VAR_account_id     - Cloudflare account ID
provider "cloudflare" {}

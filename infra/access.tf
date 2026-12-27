# Optional Cloudflare Access Service Token protection for the local OCR worker API.
# Family sign-in is handled by Clerk; Access only gates /api/worker/* when var.site_domain is set.
locals {
  enable_access = trimspace(var.site_domain) != ""
}

resource "cloudflare_zero_trust_access_service_token" "ocr_worker" {
  count      = local.enable_access ? 1 : 0
  account_id = var.account_id
  name       = "janes-pantry-ocr-worker"
  duration   = "8760h"
}

resource "cloudflare_zero_trust_access_policy" "ocr_worker" {
  count      = local.enable_access ? 1 : 0
  account_id = var.account_id
  name       = "Jane's Pantry Local OCR Worker"
  decision   = "non_identity"
  include = [
    {
      service_token = {
        token_id = cloudflare_zero_trust_access_service_token.ocr_worker[0].id
      }
    }
  ]
}

resource "cloudflare_zero_trust_access_application" "pantry" {
  count            = local.enable_access ? 1 : 0
  account_id       = var.account_id
  name             = "Jane's Pantry OCR Worker"
  domain           = "${var.site_domain}/api/worker/*"
  type             = "self_hosted"
  session_duration = "24h"

  destinations = [
    { type = "public", uri = "${var.site_domain}/api/worker/*" },
  ]

  policies = [
    {
      id         = cloudflare_zero_trust_access_policy.ocr_worker[0].id
      precedence = 1
    }
  ]
}

# Optional Cloudflare Access protection for the family recipe site.
# Enabled when var.site_domain is set (e.g. "pantry.example.com").
locals {
  enable_access = trimspace(var.site_domain) != ""
}

resource "cloudflare_zero_trust_access_service_token" "ocr_worker" {
  count      = local.enable_access ? 1 : 0
  account_id = var.account_id
  name       = "janes-pantry-ocr-worker"
  duration   = "8760h"
}

resource "cloudflare_zero_trust_access_policy" "family" {
  count      = local.enable_access && length(var.family_emails) > 0 ? 1 : 0
  account_id = var.account_id
  name       = "Jane's Pantry Family"
  decision   = "allow"
  include = [
    for addr in var.family_emails : {
      email = {
        email = addr
      }
    }
  ]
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
  name             = "Jane's Pantry"
  domain           = var.site_domain
  type             = "self_hosted"
  session_duration = "720h"

  policies = concat(
    length(cloudflare_zero_trust_access_policy.family) > 0 ? [
      {
        id         = cloudflare_zero_trust_access_policy.family[0].id
        precedence = 1
      }
    ] : [],
    [
      {
        id         = cloudflare_zero_trust_access_policy.ocr_worker[0].id
        precedence = 2
      }
    ]
  )
}

variable "account_id" {
  description = "Cloudflare account ID that owns the pantry resources"
  type        = string
}

variable "site_domain" {
  description = "Optional custom hostname for Cloudflare Access protection (e.g. pantry.example.com). Leave empty to skip Access resources."
  type        = string
  default     = ""
}

variable "family_emails" {
  description = "Email addresses allowed to access Jane's Pantry through Cloudflare Access"
  type        = list(string)
  default     = []
}

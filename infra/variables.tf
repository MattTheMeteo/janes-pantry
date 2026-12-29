variable "account_id" {
  description = "Cloudflare account ID that owns the pantry resources"
  type        = string
}

variable "site_domain" {
  description = "Optional custom hostname for Cloudflare Access protection (e.g. pantry.example.com). Leave empty to skip Access resources."
  type        = string
  default     = ""
}

variable "state_encryption_passphrase" {
  description = "Passphrase used to encrypt OpenTofu state and plan files. Provide via TF_VAR_state_encryption_passphrase (e.g. from 1Password); must be at least 16 characters."
  type        = string
  sensitive   = true
  default     = ""
}

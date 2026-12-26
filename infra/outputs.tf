output "d1_database_id" {
  description = "D1 database ID for janes-pantry-db"
  value       = cloudflare_d1_database.pantry.id
}

output "d1_database_name" {
  description = "D1 database name"
  value       = cloudflare_d1_database.pantry.name
}

output "r2_bucket_name" {
  description = "R2 bucket name for uploaded originals"
  value       = cloudflare_r2_bucket.uploads.name
}

output "access_application_aud" {
  description = "Cloudflare Access application AUD tag for JWT verification"
  value       = try(cloudflare_zero_trust_access_application.pantry[0].aud, null)
}

output "worker_access_client_id" {
  description = "Cloudflare Access Service Token Client ID for janes-pantry-worker"
  value       = try(cloudflare_zero_trust_access_service_token.ocr_worker[0].client_id, null)
}

output "worker_access_client_secret" {
  description = "Cloudflare Access Service Token Client Secret for janes-pantry-worker"
  value       = try(cloudflare_zero_trust_access_service_token.ocr_worker[0].client_secret, null)
  sensitive   = true
}

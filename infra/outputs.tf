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

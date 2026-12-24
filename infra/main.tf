resource "cloudflare_d1_database" "pantry" {
  account_id       = var.account_id
  name             = "janes-pantry-db"
  read_replication = { mode = "disabled" }

  lifecycle {
    prevent_destroy = true
  }
}

resource "cloudflare_r2_bucket" "uploads" {
  account_id = var.account_id
  name       = "janes-pantry-uploads"
  location   = "ENAM"

  lifecycle {
    prevent_destroy = true
  }
}

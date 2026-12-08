resource "google_service_account" "app" {
  for_each     = local.roles
  account_id   = "${local.name}-${each.key}"
  display_name = "${local.name} ${each.key}"
}
resource "google_storage_bucket" "code" {
  name                        = "${var.project}-${local.name}"
  location                    = var.region
  uniform_bucket_level_access = true
  public_access_prevention    = "enforced"
  soft_delete_policy { retention_duration_seconds = 0 }
  labels = { homework = "hw10" }
}
resource "google_storage_bucket_object" "code" {
  for_each       = local.files
  bucket         = google_storage_bucket.code.name
  name           = each.key
  source         = "${path.module}/app/${each.key}"
  source_md5hash = filemd5("${path.module}/app/${each.key}")
}
resource "google_storage_bucket_iam_member" "code_read" {
  for_each = local.roles
  bucket   = google_storage_bucket.code.name
  role     = "roles/storage.objectViewer"
  member   = "serviceAccount:${google_service_account.app[each.key].email}"
}
resource "google_storage_bucket_iam_member" "files_read" {
  bucket = var.source_bucket
  role   = "roles/storage.objectViewer"
  member = "serviceAccount:${google_service_account.app["web"].email}"
  condition {
    title      = "${local.name}-data"
    expression = "resource.name.startsWith('projects/_/buckets/${var.source_bucket}/objects/data/')"
  }
}
resource "google_project_iam_member" "web_roles" {
  for_each = toset(["roles/logging.logWriter", "roles/cloudsql.client"])
  project  = var.project
  role     = each.key
  member   = "serviceAccount:${google_service_account.app["web"].email}"
}
resource "google_pubsub_topic" "denied" { name = "${local.name}-denied" }
resource "google_pubsub_subscription" "listener" {
  name  = "${local.name}-sub"
  topic = google_pubsub_topic.denied.id
}
resource "google_pubsub_topic_iam_member" "publish" {
  topic  = google_pubsub_topic.denied.name
  role   = "roles/pubsub.publisher"
  member = "serviceAccount:${google_service_account.app["web"].email}"
}
resource "google_pubsub_subscription_iam_member" "receive" {
  subscription = google_pubsub_subscription.listener.name
  role         = "roles/pubsub.subscriber"
  member       = "serviceAccount:${google_service_account.app["listener"].email}"
}
resource "google_sql_database_instance" "db" {
  name                = "${local.name}-sql"
  region              = var.region
  database_version    = "MYSQL_8_0"
  deletion_protection = false
  settings {
    tier              = "db-f1-micro"
    edition           = "ENTERPRISE"
    disk_size         = 10
    disk_autoresize   = false
    availability_type = "ZONAL"
    user_labels       = { homework = "hw10" }
    ip_configuration {
      ipv4_enabled = true
    }
    backup_configuration {
      enabled            = false
      binary_log_enabled = false
    }
  }
}
resource "google_sql_database" "app" {
  name     = "hw10"
  instance = google_sql_database_instance.db.name
}
resource "random_password" "db" {
  length  = 32
  special = false
}
resource "google_sql_user" "app" {
  name     = "hw10app"
  instance = google_sql_database_instance.db.name
  password = random_password.db.result
}
resource "google_secret_manager_secret" "db" {
  secret_id = "${local.name}-db"
  replication {
    auto {}
  }
}
resource "google_secret_manager_secret_version" "db" {
  secret      = google_secret_manager_secret.db.id
  secret_data = random_password.db.result
}
resource "google_secret_manager_secret_iam_member" "db" {
  secret_id = google_secret_manager_secret.db.id
  role      = "roles/secretmanager.secretAccessor"
  member    = "serviceAccount:${google_service_account.app["web"].email}"
}

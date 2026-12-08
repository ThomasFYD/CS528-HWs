locals {
  machines = {
    web-a    = { role = "web", zone = local.zones.a }
    web-b    = { role = "web", zone = local.zones.b }
    listener = { role = "listener", zone = local.zones.a }
  }
}
resource "google_compute_instance" "vm" {
  for_each     = local.machines
  name         = "${local.name}-${each.key}"
  zone         = each.value.zone
  machine_type = "e2-small"
  tags         = ["${local.name}-vm", "${local.name}-${each.value.role}"]
  labels       = { homework = "hw10", role = each.value.role }
  boot_disk {
    auto_delete = true
    initialize_params {
      image = "ubuntu-os-cloud/ubuntu-2404-lts-amd64"
      size  = 12
      type  = "pd-standard"
    }
  }
  network_interface {
    subnetwork = google_compute_subnetwork.subnet.id
    access_config {
      nat_ip = each.key == "listener" ? google_compute_address.client.address : null
    }
  }
  service_account {
    email  = google_service_account.app[each.value.role].email
    scopes = ["cloud-platform"]
  }
  metadata_startup_script = templatefile("${path.module}/startup.sh.tftpl", {
    role          = each.value.role
    project       = var.project
    bucket        = var.source_bucket
    code_bucket   = google_storage_bucket.code.name
    topic         = google_pubsub_topic.denied.name
    subscription  = google_pubsub_subscription.listener.name
    connection    = google_sql_database_instance.db.connection_name
    secret        = google_secret_manager_secret.db.secret_id
    log_name      = "${local.name}-web"
    code_revision = sha256(join("", [for f in sort(tolist(local.files)) : filesha256("${path.module}/app/${f}")]))
  })
  depends_on = [google_storage_bucket_object.code, google_storage_bucket_iam_member.code_read,
    google_storage_bucket_iam_member.files_read, google_project_iam_member.web_roles,
    google_pubsub_topic_iam_member.publish, google_pubsub_subscription_iam_member.receive,
    google_secret_manager_secret_version.db, google_secret_manager_secret_iam_member.db,
  google_sql_database.app, google_sql_user.app]
}
output "run" {
  value = {
    project     = var.project
    prefix      = local.name
    region      = var.region
    zones       = local.zones
    ip          = google_compute_address.lb.address
    bucket      = var.source_bucket
    code_bucket = google_storage_bucket.code.name
    vms         = { for k, v in google_compute_instance.vm : k => v.name }
  }
}

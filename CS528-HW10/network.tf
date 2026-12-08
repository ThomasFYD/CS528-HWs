resource "google_compute_network" "net" {
  name                    = "${local.name}-net"
  auto_create_subnetworks = false
}
resource "google_compute_subnetwork" "subnet" {
  name          = "${local.name}-subnet"
  ip_cidr_range = "10.84.0.0/24"
  network       = google_compute_network.net.id
  region        = var.region
}
resource "google_compute_address" "client" { name = "${local.name}-client" }
resource "google_compute_address" "lb" { name = "${local.name}-lb" }
resource "google_compute_firewall" "ssh" {
  name          = "${local.name}-iap"
  network       = google_compute_network.net.id
  source_ranges = ["35.235.240.0/20"]
  target_tags   = ["${local.name}-vm"]
  allow {
    protocol = "tcp"
    ports    = ["22"]
  }
}
resource "google_compute_firewall" "http" {
  name          = "${local.name}-http"
  network       = google_compute_network.net.id
  source_ranges = ["35.191.0.0/16", "209.85.152.0/22", "209.85.204.0/22", "130.211.0.0/22", google_compute_subnetwork.subnet.ip_cidr_range, "${google_compute_address.client.address}/32"]
  target_tags   = ["${local.name}-web"]
  allow {
    protocol = "tcp"
    ports    = ["8080"]
  }
}
resource "google_compute_region_health_check" "web" {
  name                = "${local.name}-health"
  check_interval_sec  = 2
  timeout_sec         = 1
  healthy_threshold   = 2
  unhealthy_threshold = 2
  http_health_check {
    port         = 8080
    request_path = "/healthz"
  }
}
resource "google_compute_instance_group" "web" {
  for_each  = local.zones
  name      = "${local.name}-ig-${each.key}"
  zone      = each.value
  instances = [google_compute_instance.vm["web-${each.key}"].self_link]
}
resource "google_compute_region_backend_service" "web" {
  name                  = "${local.name}-backends"
  load_balancing_scheme = "EXTERNAL"
  protocol              = "TCP"
  session_affinity      = "NONE"
  health_checks         = [google_compute_region_health_check.web.id]
  dynamic "backend" {
    for_each = google_compute_instance_group.web
    content {
      group          = backend.value.self_link
      balancing_mode = "CONNECTION"
    }
  }
}
resource "google_compute_forwarding_rule" "web" {
  name                  = "${local.name}-forward"
  load_balancing_scheme = "EXTERNAL"
  ip_protocol           = "TCP"
  ports                 = ["8080"]
  ip_address            = google_compute_address.lb.address
  backend_service       = google_compute_region_backend_service.web.id
}

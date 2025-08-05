# nsx_transport_node/main.tf
terraform {
  required_providers {
    nsxt = {
      source  = "vmware/nsxt"
      version = ">= 3.2.0"
    }
  }
}

provider "nsxt" {
  host                 = var.nsx_manager
  username             = var.nsx_user
  password             = var.nsx_pass
  allow_unverified_ssl = true
}

resource "nsxt_transport_node" "esxi_host" {
  display_name = "tn-${var.esxi_host_ip}"
  node_id      = var.esxi_host_ip
  ip_addresses = [var.esxi_host_ip]

  host_switch {
    host_switch_name  = "nsx-vds"
    host_switch_mode  = "STANDARD"
    transport_zone_id = var.transport_zone_id
  }
}

output "nsx_transport_node_id" {
  value = nsxt_transport_node.esxi_host.id
}

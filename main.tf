# main_clean_terraform/main.tf
provider "oci" {
  tenancy_ocid     = var.tenancy_ocid
  user_ocid        = var.user_ocid
  fingerprint      = var.fingerprint
  private_key_path = var.private_key_path
  region           = var.region
}

resource "oci_ocvs_esxi_host" "esxi_host" {
  count                 = var.number_of_hosts
  sddc_id               = var.sddc_id
  availability_domain   = var.availability_domain
  billing_donor_host_id = var.billing_donor_host_id
  display_name          = "esxi-host-${count.index + 1}"
}

output "esxi_host_ip" {
  value = oci_ocvs_esxi_host.esxi_host[0].vmware_esxi_hostname
}

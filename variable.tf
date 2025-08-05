variable "tenancy_ocid" {}
variable "user_ocid" {}
variable "fingerprint" {}
variable "private_key_path" {}
variable "region" {}
variable "ad" {}
variable "compartment_ocid" {}
variable "subnet_id" {}
variable "shape" {
  default = "BM.Standard.E3.128" # select  physical host
}
variable "oci_ocvs_esxi_host" {
  default = "esxi_host"
}
variable "hostname_label" {
  default = "esxi01"
}
variable "image_ocid" {}
variable "ssh_public_key_path" {}
variable "number_of_hosts" {
  default = "1"
}
variable "sddc_id" {}

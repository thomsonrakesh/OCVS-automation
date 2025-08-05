# config.py
from dotenv import load_dotenv
import os

load_dotenv()

CONFIG = {
    # OCVS SDDC Configuration
    "OCVS_SDDC_ID": os.getenv("OCVS_SDDC_ID"),
    "AVAILABILITY_DOMAIN": os.getenv("AVAILABILITY_DOMAIN"),
    "NUMBER_OF_HOSTS": int(os.getenv("NUMBER_OF_HOSTS", 1)),
    "BILLING_DONOR_HOST_ID": os.getenv("BILLING_DONOR_HOST_ID"),  # optional

    # vCenter Credentials
    "VCENTER_IP": os.getenv("VCENTER_IP"),
    "VCENTER_USER": os.getenv("VCENTER_USER"),
    "VCENTER_PASS": os.getenv("VCENTER_PASS"),
    "DATACENTER_NAME": os.getenv("DATACENTER_NAME"),

    # NSX-T Manager Configuration
    "NSX_MANAGER": os.getenv("NSX_MANAGER"),
    "NSX_USER": os.getenv("NSX_USER"),
    "NSX_PASS": os.getenv("NSX_PASS"),
    "TRANSPORT_ZONE_ID": os.getenv("TRANSPORT_ZONE_ID"),

    # Terraform Path
    "TERRAFORM_PATH": os.getenv("TERRAFORM_PATH", "./terraform"),

    # ESXi Credentials
    "ESXI_USER": os.getenv("ESXI_USER"),
    "ESXI_PASS": os.getenv("ESXI_PASS"),

    # Block Volume for iSCSI
    "OCI_VOLUME_ID": os.getenv("OCI_VOLUME_ID"),

    # Optional OCI Monitoring Access
    "OCI_COMPARTMENT_ID": os.getenv("OCI_COMPARTMENT_ID"),

    # DVS information
    "CLUSTER_NAME": os.getenv("Cluster-1"),
    "DVS_NAME": os.getenv("dvSwitch1"),
    "UPLINK_VMNIC0": os.getenv("uplink-1"),
    "UPLINK_VMNIC1": os.getenv("uplink-2"),
    "PG_MANAGEMENT": os.getenv("Management-Network"),
    "PG_VMOTION": os.getenv("vMotion"),
    "PG_VSAN": os.getenv("vSAN"),
    "PG_REPLICATION": os.getenv("Replication"),
    "PG_PROVISIONING": os.getenv("Provisioning"),
    "ISCSI_TARGET_IPS": os.getenv([""]),
    ...
}

}

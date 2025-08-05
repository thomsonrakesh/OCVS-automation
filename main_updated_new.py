import time
import subprocess
import json
import oci
import ssl
import requests.auth
import os
from pyVim.connect import SmartConnect
from pyVmomi import vim
from requests.auth import HTTPBasicAuth
from config import CONFIG

def is_cpu_high(threshold=70):
    config = oci.config.from_file()
    monitoring = oci.monitoring.MonitoringClient(config)
    end = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    start = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() - 300))
    query = f"CpuUtilization[1m].mean() > {threshold}"
    details = oci.monitoring.models.SummarizeMetricsDataDetails(
        namespace="oci_computeagent", query=query, start_time=start, end_time=end, resource_group="default",
    )
    data = monitoring.summarize_metrics_data(CONFIG["OCI_COMPARTMENT_ID"], details)
    points = data.data[0].aggregated_datapoints if data.data else []
    for point in points:
        if point.value > threshold:
            print(f"CPU is high: {point.value}%")
            return True
    print("CPU is normal.")
    return False

def deploy_host():
    subprocess.run(["terraform", "init"], cwd=CONFIG["TERRAFORM_PATH"])
    subprocess.run(["terraform", "apply", "-auto-approve"], cwd=CONFIG["TERRAFORM_PATH"])

def get_host_ip():
    try:
        result = subprocess.run(["terraform", "output", "-json"], capture_output=True, text=True, cwd=CONFIG["TERRAFORM_PATH"])
        output = json.loads(result.stdout)
        return output["esxi_host_ip"]["value"]
    except Exception as e:
        print(f"Error getting IP: {e}")
        return None

def get_iscsi_ip():
    block = oci.core.BlockstorageClient(oci.config.from_file())
    vol = block.get_volume(CONFIG["OCI_VOLUME_ID"]).data
    return vol.iqn, vol.iscsi_login_state

def wait_for_task(task):
    while task.info.state not in ["success", "error"]:
        time.sleep(2)
    if task.info.state == "error":
        raise Exception(task.info.error.msg)

def get_dvs_name(content):
    env_name = os.getenv("OCVS_DVS_NAME")
    if env_name:
        print(f"Using DVS from environment: {env_name}")
        return env_name
    dvs_list = [n.name for n in content.networkFolder.childEntity if isinstance(n, vim.DistributedVirtualSwitch)]
    if dvs_list:
        print(f"Auto-discovered DVS: {dvs_list[0]}")
        return dvs_list[0]
    raise RuntimeError("No Distributed Virtual Switch found in vCenter.")

def setup_vcenter(ip):
    context = ssl._create_unverified_context()
    si = SmartConnect(host=CONFIG["VCENTER_IP"], user=CONFIG["VCENTER_USER"], pwd=CONFIG["VCENTER_PASS"], sslContext=context)
    content = si.RetrieveContent()
    datacenter = [d for d in content.rootFolder.childEntity if d.name == CONFIG["DATACENTER_NAME"]][0]
    cluster = [c for c in datacenter.hostFolder.childEntity if c.name == CONFIG["CLUSTER_NAME"]][0]

    spec = vim.host.ConnectSpec(hostName=ip, userName=CONFIG["ESXI_USER"], password=CONFIG["ESXI_PASS"])
    task = cluster.AddHost_Task(spec=spec, asConnected=True, force=True)
    wait_for_task(task)

    host = task.info.result
    assign_license(content.licenseManager, host)
    set_lockdown_mode(host)

    wait_for_task(host.EnterMaintenanceMode_Task(timeout=300))
    dvs_name = get_dvs_name(content)
    add_host_to_dvs(content, host, dvs_name)
    configure_vmkernel_adapters(host)
    configure_nsx(ip)
    configure_iscsi(ip)
    validate_datastore(content, host)
    wait_for_task(host.ExitMaintenanceMode_Task(timeout=300))
    print("Host setup complete.")

def assign_license(license_manager, host):
    for lic in license_manager.licenseAssignmentManager.QueryAssignedLicenses(None):
        if lic.assignedEntityId == "":
            license_manager.licenseAssignmentManager.UpdateAssignedLicense(
                entity=host._moId, licenseKey=lic.licenseKey, entityDisplayName=host.name
            )
            print("License assigned.")
            return

def set_lockdown_mode(host):
    host.configManager.securityManager.ChangeLockdownMode(mode="lockdownNormal")
    print("Lockdown mode set to normal.")

def add_host_to_dvs(content, host, dvs_name):
    dvs = [n for n in content.networkFolder.childEntity if isinstance(n, vim.DistributedVirtualSwitch) and n.name == dvs_name][0]
    config_spec = vim.dvs.HostMember.ConfigSpec(
        operation="add",
        host=host,
        backing=vim.dvs.HostMember.PnicBacking(pnicSpec=[
            vim.dvs.HostMember.PnicSpec(pnicDevice="vmnic0", uplinkPortKey=None, uplinkPortgroupKey=CONFIG["UPLINK_VMNIC0"]),
            vim.dvs.HostMember.PnicSpec(pnicDevice="vmnic1", uplinkPortKey=None, uplinkPortgroupKey=CONFIG["UPLINK_VMNIC1"])
        ])
    )
    task = dvs.AddHost_Task([config_spec])
    wait_for_task(task)
    print(f"Host added to DVS: {dvs_name}")

def configure_vmkernel_adapters(host):
    vnic_manager = host.configManager.virtualNicManager
    port_groups = {
        "vmk0": CONFIG["PG_MANAGEMENT"],
        "vmk1": CONFIG["PG_VMOTION"],
        "vmk2": CONFIG["PG_VSAN"],
        "vmk3": CONFIG["PG_REPLICATION"],
        "vmk4": CONFIG["PG_PROVISIONING"]
    }

    for vmk, pg in port_groups.items():
        vnic_manager.SelectVnicForNicType(nicType=vmk, device=pg)
        print(f"{vmk} assigned to {pg}")

def configure_nsx(ip):
    url = f"https://{CONFIG['NSX_MANAGER']}/api/v1/transport-nodes"
    headers = {"Content-Type": "application/json"}
    auth = HTTPBasicAuth(CONFIG["NSX_USER"], CONFIG["NSX_PASS"])

    payload = {
        "display_name": f"tn-{ip}",
        "node_id": ip,
        "ip_addresses": [ip],
        "resource_type": "TransportNode",
        "transport_zone_endpoints": [{"transport_zone_id": CONFIG["TRANSPORT_ZONE_ID"], "transport_zone_profile_ids": []}],
        "host_switch_spec": {
            "host_switches": [{
                "host_switch_name": "nsx-vds",
                "host_switch_type": "VDS",
                "host_switch_mode": "STANDARD",
                "uplinks": [],
                "pnics": []
            }]
        }
    }

    response = requests.post(url, json=payload, headers=headers, auth=auth, verify=False)
    if response.status_code == 200:
        print("NSX configured successfully.")
    else:
        print("NSX configuration failed:", response.status_code)

    def configure_iscsi(ip):
    iqn, iscsi_ip = get_iscsi_ip()
    for target_ip in CONFIG["ISCSI_TARGET_IPS"]:
        cmd = f"sshpass -p '{CONFIG['ESXI_PASS']}' ssh -o StrictHostKeyChecking=no {CONFIG['ESXI_USER']}@{ip} 'esxcli iscsi adapter discovery sendtarget add -a {target_ip} -p 3260'"
        subprocess.run(cmd, shell=True)
    cmd_rescan = f"sshpass -p '{CONFIG['ESXI_PASS']}' ssh -o StrictHostKeyChecking=no {CONFIG['ESXI_USER']}@{ip} 'esxcli storage core adapter rescan --all'"
    subprocess.run(cmd_rescan, shell=True)
    print("iSCSI targets configured and rescanned.")

def validate_datastore(content, host):
    view_manager = content.viewManager
    datastore_view = view_manager.CreateContainerView(content.rootFolder, [vim.Datastore], True)
    datastores = [ds for ds in datastore_view.view if host in ds.host]
    if datastores:
        print("Datastores mounted:", [ds.name for ds in datastores])
    else:
        print("No datastores found.")
    datastore_view.Destroy()

if __name__ == "__main__":
    print("Checking CPU...")
    while not is_cpu_high():
        time.sleep(60)

    print("Deploying host...")
    deploy_host()

    print("Waiting for IP...")
    esxi_ip = None
    while not esxi_ip:
        time.sleep(30)
        esxi_ip = get_host_ip()

    print(f"ESXi IP: {esxi_ip}")
    setup_vcenter(esxi_ip)

def attach_volume():
    print("Attaching volume (functionality to be implemented).")
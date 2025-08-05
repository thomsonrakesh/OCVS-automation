import time
import subprocess
import json
import oci
import ssl
import requests
from pyVim.connect import SmartConnect
from pyVmomi import vim
from requests.auth import HTTPBasicAuth
from config import CONFIG

# Step 1: Check CPU usage
def is_cpu_high(threshold=70):
    config = oci.config.from_file()
    monitoring = oci.monitoring.MonitoringClient(config)
    end = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    start = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() - 300))

    query = f"CpuUtilization[1m].mean() > {70%}"
    details = oci.monitoring.models.SummarizeMetricsDataDetails(
        namespace="oci_computeagent",
        query=query,
        start_time=start,
        end_time=end,
        resource_group="default",
    )

    data = monitoring.summarize_metrics_data(CONFIG["OCI_COMPARTMENT_ID"], details)
    points = data.data[0].aggregated_datapoints if data.data else []
    for point in points:
        if point.value > threshold:
            print(f"CPU is high: {point.value}%")
            return True
    print("CPU is normal.")
    return False

# Step 2: Run Terraform to deploy host
def deploy_host():
    subprocess.run(["terraform", "init"], cwd=CONFIG["TERRAFORM_PATH"])
    subprocess.run(["terraform", "apply", "-auto-approve"], cwd=CONFIG["TERRAFORM_PATH"])

# Step 3: Get IP from Terraform output
def get_host_ip():
    try:
        result = subprocess.run(["terraform", "output", "-json"], capture_output=True, text=True, cwd=CONFIG["TERRAFORM_PATH"])
        output = json.loads(result.stdout)
        return output["esxi_host_ip"]["value"]
    except Exception as e:
        print(f"Error getting IP: {e}")
        return None

# Step 4: Attach volume
def attach_volume():
    try:
        compute = oci.core.ComputeClient(oci.config.from_file())
        details = oci.core.models.AttachParavirtualizedVolumeDetails(
            instance_id=CONFIG["OCI_INSTANCE_ID"],
            volume_id=CONFIG["OCI_VOLUME_ID"],
            is_shareable=True,
            type="paravirtualized"
        )
        compute.attach_volume(details)
        print("Volume attached.")
    except Exception as e:
        print(f"Failed to attach volume: {e}")

# Step 5: Get iSCSI IP
def get_iscsi_ip():
    block = oci.core.BlockstorageClient(oci.config.from_file())
    vol = block.get_volume(CONFIG["OCI_VOLUME_ID"]).data
    return vol.iqn, vol.iscsi_login_state

# Step 6: Connect to vCenter and add host
def setup_vcenter(ip):
    context = ssl._create_unverified_context()
    si = SmartConnect(host=CONFIG["VCENTER_IP"], user=CONFIG["VCENTER_USER"], pwd=CONFIG["VCENTER_PASS"], sslContext=context)
    dc = [d for d in si.content.rootFolder.childEntity if d.name == CONFIG["DATACENTER_NAME"]][0]

    spec = vim.host.ConnectSpec(hostName=ip, userName=CONFIG["ESXI_USER"], password=CONFIG["ESXI_PASS"])
    task = dc.hostFolder.AddStandaloneHost_Task(spec=spec, addConnected=True)
    wait_for_task(task)

    host = task.info.result
    wait_for_task(host.EnterMaintenanceMode_Task(timeout=300))

    print("Configuring NSX...")
    configure_nsx(ip)

    print("Adding iSCSI target...")
    configure_iscsi(ip)

    wait_for_task(host.ExitMaintenanceMode_Task(timeout=300))
    print("Host setup complete.")

# Wait helper
def wait_for_task(task):
    while task.info.state not in ["success", "error"]:
        time.sleep(2)

# Configure NSX Transport Node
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
    print("NSX response:", response.status_code)

# Add iSCSI discovery
def configure_iscsi(ip):
    iqn, iscsi_ip = get_iscsi_ip()
    cmd = f"sshpass -p '{CONFIG['ESXI_PASS']}' ssh -o StrictHostKeyChecking=no {CONFIG['ESXI_USER']}@{ip} \"esxcli iscsi adapter discovery sendtarget add -a {iscsi_ip} -p 3260\""
    subprocess.run(cmd, shell=True)

# MAIN ENTRY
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
    attach_volume()
    setup_vcenter(esxi_ip)

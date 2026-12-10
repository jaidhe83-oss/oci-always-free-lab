# Episode 6: a free network + an Always Free Arm VM,
# SSH open ONLY to my IP. Everything in compartment en-lab.
#   python 14_vm_lab.py net-up       VCN, internet gateway,
#                                    route, security list, subnet
#   python 14_vm_lab.py vm-up        Arm VM (A1.Flex), Oracle Linux 9
#   python 14_vm_lab.py show         what exists, and its state
#   python 14_vm_lab.py ssh "cmd"    run a command on the VM
#   python 14_vm_lab.py port 1521    can my PC reach this port?
#   python 14_vm_lab.py allow 1521   open a port for MY IP only
#   python 14_vm_lab.py db           connect from my PC to FREEPDB1
#   python 14_vm_lab.py vm-down      terminate VM + boot volume
#   python 14_vm_lab.py net-down     delete the network
import json, os, re, socket, subprocess, sys, time, urllib.request
from pathlib import Path
import oci

cfg = oci.config.from_file()
idn = oci.identity.IdentityClient(cfg)
vn = oci.core.VirtualNetworkClient(cfg)
cc = oci.core.ComputeClient(cfg)
LAB = [c for c in idn.list_compartments(cfg["tenancy"]).data
       if c.name == "en-lab" and c.lifecycle_state == "ACTIVE"][0].id
KEY = Path(__file__).resolve().parent.parent / "keys" / "lab_vm"
STATE = Path("vm_state.json")      # VM public IP, kept locally
OCPUS = int(os.environ.get("VM_OCPUS", 2))   # account free A1 limit:
MEM_GB = int(os.environ.get("VM_MEM_GB", 12))  # 2 OCPU / 12 GB
MYIP = urllib.request.urlopen(
    "https://checkip.amazonaws.com").read().decode().strip()


def mask(text):
    text = text.replace(MYIP, "<my-ip>")
    if STATE.exists():
        text = text.replace(json.loads(STATE.read_text())["ip"],
                            "<vm-ip>")
    text = re.sub(r"ocid1\.[a-z0-9.\-]+", "<ocid>", text)
    return re.sub(r"\b[a-z]{2}-[a-z]+-\d\b", "<region>", text)


def find(kind, name):
    lister = {"vcn": vn.list_vcns, "igw": vn.list_internet_gateways,
              "sl": vn.list_security_lists, "subnet": vn.list_subnets,
              "vm": cc.list_instances}[kind]
    for r in lister(LAB).data:
        state = r.lifecycle_state
        if r.display_name == name and state not in (
                "TERMINATED", "TERMINATING"):
            return r
    return None


def wait(get, rid, state):
    oci.wait_until(get.__self__, get(rid), "lifecycle_state", state,
                   max_wait_seconds=1800,
                   succeed_on_not_found=(state == "TERMINATED"))


def rules(ports):
    # ingress: only from MY IP, only these TCP ports
    return [oci.core.models.IngressSecurityRule(
        protocol="6", source=MYIP + "/32",
        tcp_options=oci.core.models.TcpOptions(
            destination_port_range=oci.core.models.PortRange(
                min=p, max=p))) for p in ports]


def net_up():
    t0 = time.time()
    m = oci.core.models
    vcn = vn.create_vcn(m.CreateVcnDetails(
        compartment_id=LAB, cidr_blocks=["10.0.0.0/16"],
        display_name="lab-vcn", dns_label="labvcn")).data
    wait(vn.get_vcn, vcn.id, "AVAILABLE")
    igw = vn.create_internet_gateway(m.CreateInternetGatewayDetails(
        compartment_id=LAB, vcn_id=vcn.id, is_enabled=True,
        display_name="lab-igw")).data
    wait(vn.get_internet_gateway, igw.id, "AVAILABLE")
    vn.update_route_table(vcn.default_route_table_id,
        m.UpdateRouteTableDetails(route_rules=[m.RouteRule(
            destination="0.0.0.0/0", destination_type="CIDR_BLOCK",
            network_entity_id=igw.id)]))
    sl = vn.create_security_list(m.CreateSecurityListDetails(
        compartment_id=LAB, vcn_id=vcn.id,
        display_name="lab-ssh-my-ip-only",
        ingress_security_rules=rules([22]),
        egress_security_rules=[m.EgressSecurityRule(
            protocol="all", destination="0.0.0.0/0")])).data
    sub = vn.create_subnet(m.CreateSubnetDetails(
        compartment_id=LAB, vcn_id=vcn.id, cidr_block="10.0.1.0/24",
        display_name="lab-public", dns_label="pub",
        security_list_ids=[sl.id],
        route_table_id=vcn.default_route_table_id)).data
    wait(vn.get_subnet, sub.id, "AVAILABLE")
    print(f"network up in {time.time() - t0:.0f} s:",
          "lab-vcn 10.0.0.0/16, lab-igw, route 0.0.0.0/0 -> igw,",
          "lab-public 10.0.1.0/24, ingress: tcp 22 from <my-ip>/32")


def vm_up():
    m = oci.core.models
    if not KEY.exists():
        KEY.parent.mkdir(exist_ok=True)
        subprocess.run(["ssh-keygen", "-t", "ed25519", "-N", "",
                        "-q", "-f", str(KEY)], check=True)
    img = cc.list_images(cfg["tenancy"],
        operating_system="Oracle Linux", operating_system_version="9",
        shape="VM.Standard.A1.Flex", sort_by="TIMECREATED",
        sort_order="DESC").data[0]
    ad = idn.list_availability_domains(cfg["tenancy"]).data[0].name
    sub = find("subnet", "lab-public")
    t0 = time.time()
    try:
        vm = cc.launch_instance(m.LaunchInstanceDetails(
            compartment_id=LAB, availability_domain=ad,
            fault_domain=os.environ.get("VM_FD") or None,
            display_name="lab-arm-vm", shape="VM.Standard.A1.Flex",
            shape_config=m.LaunchInstanceShapeConfigDetails(
                ocpus=OCPUS, memory_in_gbs=MEM_GB),
            source_details=m.InstanceSourceViaImageDetails(
                image_id=img.id, boot_volume_size_in_gbs=50),
            create_vnic_details=m.CreateVnicDetails(
                subnet_id=sub.id, assign_public_ip=True),
            metadata={"ssh_authorized_keys":
                      KEY.with_suffix(".pub").read_text()})).data
    except oci.exceptions.ServiceError as e:
        print("LAUNCH REFUSED:", e.status, e.code)
        print(" ", mask(e.message))
        return
    wait(cc.get_instance, vm.id, "RUNNING")
    att = cc.list_vnic_attachments(LAB, instance_id=vm.id).data[0]
    ip = vn.get_vnic(att.vnic_id).data.public_ip
    STATE.write_text(json.dumps({"ip": ip}))
    print(f"VM RUNNING in {time.time() - t0:.0f} s:",
          f"{img.display_name}, A1.Flex {OCPUS} OCPU / {MEM_GB} GB,",
          "public IP <vm-ip>")


def show():
    for kind, name in (("vcn", "lab-vcn"), ("igw", "lab-igw"),
                       ("sl", "lab-ssh-my-ip-only"),
                       ("subnet", "lab-public"), ("vm", "lab-arm-vm")):
        r = find(kind, name)
        print(f"{name:20}", r.lifecycle_state if r else "-")
    sl = find("sl", "lab-ssh-my-ip-only")
    if sl:
        for r in sl.ingress_security_rules:
            p = r.tcp_options.destination_port_range
            print(" ingress tcp", p.min, "from", mask(r.source))


def ssh(cmd):
    ip = json.loads(STATE.read_text())["ip"]
    r = subprocess.run(["ssh", "-i", str(KEY), "-o", "BatchMode=yes",
                        "-o", "ConnectTimeout=15",
                        "-o", "StrictHostKeyChecking=accept-new",
                        "opc@" + ip, cmd],
                       capture_output=True, text=True)
    print(mask((r.stdout + r.stderr).rstrip()))
    print("exit code:", r.returncode)


def port(p):
    ip = json.loads(STATE.read_text())["ip"]
    t0 = time.time()
    try:
        socket.create_connection((ip, p), timeout=10).close()
        print(f"port {p}: OPEN ({time.time() - t0:.1f} s)")
    except socket.timeout:
        print(f"port {p}: no answer (blocked, {time.time() - t0:.0f} s)")
    except ConnectionRefusedError:
        print(f"port {p}: REFUSED by the VM (reached it, nothing "
              f"listening or OS firewall)")


def db():
    # connect from MY PC to the 26ai Free PDB on the VM (thin mode,
    # no client install). Password: env LAB_DB_PW, never printed.
    import oracledb
    ip = json.loads(STATE.read_text())["ip"]
    t0 = time.time()
    try:
        con = oracledb.connect(user="system",
                               password=os.environ["LAB_DB_PW"],
                               dsn=f"{ip}:1521/FREEPDB1",
                               tcp_connect_timeout=15)
    except oracledb.Error as e:
        print(f"connect FAILED after {time.time() - t0:.1f} s:",
              mask(str(e)).splitlines()[0])
        return
    print(f"connected in {time.time() - t0:.1f} s")
    cur = con.cursor()
    for sql in ("select banner_full from v$version",
                "select sys_context('userenv','con_name') from dual",
                "select platform_name from v$database",
                "select round(sum(bytes)/1024/1024/1024,2) || ' GB' "
                "from dba_data_files"):
        print(" ", mask(" ".join(str(cur.execute(sql).fetchone()[0])
                                  .split())))


def allow(p):
    sl = find("sl", "lab-ssh-my-ip-only")
    ports = sorted({r.tcp_options.destination_port_range.min
                    for r in sl.ingress_security_rules} | {p})
    vn.update_security_list(sl.id, oci.core.models.
        UpdateSecurityListDetails(ingress_security_rules=rules(ports)))
    print("ingress now: tcp", ports, "from <my-ip>/32 only")


def vm_down():
    vm = find("vm", "lab-arm-vm")
    if vm:
        t0 = time.time()
        cc.terminate_instance(vm.id, preserve_boot_volume=False)
        wait(cc.get_instance, vm.id, "TERMINATED")
        print(f"VM TERMINATED in {time.time() - t0:.0f} s",
              "(boot volume deleted too)")
    STATE.unlink(missing_ok=True)


def net_down():
    t0 = time.time()
    vcn = find("vcn", "lab-vcn")
    sub, sl = find("subnet", "lab-public"), \
        find("sl", "lab-ssh-my-ip-only")
    igw = find("igw", "lab-igw")
    if sub:
        vn.delete_subnet(sub.id)
        wait(vn.get_subnet, sub.id, "TERMINATED")
    if sl:
        vn.delete_security_list(sl.id)
    if vcn:
        vn.update_route_table(vcn.default_route_table_id,
            oci.core.models.UpdateRouteTableDetails(route_rules=[]))
    if igw:
        vn.delete_internet_gateway(igw.id)
        wait(vn.get_internet_gateway, igw.id, "TERMINATED")
    if vcn:
        vn.delete_vcn(vcn.id)
        wait(vn.get_vcn, vcn.id, "TERMINATED")
    print(f"network deleted in {time.time() - t0:.0f} s")


cmd = sys.argv[1]
arg = sys.argv[2] if len(sys.argv) > 2 else ""
{"net-up": net_up, "vm-up": vm_up, "show": show, "db": db,
 "vm-down": vm_down, "net-down": net_down}.get(
    cmd, lambda: None)()
if cmd == "ssh":
    ssh(arg)
elif cmd == "port":
    port(int(arg))
elif cmd == "allow":
    allow(int(arg))

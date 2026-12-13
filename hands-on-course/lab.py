# The whole database lab in one script: up, status, ip, stop, down.
#   python lab.py up        create (or start) the free 26ai lab DB,
#                              locked to MY IP, no wallet needed
#   python lab.py status    everything that exists in cloud-lab
#   python lab.py stop      park the DB (kept, not running)
#   python lab.py ip        my IP changed? update the allow list
#   python lab.py down      DRY RUN: what would be deleted
#   python lab.py down --yes   really delete the lab DB
# Only touches resources tagged lab=script-lab in compartment cloud-lab.
import os, re, sys, time, urllib.request
import oci, oracledb

NAME = "ScriptLab"
TAG = {"lab": "script-lab"}
cfg = oci.config.from_file()
idn = oci.identity.IdentityClient(cfg)
db = oci.database.DatabaseClient(cfg)
cc = oci.core.ComputeClient(cfg)
bs = oci.core.BlockstorageClient(cfg)
vn = oci.core.VirtualNetworkClient(cfg)
osc = oci.object_storage.ObjectStorageClient(cfg)
LAB = [c for c in idn.list_compartments(cfg["tenancy"]).data
       if c.name == "cloud-lab" and c.lifecycle_state == "ACTIVE"][0].id
m = oci.database.models
GONE = ("TERMINATED", "TERMINATING", "DELETED")


def my_ip():
    url = "https://checkip.amazonaws.com"
    return urllib.request.urlopen(url).read().decode().strip()


MYIP = my_ip()


_pw = []
def pw():
    import getpass
    if not _pw:
        _pw.append(getpass.getpass("Database password: "))
    return _pw[0]


def mask(text):
    text = str(text).replace(MYIP, "<my-ip>")
    text = re.sub(r"ocid1\.[a-z0-9.\-]+", "<ocid>", text)
    text = re.sub(r"\b[a-z]{2}-[a-z]+-\d\b", "<region>", text)
    return re.sub(r"[A-Z0-9]{15}_", "<svc>_", text)


def say(*a):
    print(time.strftime("%H:%M:%S"), *a)


def lab_db():
    for a in db.list_autonomous_databases(LAB, display_name=NAME).data:
        if a.lifecycle_state not in GONE:
            return a
    return None


def wait(a, state, limit=1800):
    return oci.wait_until(db, db.get_autonomous_database(a.id),
                          "lifecycle_state", state,
                          max_wait_seconds=limit,
                          succeed_on_not_found=(state == "TERMINATED")
                          ).data


def tls_dsn(a):
    p = [p for p in a.connection_strings.profiles
         if p.tls_authentication == "SERVER"
         and p.consumer_group == "LOW"][0]
    return p.value


def check(a):
    t0 = time.time()
    con = oracledb.connect(user="ADMIN",
                           password=pw(),
                           dsn=tls_dsn(a), tcp_connect_timeout=20)
    banner = con.cursor().execute(
        "select banner_full from v$version").fetchone()[0]
    say(f"connected with NO wallet in {time.time() - t0:.1f} s")
    print("  ", banner.splitlines()[-1])
    con.close()


def up():
    t0 = time.time()
    a = lab_db()
    if a and a.lifecycle_state == "AVAILABLE":
        say("lab DB already up - nothing created")
    elif a and a.lifecycle_state == "STOPPED":
        say("lab DB is stopped - starting it")
        db.start_autonomous_database(a.id)
        a = wait(a, "AVAILABLE")
    elif a:
        say("lab DB is busy:", a.lifecycle_state, "- try again later")
        return
    else:
        say("creating free 26ai lab DB, allow list = my IP only")
        a = db.create_autonomous_database(
            m.CreateAutonomousDatabaseDetails(
                compartment_id=LAB, display_name=NAME, db_name="SCRIPTLAB",
                is_free_tier=True, db_workload="OLTP", db_version="26ai",
                admin_password=pw(),
                whitelisted_ips=[MYIP],
                is_mtls_connection_required=False,
                freeform_tags=TAG)).data
        a = wait(a, "AVAILABLE")
    a = db.get_autonomous_database(a.id).data
    say(f"UP in {time.time() - t0:.0f} s | free:", a.is_free_tier,
        "| mTLS needed:", a.is_mtls_connection_required,
        "| allow list:", [mask(i) for i in a.whitelisted_ips or []])
    check(a)


def ip():
    a = lab_db()
    if not a:
        return say("no lab DB")
    if MYIP in (a.whitelisted_ips or []):
        return say("allow list already has my IP - nothing to do")
    t0 = time.time()
    db.update_autonomous_database(
        a.id, m.UpdateAutonomousDatabaseDetails(whitelisted_ips=[MYIP]))
    time.sleep(15)
    a = wait(a, "AVAILABLE")
    say(f"allow list -> <my-ip> in {time.time() - t0:.0f} s")
    check(a)


def stop():
    a = lab_db()
    if not a or a.lifecycle_state != "AVAILABLE":
        return say("nothing running to stop")
    t0 = time.time()
    db.stop_autonomous_database(a.id)
    wait(a, "STOPPED")
    say(f"STOPPED in {time.time() - t0:.0f} s (kept; 'up' starts it)")


def status():
    say("everything in compartment cloud-lab:")
    rows = []
    for a in db.list_autonomous_databases(LAB).data:
        if a.lifecycle_state not in GONE:
            rows.append(("database", a.display_name, a.lifecycle_state,
                         "free" if a.is_free_tier else "PAID",
                         a.freeform_tags.get("lab") == TAG["lab"]))
    for i in cc.list_instances(LAB).data:
        if i.lifecycle_state not in GONE:
            rows.append(("vm", i.display_name, i.lifecycle_state,
                         i.shape, i.freeform_tags.get("lab") == TAG["lab"]))
    for v in bs.list_volumes(compartment_id=LAB).data:
        if v.lifecycle_state not in GONE:
            rows.append(("block volume", v.display_name,
                         v.lifecycle_state, f"{v.size_in_gbs} GB", False))
    for ad in idn.list_availability_domains(LAB).data:
        for v in bs.list_boot_volumes(availability_domain=ad.name, compartment_id=LAB).data:
            if v.lifecycle_state not in GONE:
                rows.append(("boot volume", v.display_name,
                             v.lifecycle_state, f"{v.size_in_gbs} GB",
                             False))
    for v in vn.list_vcns(LAB).data:
        if v.lifecycle_state not in GONE:
            rows.append(("network", v.display_name, v.lifecycle_state,
                         "free", False))
    ns = osc.get_namespace().data
    for b in osc.list_buckets(ns, LAB).data:
        rows.append(("bucket", b.name, "-", "", False))
    for kind, name, state, note, mine in rows:
        tag = "  <- this script's lab" if mine else ""
        print(f"   {kind:13} {name:20} {state:10} {note}{tag}")
    if not rows:
        print("   (empty) - nothing left running, nothing to pay")


def down(really):
    a = lab_db()
    if not a or (a.freeform_tags or {}).get("lab") != TAG["lab"]:
        say("no tagged lab DB - nothing to delete")
        return status()
    if not really:
        say(f"DRY RUN: would delete database {a.display_name} "
            f"({a.lifecycle_state}). Add --yes to do it.")
        return
    if a.lifecycle_state not in ("AVAILABLE", "STOPPED"):
        say("busy:", a.lifecycle_state, "- waiting first")
        a = wait(a, "AVAILABLE")
    t0 = time.time()
    db.delete_autonomous_database(a.id)
    wait(a, "TERMINATED")
    say(f"DELETED {a.display_name} in {time.time() - t0:.0f} s")
    status()


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "status"
    {"up": up, "ip": ip, "stop": stop, "status": status,
     "down": lambda: down("--yes" in sys.argv)}[cmd]()

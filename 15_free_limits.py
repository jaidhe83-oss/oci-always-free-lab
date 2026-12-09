# Episode 8: what Always Free can NOT do - tested, not guessed.
#   python 15_free_limits.py limits          my account's free limits
#   python 15_free_limits.py create NAME     one Always Free 26ai ADB
#   python 15_free_limits.py try-scale NAME  more ECPUs on a free ADB
#   python 15_free_limits.py try-autoscale NAME
#   python 15_free_limits.py try-private NAME   private endpoint
#   python 15_free_limits.py try-storage NAME   more storage
#   python 15_free_limits.py destroy NAME
import os, re, sys, time
import oci

cfg = oci.config.from_file()
idn = oci.identity.IdentityClient(cfg)
db = oci.database.DatabaseClient(cfg)
vn = oci.core.VirtualNetworkClient(cfg)
lim = oci.limits.LimitsClient(cfg)
LAB = [c for c in idn.list_compartments(cfg["tenancy"]).data
       if c.name == "en-lab" and c.lifecycle_state == "ACTIVE"][0].id
m = oci.database.models


def mask(text):
    text = re.sub(r"ocid1\.[a-z0-9.\-]+", "<ocid>", str(text))
    text = re.sub(r"[A-Za-z]{4}:[A-Z]{2}-[A-Z]+-\d-AD-\d", "<AD>", text)
    return re.sub(r"\b[a-z]{2}-[a-z]+-\d\b", "<region>", text)


def adb(name):
    return [a for a in db.list_autonomous_databases(
                LAB, display_name=name).data
            if a.lifecycle_state != "TERMINATED"][0]


def attempt(label, fn):
    t0 = time.time()
    try:
        fn()
        print(f"{label}: ACCEPTED ({time.time() - t0:.1f} s)")
    except oci.exceptions.ServiceError as e:
        print(f"{label}: REFUSED {e.status} {e.code}")
        print("  ", mask(e.message))


def limits():
    ad = idn.list_availability_domains(cfg["tenancy"]).data[0].name
    for svc, names in (("database", ["adb-free-count"]),
                       ("compute", ["standard-a1-core-count",
                                    "standard-a1-memory-count",
                                    "standard-e2-micro-core-count"]),
                       ("block-storage", ["total-free-storage-gb"])):
        for n in names:
            try:
                kw = {} if svc != "compute" else {"availability_domain": ad}
                if svc == "block-storage":
                    kw = {}
                r = lim.get_resource_availability(svc, n, cfg["tenancy"],
                                                  **kw).data
                print(f"{svc:14} {n:30} limit/available {r.available}"
                      f"  used {r.used}")
            except oci.exceptions.ServiceError as e:
                print(f"{svc:14} {n:30} ({e.status} {e.code})")


def create(name):
    t0 = time.time()
    try:
        a = db.create_autonomous_database(
            m.CreateAutonomousDatabaseDetails(
                compartment_id=LAB, display_name=name,
                db_name=name.replace("-", "").upper()[:14],
                is_free_tier=True, db_version="26ai", db_workload="OLTP",
                admin_password=os.environ["ADB_ADMIN_PASSWORD"])).data
    except oci.exceptions.ServiceError as e:
        print(f"create {name}: REFUSED {e.status} {e.code}")
        print("  ", mask(e.message))
        return
    oci.wait_until(db, db.get_autonomous_database(a.id),
                   "lifecycle_state", "AVAILABLE", max_wait_seconds=3600)
    print(f"create {name}: AVAILABLE in {time.time() - t0:.0f} s"
          f" (always free: {a.is_free_tier})")


def upd(name, **kw):
    return lambda: db.update_autonomous_database(
        adb(name).id, m.UpdateAutonomousDatabaseDetails(**kw))


def destroy(name):
    t0 = time.time()
    a = adb(name)
    if a.lifecycle_state == "UPDATING":   # a "try-" change still running
        oci.wait_until(db, db.get_autonomous_database(a.id),
                       "lifecycle_state", "AVAILABLE",
                       max_wait_seconds=1800)
    db.delete_autonomous_database(a.id)
    oci.wait_until(db, db.get_autonomous_database(a.id),
                   "lifecycle_state", "TERMINATED",
                   succeed_on_not_found=True, max_wait_seconds=1800)
    print(f"destroy {name}: TERMINATED in {time.time() - t0:.0f} s")


cmd = sys.argv[1]
name = sys.argv[2] if len(sys.argv) > 2 else ""
if cmd == "limits":
    limits()
elif cmd == "create":
    create(name)
elif cmd == "try-scale":
    attempt("scale to 4 ECPUs", upd(name, compute_count=4))
elif cmd == "try-autoscale":
    attempt("turn on auto scaling",
            upd(name, is_auto_scaling_enabled=True))
elif cmd == "try-storage":
    attempt("storage to 100 GB", upd(name, data_storage_size_in_gbs=100))
elif cmd == "try-private":
    sub = [s for s in vn.list_subnets(LAB).data
           if s.display_name == "lab-public"][0]
    attempt("private endpoint", upd(name, subnet_id=sub.id))
elif cmd == "destroy":
    destroy(name)

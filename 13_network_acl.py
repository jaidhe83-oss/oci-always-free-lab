# Episode 5: lock down the free database (network ACL) and
# connect WITHOUT a wallet (TLS instead of mTLS).
#   python 13_network_acl.py show
#   python 13_network_acl.py acl 203.0.113.10   (an IP that is not me)
#   python 13_network_acl.py acl myip           (only my public IP)
#   python 13_network_acl.py mtls off | on
#   python 13_network_acl.py connect wallet | tls
import os, re, sys, time, urllib.request
import oci, oracledb

NAME = os.environ.get("ADB_NAME", "enlab26ai")
cfg = oci.config.from_file()
db = oci.database.DatabaseClient(cfg)
idn = oci.identity.IdentityClient(cfg)
lab = [c for c in idn.list_compartments(cfg["tenancy"]).data
       if c.name == "en-lab" and c.lifecycle_state == "ACTIVE"][0]
adb = [a for a in db.list_autonomous_databases(
           lab.id, display_name=NAME).data
       if a.lifecycle_state != "TERMINATED"][0]


def my_ip():
    url = "https://checkip.amazonaws.com"
    return urllib.request.urlopen(url).read().decode().strip()


def mask(text):
    # never print my real public IP
    text = text.replace(MYIP, "<my-ip>") if MYIP else text
    text = re.sub(r"ocid1\.[a-z0-9.\-]+", "<ocid>", text)
    text = re.sub(r"\b[a-z]{2}-[a-z]+-\d\b", "<region>", text)
    return re.sub(r"[A-Z0-9]{15}_", "<svc>_", text)


MYIP = my_ip()


def update(**changes):
    t0 = time.time()
    details = oci.database.models.UpdateAutonomousDatabaseDetails(
        **changes)
    try:
        db.update_autonomous_database(adb.id, details)
    except oci.exceptions.ServiceError as e:
        print("REFUSED by OCI:", e.status, e.code)
        print(" ", mask(e.message))
        return
    time.sleep(15)
    oci.wait_until(db, db.get_autonomous_database(adb.id),
                   "lifecycle_state", "AVAILABLE",
                   max_wait_seconds=1200)
    print(f"updated in {time.time() - t0:.0f} s")
    show()


def show():
    a = db.get_autonomous_database(adb.id).data
    acl = [mask(ip) for ip in (a.whitelisted_ips or [])]
    print("state      :", a.lifecycle_state)
    print("ACL        :", acl or "none (open to any IP)")
    print("mTLS needed:", a.is_mtls_connection_required)


def connect(mode):
    a = db.get_autonomous_database(adb.id).data
    pw = os.environ["ADB_ADMIN_PASSWORD"]
    t0 = time.time()
    try:
        if mode == "wallet":
            con = oracledb.connect(
                user="ADMIN", password=pw, dsn=NAME + "_low",
                config_dir="wallet", wallet_location="wallet",
                wallet_password=os.environ["ADB_WALLET_PASSWORD"],
                tcp_connect_timeout=20)
        else:
            # TLS profile: no wallet folder, just a connect string
            tls = [p for p in a.connection_strings.profiles
                   if p.tls_authentication == "SERVER"
                   and p.consumer_group == "LOW"]
            if not tls:
                print("no TLS connect string offered:",
                      "mTLS (wallet) is still required")
                return
            con = oracledb.connect(user="ADMIN", password=pw,
                                   dsn=tls[0].value,
                                   tcp_connect_timeout=20)
        cur = con.cursor()
        cur.execute("select 'connected to ' || sys_context("
                    "'userenv','db_name') from dual")
        print(mask(cur.fetchone()[0]), f"({time.time() - t0:.1f} s)")
    except oracledb.Error as e:
        print(f"FAILED ({time.time() - t0:.1f} s):")
        for line in str(e).splitlines()[:4]:
            print(" ", mask(line))


cmd, arg = sys.argv[1], (sys.argv[2] if len(sys.argv) > 2 else "")
if cmd == "show":
    show()
elif cmd == "acl":
    update(whitelisted_ips=[MYIP if arg == "myip" else arg])
elif cmd == "mtls":
    update(is_mtls_connection_required=(arg == "on"))
elif cmd == "connect":
    connect(arg)

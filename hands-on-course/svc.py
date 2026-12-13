import getpass
import sys
import oracledb

HOST = "198.51.100.20"          # public IP of your server
service = sys.argv[1]           # python svc.py FREEPDB1
pw = getpass.getpass("Database password: ")
try:
    con = oracledb.connect(user="system", password=pw,
                           dsn=f"{HOST}/{service}", tcp_connect_timeout=10)
except oracledb.Error as e:
    raise SystemExit("FAILED: " + str(e).splitlines()[-1])
print("connected to", service)

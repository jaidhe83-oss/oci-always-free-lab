import getpass
import oracledb

HOST = "198.51.100.20"          # public IP of your server
pw = getpass.getpass("Database password: ")
try:
    con = oracledb.connect(user="system", password=pw,
                           dsn=f"{HOST}/FREEPDB1", tcp_connect_timeout=10)
except oracledb.Error as e:
    raise SystemExit("FAILED: " + str(e).splitlines()[-1])
cur = con.cursor()
cur.execute("select banner_full from v$version")
print(cur.fetchone()[0])
cur.execute("select platform_name from v$database")
print(cur.fetchone()[0])

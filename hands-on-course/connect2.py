import getpass
import oracledb

dsn = open("dsn.txt").read().strip()     # the copied connection string
pw = getpass.getpass("Database password: ")
try:
    con = oracledb.connect(user="ADMIN", password=pw, dsn=dsn)   # no wallet!
except oracledb.Error as e:
    raise SystemExit("FAILED: " + str(e).splitlines()[-1])

cur = con.cursor()
cur.execute("select * from hello")
print("connected without a wallet:", cur.fetchall())

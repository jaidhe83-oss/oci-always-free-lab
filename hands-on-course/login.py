import getpass
import oracledb

dsn = open("dsn.txt").read().strip()
user = input("User: ")
pw = getpass.getpass("Password: ")
try:
    con = oracledb.connect(user=user, password=pw, dsn=dsn)
except oracledb.Error as e:
    raise SystemExit("FAILED: " + str(e).splitlines()[0])
print("logged in as", con.username)

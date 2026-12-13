import getpass
import oracledb

pw = getpass.getpass("Database password: ")

con = oracledb.connect(
    user="ADMIN", password=pw,
    dsn="cloudlab_low",          # name of the service in the wallet
    config_dir="wallet",
    wallet_location="wallet",
    wallet_password=pw)          # I used the same password

cur = con.cursor()
cur.execute("select banner_full from v$version")
print(cur.fetchone()[0])
cur.execute("select * from hello")
print(cur.fetchall())

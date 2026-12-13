# a small SQL prompt: type SQL, end with ;   @file.sql runs a file   exit leaves
import getpass
import oracledb

dsn = open("dsn.txt").read().strip()
con = oracledb.connect(user="ADMIN", password=getpass.getpass("Database password: "), dsn=dsn)
con.autocommit = True
cur = con.cursor()
print("connected. Type SQL, end with ;")

def show(v):
    return (v.read() if hasattr(v, "read") else "" if v is None else str(v))

def run(sql):
    try:
        cur.execute(sql)
    except oracledb.Error as e:
        print("ERROR:", str(e).splitlines()[0], "\n"); return
    if not cur.description:
        print(f"done, {cur.rowcount} row(s)\n"); return
    rows = [[show(v) for v in r] for r in cur.fetchall()]
    head = [d[0] for d in cur.description]
    w = [max(len(x) for x in c) for c in zip(head, *rows)]
    for r in [head, ["-" * n for n in w]] + rows:
        print("  ".join(x.ljust(n) for x, n in zip(r, w)).rstrip())
    print(f"{len(rows)} row(s)\n")

while True:
    sql = input("SQL> ").strip()
    if sql.lower() in ("exit", "quit"):
        break
    if sql.startswith("@"):
        for s in open(sql[1:].strip(), encoding="utf-8").read().split(";\n"):
            if s.strip():
                print(s.strip() + ";"); run(s.strip().rstrip(";"))
        continue
    while not sql.endswith(";"):
        sql += " " + input("   > ").strip()
    run(sql.rstrip(";"))

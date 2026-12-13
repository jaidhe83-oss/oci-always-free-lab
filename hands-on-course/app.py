# A tiny web page on your server that reads the database.
# On the server:  python3 app.py      then open  http://YOUR-SERVER-IP:8080
import getpass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import oracledb

pw = getpass.getpass("Database password: ")
con = oracledb.connect(user="system", password=pw, dsn="localhost/FREEPDB1")
con.autocommit = True
con.cursor().execute("create table if not exists visits (seen timestamp default systimestamp)")


class Page(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path != "/":
            self.send_error(404)
            return
        cur = con.cursor()
        cur.execute("insert into visits values (default)")
        cur.execute("select count(*) from visits")
        n = cur.fetchone()[0]
        cur.execute("select banner_full from v$version")
        version = cur.fetchone()[0]
        html = f"""<html><body style="font-family:sans-serif;margin:80px">
<h1 style="font-size:64px">Hello from my free cloud server</h1>
<p style="font-size:40px">This page was opened <b>{n}</b> times.</p>
<p style="font-size:26px;color:#555">{version}</p>
</body></html>"""
        body = html.encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


print("Web page ready on port 8080. Stop it with Ctrl+C.")
try:
    ThreadingHTTPServer(("", 8080), Page).serve_forever()
except KeyboardInterrupt:
    print("Web page stopped.")

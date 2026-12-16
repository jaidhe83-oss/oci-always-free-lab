# Oracle Cloud Free Tier: Complete Hands-On Lab (course files)

Files for the video course *Oracle Cloud Free Tier: Complete Hands-On Lab* on The Engineer's Notebook.

**Download:** [oracle-cloud-hands-on-lab-files.zip](https://github.com/engineers-notebook-labs/oci-always-free-lab/raw/main/hands-on-course/oracle-cloud-hands-on-lab-files.zip)
Unpack it and copy all files **directly** into `C:\lab` (Mac/Linux: `~/lab`).

`commands.txt` has every command of the course, chapter by chapter, plus the Mac/Linux differences.

| File | Chapter | What it does |
|---|---|---|
| `hello_cloud.py` | 4 | reads your OCI config, lists compartments and free DB versions |
| `connect.py` | 5 | connects with the wallet |
| `connect2.py` | 6 | connects without a wallet (TLS, access list) |
| `load_model.py`, `sql.py`, `notes.sql` | 7 | loads the ONNX model, small SQL prompt, AI Vector Search |
| `orders.sql` | 8 | tables + JSON duality view |
| `connect3.py` | 11 | connects to Oracle 26ai Free on your own server |
| `lab.py` | 12 | the lab in one script: up / status / stop / down (dry run first) |
| `login.py`, `svc.py` | 13 | locked user, wrong service name |
| `app.py` | 15 | a small web page on your server that reads the database |

Addresses like `198.51.100.20` are examples: use your own.
Passwords are asked at run time and never stored in the files.

> Independent educational material, not affiliated with or endorsed by Oracle. Run at your own risk, and always check that resources are marked **Always Free**.

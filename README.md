# OCI Always Free Lab: Oracle 26ai for ₹0

Scripts from The Engineer's Notebook series *OCI Always Free Lab*, Episodes 1–5. Every run is create → test → **destroy**, so nothing is left running.

> Independent educational material, not affiliated with or endorsed by Oracle. Run at your own risk, and always check that resources are marked **Always Free**.

## Before you start

- An Oracle Cloud account. An expired free trial still works on Always Free.
- An API key and `~/.oci/config`. See the *API-key* Short, or Oracle's "Required Keys and OCIDs" page.
- Python 3 with:

  ```
  pip install oci oracledb
  ```

  The OCI **CLI** did not install on Python 3.14 for me (PyYAML build failure). The **Python SDK** (`pip install oci`) works fine.
- Passwords go in environment variables, never in the scripts:

  ```
  # PowerShell
  $env:ADB_ADMIN_PASSWORD  = "..."   # 12-30 chars, upper + lower + number, no ", not "admin"
  $env:ADB_WALLET_PASSWORD = "..."   # 8+ chars, letters + a number or special character
  ```

## Episode 1: create, connect, destroy

| Step | Script | What it does | My result |
|---|---|---|---|
| 1 | `01_setup_check.py` | Finds or creates the compartment `en-lab`, lists the Always Free versions, and reads the limit `adb-free-count` | 19c / 23ai / 26ai offered; limit 2 per region |
| 2 | `02_create_adb.py` | `is_free_tier=True`, `db_version="26ai"`, `db_workload="OLTP"`, then waits for AVAILABLE | 106 s on one run, 1305 s (≈22 min) on another |
| 3 | `03_wallet.py` | Downloads and unzips the wallet into `wallet/` | 9 files; services `_high _medium _low _tp _tpurgent` |
| 4 | `04_connect.py` | python-oracledb thin mode with the wallet; prints the version, creates a table with 2 rows and reads them back | Oracle AI Database 26ai EE 23.26.4.1.0 |
| 5 | `05_destroy.py` | Checks `is_free_tier`, deletes, waits for TERMINATED, then counts what's left | 77 s / 95 s; 0 left |

⚠️ Without `is_free_tier=True` you are asking for a **paid** database.

## Episode 2: AI Vector Search

1. Open the Oracle AI Vector Search User's Guide, find the pretrained ONNX models, and download the **all_MiniLM_L12_v2** zip (Apache 2.0). Unzip it to get `all_MiniLM_L12_v2.onnx` (127 MB).
2. Run `06_load_model.py`. It sends the model as a BLOB to `dbms_data_mining.import_onnx_model`. That took 16 s and 32 s in my two runs.
3. Run `python run_sql.py ep2_vector_search.sql`. It:
   - checks the model;
   - creates a table with a `VECTOR(384, FLOAT32)` column;
   - adds 8 notes and their embeddings;
   - runs three searches;
   - creates an IVF index.

The results were identical in both sessions:

| Query | Top hit | Distance |
|---|---|---|
| "my server got kicked out of the cluster" | node eviction | 0.427 |
| (keyword `LIKE '%kicked out%'`) | (no rows) | — |
| "cannot sign in, password tried too many times" | account locked | 0.324 |
| "disk space problem" | recovery area full, then tablespace full | 0.499 / 0.568 |

Eight notes is a demo, not a benchmark, and the index was not benchmarked.

## Episode 3: JSON-Relational Duality

1. Run `python run_sql.py ep3_duality.sql`. It:
   - creates two tables and a duality view;
   - inserts one JSON document, which becomes 1 + 2 rows;
   - updates a row, which changes the JSON;
   - updates the JSON, which changes the rows.
2. Run `07_etag_conflict.py`. A write that carries a stale ETAG is **rejected** with `ORA-42699`, and nothing is silently overwritten.

## Episode 4: Select AI on a real incident ("what happened at 3 PM?")

Order jobs time out because a batch holds row locks. Monitoring records it, then you ask the database in plain English.

1. `python run_sql.py ep4_app.sql`: orders, app log, `app_worker` (`select ... for update wait 3`), `price_batch` (one 2-minute transaction), `schedule_incident`.
2. `python run_sql.py ep4_more_evidence.sql`: `LOCK_MONITOR`, the 5-second monitor, `price_batch_fixed` (commit every 5 rows), `schedule_fixed_run`.
3. `python 08_schedule_incident.py "2026-11-26 15:00"` (IST). App jobs start 5 min before, the batch at the given time.
4. After the run: `python run_sql.py ep4_collect.sql` (copies ASH + shows the evidence).
5. Select AI with a free Gemini key (AI Studio, billing disabled):
   ```
   $env:GEMINI_API_KEY = "..."; $env:GEMINI_MODEL = "gemini-flash-lite-latest"
   python 09_select_ai_setup.py
   python 11_investigate.py 15:00
   ```
6. Optional, paid: `$env:ANTHROPIC_API_KEY = "..."; $env:CLAUDE_MODEL = "claude-opus-4-6"; python 12_select_ai_claude.py`, then `$env:AI_PROFILE = "OPS_AI_CLAUDE"; python 11_investigate.py 15:00`.
7. The fix: `begin schedule_fixed_run(timestamp '... 16:00:00 +05:30'); end;` and compare.

Set `ADB_NAME` if your database is not called `enlab26ai`.

| My result (26 Nov 2026) | |
|---|---|
| Incident | 48 timeouts at 15:00–15:01; blocker SID 2821 (PRICE_BATCH), row locks held 119 s |
| Gemini Flash-Lite (free) | 4 of 7 questions right; wrong root cause (named a victim job, not the blocker) |
| Claude Opus 4.6 (paid, est. < ₹50) | 4 of 7 right; found the real root cause |
| Both missed | "who blocked them?" (wrong wait class + self-join to the idle blocker's ASH rows; ASH did record blocker 2821); longest lock holder (`ORDER BY ... DESC` puts NULLs first) |
| Fix run | 0 timeouts, 0 ASH lock waits |

⚠️ Watch out:
- **The ADB clock is UTC.** The scripts log India time through `ist_now()`; change `Asia/Kolkata` for your zone.
- **26ai lock timeout** for `FOR UPDATE WAIT n` came back as **ORA-00054 + ORA-40097**, not ORA-30006. Catch both.
- **When a Gemini call fails, the Select AI error text contains your API key** (in the URL). Mask logs, and rotate a leaked key.
- `claude-opus-5-5` returned HTTP 400 through Select AI (likely because it rejects sampling settings such as `temperature`); `claude-opus-4-6` works.
- **Free Gemini Flash** may answer 503/429, and each failed call can block for minutes. Use Flash-Lite with pauses.
## Episode 5: lock the database to your IP, then connect without a wallet

`python 13_network_acl.py` (from the folder with your `wallet/`; set `ADB_NAME` if your database is not `enlab26ai`):

| Step | Command | My result (8 Dec 2026) |
|---|---|---|
| 1 | `show` / `connect wallet` | no ACL, mTLS required; wallet connect OK (2.6 s) |
| 2 | `mtls off` | **refused by OCI (400)**: one-way TLS needs a private endpoint, a VCN with an ACL, or a public IP with an ACL |
| 3 | `acl 203.0.113.10` (not my IP) → `connect wallet` | listener refused after 66 s (DPY-6000, similar to ORA-12506) |
| 4 | `acl myip` → `connect wallet` | OK (1.6 s) |
| 5 | `connect tls` while mTLS is on | no TLS connect string is offered at all |
| 6 | `mtls off` → `connect tls` | **OK without a wallet** (0.7 s) |
| 7 | `acl 203.0.113.10` → `connect tls` | refused (65 s): without a wallet, the ACL is your front door |
| 8 | `acl myip` → `mtls on` → `connect wallet` | OK (0.8 s) |

Each ACL/mTLS change took 17–20 s. The script masks your IP, OCIDs and region in its output. Not tested: private endpoints, VCNs, removing the ACL again. If your home IP changes, run `acl myip` again.
## Episode 6: what Always Free can NOT do (tested, not guessed)

`python 15_free_limits.py` (needs `ADB_ADMIN_PASSWORD` set for `create`):

| Step | Command | My result (8 Dec 2026) |
|---|---|---|
| 1 | `limits` | 2 free databases, 2 Arm OCPUs, 12 GB Arm memory, 2 E2 micro cores |
| 2 | `create enlab-free1`, `create enlab-free2` | AVAILABLE in 100 s / 96 s |
| 3 | `create enlab-free3` | **REFUSED 400 QuotaExceeded** (adb-free-count) |
| 4 | `try-scale enlab-free1` (4 ECPUs) | **REFUSED 403**: not supported in an Always Free database |
| 5 | `try-autoscale enlab-free1` | **REFUSED 403** (same) |
| 6 | `try-storage enlab-free1` (100 GB) | "ACCEPTED" (2.3 s), but it **stayed 20 GB** |
| 7 | `try-private enlab-free1` | "ACCEPTED" (3.0 s), **never applied**: "Operation UPDATE_TENANT_DATABASE_PRIVATE_ENDPOINT is disabled" |
| 8 | `destroy enlab-free1`, `destroy enlab-free2` | 97 s / 98 s (the script now waits if the database is still UPDATING; my first run got 409 IncorrectState) |
| 9 | `limits` | right after: still "used 1"; back to 0 by the evening |

`try-private` uses the `lab-public` subnet from `14_vm_lab.py net-up`. Lessons: read limits from the API; "ACCEPTED" is not "applied", so read the state back; a free limit is not reserved capacity (my free Arm VM got 500 "Out of host capacity" on all 37 tries that day).

## Episode 7: the whole lab in one script (up / status / ip / stop / down)

`python 16_lab.py` (needs `ADB_ADMIN_PASSWORD` set for `up`). It only works in compartment `en-lab` and only deletes what it created (tag `lab=oci-free-lab`).

| Step | Command | My result (9 Dec 2026) |
|---|---|---|
| 1 | `up` | created free 26ai DB in 159 s, allow list = my IP, no wallet needed; connected in 6.0 s |
| 2 | `up` (again) | "already up - nothing created" (2 s) |
| 3 | `status` | lab DB (tagged) + the free `lab-vcn` from `14_vm_lab.py` |
| 4 | (my IP changed) | connect hung, failed after 67 s with DPY-6005 (no "access denied") |
| 5 | `ip` | allow list back to my IP in 17 s; connect 1.0 s |
| 6 | `stop`, then `up` | stopped in 18 s; started in 72 s |
| 7 | `down` | dry run only: says what it would delete |
| 8 | `down --yes` | deleted in 102 s, then prints status |
| 9 | `down --yes` (again) | nothing to delete, no error |

`ip` replaces the whole allow list with your current IP (right for a one-person lab). The network is removed with `python 14_vm_lab.py net-down`.

## Episode 8: the free Arm VM (205 x "Out of host capacity"), then Oracle 26ai Free on it

`14_vm_lab.py` builds the network and the Always Free Arm VM (A1.Flex), all in compartment `en-lab`, SSH only from your IP. `17_budget.py create` adds a monthly budget with email alerts at actual and forecast spend of 1 (set it BEFORE any upgrade).

| Step | Command | My result (8-10 Dec 2026) |
|---|---|---|
| 1 | `python 14_vm_lab.py net-up` | VCN, gateway, route, security list (tcp 22 from my IP), subnet in 9 s |
| 2 | `python 14_vm_lab.py vm-up` (retried in a loop; `VM_FD=FAULT-DOMAIN-1..3`, `VM_OCPUS=1`, `VM_MEM_GB=6`) | 205 refusals: 204 x 500 "Out of host capacity" + one 429 (tries too close together) |
| 3 | `python 17_budget.py create` | budget + alerts at 1 (actual and forecast) |
| 4 | (Pay As You Go upgrade submitted) | try 206: RUNNING in 37 s, less than an hour later (timing, not proof) |
| 5 | `ssh "sudo dnf install -y oracle-ai-database-preinstall-26ai"` | 2 min 16 s |
| 6 | download `oracle-ai-database-free-26ai-23.26.3-1.el9.aarch64.rpm` + `sha256sum` | 1.36 GB in 19 s, checksum matches Oracle's page |
| 7 | `sudo dnf install -y ./oracle-ai-database-free-26ai-*.rpm` | 2 min 6 s |
| 8 | `sudo /etc/init.d/oracle-free-26ai configure` | database FREE + FREEPDB1 in 4 min 56 s |
| 9 | `python 14_vm_lab.py db` | FAILED after 15 s (port 1521 blocked) |
| 10 | `python 14_vm_lab.py allow 1521` | security list opened for my IP; port test: still no answer |
| 11 | `ssh "sudo firewall-cmd --permanent --add-port=1521/tcp; sudo firewall-cmd --reload"` | port 1521 open in 0.1 s |
| 12 | `python 14_vm_lab.py db` (needs `LAB_DB_PW`) | connected in 0.6 s: Oracle AI Database 26ai Free 23.26.3, Linux AARCH64 |

Lessons: Always Free compute only in your home region; with one availability domain, rotate fault domains and retry slowly; set a budget alert before upgrading; a port needs BOTH the security list and the Linux firewall. Idle Always Free VMs can be reclaimed (7 days under 20% CPU, network and memory), so give the server real work. Remove with `python 14_vm_lab.py vm-down` then `net-down`.

## Always finish with

```
python 05_destroy.py
```

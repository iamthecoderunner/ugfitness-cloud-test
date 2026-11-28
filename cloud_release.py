"""Run in Azure Bash Cloud Shell from the release checkout."""
import getpass
import json
import os
from pathlib import Path
import re
import secrets
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone

import psycopg
from werkzeug.security import check_password_hash, generate_password_hash

GROUP = "UGFitness-Capstone"
APP = "ugfitness-capstone-api"
SERVER = "ugfitness-capstone-db"
REPO = "iamthecoderunner/ugfitness-cloud-test"
WORKFLOW = "main_ugfitness-capstone-api.yml"
BASE = "02406e7"


def run(*cmd):
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode:
        raise SystemExit("Command failed: " + " ".join(cmd[:3]) + ". Check your sign-in, permissions or network, then retry.")
    return result.stdout.strip()


def azure(*args):
    return json.loads(run("az", *args, "--only-show-errors", "-o", "json"))


def check_schema(db):
    ddl = Path("init_schema.py").read_text()
    cur = db.cursor()
    cur.execute("SET TRANSACTION READ ONLY")
    cur.execute("SELECT current_database(), current_schema()")
    if cur.fetchone() != ("postgres", "public"):
        raise SystemExit("Unexpected PostgreSQL database or search path.")
    for table, body in re.findall(r"CREATE TABLE IF NOT EXISTS (\w+) \((.*?)\n\s*\);", ddl, re.S):
        columns = re.findall(r"^\s*(\w+) (BIGSERIAL|BIGINT|VARCHAR\(\d+\)|TEXT|DATE\b|BOOLEAN|TIMESTAMPTZ|NUMERIC\(\d+,\d+\))", body, re.M)
        cur.execute("""SELECT a.attname,format_type(a.atttypid,a.atttypmod)
                       FROM pg_attribute a WHERE a.attrelid=to_regclass(%s) AND a.attnum>0 AND NOT a.attisdropped""",("public."+table,))
        actual = dict(cur.fetchall())
        for name, kind in columns:
            expected = kind.lower().replace("bigserial","bigint").replace("varchar","character varying").replace("timestamptz","timestamp with time zone")
            if actual.get(name) != expected:
                raise SystemExit("Schema mismatch: "+table+"."+name)
        cur.execute("""SELECT a.attname, format_type(a.atttypid,a.atttypmod) FROM pg_attribute a
            WHERE a.attrelid=to_regclass(%s) AND a.attnum>0 AND NOT a.attisdropped""",("public."+table,))
        actual=dict(cur.fetchall())
        for column,declared in columns:
            expected=declared.lower().replace("bigserial","bigint").replace("varchar","character varying").replace("timestamptz","timestamp with time zone")
            if actual.get(column)!=expected:
                raise SystemExit("Schema mismatch: "+table+"."+column)
    for kind in ("member","walkin"):
        cur.execute("""SELECT i.indisunique,i.indisvalid,pg_get_indexdef(i.indexrelid,1,true),
                      pg_get_expr(i.indpred,i.indrelid) FROM pg_index i
                      WHERE i.indexrelid=to_regclass(%s) AND i.indrelid='public.visits'::regclass""",("public.uq_open_visit_"+kind,))
        row=cur.fetchone()
        if not row or row[:3] != (True,True,kind+"_id") or "OPEN" not in (row[3] or "") or kind+"_id IS NOT NULL" not in row[3]:
            raise SystemExit("Visit uniqueness check failed: "+kind)
    cur.execute("SELECT node_code,node_type FROM iot_nodes WHERE enabled")
    if not {("RFID-01","RFID"),("COMFORT-01","COMFORT")} <= set(cur.fetchall()):
        raise SystemExit("Expected enabled nodes missing.")
    cur.execute("SELECT key,value FROM system_settings WHERE key IN ('crowd_low_max','crowd_moderate_max')")
    bands=dict(cur.fetchall())
    if not 0 <= int(bands["crowd_low_max"]) < int(bands["crowd_moderate_max"]):
        raise SystemExit("Invalid crowd thresholds.")


def main():
    commit=run("git","rev-parse","HEAD")
    base=run("git","rev-parse",BASE)
    run("gh","auth","setup-git")
    remote="https://github.com/"+REPO+".git"
    tip=run("git","ls-remote",remote,"refs/heads/main").split()[0]
    if tip not in (base,commit):
        raise SystemExit("Remote main diverged. Reconcile before deploying.")
    if tip==base:
        history=json.loads(run("gh","run","list","-R",REPO,"--workflow",WORKFLOW,"--branch","main","--status","success","--limit","1","--json","headSha"))
        if not history or history[0]["headSha"]!=base:
            raise SystemExit("Cannot establish the previous successful workflow checkpoint. Verify deployment history.")
    backup=azure("postgres","flexible-server","show","-g",GROUP,"-n",SERVER).get("backup") or {}
    earliest=backup.get("earliestRestoreDate")
    if not earliest or datetime.fromisoformat(earliest.replace("Z","+00:00")) >= datetime.now(timezone.utc):
        raise SystemExit("No earlier PostgreSQL restore point verified.")
    app=azure("webapp","show","-g",GROUP,"-n",APP)
    host=app["defaultHostName"]
    if not host.startswith(APP) or not host.endswith(".azurewebsites.net"):
        raise SystemExit("Unexpected Azure hostname.")
    settings={r["name"]:r["value"] for r in azure("webapp","config","appsettings","list","-g",GROUP,"-n",APP)}
    if settings.get("DBHOST") != SERVER+".postgres.database.azure.com" or settings.get("DBNAME","postgres")!="postgres" or not settings.get("DEVICE_API_KEY"):
        raise SystemExit("Existing database target or IoT configuration differs.")
    conn=dict(host=settings["DBHOST"],dbname="postgres",user=settings["DBUSER"],password=settings["DBPASSWORD"],sslmode="verify-full",sslrootcert="/etc/ssl/certs/ca-certificates.crt",connect_timeout=10)
    with psycopg.connect(**conn) as db:
        check_schema(db)
    print("Live catalog, enabled IoT nodes and PostgreSQL restore window verified.",flush=True)
    run("git","push",remote,base+":refs/heads/rollback/azure-02406e7")
    username=input("Defense administrator username: ").strip()
    password=getpass.getpass("Administrator password (existing or new): ")
    if not username or len(password)<10:
        raise SystemExit("Supply an administrator name and at least 10 password characters.")
    with psycopg.connect(**conn) as db:
        row=db.execute("SELECT role,active,password_hash FROM users WHERE username=%s",(username,)).fetchone()
        if row:
            if row[:2]!=("ADMIN",True) or not check_password_hash(row[2],password):
                raise SystemExit("Existing account could not be verified as an active administrator.")
        else:
            if db.execute("SELECT EXISTS(SELECT 1 FROM users WHERE role='ADMIN' AND active)").fetchone()[0]:
                raise SystemExit("An active administrator exists. Retry with that account.")
            if password!=getpass.getpass("Confirm first administrator password: "):
                raise SystemExit("Passwords differ.")
            db.execute("INSERT INTO users(username,full_name,password_hash,role,active) VALUES(%s,%s,%s,'ADMIN',true)",(username,"Defense administrator",generate_password_hash(password)))
    changes={k:v for k,v in {"SESSION_COOKIE_SECURE":"1","SCM_DO_BUILD_DURING_DEPLOYMENT":"true"}.items() if settings.get(k)!=v}
    if settings.get("SSLMODE","require") not in ("require","verify-ca","verify-full"):
        changes["SSLMODE"]="require"
    signing=settings.get("APP_SECRET_KEY","").strip()
    if len(signing)<32 or signing.lower().startswith(("replace","change","your")):
        changes["APP_SECRET_KEY"]=secrets.token_urlsafe(48)
    if changes:
        with tempfile.NamedTemporaryFile(mode="w") as f:
            json.dump(changes,f);f.flush()
            run("az","webapp","config","appsettings","set","-g",GROUP,"-n",APP,"--settings","@"+f.name,"-o","none")
    if not app["httpsOnly"]:
        run("az","webapp","update","-g",GROUP,"-n",APP,"--https-only","true","-o","none")
    if tip!=commit:
        run("git","push",remote,commit+":refs/heads/main")
    for _ in range(30):
        runs=json.loads(run("gh","run","list","-R",REPO,"--workflow",WORKFLOW,"--commit",commit,"--limit","1","--json","databaseId"))
        if runs: break
        time.sleep(3)
    else: raise SystemExit("Check GitHub Actions for the release commit.")
    subprocess.run(["gh","run","watch",str(runs[0]["databaseId"]),"-R",REPO,"--exit-status"],check=True)
    env=dict(os.environ,BASE_URL="https://"+host,SMOKE_USERNAME=username,SMOKE_PASSWORD=password)
    env.pop("DEVICE_API_KEY",None);env.pop("SMOKE_NODE_CODE",None)
    subprocess.run([sys.executable,"smoke_test.py"],env=env,check=True)
    import urllib.request
    import urllib.error
    for route in ("rfid-scan","comfort-reading","node-heartbeat"):
        req=urllib.request.Request("https://"+host+"/api/"+route,data=b"{}",headers={"Content-Type":"application/json","X-Device-Key":settings["DEVICE_API_KEY"]})
        try:
            urllib.request.urlopen(req,timeout=20).close()
        except urllib.error.HTTPError as err:
            if err.code==400:
                print("PASS authenticated device route (empty body safely rejected):",route)
                continue
        raise SystemExit("Device contract failed on "+route)
    print("Production smoke passed. Staff https://"+host+"/   Members https://"+host+"/floor")


if __name__=="__main__":
    try:
        main()
    except psycopg.Error as error:
        sys.exit("Database check failed ("+type(error).__name__+"). Check Cloud Shell network access and DB privileges.")

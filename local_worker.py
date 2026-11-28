"""Local Docker health worker. No live grant submission or remote-control port."""
import argparse, getpass, json, os, re, secrets, ssl, smtplib, time
from pathlib import Path
from datetime import datetime, timezone
from urllib.parse import urlsplit
from worker import browser_smoke, federal_training_probe, require

ROLE = "aiaj_grants_worker_reader"
CONFIG = Path("/private/database.json")
CA = "/private/supabase-ca.crt"
COUNTS = """select current_user,
 (select count(*) from grants_private.organization_facts),
 (select count(*) from grants_private.protected_cycles),
 (select count(*) from grants_private.application_jobs),
 (select count(*) from grants_private.reconciliation_runs)"""

def connection(host, user, password):
    import psycopg
    require(Path(CA).is_file(), "Download the project CA certificate from Supabase Database Settings and save it as supabase-ca.crt in the private worker directory")
    require(bool(re.fullmatch(r"(?:db\.[a-z0-9]+\.supabase\.co|[a-z0-9-]+\.pooler\.supabase\.com)", host)), "Use official Supabase direct/session-pooler host")
    return psycopg.connect(host=host,port=5432,dbname="postgres",user=user,
        password=password,sslmode="verify-full",sslrootcert=CA,
        connect_timeout=15)

def database_check(config=None):
    if config is None:
        config=json.loads(CONFIG.read_text())
    require(config["user"].split(".")[0]==ROLE,"Worker must not run as admin")
    with connection(**config) as conn:
        with conn.cursor() as cur:
            cur.execute(COUNTS)
            role,facts,cycles,jobs,reports=cur.fetchone()
            require(role==ROLE,"Incorrect database role")
            cur.execute("select has_table_privilege(current_user,'grants_private.application_jobs','UPDATE'),has_table_privilege(current_user,'grants_private.organization_facts','INSERT')")
            require(cur.fetchone()==(False,False),"Worker has unexpected write privileges")
    return {"state":"DB_READ_VERIFIED","facts":facts,"protected_cycles":cycles,"application_jobs":jobs,"reconciliation_records":reports}

def configure():
    """Run interactively on the user's computer only. No admin credential saved."""
    from psycopg import sql
    require(not CONFIG.exists(),"Config already exists; run db-check instead")
    host=input("Supabase Connect: session pooler hostname (port 5432): ").strip()
    project=input("Supabase project reference: ").strip()
    require(bool(re.fullmatch(r"[a-z0-9]{20}",project)),"Invalid project reference")
    require(host.endswith(".pooler.supabase.com") or host=="db."+project+".supabase.co","Host does not match project")
    pool=host.endswith(".pooler.supabase.com")
    admin="postgres."+project if pool else "postgres"
    worker=ROLE+"."+project if pool else ROLE
    pw=getpass.getpass("Existing Supabase database password (not saved): ")
    with connection(host,admin,pw) as conn:
        with conn.cursor() as cur:
            cur.execute("select current_user")
            require(cur.fetchone()[0]=="postgres","Not the project administrator")
            cur.execute("select rolcanlogin from pg_roles where rolname=%s",(ROLE,))
            row=cur.fetchone()
            require(row is not None,"Restricted worker role has not been provisioned")
            if row[0]:
                secret=getpass.getpass("Existing restricted worker password (not reset): ")
            else:
                secret=secrets.token_urlsafe(48)
                require(input("Enable dedicated read-only worker login in this database? Type YES: ")=="YES","Cancelled")
                cur.execute(sql.SQL("alter role {} login password {}").format(sql.Identifier(ROLE),sql.Literal(secret)))
    cfg={"host":host,"user":worker,"password":secret}
    fd=os.open(CONFIG,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    with os.fdopen(fd,"w") as f: json.dump(cfg,f)
    print("Private worker configuration saved locally. Admin password not saved.",flush=True)
    print(json.dumps(database_check(cfg)),flush=True)

def portal_probe(url):
    from playwright.sync_api import sync_playwright
    parts=urlsplit(url)
    require(parts.scheme=="https" and parts.hostname and not parts.username and not parts.password,"Official HTTPS URL only")
    with sync_playwright() as p:
        browser=p.chromium.launch()
        page=browser.new_page(accept_downloads=False)
        response=page.goto(url,wait_until="domcontentloaded",timeout=45000)
        final=urlsplit(page.url)
        result={"state":"PUBLIC_PAGE_PROBE_ONLY","http_status":response.status if response else None,
                "origin":final.scheme+"://"+str(final.hostname),"title":page.title()[:200]}
        browser.close()
    return result

def smtp_probe():
    user=input("Authorized Namecheap mailbox address: ").strip()
    password=getpass.getpass("Mailbox password (not saved): ")
    with smtplib.SMTP_SSL("mail.privateemail.com",465,timeout=20,context=ssl.create_default_context()) as client:
        client.login(user,password)
        code,_=client.noop()
        require(code==250,"SMTP NOOP failed")
    return {"state":"SMTP_AUTHENTICATED_NO_MESSAGE_SENT"}

def monitor():
    while True:
        try:
            result=database_check()
            result["browser"]=browser_smoke()
            result["utc"]=datetime.now(timezone.utc).isoformat()
            print(json.dumps(result),flush=True)
        except Exception as exc:
            # Never log connection strings, passwords, or raw exception details.
            print(json.dumps({"state":"HEALTH_CHECK_FAILED","error_type":type(exc).__name__,"utc":datetime.now(timezone.utc).isoformat()}),flush=True)
        time.sleep(900)

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("mode",choices=["configure","db-check","monitor","portal-probe","smtp-probe","federal-training-probe"])
    ap.add_argument("url",nargs="?")
    args=ap.parse_args()
    if args.mode=="configure": configure()
    elif args.mode=="db-check": print(json.dumps(database_check()))
    elif args.mode=="monitor": monitor()
    elif args.mode=="portal-probe": print(json.dumps(portal_probe(args.url or "")))
    elif args.mode=="smtp-probe": print(json.dumps(smtp_probe()))
    else: print(json.dumps(federal_training_probe()))
if __name__=="__main__": main()

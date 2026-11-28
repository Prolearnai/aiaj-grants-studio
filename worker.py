"""Local grant execution helpers. No automatic submission on startup."""
import argparse, hashlib, json, os, pathlib, ssl, smtplib, urllib.request
from datetime import datetime, timezone
from email import policy
from email.parser import BytesParser
from urllib.parse import urlsplit

TRAINING="https://trainingws.grants.gov/grantsws-applicant/services/v2/ApplicantWebServicesSoapPort"
PRODUCTION="https://ws07.grants.gov/grantsws-applicant/services/v2/ApplicantWebServicesSoapPort"

def digest(data): return hashlib.sha256(data).hexdigest()

def require(ok, reason):
    if not ok: raise RuntimeError(reason)

def verify_row(expected, observed):
    require(isinstance(expected,list) and len(expected)==8 and expected==observed,
            "Hourly report not independently verified")
    return "VERIFIED"

def approved(packet, manifest):
    require(os.getenv("GRANTS_LIVE_SUBMIT")=="yes","Live submissions disabled")
    for key in ("applicant","opportunity","cycle","deadline","eligibility_evidence",
                "authorization_evidence","signed_packet_sha256","dedup_clearance"):
        require(bool(manifest.get(key)),f"Missing {key}")
    require(manifest["signed_packet_sha256"]==digest(packet),"Approved packet changed")
    require(datetime.fromisoformat(manifest["deadline"])>datetime.now(timezone.utc),"Deadline expired")
    require(manifest.get("prior_submission_checked") is True,"Prior filing not reconciled")
    require(manifest.get("required_fields_verified") is True,"Required fields not verified")
    require(manifest.get("final_approval_verified") is True,"Final approval not verified")

def claim(root, manifest):
    # Atomic local attempt lock. Never remove on ambiguous failure. Cross-worker
    # use additionally requires a transactional central DB claim.
    key=digest(json.dumps([manifest[k] for k in ("applicant","opportunity","cycle")],
                          separators=(",",":")).encode())
    root.mkdir(mode=0o700,parents=True,exist_ok=True)
    path=root/(key+".json")
    with path.open("x") as f:
        json.dump({"state":"ATTEMPTING","utc":datetime.now(timezone.utc).isoformat()},f)
    return path

def email_application(packet, manifest, root):
    approved(packet,manifest)
    require(manifest.get("email_application_permission_source"),"Funder has not authorized email applications")
    message=BytesParser(policy=policy.SMTP).parsebytes(packet)
    require(str(message["To"])==manifest.get("official_recipient"),"Recipient mismatch")
    require(str(message["From"])==os.environ["GRANTS_SMTP_USER"],"Sender mismatch")
    require(not message["Cc"] and not message["Bcc"],"Unexpected recipients")
    require(message["Message-ID"],"Missing stable Message-ID")
    lock=claim(root,manifest)
    with smtplib.SMTP_SSL(os.environ["GRANTS_SMTP_HOST"],465,timeout=30,
                          context=ssl.create_default_context()) as client:
        client.login(os.environ["GRANTS_SMTP_USER"],os.environ["GRANTS_SMTP_PASSWORD"])
        refused=client.send_message(message,from_addr=os.environ["GRANTS_SMTP_USER"],
                                    to_addrs=[manifest["official_recipient"]])
        require(not refused,"Recipient refused")
    lock.write_text(json.dumps({"state":"PENDING_RECEIPT","message_id":str(message["Message-ID"])}))
    return "SMTP_ACCEPTED_PENDING_FUNDER_RECEIPT"

def browser_smoke():
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        browser=p.chromium.launch()
        page=browser.new_page()
        page.set_content("<form><label>Project<input name='project'></label></form>")
        page.get_by_label("Project").fill("synthetic test")
        require(page.get_by_label("Project").input_value()=="synthetic test","Browser test failed")
        browser.close()
    return "BROWSER_SMOKE_PASSED"

def portal_review(url, profile):
    # Dedicated user-owned local profile. Human signs in and reviews; no
    # automated submit, CAPTCHA solving, or MFA bypass.
    from playwright.sync_api import sync_playwright
    require(urlsplit(url).scheme=="https","HTTPS required")
    require(profile.is_absolute(),"Use an absolute private profile path")
    with sync_playwright() as p:
        ctx=p.chromium.launch_persistent_context(str(profile),headless=False)
        page=ctx.pages[0] if ctx.pages else ctx.new_page()
        page.goto(url,wait_until="domcontentloaded",timeout=45000)
        input("Sign in and review the official application. Press Enter to close: ")
        ctx.close()
    return "REVIEW_SESSION_CLOSED_NOT_SUBMITTED"

def federal_training_probe():
    # Only read-only WSDL connectivity, not a grant filing.
    ctx=ssl.create_default_context()
    ctx.load_cert_chain(os.environ["GRANTS_S2S_CERT"],os.environ["GRANTS_S2S_KEY"])
    with urllib.request.urlopen(TRAINING+"?wsdl",context=ctx,timeout=30) as res:
        require(res.status==200,"Training WSDL unavailable")
        return {"state":"WSDL_RETRIEVED_NOT_AOR_VERIFIED","bytes":len(res.read())}

def main():
    p=argparse.ArgumentParser()
    sub=p.add_subparsers(dest="mode",required=True)
    sub.add_parser("smoke")
    sub.add_parser("federal-training-probe")
    b=sub.add_parser("portal-review"); b.add_argument("url"); b.add_argument("profile",type=pathlib.Path)
    e=sub.add_parser("email"); e.add_argument("packet",type=pathlib.Path); e.add_argument("manifest",type=pathlib.Path); e.add_argument("attempts",type=pathlib.Path)
    a=p.parse_args()
    if a.mode=="smoke": print(browser_smoke())
    elif a.mode=="federal-training-probe": print(federal_training_probe())
    elif a.mode=="portal-review": print(portal_review(a.url,a.profile))
    else: print(email_application(a.packet.read_bytes(),json.loads(a.manifest.read_text()),a.attempts))

if __name__=="__main__": main()

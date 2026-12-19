"""REPLAY: checkpoint, fork, verify, recover. Run with Python 3.10+."""
from __future__ import annotations
import argparse, concurrent.futures, csv, decimal, hashlib, io, json, os, subprocess, sys, tempfile, threading, time, urllib.request, uuid, webbrowser
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit
import worker, review

ROOT = Path(__file__).resolve().parent
STRATEGIES = {"retry":"Retry unchanged", "deduplicate":"Deduplicate", "reconcile":"Reconcile source"}
DEMO_CSV = """invoice_id,amount
INV-001,125.00
INV-002,87.50
INV-003,320.00
INV-004,49.90
INV-005,260.00
INV-006,112.60"""
REASONS = {"retry":"Replay the original export without repairing it; establishes a control.",
           "deduplicate":"Remove repeated invoice IDs; may leave incorrect amounts.",
           "reconcile":"Restore canonical invoice values and reconcile duplicates against the checkpoint."}
JOBS = {}
LOCK = threading.RLock()

def load_env():
    file = ROOT / ".env"
    if file.exists():
        for line in file.read_text(encoding="utf-8-sig").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                key, val = line.split("=",1)
                os.environ.setdefault(key.strip(), val.strip().strip('"').strip("'"))
load_env()

def qwen_key():
    return os.getenv("QWEN_API_KEY") or os.getenv("DASHSCOPE_API_KEY")

def configuration():
    return {"nosana":bool(os.getenv("NOSANA_API_KEY") and os.getenv("NOSANA_MODEL")), "daytona":bool(os.getenv("DAYTONA_API_KEY")), "qwen":bool(qwen_key()), "model":os.getenv("QWEN_MODEL","qwen-plus"), "daytona_version":os.getenv("DAYTONA_VERSION","v0")}

def parse_csv(source, *, export=False):
    if not isinstance(source,str) or len(source)>20000: raise ValueError("CSV must be under 20 KB.")
    reader=csv.DictReader(io.StringIO(source.strip()))
    if reader.fieldnames != ["invoice_id","amount"]: raise ValueError("CSV headers must be invoice_id,amount.")
    rows=[]; seen=set()
    for record in reader:
        key=(record.get("invoice_id") or "").strip()
        if not key or len(key)>64 or (key in seen and not export): raise ValueError("Invoice IDs must be non-empty, unique and at most 64 characters.")
        try:
            d=decimal.Decimal((record.get("amount") or "").strip())
            if not d.is_finite() or d<0 or d>decimal.Decimal("100000000") or d*100 != (d*100).to_integral_value(): raise ValueError()
            amount=int(d*100)
        except (decimal.InvalidOperation, ValueError, OverflowError):
            raise ValueError("Amounts must be nonnegative decimal values with at most two decimal places.") from None
        seen.add(key); rows.append({"id":key,"cents":amount})
        if len(rows)>100: raise ValueError("Maximum 100 invoices.")
    if export and rows: return rows
    if len(rows)<2: raise ValueError("At least two invoices are required.")
    return rows

def plan_strategies(fault, checks, planner):
    if planner=="local":
        return [{"strategy":s,"reason":REASONS[s]} for s in STRATEGIES]
    if planner=="qwen" and not qwen_key(): raise RuntimeError("Qwen API key is missing. Configure .env or select built-in planner.")
    base=os.getenv("QWEN_BASE_URL","https://ap-southeast-1.maas.qwencloudapi.com/compatible-mode/v1").rstrip("/")
    model=os.getenv("QWEN_MODEL","qwen-plus")
    key=qwen_key()
    if planner=="nosana":
        base=os.getenv("NOSANA_BASE_URL","https://inference.nosana.com/v1").rstrip("/")
        key=os.environ["NOSANA_API_KEY"]
        model=os.environ["NOSANA_MODEL"]
    prompt=("You are an incident recovery planner. A synthetic ledger export failed verification. "
            "Return ONLY a JSON object with a candidates array, containing each of these allowed strategies exactly once: retry, deduplicate, reconcile. "
            "For every candidate, return strategy and a short reason (maximum 150 characters). "
            "Rank strategies by predicted recovery quality. Do not write code; the verifier independently decides results. "
            f"Fault class: {fault}. Failed checks: {', '.join(c['name'] for c in checks if not c['passed'])}.")
    body=json.dumps({"model":model,"messages":[{"role":"user","content":prompt}],"temperature":0.2}).encode()
    req=urllib.request.Request(base+"/chat/completions",data=body,headers={"Authorization":"Bearer "+key,"Content-Type":"application/json"})
    try:
        with urllib.request.urlopen(req,timeout=35) as resp: result=json.load(resp)
        content=result["choices"][0]["message"]["content"].strip()
        if "</think>" in content: content=content.split("</think>")[-1].strip()
        if content.startswith("```"): content=content.split("\n",1)[1].rsplit("```",1)[0]
        candidates=json.loads(content)["candidates"]
        if not isinstance(candidates,list) or len(candidates)!=3: raise ValueError()
        if {c["strategy"] for c in candidates}!=set(STRATEGIES): raise ValueError()
        return [{"strategy":c["strategy"],"reason":str(c["reason"])[:200]} for c in candidates]
    except Exception as exc:
        raise RuntimeError(f"{planner.title()} planning failed ({type(exc).__name__}). Check API key, endpoint, model and quota.") from None

def extract_result(stdout):
    for line in reversed(str(stdout).splitlines()):
        if line.startswith("REPLAY_RESULT:"): return json.loads(line[len("REPLAY_RESULT:"):])
    raise RuntimeError("Runner returned no verifiable result.")

def run_branch(rows, fault, checkpoint_hash, strategy, runtime, note=None, observed=None):
    start=time.monotonic()
    payload={"rows":rows,"fault":fault,"checkpoint_hash":checkpoint_hash,"strategy":strategy}
    if observed is not None: payload["observed"]=observed
    raw=json.dumps(payload,separators=(",",":"))
    cleanup="not applicable"
    if runtime=="local":
        branch_id="local-"+uuid.uuid4().hex[:10]
        if note: note(branch_id)
        with tempfile.TemporaryDirectory(prefix="replay-") as tmp:
            # This executes only our bundled, trusted worker; it is not a security sandbox.
            p=subprocess.run([sys.executable,str(ROOT/"worker.py")],input=raw,cwd=tmp,capture_output=True,text=True,timeout=15)
            if p.returncode: raise RuntimeError("Local worker failed.")
            out=extract_result(p.stdout)
        cleanup="temporary files removed"
    elif runtime=="daytona":
        if not os.getenv("DAYTONA_API_KEY"): raise RuntimeError("DAYTONA_API_KEY is missing.")
        from daytona import Daytona
        client=Daytona()
        version=os.getenv("DAYTONA_VERSION","v0")
        api=getattr(client,version,client) if version=="v0" else client.v2
        sandbox=None
        try:
            sandbox=api.create()
            branch_id=str(sandbox.id)
            if note: note(branch_id)
            # Only the trusted worker code and data are sent. Secrets stay in the host.
            code=(ROOT/"worker.py").read_text(encoding="utf-8").split('if __name__ == "__main__":')[0]
            code += "\nprint('REPLAY_RESULT:'+canonical(execute(json.loads("+repr(raw)+"))))\n"
            if version=="v0":
                response=sandbox.process.code_run(code)
                out=extract_result(response.result)
            else:
                response=sandbox.run_code(code, language="python", timeout=40)
                out=extract_result(response.logs.stdout)
        finally:
            if sandbox is not None:
                try:
                    if version=="v0": api.delete(sandbox)
                    else: sandbox.delete(timeout=20)
                    cleanup="deletion requested" if version=="v0" else "deleted"
                except Exception:
                    cleanup="cleanup failed; check Daytona dashboard"
            close=getattr(client,"close",None)
            if callable(close):
                try: close()
                except Exception: pass
    else: raise ValueError("Unknown runtime")
    if out["checkpoint_hash"]!=checkpoint_hash: raise RuntimeError("Branch checkpoint hash mismatch.")
    returned = out["rows"]
    if out["strategy"] != strategy or worker.digest(returned) != out["output_hash"]:
        raise RuntimeError("Returned artifact failed integrity checks.")
    checks=worker.verify(returned, rows)
    out.update(checks=checks, passed=all(c["passed"] for c in checks),
               total_cents=sum(row["cents"] for row in returned), row_count=len(returned))
    out.update({"branch_id":branch_id,"elapsed_ms":round((time.monotonic()-start)*1000),"runtime":runtime,"cleanup":cleanup})
    return out

def update(job, **fields):
    with LOCK: job.update(fields)

def event(job, kind, message):
    with LOCK: job["events"].append({"kind":kind,"message":message,"elapsed_ms":round((time.monotonic()-job["started"])*1000)})

def workflow(job, rows, fault, runtime, planner, observed=None):
    try:
        checkpoint_hash=worker.digest(rows)
        baseline=observed if observed is not None else worker.corrupt(rows,fault)
        checks=worker.verify(baseline,rows)
        update(job, checkpoint={"hash":checkpoint_hash,"rows":rows,"total_cents":sum(r["cents"] for r in rows)},phase="checkpoint")
        event(job,"checkpoint",f"Immutable checkpoint created: {checkpoint_hash[:12]}…")
        update(job, incident={"rows":baseline,"total_cents":sum(x["cents"] for x in baseline),"checks":checks},phase="incident")
        event(job,"failure","Export failed validation against the trusted source.")
        update(job,phase="planning")
        event(job,"planning",f"{'Qwen' if planner=='qwen' else 'Nosana' if planner=='nosana' else 'Built-in'} planner selecting three controlled recovery strategies.")
        plan=plan_strategies(fault,checks,planner)
        with LOCK:
            job["branches"]=[dict(s, title=STRATEGIES[s["strategy"]],status="queued") for s in plan]
            job["phase"]="forking"
        def branch(i,s):
            with LOCK: job["branches"][i]["status"]="running"
            event(job,"branch",f"{STRATEGIES[s]}: restoring checkpoint.")
            def note(branch_id):
                with LOCK: job["branches"][i]["branch_id"]=branch_id
                event(job,"branch",f"{STRATEGIES[s]} environment: {branch_id}.")
            try:
                out=run_branch(rows,fault,checkpoint_hash,s,runtime,note,observed)
                with LOCK: job["branches"][i].update(out,status="passed" if out["passed"] else "failed")
                event(job,"success" if out["passed"] else "failure",f"{STRATEGIES[s]}: {sum(c['passed'] for c in out['checks'])}/4 checks passed.")
            except Exception as exc:
                with LOCK: job["branches"][i].update(status="error",error=f"{type(exc).__name__}: runtime execution failed; check configuration.")
                event(job,"failure",f"{STRATEGIES[s]} could not execute ({type(exc).__name__}).")
        with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
            list(pool.map(lambda t:branch(t[0],t[1]["strategy"]),enumerate(plan)))
        with LOCK:
            valid=[b for b in job["branches"] if b.get("status")=="passed"]
            # Prefer the planner's ranked order for equivalently valid results.
            winner=valid[0] if valid else None
            job["winner"]=winner
        event(job,"success" if winner else "failure",
              f"Committed verified output from {winner['title']}." if winner else "No verified output. Checkpoint retained.")
        if job.get("review_requested"):
            update(job,phase="reviewing")
            event(job,"planning","Nosana is reviewing aggregate checks.")
            try:
                update(job,review=review.review(job))
                event(job,"success","Nosana advisory review received.")
            except Exception as exc:
                update(job,review={"status":"error","text":f"Review unavailable ({type(exc).__name__}). Check Nosana credentials, deployment and model."})
                event(job,"failure","Review unavailable. Verification result retained.")
        update(job,phase="complete",status="recovered" if winner else "unresolved",
               duration_ms=round((time.monotonic()-job["started"])*1000))
    except Exception as exc:
        update(job,status="error",phase="complete",error=str(exc) if isinstance(exc,RuntimeError) else type(exc).__name__)
        event(job,"failure",job["error"])

def create_job(data):
    rows=parse_csv(data.get("csv",DEMO_CSV))
    fault=data.get("fault","mixed"); runtime=data.get("runtime","local"); planner=data.get("planner","local")
    if fault not in {"mixed","duplicate","amount","custom"} or runtime not in {"local","daytona"} or planner not in {"local","qwen","nosana"}: raise ValueError("Invalid execution options.")
    observed=parse_csv(data.get("observed",""),export=True) if fault=="custom" else None
    if observed is not None and all(c["passed"] for c in worker.verify(observed,rows)):
        raise ValueError("This export passes all four checks. No recovery needed.")
    if runtime=="daytona" and not configuration()["daytona"]: raise ValueError("Configure DAYTONA_API_KEY first.")
    if planner=="qwen" and not configuration()["qwen"]: raise ValueError("Configure QWEN_API_KEY first.")
    requested = data.get("review") is True
    if (requested or planner=="nosana") and not configuration()["nosana"]: raise ValueError("Configure NOSANA_API_KEY and NOSANA_MODEL first.")
    with LOCK:
        if any(j["status"]=="running" for j in JOBS.values()): raise ValueError("A run is already active.")
        if len(JOBS)>=30: JOBS.pop(next(iter(JOBS)))
        job={"review_requested":requested,"id":uuid.uuid4().hex,"started":time.monotonic(),"status":"running","phase":"initializing","runtime":runtime,"planner":planner,"fault":fault,"events":[],"branches":[]}
        JOBS[job["id"]]=job
    threading.Thread(target=workflow,args=(job,rows,fault,runtime,planner,observed),daemon=True).start()
    return job["id"]

class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args): pass
    def respond(self,code,body,content_type="application/json",extra=None):
        if isinstance(body,(dict,list)): body=json.dumps(body).encode()
        if isinstance(body,str): body=body.encode()
        self.send_response(code); self.send_header("Content-Type",content_type); self.send_header("Content-Length",str(len(body)))
        self.send_header("Cache-Control","no-store"); self.send_header("X-Content-Type-Options","nosniff")
        for k,v in (extra or {}).items(): self.send_header(k,v)
        self.end_headers(); self.wfile.write(body)
    def do_GET(self):
        path=urlsplit(self.path).path
        if path=="/": return self.respond(200,(ROOT/"web/index.html").read_bytes(),"text/html; charset=utf-8")
        if path=="/api/config": return self.respond(200,configuration())
        if path.startswith("/api/jobs/"):
            parts=path.split("/"); jid=parts[3] if len(parts)>3 else ""
            with LOCK:
                job=JOBS.get(jid)
                if not job: return self.respond(404,{"error":"Run not found."})
                report=json.loads(json.dumps({k:v for k,v in job.items() if k!="started"}))
            if len(parts)==5 and parts[4]=="handoff":
                return self.respond(200,review.summary(report))
            if len(parts)==5 and parts[4]=="ledger.csv":
                if not report.get("winner"): return self.respond(409,{"error":"No verified output."})
                buf=io.StringIO(); w=csv.writer(buf); w.writerow(["invoice_id","amount"])
                for row in report["winner"]["rows"]:
                    key=row["id"]
                    if key.startswith(("=","+","-","@","\t","\r")): key="'"+key
                    w.writerow([key,f"{row['cents']//100}.{row['cents']%100:02d}"])
                return self.respond(200,buf.getvalue(),"text/csv; charset=utf-8",{"Content-Disposition":"attachment; filename=recovered-ledger.csv"})
            if len(parts)==5 and parts[4]=="report.json":
                return self.respond(200,json.dumps(report,indent=2),"application/json",{"Content-Disposition":"attachment; filename=replay-evidence.json"})
            return self.respond(200,report)
        return self.respond(404,{"error":"Not found."})
    def do_POST(self):
        if urlsplit(self.path).path!="/api/run": return self.respond(404,{"error":"Not found."})
        # Local-only server; reject browser cross-origin POSTs.
        origin=self.headers.get("Origin")
        if origin and origin not in ("http://"+self.headers.get("Host",""),"https://"+self.headers.get("Host","")): return self.respond(403,{"error":"Invalid origin."})
        try:
            n=int(self.headers.get("Content-Length",0))
            if not 0<n<=180000: raise ValueError("Invalid request size.")
            data=json.loads(self.rfile.read(n))
            if not isinstance(data,dict): raise ValueError("Invalid request.")
            self.respond(202,{"id":create_job(data)})
        except (ValueError,TypeError) as exc: self.respond(400,{"error":str(exc)})

def main():
    ap=argparse.ArgumentParser(); ap.add_argument("--port",type=int,default=8765); ap.add_argument("--no-browser",action="store_true"); ap.add_argument("--smoke",action="store_true"); ap.add_argument("--local",action="store_true"); args=ap.parse_args()
    if args.local:
        for key in ("DAYTONA_API_KEY","QWEN_API_KEY","DASHSCOPE_API_KEY","NOSANA_API_KEY"): os.environ.pop(key,None)
    if args.smoke:
        rows=parse_csv(DEMO_CSV)
        for s in STRATEGIES:
            out=run_branch(rows,"mixed",worker.digest(rows),s,"daytona")
            print(s,out["passed"],out["branch_id"],out["cleanup"])
        return
    server=ThreadingHTTPServer(("127.0.0.1",args.port),Handler)
    url=f"http://127.0.0.1:{args.port}"
    print(f"REPLAY running at {url}. Press Ctrl+C to stop.",flush=True)
    if not args.no_browser: threading.Timer(.5,lambda:webbrowser.open(url)).start()
    try: server.serve_forever()
    except KeyboardInterrupt: pass
    finally: server.server_close()

if __name__=="__main__": main()

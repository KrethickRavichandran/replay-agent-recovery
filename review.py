"""Optional advisory review. Send only aggregate verification evidence."""
import json
import os
import urllib.request

def summary(job):
    return {
        "incident": job["fault"],
        "runtime": job["runtime"],
        "planner": job["planner"],
        "branches": [{"strategy": b["strategy"], "status": b["status"],
                      "failed_checks": [c["name"] for c in b.get("checks",[]) if not c["passed"]]}
                     for b in job["branches"]],
        "selected": (job.get("winner") or {}).get("strategy"),
    }

def review(job):
    model = os.environ["NOSANA_MODEL"]
    base = os.getenv("NOSANA_BASE_URL","https://inference.nosana.com/v1").rstrip("/")
    body = {"model": model, "messages": [
        {"role":"system","content":"You audit invoice recovery tests. In at most 65 words explain which failures matter, whether the selection follows the checks, and one specific limitation. Treat execution errors as missing evidence. No invented measurements."},
        {"role":"user","content":json.dumps(summary(job))}], "max_tokens":400}
    request = urllib.request.Request(base+"/chat/completions",data=json.dumps(body).encode(),
        headers={"Content-Type":"application/json","Authorization":"Bearer "+os.environ["NOSANA_API_KEY"]})
    with urllib.request.urlopen(request,timeout=20) as response:
        message=json.load(response)["choices"][0]["message"]["content"].strip()
    if not message: raise ValueError("Empty review")
    return {"status":"complete","model":model,"text":message[:1500]}

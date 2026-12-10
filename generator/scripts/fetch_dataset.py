"""Fetch a whole data.gov.il datastore resource to gzipped JSONL. Usage: fetch_dataset.py RESOURCE_ID OUT [fields]"""
import gzip, json, sys, time, urllib.parse, urllib.request
R, out = sys.argv[1], sys.argv[2]
fields = sys.argv[3] if len(sys.argv) > 3 else None
PAGE = 32000
def get(offset):
    p = {"resource_id": R, "limit": PAGE, "offset": offset, "include_total": "false", "sort": "_id"}
    if fields: p["fields"] = fields
    for a in range(10):
        try:
            with urllib.request.urlopen("https://data.gov.il/api/3/action/datastore_search?" + urllib.parse.urlencode(p), timeout=180) as r:
                return json.load(r)["result"]["records"]
        except Exception as e:
            print("retry", offset, e, flush=True); time.sleep(min(2 ** a, 60))
    raise SystemExit("failed")
import os
n = 0
if os.path.exists(out):                      # resume: count rows already written (gzip append adds a member)
    try:
        with gzip.open(out, "rt", encoding="utf-8") as f:
            for line in f:
                if line.endswith("\n"): n += 1
    except EOFError: n = 0
mode = "at" if n else "wt"
with gzip.open(out, mode, encoding="utf-8") as f:
    while True:
        recs = get(n)
        for r in recs: f.write(json.dumps(r, ensure_ascii=False) + "\n")
        n += len(recs); print(out, n, flush=True)
        if len(recs) < PAGE: break

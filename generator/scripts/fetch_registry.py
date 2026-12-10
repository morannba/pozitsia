"""Pull the active vehicle registry from data.gov.il (CKAN datastore_search, no key)
and write a gzipped CSV with the fields needed for model+year pages."""
import csv, gzip, json, sys, time, urllib.parse, urllib.request

R = "053cea08-09bc-40ec-8f7a-156f0677aff3"
FIELDS = ["_id", "mispar_rechev", "tozeret_cd", "degem_cd", "degem_manoa", "tozeret_nm", "kinuy_mishari", "degem_nm", "shnat_yitzur", "sug_delek_nm",
          "baalut", "ramat_gimur", "ramat_eivzur_betihuty", "kvutzat_zihum", "tzeva_rechev",
          "moed_aliya_lakvish", "mivchan_acharon_dt", "sug_degem", "zmig_kidmi"]
PAGE = 32000
out = sys.argv[1]

def get(offset):
    q = urllib.parse.urlencode({"resource_id": R, "limit": PAGE, "offset": offset,
                                "include_total": "false", "fields": ",".join(FIELDS), "sort": "_id"})
    for attempt in range(10):
        try:
            with urllib.request.urlopen("https://data.gov.il/api/3/action/datastore_search?" + q, timeout=180) as r:
                return json.load(r)["result"]["records"]
        except Exception as e:
            print("retry", offset, e, flush=True); time.sleep(min(2 ** attempt, 60))
    raise SystemExit("failed at offset %d" % offset)

with gzip.open(out, "wt", newline="", encoding="utf-8") as f:
    w = csv.writer(f); w.writerow(FIELDS)
    offset = 0
    while True:
        recs = get(offset)
        for r in recs: w.writerow([r.get(k) for k in FIELDS])
        offset += len(recs)
        print(offset, flush=True)
        if len(recs) < PAGE: break

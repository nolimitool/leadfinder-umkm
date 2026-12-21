import os,json,re,urllib.request,csv,io,time
from http.server import BaseHTTPRequestHandler,HTTPServer
from urllib.parse import urlparse,parse_qs
KEY=os.environ.get("CONTEXT_DEV_API_KEY","")
CACHE={}  # query -> (timestamp, rows); CSV reuses search result, no double credit spend
CACHE_TTL=900
def ctx(path,payload):
    req=urllib.request.Request("https://api.context.dev/v1"+path,data=json.dumps(payload).encode(),headers={"Content-Type":"application/json","Authorization":"Bearer "+KEY})
    with urllib.request.urlopen(req,timeout=60) as r: return json.load(r)
def leads(q):
    q=q.strip()[:120]
    hit=CACHE.get(q.lower())
    if hit and time.time()-hit[0]<CACHE_TTL: return hit[1]
    res=ctx("/search",{"query":q+" kontak email whatsapp"})["results"]
    out=[]
    for r in res[:10]:
        item={"nama":r.get("title",""),"website":r.get("url",""),"deskripsi":r.get("description",""),"email":"","whatsapp":""}
        try:
            md=ctx("/web/scrape",{"url":r["url"],"formats":{"markdown":True}})
            text=json.dumps(md)
            m=re.search(r"[\w.+-]+@[\w-]+\.[\w.]+",text); item["email"]=m.group(0) if m else ""
            w=re.search(r"(?:wa\.me/|whatsapp[^0-9]{0,20})(\+?62[0-9]{8,14}|08[0-9]{8,13})",text,re.I)
            if w:
                num=w.group(1).lstrip("+")
                item["whatsapp"]="62"+num[1:] if num.startswith("0") else num
        except Exception: pass
        out.append(item)
    CACHE[q.lower()]=(time.time(),out)
    return out
PAGE=open(os.path.join(os.path.dirname(__file__),"index.html")).read()
class H(BaseHTTPRequestHandler):
    def send(self,code,body,ct):
        b=body.encode() if isinstance(body,str) else body
        self.send_response(code); self.send_header("Content-Type",ct); self.end_headers(); self.wfile.write(b)
    def do_GET(self):
        u=urlparse(self.path); q=parse_qs(u.query).get("q",[""])[0].strip()
        if u.path in ("/api","/csv"):
            if not KEY:
                return self.send(503,json.dumps({"error":"Pencarian belum aktif. Coba lagi nanti."}),"application/json")
            if not q:
                return self.send(400,json.dumps({"error":"Isi kategori dan kota dulu."}),"application/json")
            try: rows=leads(q)
            except Exception:
                return self.send(502,json.dumps({"error":"Pencarian gagal, coba lagi sebentar."}),"application/json")
            if u.path=="/api":
                return self.send(200,json.dumps(rows),"application/json")
            s=io.StringIO(); w=csv.DictWriter(s,fieldnames=["nama","website","email","whatsapp","deskripsi"]); w.writeheader(); w.writerows(rows)
            return self.send(200,s.getvalue(),"text/csv")
        self.send(200,PAGE,"text/html")
    def log_message(self,*a): pass
if __name__=="__main__": HTTPServer(("0.0.0.0",int(os.environ.get("PORT","8787"))),H).serve_forever()

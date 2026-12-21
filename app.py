import os,json,re,urllib.request,csv,io
from http.server import BaseHTTPRequestHandler,HTTPServer
from urllib.parse import urlparse,parse_qs
KEY=os.environ.get("CONTEXT_DEV_API_KEY","")
def ctx(path,payload):
    req=urllib.request.Request("https://api.context.dev/v1"+path,data=json.dumps(payload).encode(),headers={"Content-Type":"application/json","Authorization":"Bearer "+KEY})
    with urllib.request.urlopen(req,timeout=60) as r: return json.load(r)
def leads(q):
    res=ctx("/search",{"query":q+" kontak email whatsapp"})["results"]
    out=[]
    for r in res[:10]:
        item={"nama":r.get("title",""),"website":r.get("url",""),"deskripsi":r.get("description",""),"email":"","whatsapp":""}
        try:
            md=ctx("/web/scrape",{"url":r["url"],"formats":{"markdown":True}})
            text=json.dumps(md)
            m=re.search(r"[\w.+-]+@[\w-]+\.[\w.]+",text); item["email"]=m.group(0) if m else ""
            w=re.search(r"(?:wa\.me/|whatsapp[^0-9]{0,20})(\+?62[0-9]{8,14}|08[0-9]{8,13})",text,re.I); item["whatsapp"]=w.group(1) if w else ""
        except Exception: pass
        out.append(item)
    return out
PAGE=open(os.path.join(os.path.dirname(__file__),"index.html")).read()
class H(BaseHTTPRequestHandler):
    def do_GET(self):
        u=urlparse(self.path); q=parse_qs(u.query).get("q",[""])[0]
        if u.path=="/api":
            data=leads(q) if KEY else {"error":"CONTEXT_DEV_API_KEY belum diset"}
            b=json.dumps(data).encode(); ct="application/json"
        elif u.path=="/csv":
            rows=leads(q); s=io.StringIO(); w=csv.DictWriter(s,fieldnames=["nama","website","email","whatsapp","deskripsi"]); w.writeheader(); w.writerows(rows)
            b=s.getvalue().encode(); ct="text/csv"
        else: b=PAGE.encode(); ct="text/html"
        self.send_response(200); self.send_header("Content-Type",ct); self.end_headers(); self.wfile.write(b)
    def log_message(self,*a): pass
if __name__=="__main__": HTTPServer(("0.0.0.0",int(os.environ.get("PORT","8787"))),H).serve_forever()

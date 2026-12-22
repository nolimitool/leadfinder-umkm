import os,json,re,urllib.request,csv,io,time,hashlib,base64,uuid,smtplib
from email.message import EmailMessage
from http.server import BaseHTTPRequestHandler,HTTPServer
from urllib.parse import urlparse,parse_qs
KEY=os.environ.get("CONTEXT_DEV_API_KEY","")
MID_SERVER=os.environ.get("MIDTRANS_SERVER_KEY","")
MID_CLIENT=os.environ.get("MIDTRANS_CLIENT_KEY","")
MID_PROD=os.environ.get("MIDTRANS_PRODUCTION","")=="1" or (MID_SERVER.startswith("Mid-") and not MID_SERVER.startswith("SB-"))
PRICE=49000
import threading
DATA_FILE=os.environ.get("DATA_FILE","/tmp/leadfinder-data.json")
_lock=threading.Lock()
def _load():
    try:
        d=json.load(open(DATA_FILE)); return d.get("orders",{}),d.get("members",{}),d.get("accounts",{})
    except Exception: return {},{},{}
def _save():
    try:
        os.makedirs(os.path.dirname(DATA_FILE),exist_ok=True)
        with _lock: json.dump({"accounts":ACCOUNTS,"orders":ORDERS,"members":{k:{kk:vv for kk,vv in v.items()} for k,v in MEMBERS.items()}},open(DATA_FILE,"w"))
    except Exception: pass
ORDERS,_saved_members,_saved_accounts=_load()
TG_TOKEN=os.environ.get("TELEGRAM_BOT_TOKEN","")
TG_CHAT=os.environ.get("TELEGRAM_CHAT_ID","")
ADMIN_KEY=os.environ.get("ADMIN_KEY","")
SMTP_USER=os.environ.get("SMTP_USER",""); SMTP_PASS=os.environ.get("SMTP_APP_PASSWORD","").replace(" ","") or os.environ.get("SMTP_KEY","").replace(" ",""); RESEND_KEY=os.environ.get("RESEND_API_KEY",""); FROM_EMAIL=os.environ.get("FROM_EMAIL","LeadFinder UMKM <onboarding@resend.dev>"); BREVO_KEY=os.environ.get("BREVO_API_KEY","")
def send_code_email(email,code):
    if BREVO_KEY:
        try:
            payload={"sender":{"name":"LeadFinder UMKM","email":SMTP_USER or "opetdev06@gmail.com"},"to":[{"email":email}],"subject":"Kode Akses LeadFinder UMKM Kamu","textContent":"Halo,\n\nPembayaran kamu terkonfirmasi. Akun LeadFinder UMKM kamu aktif 30 hari dengan pencarian sesuai plan.\n\nEmail: "+email+"\nKlik link ini untuk langsung aktif, tanpa input apa pun:\nhttps://leadfinder-umkm-production.up.railway.app/?email="+email+"&code="+code+"\n\nKode akses kamu: "+code+"\n\nSimpan email ini baik-baik."}
            req=urllib.request.Request("https://api.brevo.com/v3/smtp/email",data=json.dumps(payload).encode(),headers={"Content-Type":"application/json","api-key":BREVO_KEY})
            urllib.request.urlopen(req,timeout=20).read(); return True
        except Exception as e:
            globals()['LAST_EMAIL_ERROR']=type(e).__name__+': '+str(e)[:150]+' '+(e.read().decode(errors='ignore')[:250] if hasattr(e,'read') else ''); return False
    if RESEND_KEY:
        try:
            payload={"from":FROM_EMAIL,"to":[email],"subject":"Kode Akses LeadFinder UMKM Kamu","text":"Halo,\n\nPembayaran kamu terkonfirmasi. Akun LeadFinder UMKM kamu aktif 30 hari dengan pencarian sesuai plan.\n\nEmail: "+email+"\nKlik link ini untuk langsung aktif, tanpa input apa pun:\nhttps://leadfinder-umkm-production.up.railway.app/?email="+email+"&code="+code+"\n\nKode akses kamu: "+code+"\n\nSimpan email ini baik-baik."}
            req=urllib.request.Request("https://api.resend.com/emails",data=json.dumps(payload).encode(),headers={"Content-Type":"application/json","Authorization":"Bearer "+RESEND_KEY})
            urllib.request.urlopen(req,timeout=20).read(); return True
        except Exception as e:
            globals()['LAST_EMAIL_ERROR']=type(e).__name__+': '+str(e)[:200]; return False
    if not SMTP_USER or not SMTP_PASS: return False
    try:
        m=EmailMessage(); m["From"]=SMTP_USER; m["To"]=email; m["Subject"]="Kode Akses LeadFinder UMKM Kamu"
        m.set_content("Halo,\n\nPembayaran kamu terkonfirmasi. Akun LeadFinder UMKM kamu aktif 30 hari dengan pencarian sesuai plan.\n\nEmail: "+email+"\nKode akses: "+code+"\n\nSimpan kode ini baik-baik.\n\nLeadFinder UMKM")
        try:
            with smtplib.SMTP_SSL("smtp.gmail.com",465,timeout=20) as s:
                s.login(SMTP_USER,SMTP_PASS); s.send_message(m)
        except Exception:
            with smtplib.SMTP("smtp.gmail.com",587,timeout=20) as s:
                s.starttls(); s.login(SMTP_USER,SMTP_PASS); s.send_message(m)
        return True
    except Exception as e:
        globals()['LAST_EMAIL_ERROR']=type(e).__name__+': '+str(e)[:250]; return False
MEMBERS=_saved_members; ACCOUNTS=_saved_accounts  # email -> {code, expiry, quota}
def notify(text):
    if not TG_TOKEN or not TG_CHAT: return
    try:
        req=urllib.request.Request("https://api.telegram.org/bot"+TG_TOKEN+"/sendMessage",data=json.dumps({"chat_id":TG_CHAT,"text":text}).encode(),headers={"Content-Type":"application/json"})
        urllib.request.urlopen(req,timeout=15).read()
    except Exception: pass
def midtrans_token(email):
    oid="LF-"+uuid.uuid4().hex[:16]
    payload={"transaction_details":{"order_id":oid,"gross_amount":PRICE},"item_details":[{"id":"leadfinder-1bln","price":PRICE,"quantity":1,"name":"LeadFinder UMKM 1 bulan"}],"customer_details":{"email":email},"enabled_payments":["qris","gopay","shopeepay","bank_transfer","echannel"]}
    base="https://app.midtrans.com" if MID_PROD else "https://app.sandbox.midtrans.com"
    req=urllib.request.Request(base+"/snap/v1/transactions",data=json.dumps(payload).encode(),headers={"Content-Type":"application/json","Accept":"application/json","Authorization":"Basic "+base64.b64encode((MID_SERVER+":").encode()).decode()})
    with urllib.request.urlopen(req,timeout=30) as r: d=json.load(r)
    ORDERS[oid]={"email":email,"status":"pending","ts":time.time()}
    return oid,d["token"]
FREE_USAGE={}
CACHE={}  # query -> (timestamp, rows); CSV reuses search result, no double credit spend
CACHE_TTL=86400
def ctx(path,payload):
    req=urllib.request.Request("https://api.context.dev/v1"+path,data=json.dumps(payload).encode(),headers={"Content-Type":"application/json","Authorization":"Bearer "+KEY})
    with urllib.request.urlopen(req,timeout=60) as r: return json.load(r)
def normalize_wa(raw,international=False):
    raw=raw.strip(); digits=re.sub(r"\D","",raw)
    if digits.startswith("00"): digits=digits[2:]; international=True
    if raw.startswith("+") or international:
        pass  # already carries a country code
    elif digits.startswith("08"):
        digits="62"+digits[1:]  # Indonesian mobile in local format
    elif digits.startswith("0"):
        return ""  # local format, country unknown: a guessed code dials a stranger
    return digits if 8<=len(digits)<=15 and not digits.startswith("0") else ""
def leads(q):
    q=q.strip()[:120]
    hit=CACHE.get(q.lower())
    if hit and time.time()-hit[0]<CACHE_TTL: return hit[1]
    res=ctx("/search",{"query":q+" contact email whatsapp phone"})["results"]
    out=[]
    for r in res[:20]:
        item={"nama":r.get("title",""),"website":r.get("url",""),"deskripsi":r.get("description",""),"email":"","whatsapp":""}
        try:
            md=ctx("/web/scrape",{"url":r["url"],"formats":{"markdown":True}})
            text=json.dumps(md)
            m=re.search(r"[\w.+-]+@[\w-]+\.[\w.]+",text); item["email"]=m.group(0) if m else ""
            w=re.search(r"(wa\.me/|whatsapp[^0-9+]{0,20})(\+?[0-9][0-9 \-]{7,16}[0-9])",text,re.I)
            if w: item["whatsapp"]=normalize_wa(w.group(2),international=w.group(1).lower().startswith("wa.me"))
        except Exception: pass
        out.append(item)
    CACHE[q.lower()]=(time.time(),out)
    return out
PAGE=open(os.path.join(os.path.dirname(__file__),"index.html")).read()
ADMIN_PAGE="""<!doctype html><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1"><title>Admin LeadFinder</title>
<body style="font-family:system-ui;max-width:760px;margin:32px auto;padding:0 16px;background:#0f172a;color:#e2e8f0">
<h1>Admin LeadFinder</h1><p>Masukkan ADMIN_KEY, lihat konfirmasi masuk, klik Aktivasi. Kode akses pelanggan muncul untuk kamu kirim ke emailnya.</p>
<input id=k type=password placeholder=ADMIN_KEY style="width:70%;padding:12px;border-radius:10px;border:1px solid #334155;background:#1e293b;color:#fff">
<button onclick=load() style="padding:12px 20px;border-radius:10px;border:0;background:#2563eb;color:#fff;font-weight:700">Muat</button>
<button onclick=testmail() style="padding:12px 20px;border-radius:10px;border:0;background:#7c3aed;color:#fff;font-weight:700;margin-left:8px">Tes Email</button><div id=o style="margin-top:20px"></div>
<script>
async function testmail(){let r=await fetch('/admin/test-email',{method:'POST',headers:{'Content-Type':'application/json','X-Admin-Key':k.value},body:JSON.stringify({email:'opetdev06@gmail.com'})});let d=await r.json();alert(JSON.stringify(d))}
async function load(){let r=await fetch('/admin/orders',{headers:{'X-Admin-Key':k.value}});let d=await r.json();
if(d.error){o.textContent='Key salah.';return}
let rows=Object.entries(d.orders).map(([code,x])=>`<div style="background:#1e293b;border-radius:14px;padding:16px;margin:10px 0"><b>${x.email||''}</b> · ${x.status} · ${code}<br>Nama pengirim: <b>${x.nama||'-'}</b> · ${new Date(x.ts*1000).toLocaleString('id-ID')}<br>${x.proof?`<img src="${x.proof}" style="max-width:280px;border-radius:10px;margin-top:10px">`:'<i>Tidak ada bukti upload</i>'}<br><button onclick="act('${x.email}')" style="margin-top:10px;padding:10px 18px;border-radius:10px;border:0;background:#059669;color:#fff;font-weight:700">Aktivasi 30 hari / pencarian sesuai plan</button></div>`).join('');
let acc=(d.accounts||[]).map(e=>{let m=d.members[e];let aktif=m&&m.expiry*1000>Date.now();
return `<div style="background:${aktif?'#14532d':'#1e293b'};border-radius:14px;padding:16px;margin:10px 0"><b>${e}</b> · ${aktif?('MEMBER AKTIF · sisa kuota '+m.quota):'FREE / belum berlangganan'}<br>${aktif?'':`<button onclick="act('${e}')" style="margin-top:10px;padding:10px 18px;border-radius:10px;border:0;background:#059669;color:#fff;font-weight:700">Aktivasi berlangganan</button>`}</div>`}).join('');
let mem=Object.entries(d.members).map(([e,m])=>`<div style="background:#14532d;border-radius:14px;padding:16px;margin:10px 0"><b>${e}</b><br>Kode akses: <b>${m.code}</b> · sisa kuota ${m.quota}</div>`).join('');
o.innerHTML='<h2>Akun terdaftar</h2>'+(acc||'<p>Belum ada akun.</p>')+'<h2>Konfirmasi masuk</h2>'+(rows||'<p>Belum ada.</p>')+'<h2>Member aktif</h2>'+(mem||'<p>Belum ada.</p>')}
async function act(email){let plan=prompt('Plan: lite (Rp7rb/100), plus (Rp14rb/300), pro (Rp20rb/1000)','pro');if(!plan)return;let r=await fetch('/admin/activate',{method:'POST',headers:{'Content-Type':'application/json','X-Admin-Key':k.value},body:JSON.stringify({email,plan})});let d=await r.json();
alert(d.ok?(d.emailed?('Aktif! Kode otomatis terkirim ke '+email):('Aktif, tapi email otomatis belum jalan. Kode: '+d.code)):'Gagal');load()}
</script>"""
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
            mem_email=(self.headers.get("X-Member-Email") or "").strip().lower(); mem_code=(self.headers.get("X-Member-Code") or "").strip().upper()
            member=MEMBERS.get(mem_email) if mem_email else None
            is_member=bool(member and mem_code and member["code"]==mem_code and member["expiry"]>time.time() and member["quota"]>0)
            if not is_member and u.path=="/api":
                ip=self.headers.get("X-Forwarded-For",self.client_address[0]).split(",")[0].strip()
                day=time.strftime("%Y-%m-%d"); key=ip+"|"+day
                if FREE_USAGE.get(key,0)>=3:
                    return self.send(429,json.dumps({"error":"Batas gratis hari ini habis (3 pencarian). Berlangganan mulai Rp7.000 untuk lanjut."}),"application/json")
                FREE_USAGE[key]=FREE_USAGE.get(key,0)+1
            if u.path=="/csv" and (not is_member or member.get("plan","pro")=="lite"):
                return self.send(403,"Export CSV tersedia di plan Plus dan Pro.","text/plain")
            if mem_code and not is_member:
                return self.send(403,json.dumps({"error":"Kode akses tidak valid, kedaluwarsa, atau kuota habis."}),"application/json")
            cached=q.lower() in CACHE and time.time()-CACHE[q.lower()][0]<CACHE_TTL
            try: rows=leads(q)
            except Exception:
                return self.send(502,json.dumps({"error":"Pencarian gagal, coba lagi sebentar."}),"application/json")
            if is_member and u.path=="/api" and not cached: member["quota"]-=1; _save()
            if not is_member:
                rows=[dict(r,email="",whatsapp="",deskripsi=(r.get("deskripsi","")[:60]+"…")) for r in rows[:3]]
            elif member.get("plan","pro")=="lite":
                rows=rows[:10]
            if u.path=="/api":
                return self.send(200,json.dumps(rows),"application/json")
            s=io.StringIO(); w=csv.DictWriter(s,fieldnames=["nama","website","email","whatsapp","deskripsi"]); w.writeheader(); w.writerows(rows)
            return self.send(200,s.getvalue(),"text/csv")
        if u.path in ("/","/home","/search","/pricing","/login","/register","/setting"):
            route=u.path.strip("/") or "home"
            titles={"home":"LeadFinder UMKM — Cari Pelanggan Bisnis dalam Detik","search":"Search — LeadFinder UMKM","pricing":"Pricing — LeadFinder UMKM","login":"Login — LeadFinder UMKM","register":"Register — LeadFinder UMKM","setting":"Setting — LeadFinder UMKM"}
            html=open(os.path.join(os.path.dirname(__file__),"index.html"),encoding="utf-8").read()
            # Server-side route rendering: hide other pages in CSS before first paint,
            # so a phone never sees every page stacked while JS loads.
            css=f'[data-page]:not([data-page~="{route}"]){{display:none!important}}'
            if route!="search":
                css+="#hist,#tools,#o{display:none!important}"
            if route=="login":
                css+="#btnregister{display:none!important}"
            if route=="register":
                css+="#btnlogin{display:none!important}"
            import re as _re
            html=_re.sub(r"<title>.*?</title>",f"<title>{titles[route]}</title>",html,count=1)
            html=html.replace("</head>",f"<style>{css}</style></head>",1)
            html=html.replace("<body>",f'<body data-route="{route}">',1)
            heads={"login":"Login akun","register":"Daftar akun gratis","setting":"Setting akun"}
            if route in heads:
                html=html.replace("<summary>Login / Daftar akun</summary>",f"<summary>{heads[route]}</summary>",1)
            return self.send(200,html,"text/html")
        if u.path=="/admin":
            return self.send(200,ADMIN_PAGE,"text/html")
        if u.path=="/admin/orders":
            if not ADMIN_KEY or self.headers.get("X-Admin-Key")!=ADMIN_KEY: return self.send(403,json.dumps({"error":"forbidden"}),"application/json")
            return self.send(200,json.dumps({"orders":ORDERS,"members":MEMBERS,"accounts":sorted(ACCOUNTS.keys())}),"application/json")
        if u.path=="/hero.webp":
            return self.send(200,open(os.path.join(os.path.dirname(__file__),"hero.webp"),"rb").read(),"image/webp")
        if u.path.startswith("/qris-"):
            fn={"lite":"qris-lite.jpg","plus":"qris-plus.jpg","pro":"qris-pro.jpg"}.get(u.path[6:-4],"qris.jpg")
            p=os.path.join(os.path.dirname(__file__),fn)
            if not os.path.exists(p): p=os.path.join(os.path.dirname(__file__),"qris.jpg")
            return self.send(200,open(p,"rb").read(),"image/jpeg")
        if u.path=="/qris.jpg":
            return self.send(200,open(os.path.join(os.path.dirname(__file__),"qris.jpg"),"rb").read(),"image/jpeg")
        self.send(200,PAGE,"text/html")
    def do_POST(self):
        u=urlparse(self.path); n=int(self.headers.get("Content-Length","0")); raw=self.rfile.read(n) if n else b"{}"
        try: body=json.loads(raw or b"{}")
        except Exception: body={}
        if u.path=="/pay":
            if not MID_SERVER: return self.send(503,json.dumps({"error":"Pembayaran belum aktif."}),"application/json")
            email=str(body.get("email","")).strip()
            if "@" not in email: return self.send(400,json.dumps({"error":"Isi email yang valid."}),"application/json")
            try:
                oid,token=midtrans_token(email)
                return self.send(200,json.dumps({"order_id":oid,"token":token,"client_key":MID_CLIENT,"production":MID_PROD}),"application/json")
            except urllib.error.HTTPError as e:
                detail=e.read().decode(errors="ignore")[:300]
                return self.send(502,json.dumps({"error":"Midtrans menolak: "+detail}),"application/json")
            except Exception as e:
                return self.send(502,json.dumps({"error":"Gagal membuat pembayaran: "+type(e).__name__}),"application/json")
        if u.path=="/admin/test-email":
            if not ADMIN_KEY or self.headers.get("X-Admin-Key")!=ADMIN_KEY: return self.send(403,json.dumps({"error":"forbidden"}),"application/json")
            ok=send_code_email(str(body.get("email","opetdev06@gmail.com")),"TEST123")
            return self.send(200,json.dumps({"ok":ok,"smtp_user_set":bool(SMTP_USER),"smtp_pass_set":bool(SMTP_PASS),"resend_set":bool(RESEND_KEY),"brevo_set":bool(BREVO_KEY),"error":globals().get("LAST_EMAIL_ERROR","")}),"application/json")
        if u.path=="/admin/activate":
            if not ADMIN_KEY or self.headers.get("X-Admin-Key")!=ADMIN_KEY: return self.send(403,json.dumps({"error":"forbidden"}),"application/json")
            email=str(body.get("email","")).strip().lower()
            if "@" not in email: return self.send(400,json.dumps({"error":"email invalid"}),"application/json")
            code=uuid.uuid4().hex[:10].upper(); plan=str(body.get("plan","pro")); quota={"lite":100,"plus":300,"pro":1000}.get(plan,1000)
            old=MEMBERS.get(email,{}); MEMBERS[email]={"code":code,"expiry":time.time()+30*86400,"quota":quota,"plan":plan}; _save()
            for o in ORDERS.values():
                if o.get("email","").lower()==email: o["status"]="paid"
            emailed=send_code_email(email,code)
            return self.send(200,json.dumps({"ok":True,"email":email,"code":code,"quota":quota,"plan":plan,"emailed":emailed}),"application/json")
        if u.path in ("/register","/login"):
            email=str(body.get("email","")).strip().lower(); pw=str(body.get("password",""))
            if "@" not in email or len(pw)<6: return self.send(400,json.dumps({"error":"Email valid dan password minimal 6 karakter."}),"application/json")
            h=hashlib.sha256((email+":"+pw).encode()).hexdigest()
            if u.path=="/register":
                if email in ACCOUNTS: return self.send(409,json.dumps({"error":"Email sudah terdaftar, silakan login."}),"application/json")
                ACCOUNTS[email]={"pw":h,"ts":time.time()}; _save()
            elif ACCOUNTS.get(email,{}).get("pw")!=h:
                return self.send(401,json.dumps({"error":"Email atau password salah."}),"application/json")
            m=MEMBERS.get(email)
            active=bool(m and m["expiry"]>time.time() and m["quota"]>0)
            return self.send(200,json.dumps({"ok":True,"email":email,"active":active,"code":m["code"] if active else "","quota":m["quota"] if active else 0}),"application/json")
        if u.path=="/confirm":
            email=str(body.get("email","")).strip(); nama=str(body.get("nama","")).strip()[:80]
            proof=str(body.get("proof",""))[:1500000]
            if "@" not in email: return self.send(400,json.dumps({"error":"Email tidak valid."}),"application/json")
            if len(nama)<3: return self.send(400,json.dumps({"error":"Isi nama pengirim sesuai akun pembayaran."}),"application/json")
            code="LF-"+uuid.uuid4().hex[:8].upper()
            ORDERS[code]={"email":email,"nama":nama,"proof":proof,"plan":str(body.get("plan","pro")),"status":"awaiting_manual","ts":time.time()}; _save()
            notify("💰 Konfirmasi bayar LeadFinder\nEmail: "+email+"\nNama pengirim: "+nama+"\nKode: "+code+"\nPlan: "+str(body.get("plan","pro"))+"\nCocokkan nama+jam di mutasi DANA, cek bukti di panel admin, lalu aktivasi.")
            return self.send(200,json.dumps({"ok":True,"code":code}),"application/json")
        if u.path=="/midtrans/callback":
            oid=str(body.get("order_id","")); status=str(body.get("transaction_status",""))
            gross=str(body.get("gross_amount","")); sig=str(body.get("signature_key",""))
            expect=hashlib.sha512((oid+str(body.get("status_code",""))+gross+MID_SERVER).encode()).hexdigest()
            if not MID_SERVER or sig!=expect: return self.send(403,"bad signature","text/plain")
            if status in ("settlement","capture"):
                ORDERS.setdefault(oid,{})["status"]="paid"; ORDERS[oid]["paid_ts"]=time.time()
            elif status in ("expire","cancel","deny"):
                ORDERS.setdefault(oid,{})["status"]=status
            return self.send(200,"ok","text/plain")
        self.send(404,"not found","text/plain")
    def log_message(self,*a): pass
if __name__=="__main__": HTTPServer(("0.0.0.0",int(os.environ.get("PORT","8787"))),H).serve_forever()

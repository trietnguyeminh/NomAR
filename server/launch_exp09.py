"""Kaggle/Colab launcher for the actual NomAR application, not an isolated OCR model.
Use from server/colab_launcher.ipynb. No notebook inputs or training weights required.
"""
import csv
import hashlib
import html
import io
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

MANIFEST = "b96cca806d4d14393119f43812f3464cdea01c5d3c57fed8564836a53572f972"
COUNTS = {"Luc Van Tien":21, "Tale of Kieu 1866":20, "Tale of Kieu 1871":28, "Tale of Kieu 1872":33}
MODELS = {"baseline":"PP-OCRv5_server", "plaque":"PP-OCRv6_small", "book":"PP-OCRv6_medium"}
DIRECTION = "phai_sang_trai"


def run(args, **kwargs):
    return subprocess.run([str(x) for x in args], check=True, **kwargs)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def save(path, obj):
    Path(path).write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")


def safe_path(root, rel):
    p = Path(rel.replace("\\", "/"))
    if p.is_absolute() or ".." in p.parts or not rel:
        raise ValueError(f"Invalid data path: {rel}")
    p = (root / p).resolve()
    if not p.is_relative_to(root.resolve()):
        raise ValueError("Path outside repo")
    return p


def select_pages(index):
    groups = {k:[] for k in COUNTS}
    for line in index.splitlines():
        if not line.strip():
            continue
        a,b = (x.replace("\\","/") for x in line.split("\t",1))
        if a.split("/")[0] in groups:
            groups[a.split("/")[0]].append((a,b))
    if {k:len(v) for k,v in groups.items()} != COUNTS:
        raise ValueError("Nôm validation index changed")
    return [pair for rr in groups.values() for i,pair in enumerate(rr)
            if i in {round(j*(len(rr)-1)/7) for j in range(8)}]


def page_label(p):
    parts=[]
    for line in p.read_text(encoding="utf-8-sig").splitlines():
        if not line: continue
        fields=line.split(",",8)
        if len(fields)!=9 or not fields[8]: raise ValueError(f"Invalid Nôm annotation: {p}")
        for c in fields[:8]: float(c)
        parts.append(fields[8])
    return "".join(parts)


def load_refs(repo):
    pages=repo/"data/NomNaOCR/Pages"
    chosen=select_pages((pages/"Validate.txt").read_text(encoding="utf-8-sig"))
    def record(p,group,kind,text):
        if not text: raise ValueError(f"Empty reference: {p}")
        return {"id":p.relative_to(repo).as_posix(),"sha256":sha(p.read_bytes()),"group":group,"set":kind,"text":text}
    plaques=[]
    with (repo/"data/nom/label.csv").open(encoding="utf-8-sig",newline="") as f:
        for r in csv.DictReader(f):
            plaques.append(record(safe_path(repo,r["path"]),"hoanh_phi","plaque13",r["nguyên văn"]))
    nom=[record(safe_path(pages,p),p.split("/")[0],"nom32",page_label(safe_path(pages,g))) for p,g in chosen]
    hist=[]
    d=repo/"data/test-set"
    for line in (d/"Label.txt").read_text(encoding="utf-8-sig").splitlines():
        if line.strip():
            p,a=line.split("\t",1)
            hist.append(record(safe_path(d,p),"DVSKTT","history15","".join(x["transcription"] for x in json.loads(a))))
    refs=plaques+nom+hist
    digest=sha(json.dumps([(r["id"],r["sha256"],r["text"]) for r in refs],ensure_ascii=False,separators=(",",":")).encode())
    if (len(plaques),len(nom),len(hist),len({r["id"] for r in refs}),sum(len(r["text"]) for r in refs),digest)!=(13,32,15,60,7203,MANIFEST):
        raise ValueError(f"dev60 manifest mismatch: {digest}")
    return refs


def distance(a,b):
    prev=list(range(len(b)+1))
    for i,x in enumerate(a,1):
        cur=[i]
        for j,y in enumerate(b,1):
            cur.append(min(prev[j]+1,cur[-1]+1,prev[j-1]+(x!=y)))
        prev=cur
    return prev[-1]


class Launcher:
    def __init__(self, repo, work, *, device="gpu:0", port=8000, gpu_index=0):
        self.repo=Path(repo).resolve(); self.work=Path(work).resolve()
        self.evidence=self.work/"nomar_evidence";self.evidence.mkdir(exist_ok=True)
        self.device=device; self.port=int(port);self.gpu_index=int(gpu_index)
        if device not in ("gpu:0","cpu"):raise ValueError("Use gpu:0 or explicit cpu")
        self.local=f"http://127.0.0.1:{self.port}"
        self.env=dict(os.environ,NOMAR_OCR_BACKEND="paddle",NOMAR_DEVICE=device,NOMAR_DEFAULT_PROFILE="book",
                      PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK="True",OMP_NUM_THREADS="2",PYTHONUNBUFFERED="1")
        self.env.pop("NOMAR_SKIP_DEVICE_CHECK",None)
        self.server=None;self.cf=None;self.public=None
        self.refs=None

    def prepare(self):
        # Initial notebook checked out server/web; extend sparse checkout only to the exact dev60.
        commit=subprocess.check_output(["git","rev-parse","HEAD"],cwd=self.repo,text=True).strip()
        index=subprocess.check_output(["git","show","HEAD:data/NomNaOCR/Pages/Validate.txt"],cwd=self.repo).decode("utf-8-sig")
        chosen=select_pages(index)
        patterns=["/server/","/web/","/eval/","/scripts/","/pytest.ini","/data/nom/","/data/test-set/imgs/","/data/test-set/Label.txt","/data/NomNaOCR/Pages/Validate.txt"]
        for pair in chosen:
            for rel in pair:
                safe_path(self.repo/"data/NomNaOCR/Pages",rel)
                if any(c in rel for c in "*?[]\\\n"):raise ValueError("Unexpected git pattern")
                patterns.append("/data/NomNaOCR/Pages/"+rel)
        run(["git","sparse-checkout","set","--no-cone","--stdin"],cwd=self.repo,input="\n".join(patterns)+"\n",text=True)
        assert subprocess.check_output(["git","rev-parse","HEAD"],cwd=self.repo,text=True).strip()==commit
        self.refs=load_refs(self.repo)
        save(self.evidence/"manifest.json",{"repo_sha":commit,"sha256":MANIFEST,"images":60,"ref_chars":7203,"sets":{"plaque13":13,"history15":15,"nom32":32}})
        save(self.evidence/"references.json",self.refs)
        print("Verified dev60:",MANIFEST)
        if self.device.startswith("gpu"):
            raw=subprocess.check_output(["nvidia-smi","--query-gpu=index,uuid,name,driver_version","--format=csv,noheader"],text=True)
            rows=[dict(zip(("index","uuid","name","driver"),[x.strip() for x in r])) for r in csv.reader(io.StringIO(raw))]
            selected=next((r for r in rows if int(r["index"])==self.gpu_index),None)
            if selected is None:raise RuntimeError("Bật GPU NVIDIA hoặc chọn GPU index hợp lệ")
            self.env.update(CUDA_VISIBLE_DEVICES=selected["uuid"],CUDA_DEVICE_ORDER="PCI_BUS_ID")
            save(self.evidence/"gpu_inventory.json",{"available":rows,"server_gpu":selected,"worker_count":1})
            (self.evidence/"nvidia_smi.txt").write_text(subprocess.check_output(["nvidia-smi"],text=True))
            print("App uses one physical GPU:",selected,"; other GPUs not used")
        else:
            self.env["CUDA_VISIBLE_DEVICES"]=""
            print("Explicit CPU_FALLBACK; not GPU evidence")

    def install(self):
        uv=shutil.which("uv")
        if not uv:
            bootstrap=self.work/"bootstrap";bootstrap.mkdir(exist_ok=True)
            run([sys.executable,"-m","pip","install","--target",bootstrap,"uv"])
            uv=str(bootstrap/"bin/uv")
        if not Path(uv).is_file():raise RuntimeError("uv bootstrap failed")
        venv=self.work/"venv312";self.py=venv/"bin/python"
        run([uv,"venv","--python","3.12",venv])
        if self.device=="cpu":wheel,tag="paddlepaddle==3.2.0","cpu"
        else:wheel,tag="paddlepaddle-gpu==3.2.0","cu118"
        run([uv,"pip","install","--python",self.py,"--index",f"https://www.paddlepaddle.org.cn/packages/stable/{tag}/",wheel])
        run([uv,"pip","install","--python",self.py,"paddleocr==3.7.0","numpy>=1.26,<2","opencv-contrib-python==4.10.0.84","-r",self.repo/"server/requirements.txt"])
        run([uv,"pip","check","--python",self.py])
        with (self.evidence/"pip_freeze.txt").open("w") as f:run([uv,"pip","freeze","--python",self.py],stdout=f)
        code="""import paddle,paddleocr,os
gpu=os.environ['NOMAR_DEVICE']=='gpu:0'
assert paddle.is_compiled_with_cuda()==gpu
if gpu: assert paddle.device.cuda.device_count()==1
paddle.set_device(os.environ['NOMAR_DEVICE'])
x=paddle.ones([64,64]); y=paddle.matmul(x,x)
assert float(y[0,0].numpy())==64
assert y.place.is_gpu_place()==gpu
print('Runtime PASS',paddle.__version__,paddleocr.__version__,y.place)
"""
        with (self.evidence/"runtime-smoke.txt").open("w") as f:run([self.py,"-c",code],env=self.env,stdout=f,stderr=subprocess.STDOUT)
        print((self.evidence/"runtime-smoke.txt").read_text())
        # Keep original Unihan pipeline; missing dictionary is a blocker, not silent fallback.
        run([self.py,"-m","server.build_unihan"],cwd=self.repo,env=self.env)
        d=self.repo/"server/data/unihan_vi.json"
        if not json.loads(d.read_text(encoding="utf-8"))["table"]:raise RuntimeError("Unihan table empty")
        save(self.evidence/"unihan.json",{"sha256":sha(d.read_bytes()),"meta":json.loads(d.read_text(encoding="utf-8"))["meta"]})

    def build_web(self):
        node=shutil.which("node"); npm=shutil.which("npm")
        good=False
        if node and npm:
            v=subprocess.check_output([node,"--version"],text=True).strip().lstrip("v")
            nums=tuple(int(x) for x in v.split(".")[:2])
            good=nums[0]>=24 or (nums[0]==22 and nums[1]>=13)
        if not good:
            version="v22.16.0"; archive=f"node-{version}-linux-x64.tar.xz";base=f"https://nodejs.org/dist/{version}/"
            target=self.work/archive
            with urllib.request.urlopen(base+"SHASUMS256.txt",timeout=60) as f:checks=f.read().decode()
            expected=next(l.split()[0] for l in checks.splitlines() if l.split()[-1]==archive)
            with urllib.request.urlopen(base+archive,timeout=120) as src,target.open("wb") as dst:shutil.copyfileobj(src,dst)
            if sha(target.read_bytes())!=expected:raise RuntimeError("Node archive checksum mismatch")
            run(["tar","-xJf",target,"-C",self.work])
            bindir=self.work/f"node-{version}-linux-x64/bin"
            self.env["PATH"]=str(bindir)+os.pathsep+self.env["PATH"]
            node=str(bindir/"node");npm=str(bindir/"npm")
        self.env.update(VITE_NOMAR_SAME_ORIGIN="1",VITE_NOMAR_DEFAULT_PROFILE="book")
        run([npm,"ci","--no-audit","--no-fund"],cwd=self.repo/"web",env=self.env)
        run([npm,"run","build"],cwd=self.repo/"web",env=self.env)
        dist=self.repo/"web/dist"
        assert (dist/"index.html").is_file()
        save(self.evidence/"web-build.json",{"node":subprocess.check_output([node,"--version"],env=self.env,text=True).strip(),"default_profile":"book","same_origin":True,"files":{str(p.relative_to(dist)):sha(p.read_bytes()) for p in dist.rglob("*") if p.is_file()}})

    def get(self,path,base=None,timeout=20):
        with urllib.request.urlopen((base or self.local)+path,timeout=timeout) as r:return json.loads(r.read())

    def start(self):
        if self.server is not None and self.server.poll() is None:raise RuntimeError("Server already started; reuse it or stop explicitly")
        with socket.socket() as s:
            if s.connect_ex(("127.0.0.1",self.port))==0:raise RuntimeError("Port occupied; do not kill unrelated processes")
        self.env["NOMAR_UNIHAN_PATH"]=str(self.repo/"server/data/unihan_vi.json")
        with (self.work/"uvicorn.log").open("w") as f:
            self.server=subprocess.Popen([str(self.py),"-m","uvicorn","server.launcher_web:app","--host","127.0.0.1","--port",str(self.port),"--workers","1"],cwd=self.repo,env=self.env,stdout=f,stderr=subprocess.STDOUT)
        deadline=time.monotonic()+1200
        while time.monotonic()<deadline:
            if self.server.poll() is not None:raise RuntimeError("API exited: "+(self.work/"uvicorn.log").read_text(errors="replace")[-5000:])
            try:
                if self.get("/health",timeout=2).get("ok"):break
            except Exception:pass
            time.sleep(2)
        else:raise TimeoutError("API startup timed out")
        info=self.get("/info")
        assert info["mock"] is False and info["actual_device"]==self.device and info["default_profile"]=="book"
        assert info["models"]=={"detection":MODELS["book"]+"_det","recognition":MODELS["book"]+"_rec"}
        assert info["phien_am"]["dictionary"]["loaded"] is True
        save(self.evidence/"info_localhost.json",info)
        self.verify_web()
        print("API + original React frontend ready:",self.local)

    def verify_web(self,base=None):
        base=base or self.local
        with urllib.request.urlopen(base+"/",timeout=30) as r:
            page=r.read().decode("utf-8")
        assets=re.findall(r'(?:src|href)="(/assets/[^"]+)"',page)
        if not assets:raise RuntimeError("Built React assets missing from served index")
        for path in assets:
            with urllib.request.urlopen(base+path,timeout=60) as r:
                if not r.read():raise RuntimeError("Empty frontend asset")
        return len(assets)

    def ocr(self,ref,profile=None,base=None):
        # Build multipart without extra kernel dependencies. Only image bytes go into OCR.
        from urllib.parse import urlencode
        raw=safe_path(self.repo,ref["id"]).read_bytes()
        if sha(raw)!=ref["sha256"]:raise ValueError("Image bytes changed")
        import uuid
        boundary="nomar-"+uuid.uuid4().hex
        body=(f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"image.jpg\"\r\nContent-Type: image/jpeg\r\n\r\n".encode()+raw+f"\r\n--{boundary}--\r\n".encode())
        params={"huong":DIRECTION}
        if profile is not None:params["profile"]=profile
        expected=profile or "book";req=urllib.request.Request((base or self.local)+"/ocr?"+urlencode(params),data=body,headers={"Content-Type":"multipart/form-data; boundary="+boundary})
        t=time.perf_counter()
        with urllib.request.urlopen(req,timeout=300) as f:d=json.loads(f.read())
        d["request_total_ms"]=(time.perf_counter()-t)*1000
        if d.get("mock") is not False or d.get("backend")!="paddle" or d.get("actual_device")!=self.device or d.get("profile")!=expected:
            raise RuntimeError("Unexpected backend, device or profile")
        if d["models"]!={"detection":MODELS[expected]+"_det","recognition":MODELS[expected]+"_rec"}:
            raise RuntimeError("Wrong model")
        assert "".join(b["doc_text"] for b in d["boxes"])==d["text"]
        assert d["image_width"]>0 and d["image_height"]>0 and "phien_am" in d and "phien_am_coverage" in d
        if expected=="book":assert d["order_reason"].startswith("columns=")
        return d

    def smoke(self,base=None):
        book=next(r for r in self.refs if r["set"]=="history15")
        plaque=next(r for r in self.refs if r["set"]=="plaque13")
        cases=[("default_book",book,None),("explicit_baseline",book,"baseline"),("explicit_plaque",plaque,"plaque")]
        results={}
        for key,r,p in cases:
            d=self.ocr(r,p,base);assert d["text"] and d["boxes"],key
            # Compare decoded dimensions and polygon bounds on actual EXIF-corrected image.
            from PIL import Image,ImageOps
            with Image.open(self.repo/r["id"]) as img:w,h=ImageOps.exif_transpose(img).size
            assert (w,h)==(d["image_width"],d["image_height"])
            assert all(-.1<=x<=w+.1 and -.1<=y<=h+.1 for b in d["boxes"] for x,y in b["points"]),key
            results[key]={"id":r["id"],"sha256":r["sha256"],"reference":r["text"],"CER_pct":100*distance(r["text"],d["text"])/len(r["text"]),"response":d}
            print(key,"PASS",d["profile"],d["actual_device"],d["models"],"regions",len(d["boxes"]))
        save(self.evidence/("ocr_public.json" if base else "ocr_localhost.json"),results)
        return results

    def benchmark(self):
        # Same app, same exact dev60 bytes, V5 baseline on every image.
        # Candidate is manual route using known data groups (not an automatic classifier).
        # Do not omit errors; incomplete comparisons are not accepted.
        rows=[];path=self.evidence/"predictions.jsonl"
        with path.open("w",encoding="utf-8") as f:
            for i,r in enumerate(self.refs,1):
                for variant,p in [("repo_original","baseline"),("manual_route","plaque" if r["set"]=="plaque13" else "book")]:
                    row={**r,"variant":variant,"profile":p,"error":None}
                    try:d=self.ocr(r,p);row.update(prediction=d["text"],response=d)
                    except Exception as e:row.update(prediction="",response=None,error=f"{type(e).__name__}: {e}")
                    row["edits"]=distance(r["text"],row["prediction"]);row["ref_chars"]=len(r["text"]);row["CER_pct"]=100*row["edits"]/row["ref_chars"]
                    f.write(json.dumps(row,ensure_ascii=False)+"\n");f.flush();rows.append(row)
                if i%10==0:print("API benchmark",i,"/60")
        summary=[]
        for g in ("ALL","plaque13","history15","nom32",*COUNTS):
            rr=[r for r in rows if g=="ALL" or g in (r["set"],r["group"])]
            for v in ("repo_original","manual_route"):
                s=[r for r in rr if r["variant"]==v];n=sum(r["ref_chars"] for r in s);e=sum(r["edits"] for r in s)
                ts=sorted(r["response"]["request_total_ms"] for r in s if r["response"] is not None)
                def quant(q):
                    if not ts:return None
                    x=(len(ts)-1)*q;i=int(x);return ts[i]+(ts[min(i+1,len(ts)-1)]-ts[i])*(x-i)
                summary.append(dict(group=g,variant=v,images=len(s),ref_chars=n,edits=e,CER_pct=100*e/n,exact=sum(r["text"]==r["prediction"] for r in s),failures=sum(bool(r["error"]) for r in s),request_p50_ms=quant(.5),request_p95_ms=quant(.95)))
        save(self.evidence/"summary.json",summary)
        with (self.evidence/"summary.csv").open("w",encoding="utf-8-sig",newline="") as f:
            writer=csv.DictWriter(f,fieldnames=list(summary[0]));writer.writeheader();writer.writerows(summary)
        self.report(rows,summary)
        print(json.dumps([r for r in summary if r["group"]=="ALL"],ensure_ascii=False,indent=2))
        if any(r["error"] for r in rows):raise RuntimeError("Incomplete OCR benchmark; see predictions.jsonl")
        return summary

    def report(self,rows,summary):
        import base64
        from PIL import Image,ImageOps
        dest=self.evidence/"images";dest.mkdir(exist_ok=True)
        parts=['<!doctype html><meta charset="utf-8"><title>NomAR EXP-09 API benchmark</title><style>body{font:16px system-ui;max-width:1150px;margin:24px auto;padding:0 16px}article{border-top:1px solid #ccc;margin:20px 0;padding:12px}img{max-width:100%;max-height:500px}pre{white-space:pre-wrap;overflow-wrap:anywhere;font:18px system-ui}</style><h1>NomAR — actual API benchmark</h1><p>dev60; manual routing, not independent validation. Raw Unicode CER.</p><pre>'+html.escape(json.dumps(summary,ensure_ascii=False,indent=2))+'</pre>']
        for r in self.refs:
            p=self.repo/r["id"];raw=p.read_bytes();assert sha(raw)==r["sha256"];(dest/(r["sha256"]+p.suffix)).write_bytes(raw)
            with Image.open(io.BytesIO(raw)) as im:
                im=ImageOps.exif_transpose(im).convert("RGB");im.thumbnail((900,650));b=io.BytesIO();im.save(b,"JPEG",quality=82)
            parts.append('<article><h3>'+html.escape(r["id"])+'</h3><img src="data:image/jpeg;base64,'+base64.b64encode(b.getvalue()).decode()+'"><p>Reference</p><pre>'+html.escape(r["text"])+'</pre>')
            for s in rows:
                if s["id"]!=r["id"]:continue
                parts.append(f'<h4>{s["variant"]} / {s["profile"]} — CER {s["CER_pct"]:.2f}%</h4><pre>'+html.escape(s["prediction"] or "(empty)")+'</pre><p>'+html.escape(s["error"] or "")+'</p>')
            parts.append("</article>")
        (self.evidence/"report.html").write_text("".join(parts),encoding="utf-8")

    def tunnel(self):
        # Public temporary endpoint, same origin for frontend and API.
        if not self.server or self.server.poll() is not None:raise RuntimeError("Start and verify local API first")
        binary=self.work/"cloudflared"
        if not binary.is_file():
            run(["curl","-fL","--retry","2","--max-time","180","https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-amd64","-o",binary])
            binary.chmod(0o700)
        with (self.work/"cf.log").open("w") as f:
            self.cf=subprocess.Popen([str(binary),"tunnel","--no-autoupdate","--url",self.local],stdout=f,stderr=subprocess.STDOUT)
        deadline=time.monotonic()+180
        while time.monotonic()<deadline:
            if self.cf.poll() is not None:raise RuntimeError("Cloudflared exited; check local cf.log")
            m=re.search(r"https://[a-z0-9-]+\.trycloudflare\.com",(self.work/"cf.log").read_text(errors="replace"))
            if m:
                public=m.group(0)
                try:
                    if self.get("/health",public,timeout=5).get("ok"):
                        self.public=public;break
                except Exception:pass
            time.sleep(2)
        if not self.public:raise RuntimeError("Tunnel not ready")
        self.verify_web(self.public);self.smoke(self.public)
        print("LIVE APP (temporary public URL, do not publish logs):",self.public)
        return self.public

    def archive(self):
        # No tunnel URL or cf.log in evidence bundle. Retain OCR requests/results, version and original images.
        if (self.work/"uvicorn.log").is_file():
            text=(self.work/"uvicorn.log").read_text(errors="replace")
            text=re.sub(r"https://[a-z0-9-]+\.trycloudflare\.com","[redacted tunnel]",text)
            (self.evidence/"uvicorn.log").write_text(text,encoding="utf-8")
        path=shutil.make_archive(str(self.work.parent/("NomAR-EXP09-app-"+self.work.name.split("-")[-1])),"zip",root_dir=self.evidence)
        print("Evidence:",path)
        return path

    def hold(self,minutes):
        deadline=time.monotonic()+60*int(minutes)
        while time.monotonic()<deadline:
            if not self.server or self.server.poll() is not None or (self.cf and self.cf.poll() is not None):raise RuntimeError("Demo process exited")
            time.sleep(min(10,max(0,deadline-time.monotonic())))

    def stop(self):
        for p in (self.cf,self.server):
            if p is not None and p.poll() is None:
                p.terminate()
                try:p.wait(timeout=15)
                except subprocess.TimeoutExpired:p.kill();p.wait()

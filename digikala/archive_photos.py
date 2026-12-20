#!/usr/bin/env python3
"""Archive photo FILES (Digikala + Basalam) to durable storage.
Path: ~/workspace/sangstonebot/data/photos/<source>/<id>/<position>-<hash8>.jpg
Resume-safe: skips rows with file_path+hash present and file verified.
Paced; DB stores path+hash+bytes. Usage: archive_photos.py [--db PATH] [--source digikala|basalam|both] [--limit N]
"""
from __future__ import annotations
import argparse, hashlib, os, sqlite3, time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path
import httpx
ROOT = Path.home() / "workspace/sangstonebot/data/photos"
def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--db",default=str(Path.home()/"workspace/sangstonebot/data/canonical.db"))
    ap.add_argument("--source",default="both")
    ap.add_argument("--limit",type=int,default=0)
    a=ap.parse_args()
    db=sqlite3.connect(a.db)
    proxy=os.environ.get("https_proxy") or os.environ.get("HTTPS_PROXY")
    jobs=[]
    if a.source in ("digikala","both"):
        jobs += [("digikala","dk_photos",r[0],r[1],r[2],r[3]) for r in db.execute(
            "SELECT id,dkp,position,url FROM dk_photos WHERE file_path IS NULL ORDER BY dkp,position")]
    if a.source in ("basalam","both"):
        jobs += [("basalam","basalam_photos",r[0],str(r[1]),r[2],r[3]) for r in db.execute(
            "SELECT id,pid,position,url FROM basalam_photos WHERE file_path IS NULL AND url IS NOT NULL ORDER BY pid,position")]
    if a.limit: jobs=jobs[:a.limit]
    print("to archive",len(jobs))
    done=fail=0
    def fetch(job):
        source,table,rid,owner,pos,url=job
        clean=url.split("?")[0]
        if "dkstatics" in clean:
            clean += "?x-oss-process=image/resize,m_lfit,h_800,w_800/quality,q_85"
        existing=list((ROOT/source/owner).glob(f"{pos:02d}-*")) if (ROOT/source/owner).exists() else []
        if existing:
            data=existing[0].read_bytes(); digest=hashlib.sha256(data).hexdigest()
            if digest[:12] in existing[0].name:
                return job,existing[0],digest,len(data)
        try:
            with httpx.Client(timeout=20,follow_redirects=True,proxy=proxy,
                      headers={"User-Agent":"Mozilla/5.0","Referer":"https://www.digikala.com/"}) as cl:
                r=cl.get(clean); r.raise_for_status(); data=r.content
            if len(data)<1000: raise ValueError("too small")
        except Exception as e:
            return job,None,str(e),0
        digest=hashlib.sha256(data).hexdigest()
        ext=".webp" if clean.endswith(".webp") else ".jpg"
        dest=ROOT/source/owner/f"{pos:02d}-{digest[:12]}{ext}"
        dest.parent.mkdir(parents=True,exist_ok=True)
        if not dest.exists(): dest.write_bytes(data)
        return job,dest,digest,len(data)
    with ThreadPoolExecutor(max_workers=12) as ex:
        for fut in as_completed([ex.submit(fetch,j) for j in jobs]):
            job,dest,digest,nbytes=fut.result()
            source,table,rid,owner,pos,url=job
            if dest is None:
                fail+=1
                if fail<=5: print("fail",owner,digest)
                continue
            db.execute(f"UPDATE {table} SET file_hash=?,file_path=?,file_bytes=?,archived_at=? WHERE id=?",
                       (digest,str(dest),nbytes,datetime.now(timezone.utc).isoformat(timespec="seconds"),rid))
            done+=1
            if done%200==0:
                db.commit(); print("archived",done,"fail",fail,flush=True)
    db.commit()
    print(f"archived={done} failed={fail}")
    for t in ("dk_photos","basalam_photos"):
        total,arch=db.execute(f"SELECT count(*),sum(file_path IS NOT NULL) FROM {t}").fetchone()
        print(t,arch,"/",total)
if __name__=="__main__": main()

import sys,json,re,hashlib
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import quote
import acquire
def check(item):
    url="https://www.law.go.kr/LSW/precInfoP.do?evtNo="+quote(item["num"])
    try:
        data,enc,ctype=acquire.fetch(url)
        html=data.decode(enc,errors="replace")
        p=acquire.VisibleText("law");p.feed(html);t=p.text()
        allp=acquire.VisibleText("all");allp.feed(html);alltext=re.sub(r"\s+","",allp.text())
        if len(t)<1000 or not p.done or item["num"] not in alltext or re.sub(r"\s+","",item["court"]) not in alltext:
            raise ValueError("No matching full official text")
        if "대법관" not in t and "판사" not in t: raise ValueError("Judgment end not found")
        (acquire.CACHE/(item["id"]+".txt")).write_text(t,encoding="utf-8")
        return dict(id=item["id"],status="full",kind="판결문 본문",source=url,method="공식 공개 HTML 판결문",characters=len(t),sha256=hashlib.sha256(t.encode()).hexdigest())
    except Exception as e:
        return dict(id=item["id"],status="pending",error=str(e),source=url)
items=[c for c in acquire.PLAN if c["id"] in ["S01","S02","S03","S04","S07"]]
with ThreadPoolExecutor(max_workers=4) as pool:
    results=list(pool.map(check,items))
(acquire.BUILD/"lower-official-check.json").write_text(json.dumps(results,ensure_ascii=False,indent=2),encoding="utf-8")
for r in results: print(json.dumps(r,ensure_ascii=True))


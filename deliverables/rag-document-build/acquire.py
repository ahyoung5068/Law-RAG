from __future__ import annotations
import io, json, re, sys, zipfile, hashlib
from html.parser import HTMLParser
from pathlib import Path
from urllib.request import urlopen, Request
from urllib.parse import quote, urlsplit, urlunsplit
from concurrent.futures import ThreadPoolExecutor
from pypdf import PdfReader

ROOT = Path(__file__).resolve().parents[2]
BUILD = Path(__file__).resolve().parent
CACHE = BUILD / "source-cache"
CACHE.mkdir(exist_ok=True)
PLAN = json.loads((BUILD / "plan.json").read_text(encoding="utf-8"))
VOID = {"area","base","br","col","embed","hr","img","input","link","meta","param","source","track","wbr"}

class VisibleText(HTMLParser):
    def __init__(self, kind="all"):
        super().__init__(convert_charrefs=True)
        self.kind=kind; self.stack=[]; self.skip=0; self.target=None; self.done=False; self.parts=[]
    def handle_starttag(self,tag,attrs):
        a=dict(attrs)
        if self.target is None and not self.done:
            matched = (self.kind=="law" and a.get("id")=="conScroll02") or (self.kind=="blog" and "contents_style" in a.get("class","").split())
            if matched: self.target=len(self.stack)
        active = self.kind=="all" or self.target is not None
        if tag in {"script","style","noscript"}: self.skip+=1
        if active and not self.skip:
            if re.fullmatch(r"h[1-6]",tag): self.parts.append("\n\n"+"#"*min(int(tag[1]),3)+" ")
            elif tag in {"p","div","section","article","li","tr","table","blockquote","ul","ol"}: self.parts.append("\n\n")
            elif tag=="br": self.parts.append("\n")
        if tag not in VOID: self.stack.append(tag)
    def handle_endtag(self,tag):
        active=self.kind=="all" or self.target is not None
        if active and not self.skip and tag in {"p","div","section","article","li","tr","table","blockquote","ul","ol","h1","h2","h3","h4","h5","h6"}: self.parts.append("\n\n")
        if tag in {"script","style","noscript"} and self.skip: self.skip-=1
        if tag in self.stack:
            index=len(self.stack)-1-self.stack[::-1].index(tag)
            if self.target is not None and index==self.target: self.done=True; self.target=None
            self.stack=self.stack[:index]
    def handle_data(self,data):
        if not self.skip and (self.kind=="all" or self.target is not None): self.parts.append(data)
    def text(self):
        t="".join(self.parts).replace("\xa0"," ")
        t=re.sub(r"[ \t]+"," ",t)
        t=re.sub(r" *\n *","\n",t)
        return re.sub(r"\n{3,}","\n\n",t).strip()

def fetch(url):
    u=urlsplit(url)
    safe=urlunsplit((u.scheme,u.netloc,quote(u.path,safe="/%:@"),quote(u.query,safe="=&%:/?+"),""))
    req=Request(safe,headers={"User-Agent":"RAG-document-research/1.0"})
    with urlopen(req,timeout=28) as r:
        return r.read(), r.headers.get_content_charset() or "utf-8", r.headers.get("Content-Type","")

def clean_pdf(text):
    text=text.replace("\x00","")
    text=re.sub(r"(?m)^\s*-\s*\d+\s*-\s*$","",text)
    return re.sub(r"\n{3,}","\n\n",text).strip()

def run(item):
    cid=item["id"]
    try:
        if item.get("reuse"):
            with zipfile.ZipFile(ROOT/"defamation-precedents-fulltext-15.zip") as z:
                original=z.read(item["reuse"]).decode("utf-8-sig")
            original=re.sub(r"\A---\r?\n.*?\r?\n---\r?\n","",original,flags=re.S).strip()
            kind="판결문 본문"; origin=item["url"]; method="기존 원문 MD의 판시사항·요지·주문·이유 재사용"
        else:
            origin=item["fetch_url"]
            data,encoding,ctype=fetch(origin)
            if ".pdf" in urlsplit(origin).path.lower() or "application/pdf" in ctype:
                pdf=PdfReader(io.BytesIO(data))
                pages=[p.extract_text() or "" for p in pdf.pages]
                original=clean_pdf("\n\n".join(pages))
                kind="판결문 본문"; method="법원 공개 PDF 전체 페이지의 텍스트 추출"
                (CACHE/(cid+".pdf")).write_bytes(data)
            else:
                html=data.decode(encoding,errors="replace")
                mode="law" if "law.go.kr" in origin else "blog" if "tistory.com" in origin else "all"
                parser=VisibleText(mode); parser.feed(html); original=parser.text()
                (CACHE/(cid+".html")).write_bytes(data)
                method="공개 HTML 문서 영역의 텍스트 추출"; kind="판결문 본문"
                if mode=="blog":
                    start=re.search(r"-\s*1\s*-",original)
                    if start: original=original[start.end():].strip()
                if mode=="all":
                    compact=re.sub(r"\s+","",original)
                    if "판결선고" not in compact or not re.search(r"(판사|대법관).{1,50}$",compact):
                        raise ValueError("전체 판결문 확보 실패: 공개 본문이 없거나 요약·미리보기만 확인")
                if mode=="law" and not parser.done:
                    raise ValueError("공식 판결문 문서 영역을 확인하지 못함")
        compact=re.sub(r"\s+","",original)
        key=re.sub(r"\s+","",item["num"].split("·")[0].replace("(병합)",""))
        # 법령정보센터 본문 영역은 제목의 사건번호가 영역 밖에 있을 수 있음.
        if len(original)<900 or "주문" not in compact.replace("【","").replace("】","") or "이유" not in compact.replace("【","").replace("】",""):
            raise ValueError("주문·이유가 있는 판결문 본문을 확보하지 못함")
        if not any(t in compact for t in ["대법관","판사"]):
            raise ValueError("판결문 끝의 재판부 표시를 확인하지 못함")
        (CACHE/(cid+".txt")).write_text(original,encoding="utf-8")
        return {"id":cid,"status":"full","kind":kind,"source":origin,"method":method,"characters":len(original),"sha256":hashlib.sha256(original.encode()).hexdigest()}
    except Exception as e:
        return {"id":cid,"status":"pending","error":str(e),"source":item.get("fetch_url") or item["url"]}

if __name__=="__main__":
    with ThreadPoolExecutor(max_workers=4) as pool:
        results=list(pool.map(run,PLAN))
    (BUILD/"acquisition.json").write_text(json.dumps(results,ensure_ascii=False,indent=2),encoding="utf-8")
    for result in results: print(json.dumps(result,ensure_ascii=True),flush=True)


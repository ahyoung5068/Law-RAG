from __future__ import annotations
import json,re,zipfile,hashlib
from pathlib import Path
import acquire

ROOT=acquire.ROOT
BUILD=acquire.BUILD
OUT=ROOT/"deliverables"/"defamation-cases-2022-2026-rag-body-v2"
ZIP=ROOT/"deliverables"/"defamation-cases-2022-2026-rag-body-v2.zip"
if OUT.exists() or ZIP.exists(): raise RuntimeError("V2 output already exists; refusing overwrite")
OUT.mkdir()
plan=json.loads((BUILD/"plan.json").read_text(encoding="utf-8"))
records={r["id"]:r for r in json.loads((BUILD/"acquisition.json").read_text(encoding="utf-8"))}
extra=json.loads((BUILD/"public-excerpts.json").read_text(encoding="utf-8"))

# 짧은 상고심 판결문도 주문·이유·재판부가 모두 있는 공개 전재본이면 별도 확인 후 수록.
p13=(acquire.CACHE/"P13-candidate.txt").read_text(encoding="utf-8")
p13=p13[p13.index("대 법 원"):p13.index("동영상 서비스가 종료")].strip()
p13=acquire.clean_pdf(p13)
assert all(x in re.sub(r"\s+","",p13) for x in ["2024도1710","2025.7.17.","상고를기각한다","대법관노경필"])
(acquire.CACHE/"P13.txt").write_text(p13,encoding="utf-8")
records["P13"]={"id":"P13","status":"full","source":"https://0312121104.tistory.com/1057","method":"공개 판결문 전재 본문 확인","characters":len(p13)}
fix={
"S01":{"type":"형사·모욕","outcome":"벌금 100만 원. 미납 시 10만 원을 1일로 환산한 노역장 유치 및 가납 명령. 공개 주문 부분 확인.","limit":"모욕죄 사건이다. 초성만으로 피해자를 식별할 수 있는지에 관한 판단은 공개 발췌에 근거한다. 전체 판결 이유와 별지는 미확보했다."},
"S02":{"limit":"공개 판결문 미리보기에서 무죄 주문과 일부 공소사실을 확인했다. 모욕과 통신매체이용음란 각각의 무죄 이유는 전체 판결문과 대조해야 한다."},
"S03":{"type":"형사·통신매체이용음란 및 모욕","facts":"온라인 게임에서 서로 모르는 이용자 사이에 단체 채팅 및 게임 종료 후 1:1 채팅 메시지를 전송한 사건이다. 공개 판결문 일부에 피해자는 게임 닉네임을 쓰는 29세 남성으로 기재되어 있다.","outcome":"피고인은 무죄. 공개 주문 부분 확인.","limit":"사건번호·선고일·죄명·무죄 주문·일부 공소사실을 공개 미리보기에서 확인했다. 특정성 부족에 관한 자세한 법원 판단은 아직 원문 대조가 필요하다."},
"S04":{"outcome":"제1심 변경. 특정 내용의 글·영상 게시 금지, 위반일 1일당 30만 원 지급, 손해배상 500만 원 및 지연손해금, 나머지 청구 기각. 공개 주문 부분 확인.","limit":"특정성 판단 발췌와 공개 주문을 함께 수록한다. 손해배상 금액과 금지 범위는 이 사건 주문에 관한 것이며 다른 후기 사건에 일률적으로 적용할 수 없다. 전체 이유와 별지는 미확보했다."},
"S07":{"type":"형사·통신매체이용음란 기소 사건(원심 인정 죄명: 모욕)","outcome":"원심판결 파기, 피고인 무죄. 공개 주문 부분 확인.","limit":"공개 미리보기에서 사건표시·원심·주문과 항소이유 일부를 확인했다. 특정성 부정의 구체적 이유는 기사 소개에 근거하며 전체 판결서 대조가 필요하다."},
"P10":{"outcome":"상고 모두 기각. 한국소비자원의 행위와 원고들이 주장한 손해 사이의 상당인과관계를 부정한 원심 결론을 유지했다.","limit":"공익적 행정상 공표라도 사실 확인의무는 엄격하다. 이 사건은 명예훼손 판단뿐 아니라 주주 등의 주장 손해와 상당인과관계를 구분하여 읽어야 한다."},
"P15":{"outcome":"원심 중 피고 패소 부분 파기환송.","limit":"정치적 표현의 위법성 조각 여지를 이유로 한 판단이다. 대상자에 관한 범죄 의혹 자체가 사실로 확정되었다는 의미는 아니다."}
}
for c in plan: c.update(fix.get(c["id"],{}))

def clean(t):
    t=t.replace("\xa0"," ")
    t=re.sub(r"(?m)^\s*-\s*\d+\s*-\s*$","",t)
    t=re.sub(r"(?m)^\s*본 판결문은 판결서 인터넷열람 사이트에서 열람[·ㆍ]출력되었습니다[\s\S]*?비실명처리일자\s*:\s*\d{4}-\d{2}-\d{2}\s*","",t)
    t=re.sub(r"(?m)^\s*주\s+문\s*$","### 주문",t)
    t=re.sub(r"(?m)^\s*이\s+유\s*$","### 이유",t)
    return re.sub(r"\n{3,}","\n\n",t).strip()

def public_preview(cid):
    p=acquire.VisibleText("all")
    p.feed((acquire.CACHE/(cid+".html")).read_text(encoding="utf-8"))
    t=p.text()
    starts=list(re.finditer(r"\n(?:수원지방법원|인천지방법원부천지원|제주지방법원|서울고등법원)\n(?:\n제[^\n]+\n)?\n판결\n\n사건\n",t))
    if not starts: raise RuntimeError("Original public preview start not found: "+cid)
    t=t[starts[-1].start():]
    t=t.split("회원에게만 공개되는 판례입니다.",1)[0].strip()
    assert "AI 요약" not in t and "## 결과 요약" not in t
    return t

rows=[]
for c in plan:
    cid=c["id"];r=records[cid];full=r["status"]=="full"
    folder=OUT/("본문확보" if full else "원문대기")/c["category"]
    folder.mkdir(parents=True,exist_ok=True)
    filename=c["file"]
    path=folder/filename
    if full:
        body=clean((acquire.CACHE/(cid+".txt")).read_text(encoding="utf-8"))
        compact=re.sub(r"\s+","",body)
        assert "주문" in compact.replace("【","").replace("】","") and "이유" in compact.replace("【","").replace("】","")
        textkind="공개 판결문 본문"
        sourcekind="공식 판결문" if ("law.go.kr" in r["source"] or "scourt.go.kr" in r["source"]) else "비공식 사이트의 판결문 전재본"
        section="## 판결문 본문\n\n"+body
    else:
        body=public_preview(cid)
        textkind="공개 판결문 일부 및 검토 요약"
        sourcekind="공개 미리보기·발췌"
        section="## 공개된 판결문 일부\n\n아래는 공개 미리보기에서 실제로 확인한 부분이다. 전체 판결문은 아니다.\n\n"+body+"\n\n[공개 미리보기는 여기까지이며, 이후 판결문은 확보하지 못했다.]"
        if cid in extra:
            section+="\n\n## 특정성 판단 공개 발췌\n\n변호사 글에 인용된 법원 판단 부분이다. 전체 이유와 대조하기 전까지 별도 보관한다.\n\n"+extra[cid]+"\n\n발췌 출처: [초성만으로 지칭했어도 특정성이 인정될 수 있을지 여부](https://www.lawtalk.co.kr/posts/120490)"
    summary=f"""## 사건을 이해하기 위한 요약

### 사건의 배경

{c["facts"]}

### 쟁점과 판단

{c["holding"]}

### 재판 결과

{c["outcome"]}

### 판단을 읽을 때의 범위

{c["limit"]}
"""
    # 원문 확보에 따라 기존의 '요약만 확인' 표현은 현재 수집 범위로 수정.
    if full:
        summary=summary.replace("공식 보도자료 확인 범위에서 정리했다.","공식 보도자료와 공개 판결문 전재 본문을 함께 확인했다.")
        summary=summary.replace("전재 판결문 확인, 확정 여부 미확인.","공개된 판결문 전재 본문을 아래 수록했다. 이후 확정 여부는 별도 확인이 필요하다.")
    if full and cid=="P13":
        section+="""\n\n## 법원 공식 보도자료의 사건 설명

아래는 대법원 공식 보도자료에 설명된 기소 내용과 결론을 정리한 부분이다. 짧은 상고심 판결문에 없는 사건 배경을 보완하며, 판결문 자체와 구분한다.

피고인은 피해자와 제보자 사이의 대화 녹취록을 근거로 피해자가 특정 정치인에 관한 허위 사실을 제보하도록 요청했다는 취지의 내용을 정보통신망에 적시한 혐의로 기소되었다. 대법원은 공소권 남용 여부, 적시 사실의 허위성, 비방 목적이 쟁점인 사건으로 소개하면서, 원심 유죄 판단을 유지하여 상고를 기각했다고 설명했다.

[대법원 공식 보도자료](https://www.scourt.go.kr/portal/news/NewsViewAction.work?gubun=6&seqnum=2835)
"""
    header=f"""---
id: "{cid}"
topic: "{c["category"]}"
court: "{c["court"]}"
case_number: "{c["num"]}"
judgment_date: "{c["date"]}"
case_type: "{c["type"]}"
document_scope: "{textkind}"
source_type: "{sourcekind}"
source_url: "{r["source"] if full else c["fetch_url"]}"
full_published_body_available: {str(full).lower()}
rag_include: {str(full).lower()}
checked_at: "2026-12-06"
---

# {c["court"]} {c["date"]} {c["num"]}

{c["category"]} 관련: {c["title"]}

"""
    notice="" if full else "> 전체 원문 미확보 자료. 사실·판단이 불완전할 수 있어 기본 RAG 입력 대상에서 제외한다.\n\n"
    footer=f"""\n\n## 출처와 수록 범위

- [본문 확인 출처]({r["source"] if full else c["fetch_url"]})
- [사건 설명 확인 출처]({c["url"]})
"""
    if c.get("extra"): footer+=f'- [추가 확인 출처]({c["extra"]})\n'
    footer+=f'\n확인일: 2026-12-06. {"공개된 판결문 본문을 텍스트로 수록했다. 줄바꿈·페이지 번호·웹 화면 요소를 정리했으며, 원문에 생략된 별지·비실명 부분을 복원하지 않았다." if full else "일부 공개 본문과 발췌만 수록했다. 누락된 이유·별지를 생성하거나 추정해서 채우지 않았다."}\n'
    doc=header+notice+summary+"\n"+section+footer
    assert "\ufffd" not in doc, "Encoding replacement found: "+cid
    path.write_text(doc,encoding="utf-8")
    rows.append({"id":cid,"topic":c["category"],"file":path.relative_to(OUT).as_posix(),"court":c["court"],"case":c["num"],"date":c["date"],"full":full,"characters":len(body),"bytes":path.stat().st_size,"source_type":sourcekind})

fulls=[r for r in rows if r["full"]];pending=[r for r in rows if not r["full"]]
assert len(rows)==25 and len(fulls)==20 and len(pending)==5
assert sum(r["topic"]=="특정성" for r in rows)==10 and sum(r["topic"]=="공익성" for r in rows)==15
assert len({(r["court"],r["case"]) for r in rows})==25

readme="""# 최근 5개년 명예훼손 관련 판례 — 본문 수록판 V2

이 ZIP은 출처 링크만 모은 목록이 아니라 **판례 내용이 실제로 들어 있는 MD 문서 묶음**이다. 각 문서에 사건 요약과 주문·이유 등 확보한 판결문 본문을 함께 담았다. 요약은 작성한 설명이며, 판결문 본문과 구분했다.

기간은 선고일 기준 2022-01-01~2026-12-06이다. 특정성 10건·공익성 15건의 총 25건을 각각 하나의 MD 파일로 구성했다.

## 실제 수록 범위

| 폴더 | 특정성 | 공익성 | 수록 내용 |
| --- | --- | --- | --- |
| 본문확보 | 5건 | 15건 | 공개된 판결문 본문과 작성 요약. 기본 RAG 입력 대상 20건 |
| 원문대기 | 5건 | 0건 | 공개 미리보기·발췌 및 작성 요약. 전체 원문 미확보, 기본 RAG 제외 |

**25건 모두의 전문을 확보한 것은 아니다.** 특정성 S01·S02·S03·S04·S07의 5건은 공개 범위 제한으로 전체 판결문을 확보하지 못했다. 이를 전문처럼 보이도록 채우지 않고 별도 폴더로 분리했다. 나머지 20건은 링크를 열지 않아도 MD 안에서 공개 판결문 내용을 읽을 수 있다. 이 중 공식 판결문 제공처에 근거한 본문은 15건, 비공식 사이트의 판결문 전재본은 5건이다.

공개 원문 자체에서 생략된 별지·비실명 부분은 복원하지 않았다. PDF·웹 본문 추출 과정에서 줄바꿈·페이지 번호·화면 요소를 정리했다. 후속 항소·상고·환송 후 결과는 별도 확인이 필요하다.

## 읽는 방법

[전체 목록](00-전체목록.md)에서 판례를 선택한다. 문서는 사건정보 → 작성 요약 → 판결문 본문 또는 공개 발췌 → 출처 순서다. 판시사항·판결요지가 제공된 사건은 해당 부분도 본문에 포함했다. 법원 PDF에 해당 항목이 따로 없는 경우에는 존재하는 주문·이유만 수록했다.

## RAG에 넣는 방법

`본문확보` 폴더의 사건별 MD 20개를 입력한다. `원문대기` 폴더는 전체 판결문 확보·대조 후 추가한다. 메타데이터 `rag_include`도 이에 맞춰 true 또는 false로 표시했다. README·목록·검증보고서는 법적 답변의 근거 문서에서 제외한다.

사건번호·법원·선고일·주제·출처 URL을 각 청크의 메타데이터로 보존한다. 작성 요약과 판결문 본문을 청크 유형으로 구분하면, 답변에 원문 근거를 붙이기 쉽다. 출처 URL은 검증과 답변 인용을 위한 정보이며 본문을 대체하지 않는다.

짧은 판결문 P13에는 법원 공식 보도자료의 사건 설명을 별도 표시하여 덧붙였다. 원문대기 자료의 공개 미리보기에서는 사이트 AI 요약·광고를 제외하고 실제 공개 판결문 부분만 수록했다.
"""
(OUT/"README.md").write_text(readme,encoding="utf-8")
index="# 판례 전체 목록\n\n[자료 구성과 RAG 입력 범위](README.md)\n\n"
for topic in ["특정성","공익성"]:
    index+=f"## {topic}\n\n| ID | 선고일 | 법원·사건번호 | 문서 | 본문 확보 |\n| --- | --- | --- | --- | --- |\n"
    for r in rows:
        if r["topic"]==topic:
            index+=f'| {r["id"]} | {r["date"]} | {r["court"]} {r["case"]} | [MD 열기]({r["file"]}) | {"공개 판결문 본문" if r["full"] else "일부 발췌·전체 원문 대기"} |\n'
    index+="\n"
(OUT/"00-전체목록.md").write_text(index,encoding="utf-8")

# 파일 및 내용 검증
for path in OUT.rglob("*.md"):
    txt=path.read_text(encoding="utf-8",errors="strict")
    for target in re.findall(r"\]\(([^)]+)\)",txt):
        if not target.startswith(("http://","https://")):
            assert (path.parent/target).is_file(),(path,target)
for r in rows:
    txt=(OUT/r["file"]).read_text(encoding="utf-8")
    assert all(h in txt for h in ["## 사건을 이해하기 위한 요약","### 사건의 배경","### 재판 결과","## 출처와 수록 범위"])
    assert "2022-01-01"<=r["date"]<="2026-12-06"
    if r["full"]:
        assert "## 판결문 본문" in txt and "full_published_body_available: true" in txt
        compact=re.sub(r"\s+","",txt)
        assert "주문" in compact.replace("【","").replace("】","") and "이유" in compact.replace("【","").replace("】","")
    else: assert "rag_include: false" in txt and "전체 원문 미확보" in txt

report="""# V2 문서 검증 결과

- 사건별 MD: 25개, 특정성 10건 + 공익성 15건.
- 공개 판결문 본문 수록: 20개, 특정성 5건 + 공익성 15건.
- 전체 원문 대기: 5개, 기본 RAG 입력 제외 표시.
- 사건번호·법원 조합 중복 없음. 병합 사건은 하나로 계산.
- 모든 선고일이 2022-01-01~2026-12-06 범위 안에 있음.
- 본문 수록 문서의 주문·이유 및 재판부 표시 확인.
- UTF-8 디코딩·필수 본문 항목·내부 파일 링크 검사 통과.
- 요약과 원문·공개 발췌를 구분하고 출처를 각 문서에 수록.
- 원문대기 문서에서 사이트 AI 요약·광고·로그인 안내를 제외.

위 검증은 문서 구성·출처 수집·추출 범위 검사다. 법률 전문가의 사건 해석 검증이나 상소 경과의 최종 확인을 뜻하지 않는다.

## 본문 수록 분량

| ID | 본문 문자 수 | 문서 바이트 | 출처 유형 |
| --- | --- | --- | --- |
"""
for r in rows: report+=f'| {r["id"]} | {r["characters"]} | {r["bytes"]} | {r["source_type"]} |\n'
(OUT/"01-검증결과.md").write_text(report,encoding="utf-8")
mds=list(OUT.rglob("*.md"))
assert len(mds)==28
with zipfile.ZipFile(ZIP,"w",zipfile.ZIP_DEFLATED) as z:
    for p in sorted(mds): z.write(p,p.relative_to(OUT).as_posix())
with zipfile.ZipFile(ZIP) as z:
    assert z.testzip() is None
    assert len(z.infolist())==28
    for entry in z.infolist():
        assert entry.filename.endswith(".md")
        assert z.read(entry)==(OUT/entry.filename).read_bytes()
(BUILD/"v2-manifest.json").write_text(json.dumps(rows,ensure_ascii=False,indent=2),encoding="utf-8")
print(json.dumps({"zip":str(ZIP),"bytes":ZIP.stat().st_size,"case_files":len(rows),"full_body":len(fulls),"pending":len(pending),"total_md":len(mds),"crc_and_byte_match":"PASS","internal_links":"PASS"},ensure_ascii=True))


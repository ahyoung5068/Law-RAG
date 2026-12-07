import test from "node:test";
import assert from "node:assert/strict";
import { storyLength, validateStory, safeUrl, normalizeAnalysis, comparisonsForCase, caseTitle } from "../src/model.js";
import { requestAnalysis, getRegistrationStatus, ApiError } from "../src/api.js";

test("공백·한글·이모지 코드 포인트와 1,000자 경계", () => {
  assert.equal(storyLength("가 나\n🙂\t\u0085"), 3);
  assert.ok(validateStory(" \n\t"));
  assert.equal(validateStory("가".repeat(1000)), "");
  assert.ok(validateStory("🙂".repeat(1001)));
});
test("원문 링크는 HTTP(S)만 허용", () => {
  for (const value of ["javascript:alert(1)", "data:text/html,hello", "file:///private", "/relative", null]) assert.equal(safeUrl(value), null);
  assert.equal(safeUrl("https://example.org/document"), "https://example.org/document");
});
const response = () => ({status:"성공",facts:{confirmed:["테스트 입력"],unknown:[],issues:["테스트 쟁점"]},
  limitations:[],cases:[{id:"a",kind:"판례",body:"실제 판례가 아닌 테스트 본문",metadata:{case_title:"테스트 판례"}}],
  evidence:[{id:"e1",document_id:"a",excerpt:"테스트 근거"},{id:"e2",document_id:"b",excerpt:"다른 근거"}],
  comparisons:[{input_fact:"내 서술",case_fact:"a의 사실",relation:"유사",evidence_ids:["e1"]},
    {input_fact:"내 서술",case_fact:"b의 사실",relation:"차이",evidence_ids:["e2"]}],verification:[]});
test("분석 응답 형식 확인과 근거 ID에 따른 판례별 비교 분리", () => {
  const normalized = normalizeAnalysis(response());
  assert.equal(comparisonsForCase(normalized,"a").length,1);
  assert.equal(comparisonsForCase(normalized,"a")[0].case_fact,"a의 사실");
  assert.equal(caseTitle(normalized.cases[0]),"테스트 판례");
  assert.throws(() => normalizeAnalysis({status:"성공"}));
  const invalid=response(); invalid.verification=[{status:"임의의 성공"}];
  assert.throws(() => normalizeAnalysis(invalid));
});
test("중복 판례 제거와 최대 3건", () => {
  const data=response(); const item=data.cases[0];
  data.cases=[item,item,...["b","c","d"].map(id=>({...item,id}))];
  assert.deepEqual(normalizeAnalysis(data).cases.map(c=>c.id),["a","b","c"]);
});
test("일반 답변 모드는 DB 출처를 함께 표시하지 않음",()=>{
  const value={...response(),answer_mode:"general",answer:"일반 AI 설명",cases:[],evidence:[],comparisons:[],verification:[]};
  assert.equal(normalizeAnalysis(value).answer_mode,"general");
  assert.throws(()=>normalizeAnalysis({...response(),answer_mode:"general"}));
});
test("실제 API 경로·요청 본문과 상태 조회", async () => {
  const old=globalThis.fetch; const calls=[];
  globalThis.fetch=async(path,options)=>{calls.push([path,options]);return new Response(JSON.stringify(path==="/analyses"?response():{status:"ready"}),{status:200});};
  try {
    await requestAnalysis("가상 테스트 입력"); await getRegistrationStatus();
    assert.equal(calls[0][0],"/analyses");
    assert.deepEqual(JSON.parse(calls[0][1].body),{story:"가상 테스트 입력"});
    assert.equal(calls[1][0],"/documents/status");
    assert.equal(calls[0][1].cache,"no-store");
  } finally {globalThis.fetch=old;}
});
test("501·서버 오류·비 JSON 오류를 안전한 안내로 변환", async () => {
  const old=globalThis.fetch;
  try {
    for(const status of [501,503,500,422]) {
      globalThis.fetch=async()=>new Response("<html>원래 내부 오류</html>",{status});
      await assert.rejects(requestAnalysis("테스트"),error=>error instanceof ApiError && error.status===status && !error.message.includes("원래 내부 오류"));
    }
    globalThis.fetch=async()=>new Response("invalid json",{status:200});
    await assert.rejects(requestAnalysis("테스트"),error=>error.code==="INVALID_RESPONSE");
  } finally {globalThis.fetch=old;}
});
test("요청 취소는 서버 오류로 바꾸지 않음", async()=>{
  const old=globalThis.fetch;
  globalThis.fetch=async(_,options)=>new Promise((resolve,reject)=>{
    options.signal.addEventListener("abort",()=>reject(new DOMException("cancelled","AbortError")));
  });
  try {
    const controller=new AbortController();const promise=requestAnalysis("테스트",controller.signal);
    controller.abort();await assert.rejects(promise,error=>error.name==="AbortError");
  } finally {globalThis.fetch=old;}
});

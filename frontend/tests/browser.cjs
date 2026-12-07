/* 로컬 UI 회귀 검증. 성공 응답은 테스트에서만 가로채며 제품에는 예시 결과를 넣지 않는다. */
const assert = require("node:assert/strict");
const fs = require("node:fs/promises");
const path = require("node:path");
const { chromium } = require(process.env.PLAYWRIGHT_MODULE_PATH || "playwright");
const base = process.env.FRONTEND_TEST_URL || "http://127.0.0.1:8000/ui/";
const fixture = {
  status:"부분",facts:{confirmed:["테스트 입력에서 서술된 내용", "테스트긴문장".repeat(40)],unknown:["정확한 시점 미확인"],issues:["테스트 쟁점"]},
  limitations:["테스트 전용 응답이며 실제 판례 분석 결과가 아닙니다."],
  cases:[{id:"test-case-a",kind:"판례",body:"<img src=x onerror=window.fixtureExecuted=true>\n테스트 전용 원문 · 실제 판례가 아닙니다.",source_url:"javascript:alert(1)",metadata:{case_title:"테스트 판례 A · 실제 사건 아님",case_no:"TEST-A",court:"테스트 법원"}},
    {id:"test-case-b",kind:"판례",body:"테스트 전용 두 번째 원문",source_url:"https://example.org/test-b",metadata:{case_title:"테스트 판례 B · 실제 사건 아님",case_no:"TEST-B"}}],
  evidence:[{id:"test-e-a",document_id:"test-case-a",kind:"판례",excerpt:"테스트 근거 A",source_url:"https://example.org/test-a",location:"테스트 위치"},
    {id:"test-e-b",document_id:"test-case-b",kind:"판례",excerpt:"테스트 근거 B",source_url:"https://example.org/test-b"},
    {id:"test-law",document_id:"test-law-doc",kind:"법령",excerpt:"테스트 전용 조문 내용",source_url:"https://example.org/test-law",metadata:{law_name:"테스트 법령",article:"테스트 조문",effective_date:"2026-01-01"}}],
  comparisons:[{input_fact:"테스트 사용자 서술",case_fact:"A 원문 사실",relation:"유사",evidence_ids:["test-e-a"]},
    {input_fact:"테스트 사용자 서술",case_fact:"B 원문 사실",relation:"차이",evidence_ids:["test-e-b"]}],
  verification:[{evidence_id:"test-e-a",status:"확인",reason:"테스트 근거 연결 확인"},{evidence_id:"test-e-b",status:"미확인",reason:"테스트 미확인 안내"}]
};
(async()=>{
  const out=path.join(__dirname,"artifacts"); await fs.mkdir(out,{recursive:true});
  const browser=await chromium.launch({channel:"msedge",headless:true});
  const context=await browser.newContext({viewport:{width:1440,height:1050}});
  const page=await context.newPage(); const errors=[]; let requests=0;
  page.on("pageerror",error=>errors.push(error.message));
  page.on("request",request=>{if(request.method()==="POST"&&request.url().endsWith("/analyses"))requests++;});
  const visible=async selector=>{
    await page.locator(selector).waitFor({state:"visible"});
    assert.equal(await page.locator(selector).isVisible(),true,selector);
  };
  const noOverflow=async()=>assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth),false,"horizontal overflow");
  try {
    await page.goto(base); await page.waitForSelector(".source-card");
    assert.equal(await page.locator(".source-card").count(),2);
    await noOverflow();
    await page.click("#submitButton"); await visible("#storyError"); assert.equal(requests,0);
    await page.fill("#story","가".repeat(1001));await page.click("#submitButton");
    assert.match(await page.locator("#storyError").textContent(),/1,000/);assert.equal(requests,0);
    await page.route("**/analyses",route=>route.fulfill({status:501,contentType:"application/json",body:"{}"}));
    await page.click("#sampleButton"); await page.click("#submitButton"); await visible("#requestError");
    assert.match(await page.locator("#errorMessage").textContent(),/재시작/);
    await page.unroute("**/analyses");
    assert.equal(await page.locator("#resultView").isVisible(),false); assert.equal(requests,1);
    console.log("PASS B-01: real registration API, input boundaries and simulated outdated-server notice");
    await page.click("#newAnalysis");assert.equal(await page.inputValue("#story"),"");
    await page.click("#helpButton");await visible("#helpDialog");await page.keyboard.press("Escape");
    assert.equal(await page.locator("#helpDialog").isVisible(),false);
    await page.screenshot({path:path.join(out,"desktop.png"),fullPage:true});
    console.log("PASS B-02: new input clears data; accessible help modal");
    await page.route("**/analyses",route=>route.fulfill({status:200,contentType:"application/json",body:JSON.stringify(fixture)}));
    await page.fill("#story","<script>window.storyExecuted=true</script> 가상 테스트 상황");await page.click("#submitButton");
    await visible("#resultView");assert.equal(await page.locator(".case-card").count(),2);
    assert.match(await page.locator("#resultStatus").textContent(),/부분/);
    await noOverflow();await page.screenshot({path:path.join(out,"result-fixture.png"),fullPage:true});
    await page.locator(".case-card").first().click();await visible("#detailView");
    assert.match(await page.locator("#comparisonList").textContent(),/A 원문 사실/);
    assert.doesNotMatch(await page.locator("#comparisonList").textContent(),/B 원문 사실/);
    assert.equal(await page.locator("#detailBody img").count(),0);
    assert.equal(await page.evaluate(()=>Boolean(window.fixtureExecuted||window.storyExecuted)),false);
    assert.equal(await page.locator("#detailSource a").count(),0);
    await page.locator(".skip-link").focus();await page.keyboard.press("Enter");
    await visible("#detailView");
    assert.equal(await page.evaluate(()=>document.activeElement.id),"main");
    await page.setViewportSize({width:390,height:844});await noOverflow();
    await page.screenshot({path:path.join(out,"detail-fixture-mobile.png"),fullPage:true});
    await page.click("#backToResult");await visible("#resultView");assert.match(await page.locator("#storyOut").textContent(),/가상 테스트/);
    await noOverflow();await page.setViewportSize({width:1440,height:1050});
    console.log("PASS B-03: fixture result/detail/back, isolated comparisons, XSS/link safety");
    await page.reload();await visible("#inputView");assert.equal(await page.inputValue("#story"),"");
    assert.equal(await page.evaluate(()=>localStorage.length+sessionStorage.length),0);
    await page.setViewportSize({width:390,height:844});await noOverflow();
    await page.screenshot({path:path.join(out,"mobile.png"),fullPage:true});
    console.log("PASS B-04: reload clears data, no persistent storage, 390px layout");
    await page.unroute("**/analyses");
    const general={...fixture,answer_mode:"general",model:"test-model",answer:"테스트 전용 일반 지식 답변",cases:[],evidence:[],comparisons:[],verification:[]};
    await page.route("**/analyses",route=>route.fulfill({status:200,contentType:"application/json",body:JSON.stringify(general)}));
    await page.click("#sampleButton");await page.click("#submitButton");await visible("#resultView");
    assert.match(await page.locator("#answerMode").textContent(),/일반 AI/);
    assert.equal(await page.locator("#caseSection").isVisible(),false);
    assert.equal(await page.locator("#groundSections").isVisible(),false);
    await noOverflow();await page.click("#newAnalysis");
    console.log("PASS B-07: general mode clearly labeled with no DB-source panels");
    await page.unroute("**/analyses");
    let release;const delayed=new Promise(resolve=>{release=resolve;});
    await page.route("**/analyses",async route=>{await delayed;try{await route.fulfill({status:200,contentType:"application/json",body:JSON.stringify(fixture)});}catch{}});
    await page.click("#sampleButton");const before=requests;await page.click("#submitButton");await visible("#loadingNotice");
    assert.equal(await page.locator("#submitButton").isDisabled(),true);
    await page.evaluate(()=>document.getElementById("analysisForm").requestSubmit());
    await page.click("#cancelButton");release();await page.waitForTimeout(150);
    assert.equal(requests,before+1);assert.equal(await page.inputValue("#story"),"");
    assert.equal(await page.locator("#resultView").isVisible(),false);
    console.log("PASS B-05: duplicate prevention, cancellation and stale response ignored");
    await page.unroute("**/analyses");await page.route("**/analyses",route=>route.abort());
    await page.click("#sampleButton");await page.click("#submitButton");await visible("#requestError");
    assert.match(await page.locator("#errorMessage").textContent(),/연결/);
    await noOverflow();assert.deepEqual(errors,[]);
    console.log("PASS B-06: network failure notice; no uncaught browser errors");
    await fs.writeFile(path.join(out,"browser-results.json"),JSON.stringify({passed:7,failed:0,desktop:[1440,1050],mobile:[390,844],analysisMode:"RAG/general rendering with test-only fixtures + real registration API"},null,2));
  } finally {await browser.close();}
})().catch(error=>{console.error(error);process.exitCode=1;});

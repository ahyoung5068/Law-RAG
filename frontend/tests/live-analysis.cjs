/* 선택적 실연동 테스트: 실제 OpenAI 사용량이 발생한다. 개인정보 없는 고정 입력만 사용한다. */
const assert=require("node:assert/strict");
const fs=require("node:fs/promises");
const path=require("node:path");
const {chromium}=require(process.env.PLAYWRIGHT_MODULE_PATH||"playwright");
(async()=>{
  const browser=await chromium.launch({channel:"msedge",headless:true});
  const page=await browser.newPage({viewport:{width:1440,height:1050}});
  const errors=[];page.on("pageerror",error=>errors.push(error.message));
  const out=path.join(__dirname,"artifacts");await fs.mkdir(out,{recursive:true});
  const summaries=[];
  try {
    await page.goto(process.env.FRONTEND_TEST_URL||"http://127.0.0.1:8002/ui/");
    await page.waitForSelector(".source-card");
    for(const [mode,input] of [["rag","전 직장 동료가 여러 사람이 있는 단체 채팅방에서 제가 회사 돈을 횡령해 퇴사했다고 말했습니다. 저는 횡령한 적이 없고 개인 사정으로 퇴사했습니다."],
                              ["general","화성에서 감자를 재배할 때 필요한 환경을 설명해 주세요."]]) {
      await page.fill("#story",input);
      const start=Date.now();
      const responsePromise=page.waitForResponse(r=>r.url().endsWith("/analyses")&&r.request().method()==="POST",{timeout:165000});
      await page.click("#submitButton");
      const response=await responsePromise;
      assert.equal(response.status(),200,await response.text());
      const result=await response.json();
      assert.equal(result.answer_mode,mode);
      assert.equal(result.model,"gpt-6-luna");
      await page.locator("#resultView").waitFor({state:"visible"});
      assert.equal((await page.locator("#answerContent").textContent()).trim(),result.answer.trim());
      if(mode==="rag"){
        assert.ok(result.evidence.length>0);assert.ok(result.cases.length<=3);
        assert.ok(result.evidence.every(e=>e.metadata.chunk_id&&e.source_url));
        assert.match(await page.locator("#answerMode").textContent(),/RAG/);
        assert.equal(await page.locator("#groundSections").isVisible(),true);
      }else{
        assert.deepEqual([result.cases,result.evidence,result.comparisons,result.verification],[[],[],[],[]]);
        assert.match(await page.locator("#answerMode").textContent(),/일반 AI/);
        assert.equal(await page.locator("#groundSections").isVisible(),false);
        await page.setViewportSize({width:390,height:844});
      }
      assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth),false);
      await page.screenshot({path:path.join(out,`live-${mode}.png`),fullPage:true});
      summaries.push({mode,status:response.status(),model:result.model,answer_length:result.answer.length,
                      cases:result.cases.length,evidence:result.evidence.length,comparisons:result.comparisons.length,
                      seconds:Math.round((Date.now()-start)/10)/100});
      await page.click("#newAnalysis");
    }
    assert.deepEqual(errors,[]);
    await fs.writeFile("docs/analysis-live-results.json",JSON.stringify({scenarios:summaries,browser_errors:0,stored_user_inputs:false},null,2)+"\n");
    console.log(JSON.stringify({live_results:summaries,browser_errors:0}));
  }finally{await browser.close();}
})().catch(error=>{console.error(error);process.exitCode=1;});

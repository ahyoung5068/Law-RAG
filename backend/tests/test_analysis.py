import asyncio
import json
import unittest
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.api.schemas import AnalysisRequest, Comparison, Facts
from app.core.config import get_settings
from app.domain import Evidence
from app.rag.context import build_context, budget_candidates
from app.rag.llm import Plan, SelectedEvidence, Selection, RagDraft, Claim, GeneralDraft, ProviderError
from app.rag.retriever import bm25, retrieve, RetrievalError
from app.rag.service import analyze

STORY = "동료가 단체 채팅방에 글을 게시했습니다."
FACTS = Facts(confirmed=[STORY], unknown=[], issues=["공연성"])


def evidence(index=1):
    return Evidence(id=f"db-{index}", document_id=f"case:{index}", kind="판례",
                    excerpt="이 사건에서는 단체 채팅방에 글을 게시했다.", location="line:1",
                    source_url="https://www.law.go.kr/test", index_version="test", rank=index,
                    metadata={"chunk_id": f"db-{index}", "record_metadata_json": json.dumps({"case_id":f"TEST-{index}"})})


class AnalysisTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.config = replace(get_settings(), openai_api_key="")
        self.store = SimpleNamespace(collection=SimpleNamespace(count=lambda: 1))
        self.mocks = {}
        fixtures = {
            "extract_plan": Plan(facts=FACTS, search_query="단체 채팅방 공연성"),
            "embed_texts": [[1.0, 0.0]],
            "select_evidence": SelectedEvidence(selected=[Selection(evidence_id="E1",quote="단체 채팅방에 글을 게시했다",reason="매체와 전파 쟁점 비교")]),
            "generate_rag": RagDraft(claims=[Claim(text="전파 범위 등을 확인해야 합니다.",evidence_ids=["E1"])],
                comparisons=[Comparison(input_fact="단체 채팅방",case_fact="단체 채팅방",relation="유사",evidence_ids=["E1"])],limitations=[]),
            "generate_general": GeneralDraft(answer="일반 지식에 따른 설명입니다.",limitations=["최신성 확인 필요"]),
        }
        self.patches=[]
        for name,value in fixtures.items():
            p=patch(f"app.rag.service.{name}",new_callable=AsyncMock);self.patches.append(p)
            mock=p.start();mock.return_value=value;self.mocks[name]=mock
        p=patch("app.rag.service.retrieve",new_callable=AsyncMock);self.patches.append(p)
        self.retriever=p.start()
        self.retriever.side_effect=lambda *a,**kw: [evidence()] if kw["kind"]=="판례" else []

    async def asyncTearDown(self):
        for p in reversed(self.patches):p.stop()

    async def test_rag_returns_only_database_evidence_and_comparison(self):
        result=await analyze(STORY,store=self.store,config=self.config)
        self.assertEqual(result.answer_mode,"rag")
        self.assertIn("[E1]",result.answer)
        self.assertEqual(len(result.cases),1)
        self.assertEqual(result.evidence[0].metadata["chunk_id"],"db-1")
        self.assertEqual(result.comparisons[0].relation,"유사")
        self.mocks["generate_general"].assert_not_awaited()

    async def test_irrelevant_nearest_neighbors_use_general_without_fake_sources(self):
        self.mocks["select_evidence"].return_value=SelectedEvidence(selected=[])
        result=await analyze(STORY,store=self.store,config=self.config)
        self.assertEqual(result.answer_mode,"general")
        self.assertTrue(result.fallback_reason)
        self.assertEqual((result.cases,result.evidence,result.comparisons,result.verification),([],[],[],[]))
        self.mocks["generate_rag"].assert_not_awaited()

    async def test_empty_database_does_not_embed_or_select(self):
        self.store.collection.count=lambda:0
        result=await analyze(STORY,store=self.store,config=self.config)
        self.assertEqual(result.answer_mode,"general")
        self.mocks["embed_texts"].assert_not_awaited()
        self.mocks["select_evidence"].assert_not_awaited()

    async def test_database_failure_is_not_general_fallback(self):
        self.retriever.side_effect=RetrievalError("storage fault")
        with self.assertRaises(RetrievalError):await analyze(STORY,store=self.store,config=self.config)
        self.mocks["generate_general"].assert_not_awaited()

    async def test_invalid_id_and_quote_fail_closed(self):
        for record in [Selection(evidence_id="E99",quote="임의 문자",reason="test"),
                       Selection(evidence_id="E1",quote="원문에 없는 인용",reason="test")]:
            self.mocks["select_evidence"].return_value=SelectedEvidence(selected=[record])
            with self.assertRaises(ProviderError):await analyze(STORY,store=self.store,config=self.config)
        self.mocks["generate_general"].assert_not_awaited()

    async def test_invalid_generated_citations_fail(self):
        self.mocks["generate_rag"].return_value=RagDraft(claims=[Claim(text="오류",evidence_ids=["E99"])],comparisons=[],limitations=[])
        with self.assertRaises(ProviderError):await analyze(STORY,store=self.store,config=self.config)

    async def test_invalid_first_draft_is_repaired_once(self):
        valid=self.mocks["generate_rag"].return_value
        invalid=RagDraft(claims=[Claim(text="잘못된 근거",evidence_ids=["E99"])],comparisons=[],limitations=[])
        self.mocks["generate_rag"].side_effect=[invalid,valid]
        result=await analyze(STORY,store=self.store,config=self.config)
        self.assertEqual(result.answer_mode,"rag")
        self.assertEqual(self.mocks["generate_rag"].await_count,2)

    async def test_invented_comparison_facts_fail(self):
        self.mocks["generate_rag"].return_value=RagDraft(claims=[Claim(text="설명",evidence_ids=["E1"])],
            comparisons=[Comparison(input_fact="입력에 없는 사실",case_fact="단체 채팅방",relation="일치",evidence_ids=["E1"])],limitations=[])
        with self.assertRaises(ProviderError):await analyze(STORY,store=self.store,config=self.config)

    async def test_general_cannot_invent_case_identifier_or_url(self):
        self.store.collection.count=lambda:0
        for text in ["2024도12345에 따르면", "출처 https://example.org", "근거 [E1]"]:
            self.mocks["generate_general"].return_value=GeneralDraft(answer=text,limitations=[])
            with self.assertRaises(ProviderError):await analyze(STORY,store=self.store,config=self.config)

    async def test_max_three_cases_and_only_used_sources(self):
        self.retriever.side_effect=lambda *a,**kw:[evidence(i) for i in range(1,6)] if kw["kind"]=="판례" else []
        self.mocks["select_evidence"].return_value=SelectedEvidence(selected=[Selection(evidence_id=f"E{i}",quote="단체 채팅방",reason="관련") for i in range(1,6)])
        self.mocks["generate_rag"].return_value=RagDraft(claims=[Claim(text="설명",evidence_ids=["E1","E2","E3"])],comparisons=[],limitations=[])
        result=await analyze(STORY,store=self.store,config=self.config)
        self.assertEqual(len(result.cases),3)
        self.assertEqual(len(result.evidence),3)

    async def test_provider_failure_does_not_fallback(self):
        self.mocks["generate_rag"].side_effect=ProviderError("failure")
        with self.assertRaises(ProviderError):await analyze(STORY,store=self.store,config=self.config)
        self.mocks["generate_general"].assert_not_awaited()


class RetrievalTests(unittest.IsolatedAsyncioTestCase):
    async def test_bm25_exact_terms_and_unrelated(self):
        scores=bm25("단체 채팅방",["단체 채팅방의 전파 가능성","우주 환경에서 재배"])
        self.assertGreater(scores[0],scores[1])
        self.assertEqual(bm25("없는단어",["xyz"]),[0.0])

    async def test_incompatible_index_stops_before_search(self):
        collection=SimpleNamespace(get=lambda **kw:{"ids":["db1"],"documents":["원문"],
              "metadatas":[{"embedding_model":"wrong","index_version":"old"}]})
        with self.assertRaises(RetrievalError):
            await retrieve("query",kind="판례",top_k=10,store=SimpleNamespace(collection=collection),query_vector=[1.0],config=get_settings())

    async def test_context_budget_and_untrusted_data_serialization(self):
        items=[evidence(i) for i in range(30)]
        chosen=budget_candidates(items,max_tokens=1000,model="text-embedding-3-small")
        self.assertLess(len(chosen),len(items))
        self.assertTrue(json.loads(build_context(chosen))[0]["evidence_id"])


class ApiTests(unittest.TestCase):
    def setUp(self):
        from app.main import app
        self.app=app
        from app.document_processing.ingestion import IngestionService
        async def ready(service):
            service.status={"status":"ready"};service.store=object()
        self.p=patch.object(IngestionService,"sync",ready);self.p.start()
        self.client=TestClient(app);self.client.__enter__()

    def tearDown(self):
        self.client.__exit__(None,None,None);self.p.stop()

    def test_input_boundaries_do_not_call_ai_or_echo_input(self):
        with patch("app.api.chat.analyze",new_callable=AsyncMock) as call:
            for story in ["", " \n", "가"*1001, 123]:
                response=self.client.post("/analyses",json={"story":story})
                self.assertEqual(response.status_code,422)
                self.assertTrue(all("input" not in item for item in response.json()["detail"]))
            call.assert_not_awaited()

    def test_provider_and_storage_errors_are_sanitized(self):
        for error,status in [(ProviderError("sensitive-secret"),502),(RetrievalError("sensitive-secret"),503),(RuntimeError("sensitive-secret"),500)]:
            with patch("app.api.chat.analyze",new_callable=AsyncMock,side_effect=error):
                response=self.client.post("/analyses",json={"story":STORY})
                self.assertEqual(response.status_code,status)
                self.assertNotIn("sensitive-secret",response.text)

    def test_deadline_returns_504(self):
        self.app.state.ingestion.config=replace(get_settings(),analysis_timeout_seconds=0.01)
        async def delayed(*a,**kw):await asyncio.sleep(1)
        with patch("app.api.chat.analyze",side_effect=delayed):
            self.assertEqual(self.client.post("/analyses",json={"story":STORY}).status_code,504)


if __name__=="__main__":unittest.main()

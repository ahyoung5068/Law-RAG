"""임시 실제 Chroma + 모의 임베딩으로 등록·갱신·실패 복구를 검증한다."""

import asyncio
import hashlib
import json
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.document_processing.chunking import chunk_documents, tokenizer
from app.document_processing.embedding import EmbeddingError, embed_texts
from app.document_processing.ingestion import IngestionService
from app.document_processing.loader import load_source


def case_text(body="판례 원문 본문입니다.", *, include=True, url="https://www.law.go.kr/LSW/precInfoP.do?precSeq=1"):
    meta = json.dumps({"case_id": "test-case", "rag_include": include, "source_url": url}, ensure_ascii=False)
    return f"# 판례 자료\n## 시험 사건\n```json\n{meta}\n```\n### 이유\n{body}\n"


def law_text(body="법령 원문 본문입니다.", date="2026-01-01"):
    return (f"# 형법\n> 시행일: {date}\n> 원문 URL: https://www.law.go.kr/law1\n"
            f"## 조문\n### 제1조\n{body}\n")


class RegistrationTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.root = Path(self.tmp.name)
        self.case = self.root / "cases.md"
        self.law = self.root / "laws.md"
        self.case.write_text(case_text(), encoding="utf-8")
        self.law.write_text(law_text(), encoding="utf-8")
        self.config = replace(get_settings(), case_source_path=self.case, law_source_path=self.law,
                              vector_db_path=self.root / "chroma", vector_db_provider="chroma",
                              openai_api_key="", chunk_max_tokens=100, chunk_overlap_tokens=10)
        self.calls = []

        async def embedding(texts):
            self.calls.extend(texts)
            return [[1.0, 0.5, 0.25, 0.125] for _ in texts]

        self.service = IngestionService(self.config, embedder=embedding)

    async def asyncTearDown(self):
        # Chroma는 전역 client cache를 사용하므로 Windows 파일 핸들을 해제한다.
        from chromadb.api.shared_system_client import SharedSystemClient
        for system in list(SharedSystemClient._identifier_to_system.values()):
            system.stop()
        SharedSystemClient.clear_system_cache()
        self.tmp.cleanup()

    async def ready(self):
        result = await self.service.sync()
        self.assertEqual(result["status"], "ready", result.get("error"))
        return result

    async def test_first_registration_and_database_readback(self):
        result = await self.ready()
        self.assertEqual([f["vectors"] for f in result["files"]], [1, 1])
        for row in result["files"]:
            self.assertTrue(row["verified"])
            sample = row["samples"][0]
            self.assertEqual(sample["embedding_dimension"], 4)
            self.assertEqual(sample["metadata"]["source"], row["source"])
            self.assertTrue(sample["metadata"]["heading_3"])

    async def test_restart_and_unchanged_skip_embeddings(self):
        await self.ready()
        calls = len(self.calls)
        restarted = IngestionService(self.config, embedder=self.service.embedder)
        result = await restarted.sync()
        self.assertEqual(result["status"], "ready")
        self.assertEqual(len(self.calls), calls)
        self.assertTrue(all(f["action"] == "unchanged" for f in result["files"]))

    async def test_changed_and_shortened_source_removes_stale_chunks(self):
        self.case.write_text(case_text("길고 긴 판결문입니다. " * 100), encoding="utf-8")
        before = await self.ready()
        self.assertGreater(before["files"][0]["chunks"], 1)
        old_ids = set(self.service.store.records(self.case.name)["ids"])
        self.case.write_text(case_text("수정된 짧은 판결문"), encoding="utf-8")
        after = await self.ready()
        new_ids = set(self.service.store.records(self.case.name)["ids"])
        self.assertEqual(after["files"][0]["vectors"], 1)
        self.assertFalse(old_ids & new_ids)
        self.assertGreater(after["files"][0]["deleted"], 0)

    async def test_metadata_only_change_reuses_vector(self):
        await self.ready()
        calls = len(self.calls)
        self.law.write_text(law_text(date="2026-02-01"), encoding="utf-8")
        result = await self.ready()
        self.assertEqual(len(self.calls), calls)
        self.assertEqual(result["files"][1]["metadata_updated"], 1)
        self.assertEqual(result["files"][1]["samples"][0]["metadata"]["effective_date"], "2026-02-01")

    async def test_new_exclusion_cleans_previously_registered_case(self):
        await self.ready()
        self.case.write_text(case_text(include=False), encoding="utf-8")
        result = await self.ready()
        self.assertEqual(result["files"][0]["vectors"], 0)
        self.assertEqual(result["files"][0]["skipped_records"], 1)
        self.assertEqual(self.service.store.records(self.case.name)["ids"], [])

    async def test_missing_database_record_is_repaired(self):
        await self.ready()
        record_id = self.service.store.records(self.law.name)["ids"][0]
        self.service.store.delete_ids([record_id])
        result = await self.ready()
        self.assertEqual(result["files"][1]["embedded"], 1)
        self.assertEqual(result["files"][1]["vectors"], 1)

    async def test_embedding_failure_preserves_previous_source(self):
        await self.ready()
        before = self.service.store.records(self.case.name)
        self.case.write_text(case_text("변경된 원문"), encoding="utf-8")

        async def fail(texts):
            raise EmbeddingError("sensitive-value-must-not-leak")

        self.service.embedder = fail
        result = await self.service.sync()
        self.assertEqual(result["status"], "error")
        self.assertNotIn("sensitive-value", json.dumps(result))
        self.assertEqual(self.service.store.records(self.case.name), before)

    async def test_malformed_or_missing_source_preserves_data(self):
        await self.ready()
        before = self.service.store.records(self.case.name)
        self.case.write_text("# 자료만 있고 사건이 사라진 잘못된 파일", encoding="utf-8")
        self.assertEqual((await self.service.sync())["status"], "error")
        self.assertEqual(self.service.store.records(self.case.name), before)
        self.case.unlink()
        self.assertEqual((await self.service.sync())["error"], "SOURCE_UNAVAILABLE")
        self.assertEqual(self.service.store.records(self.case.name), before)

    async def test_model_change_uses_separate_collection(self):
        before = await self.ready()
        other = IngestionService(replace(self.config, embedding_model="text-embedding-3-large"),
                                 embedder=self.service.embedder)
        after = await other.sync()
        self.assertEqual(after["status"], "ready")
        self.assertNotEqual(before["collection"], after["collection"])

    async def test_polling_updates_file(self):
        self.service.config = replace(self.config, document_sync_interval_seconds=1)
        await self.ready()
        task = asyncio.create_task(self.service.watch())
        try:
            self.law.write_text(law_text("자동으로 변경된 법령"), encoding="utf-8")
            await asyncio.sleep(1.6)
            self.assertIn("자동으로 변경", self.service.store.records(self.law.name)["documents"][0])
        finally:
            task.cancel()
            with self.assertRaises(asyncio.CancelledError):
                await task

    async def test_concurrent_sync_is_idempotent(self):
        await asyncio.gather(self.service.sync(), self.service.sync())
        self.assertEqual(len(self.calls), 2)
        self.assertEqual(self.service.store.collection.count(), 2)

    async def test_partial_storage_failure_recovers_on_retry(self):
        await self.ready()
        self.case.write_text(case_text("여러 청크가 필요한 변경문. " * 60), encoding="utf-8")
        original = self.service.store.upsert

        def partial(chunks, vectors):
            original(chunks[:1], vectors[:1])
            raise RuntimeError("injected storage failure")

        with patch.object(self.service.store, "upsert", side_effect=partial):
            self.assertEqual((await self.service.sync())["status"], "error")
        result = await self.ready()
        self.assertTrue(result["files"][0]["verified"])


class ParsingTests(unittest.TestCase):
    def test_heading_metadata_and_utf8_token_limits(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "laws.md"
            path.write_text(law_text("한글 이모지🙂 혼합 문장. " * 120), encoding="utf-8")
            docs, info = load_source(path, "법령")
            chunks = chunk_documents(docs, max_tokens=80, overlap_tokens=10)
            enc = tokenizer("text-embedding-3-small")
            self.assertGreater(len(chunks), 1)
            for chunk in chunks:
                self.assertLessEqual(len(enc.encode(chunk.text)), 80)
                self.assertNotIn("\ufffd", chunk.text)
                self.assertEqual(chunk.metadata["heading_1"], "형법")
                self.assertEqual(chunk.metadata["heading_2"], "조문")
                self.assertEqual(chunk.metadata["heading_3"], "제1조")
                self.assertIn(chunk.text.split("\n\n", 1)[1], docs[0].body)
            intervals = [(c.metadata["token_start"], c.metadata["token_end"]) for c in chunks]
            self.assertEqual(intervals[0][0], 0)
            self.assertEqual(intervals[-1][1], len(enc.encode(docs[0].body)))
            self.assertTrue(all(b[0] <= a[1] for a, b in zip(intervals, intervals[1:])))

    def test_case_metadata_exclusions(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "cases.md"
            for text in (case_text(include=False), case_text(url=None), case_text(url="https://example.com/a")):
                path.write_text(text, encoding="utf-8")
                docs, info = load_source(path, "판례")
                self.assertEqual(docs, [])
                self.assertEqual(info["skipped_records"], 1)

    def test_invalid_chunk_parameters(self):
        with self.assertRaises(ValueError):
            chunk_documents([], max_tokens=10, overlap_tokens=10)


class EmbeddingTests(unittest.IsolatedAsyncioTestCase):
    async def test_missing_key_and_out_of_order_provider_items(self):
        config = replace(get_settings(), openai_api_key="")
        with self.assertRaises(EmbeddingError):
            await embed_texts(["text"], settings=config)
        class Client:
            async def __aenter__(self):
                self.embeddings = self
                return self
            async def __aexit__(self, *args):
                pass
            async def create(self, **kwargs):
                return SimpleNamespace(data=[SimpleNamespace(index=1, embedding=[0.0, 1.0]),
                                             SimpleNamespace(index=0, embedding=[1.0, 0.0])])
        with patch("app.document_processing.embedding.AsyncOpenAI", return_value=Client()):
            vectors = await embed_texts(["first", "second"], settings=replace(config, openai_api_key="fake"))
        self.assertEqual(vectors, [[1.0, 0.0], [0.0, 1.0]])


class ApiTests(unittest.TestCase):
    def test_startup_status_readback_and_out_of_scope_chat(self):
        from app.main import app
        async def sync(service):
            service.status = {"status": "ready", "collection": "test", "files": [], "error": None}
        with patch.object(IngestionService, "sync", sync):
            with TestClient(app) as client:
                self.assertEqual(client.get("/documents/status").status_code, 200)
                self.assertEqual(client.get("/documents/samples?limit=0").status_code, 422)
                self.assertEqual(client.post("/analyses", json={"story": "가상 사례"}).status_code, 503)
                app.state.ingestion.status = {"status": "error", "error": "REGISTRATION_FAILED"}
                self.assertEqual(client.get("/documents/status").status_code, 503)
                self.assertEqual(client.get("/documents/samples").status_code, 503)


if __name__ == "__main__":
    unittest.main()

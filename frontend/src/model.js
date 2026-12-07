/** 표시 전 계약 확인과 안전한 데이터 변환. 원문을 HTML로 실행하지 않는다. */
export const MAX_STORY_CHARS = 1000;
export const SAMPLE_STORY = "전 직장 동료가 여러 사람이 있는 단체 채팅방에서 제가 회사 돈을 횡령해 퇴사했다고 말했습니다. 저는 횡령한 적이 없고 개인 사정으로 퇴사했습니다.";
export function storyLength(text) {
  return Array.from(text.replace(/[\p{White_Space}\u001c-\u001f]/gu, "")).length;
}
export function validateStory(text) {
  const length = storyLength(text);
  return length === 0 ? "겪은 일을 한 글자 이상 입력해 주세요."
    : length > MAX_STORY_CHARS ? "공백·줄바꿈을 제외하고 1,000자 이내로 입력해 주세요." : "";
}
export function safeUrl(value) {
  try { const url = new URL(value); return ["https:", "http:"].includes(url.protocol) ? url.href : null; }
  catch { return null; }
}
export function field(value) {
  if (Array.isArray(value)) return value.filter(v => ["string", "number"].includes(typeof v)).join(" · ");
  return ["string", "number"].includes(typeof value) ? String(value) : "";
}
function stringList(value) { return Array.isArray(value) && value.every(v => typeof v === "string"); }
export function normalizeAnalysis(value) {
  if (!value || !["성공", "부분", "근거부족"].includes(value.status)
      || !value.facts || !["confirmed", "unknown", "issues"].every(k => stringList(value.facts[k]))
      || !stringList(value.limitations)
      || !["cases", "evidence", "comparisons", "verification"].every(k => Array.isArray(value[k]))) {
    throw new Error("응답이 분석 결과 형식과 일치하지 않습니다.");
  }
  const validCase = c => c && typeof c.id === "string" && typeof c.body === "string" && c.kind === "판례";
  const validEvidence = e => e && typeof e.id === "string" && typeof e.document_id === "string" && typeof e.excerpt === "string";
  const validComparison = c => c && typeof c.input_fact === "string" && typeof c.case_fact === "string"
    && ["일치", "유사", "차이", "미확인"].includes(c.relation) && stringList(c.evidence_ids);
  const validVerification = v => v && typeof v.evidence_id === "string" && typeof v.reason === "string"
    && ["확인", "실패", "미확인"].includes(v.status);
  if (!value.cases.every(validCase) || !value.evidence.every(validEvidence)
      || !value.comparisons.every(validComparison) || !value.verification.every(validVerification)) {
    throw new Error("판례 또는 근거 데이터 형식을 확인할 수 없습니다.");
  }
  const uniqueCases = [...new Map(value.cases.map(c => [c.id, c])).values()].slice(0, 3);
  const mode = value.answer_mode ?? "rag";
  if (!["rag", "general"].includes(mode) || (value.answer !== undefined && typeof value.answer !== "string")
      || (mode === "general" && (value.cases.length || value.evidence.length || value.verification.length || value.comparisons.length))) {
    throw new Error("답변 출처 모드를 확인할 수 없습니다.");
  }
  return { ...value, answer_mode: mode, cases: uniqueCases };
}
export function metadata(document) {
  return document.metadata && typeof document.metadata === "object" && !Array.isArray(document.metadata) ? document.metadata : {};
}
export function caseTitle(document) {
  const meta = metadata(document);
  return field(meta.case_title) || field(meta.case_no) || field(meta.case_numbers) || field(meta.case_id) || "판례 상세";
}
export function caseMeta(document) {
  const meta = metadata(document);
  return [field(meta.court), field(meta.case_no) || field(meta.case_numbers) || field(meta.case_id), field(meta.decision_date)].filter(Boolean).join(" · ") || "추가 식별 정보 없음";
}
export function evidenceForCase(result, documentId) {
  return result.evidence.filter(e => e.document_id === documentId);
}
export function comparisonsForCase(result, documentId) {
  const ids = new Set(evidenceForCase(result, documentId).map(e => e.id));
  return result.comparisons.filter(c => c.evidence_ids.some(id => ids.has(id)));
}

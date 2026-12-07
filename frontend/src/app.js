import { ApiError, requestAnalysis, getRegistrationStatus } from "./api.js";
import { SAMPLE_STORY, storyLength, validateStory, normalizeAnalysis, safeUrl, field,
  metadata, caseTitle, caseMeta, evidenceForCase, comparisonsForCase } from "./model.js";

const $ = id => document.getElementById(id);
const state = { result: null, story: "", selected: null, controller: null, sequence: 0 };
const views = { input: $("inputView"), result: $("resultView"), detail: $("detailView") };

function node(tag, text, className) {
  const element = document.createElement(tag);
  if (text !== undefined) element.textContent = text;
  if (className) element.className = className;
  return element;
}
function empty(target, text) { target.replaceChildren(node("p", text, "empty-state")); }
function list(id, values, fallback = "확인된 항목이 없습니다.") {
  $(id).replaceChildren(...(values.length ? values : [fallback]).map(text => node("li", text)));
}
function sourceLink(url, label = "원문 확인 ↗") {
  const safe = safeUrl(url);
  if (!safe) return node("p", "확인 가능한 원문 링크가 없습니다.", "small");
  const link = node("a", label);
  link.href = safe; link.target = "_blank"; link.rel = "noopener noreferrer";
  return link;
}
function route(view, focus = true) {
  if (view !== "input" && !state.result) view = "input";
  if (view === "detail" && !state.selected) view = "result";
  Object.entries(views).forEach(([key, element]) => { element.hidden = key !== view; });
  document.title = `${view === "input" ? "사건 분석" : view === "result" ? "분석 결과" : "판례 상세"} · 명예훼손 판례 RAG`;
  if (location.hash !== `#${view}`) history.pushState(null, "", `#${view}`);
  window.scrollTo({ top: 0, behavior: "instant" });
  if (focus) $({ input: "inputTitle", result: "resultTitle", detail: "detailTitle" }[view]).focus({ preventScroll: true });
}
function busy(value) {
  $("submitButton").disabled = value; $("sampleButton").disabled = value;
  $("story").readOnly = value; $("loadingNotice").hidden = !value;
  $("analysisForm").setAttribute("aria-busy", String(value));
}
function count() {
  const length = storyLength($("story").value);
  $("count").textContent = length.toLocaleString("ko-KR");
  $("counter").classList.toggle("over-limit", length > 1000);
  if ($( "story" ).getAttribute("aria-invalid") === "true") showValidation();
}
function showValidation() {
  const error = validateStory($("story").value);
  $("storyError").textContent = error; $("storyError").hidden = !error;
  $("story").setAttribute("aria-invalid", String(Boolean(error)));
  return !error;
}
function reset({ navigate = true } = {}) {
  state.sequence += 1; state.controller?.abort(); state.controller = null;
  state.result = null; state.story = ""; state.selected = null;
  $("story").value = ""; $("story").removeAttribute("aria-invalid");
  $("storyError").hidden = true; $("requestError").hidden = true;
  ["answerContent", "answerOrigin", "modelName", "storyOut", "factList", "issueList", "unknownList", "caseList", "lawList", "verificationList",
    "limitationList", "issueTags", "detailTitle", "detailMeta", "detailBody", "detailSource", "comparisonList", "detailEvidence"].forEach(id => $(id).replaceChildren());
  busy(false); count();
  if (navigate) route("input");
}
function renderResults() {
  const result = state.result;
  const general = result.answer_mode === "general";
  $("answerMode").textContent = general ? "일반 AI 답변 · DB 근거 없음" : "RAG 답변 · 등록 자료 기반";
  $("modelName").textContent = result.model || "";
  $("answerOrigin").textContent = general
    ? "등록 DB의 판례·법령으로 검증한 답변이 아닙니다. AI의 일반 지식이며 최신성과 정확성을 별도로 확인해 주세요."
    : "아래 검색 근거를 바탕으로 작성했습니다. [E번호]는 연결된 근거를 가리킵니다.";
  $("answerContent").textContent = result.answer || "요약 답변이 제공되지 않았습니다. 아래 개별 분석과 근거를 확인해 주세요.";
  $("answerPanel").classList.toggle("general-answer", general);
  for (const id of ["ragSummary", "caseSection", "groundSections"]) $(id).hidden = general;
  $("storyOut").textContent = state.story;
  $("resultStatus").textContent = result.status === "성공" ? "결과 확인" : result.status;
  $("resultStatus").className = `badge ${result.status === "성공" ? "badge-blue" : "badge-warning"}`;
  $("caseCount").textContent = result.cases.length;
  $("unknownCount").textContent = result.facts.unknown.length;
  $("issueTags").replaceChildren(...(result.facts.issues.length ? result.facts.issues : ["추가 쟁점 확인 필요"]).map(text => node("span", text, "issue-tag")));
  list("factList", result.facts.confirmed); list("issueList", result.facts.issues);
  list("unknownList", result.facts.unknown, "응답에 표시된 미확인 항목이 없습니다.");
  const cards = result.cases.map((document, index) => {
    const button = node("button", undefined, "case-card"); button.type = "button";
    const rank = node("span", String(index + 1).padStart(2, "0"), "case-rank"); rank.append(node("small", "검색 순위"));
    const content = node("div", undefined, "case-content");
    content.append(node("p", caseMeta(document)), node("h3", caseTitle(document)));
    const comparisons = comparisonsForCase(result, document.id);
    content.append(node("p", comparisons.length ? `${comparisons.length}개 비교 항목 · 원문 근거 확인` : "판례 상세와 검색 근거 확인"));
    button.append(rank, content, node("span", "→", "case-arrow"));
    button.addEventListener("click", () => { state.selected = document.id; renderDetail(); route("detail"); });
    return button;
  });
  if (cards.length) $("caseList").replaceChildren(...cards);
  else empty($("caseList"), "관련 근거가 충분한 판례를 찾지 못했습니다. 판례가 없다는 뜻은 아니며, 입력을 구체화해 다시 요청할 수 있습니다.");
  const laws = result.evidence.filter(e => e.kind === "법령");
  if (laws.length) $("lawList").replaceChildren(...laws.map(e => evidenceCard(e)));
  else empty($("lawList"), "응답에 포함된 법령 근거가 없습니다. 확인되지 않은 조문을 추가하지 않습니다.");
  const checks = result.verification.map(check => {
    const item = node("div", undefined, "evidence-item");
    item.append(node("span", check.status, `badge ${check.status === "확인" ? "badge-green" : "badge-warning"}`));
    item.append(node("p", check.reason));
    const evidence = result.evidence.find(e => e.id === check.evidence_id);
    if (evidence) item.append(sourceLink(evidence.source_url));
    if (check.checked_at) item.append(node("p", `확인 시각: ${field(check.checked_at)}`, "small"));
    return item;
  });
  if (checks.length) $("verificationList").replaceChildren(...checks);
  else empty($("verificationList"), "출처 검증 결과가 제공되지 않았습니다. 검증 완료로 간주하지 않습니다.");
  $("limitationsPanel").hidden = !result.limitations.length;
  list("limitationList", result.limitations);
}
function evidenceCard(evidence) {
  const item = node("div", undefined, "evidence-item");
  const meta = metadata(evidence);
  item.append(node("span", `근거 ${evidence.id}`, "badge badge-blue"));
  const heading = field(meta.heading_path) || [field(meta.law_name), field(meta.article)].filter(Boolean).join(" · ");
  item.append(node("strong", heading || (evidence.kind === "법령" ? "관련 법령 근거" : "검색된 원문 근거")), node("p", evidence.excerpt));
  const date = field(meta.effective_date);
  if (date) item.append(node("p", `제공된 법령 시행일: ${date}`, "small"));
  if (evidence.location) item.append(node("p", `원문 위치: ${field(evidence.location)}`, "small"));
  item.append(sourceLink(evidence.source_url)); return item;
}
function renderDetail() {
  const result = state.result;
  const index = result.cases.findIndex(c => c.id === state.selected);
  if (index < 0) return;
  const document = result.cases[index];
  $("detailRank").textContent = `검색 순위 ${index + 1}`;
  $("detailTitle").textContent = caseTitle(document); $("detailMeta").textContent = caseMeta(document);
  $("detailBody").textContent = document.body || "등록된 원문 본문이 제공되지 않았습니다.";
  $("detailSource").replaceChildren(sourceLink(document.source_url, "판결문 원문 확인 ↗"));
  const comparisons = comparisonsForCase(result, document.id).map(comparison => {
    const item = node("div", undefined, "comparison-row");
    item.append(node("span", comparison.relation, `badge ${["일치", "유사"].includes(comparison.relation) ? "badge-blue" : "badge-warning"}`));
    for (const [label, value] of [["입력한 내 상황", comparison.input_fact], ["판례에서 확인한 내용", comparison.case_fact || "미확인"]]) {
      const paragraph = node("p"); paragraph.append(node("b", label), node("span", value)); item.append(paragraph);
    }
    return item;
  });
  if (comparisons.length) $("comparisonList").replaceChildren(...comparisons);
  else empty($("comparisonList"), "이 판례에 연결된 비교 항목이 제공되지 않았습니다.");
  const evidence = evidenceForCase(result, document.id);
  if (evidence.length) $("detailEvidence").replaceChildren(...evidence.map(evidenceCard));
  else empty($("detailEvidence"), "이 판례의 검색 근거가 응답에 연결되지 않았습니다.");
}
async function refreshStatus() {
  $("refreshStatus").disabled = true;
  try {
    const response = await getRegistrationStatus();
    const files = Array.isArray(response.files) ? response.files : [];
    const ready = response.status === "ready";
    $("headerStatus").className = `status-chip ${ready ? "ready" : "warning"}`;
    $("headerStatus").replaceChildren(node("i"), document.createTextNode(ready ? "참고자료 연결됨" : "자료 준비 중"));
    const total = Number.isInteger(response.collection_count) ? response.collection_count.toLocaleString("ko-KR") : "—";
    $("dataSummary").textContent = ready ? `서버에 ${total}개 청크가 등록되어 있습니다. 분석 서비스 연결 여부와는 별개입니다.` : "자료 등록이 아직 완료되지 않았습니다.";
    $("sourceList").replaceChildren(...files.map(file => {
      const card = node("div", undefined, "source-card");
      const source = field(file.source);
      card.append(node("span", source.includes("법령") ? "형법 · 정보통신망법" : source.includes("판례") ? "명예훼손 관련 판례" : source));
      const total = node("strong", Number.isInteger(file.vectors) ? file.vectors.toLocaleString("ko-KR") : "—");
      total.append(node("small", "청크")); card.append(total); return card;
    }));
  } catch (error) {
    $("headerStatus").className = "status-chip warning";
    $("headerStatus").replaceChildren(node("i"), document.createTextNode(error.status === 503 ? "자료 준비 확인 필요" : "서버 연결 확인 필요"));
    $("dataSummary").textContent = error instanceof ApiError ? error.message : "자료 상태를 확인하지 못했습니다.";
    $("sourceList").replaceChildren();
  } finally { $("refreshStatus").disabled = false; }
}

$("analysisForm").addEventListener("submit", async event => {
  event.preventDefault();
  if (state.controller || !showValidation()) { if (!state.controller) $("story").focus(); return; }
  $("requestError").hidden = true;
  const sequence = ++state.sequence;
  state.controller = new AbortController(); busy(true);
  try {
    const story = $("story").value;
    const response = await requestAnalysis(story, state.controller.signal);
    if (sequence !== state.sequence) return;
    state.result = normalizeAnalysis(response); state.story = story;
    renderResults(); route("result");
  } catch (error) {
    if (sequence !== state.sequence || error.name === "AbortError") return;
    $("errorTitle").textContent = "분석을 완료하지 못했습니다";
    $("errorMessage").textContent = error instanceof ApiError ? error.message : "분석 결과 형식을 확인하지 못했습니다. 다시 시도해 주세요.";
    $("requestError").hidden = false;
  } finally { if (sequence === state.sequence) { state.controller = null; busy(false); } }
});
$("story").addEventListener("input", count);
$("sampleButton").addEventListener("click", () => { $("story").value = SAMPLE_STORY; count(); $("story").focus(); $("requestError").hidden = true; });
$("cancelButton").addEventListener("click", () => reset());
$("newAnalysis").addEventListener("click", () => reset());
$("homeLink").addEventListener("click", event => { event.preventDefault(); reset(); });
document.querySelectorAll("[data-new]").forEach(button => button.addEventListener("click", () => reset()));
$("backToResult").addEventListener("click", () => route("result"));
$("refreshStatus").addEventListener("click", refreshStatus);
$("helpButton").addEventListener("click", () => $("helpDialog").showModal());
$("closeHelp").addEventListener("click", () => $("helpDialog").close());
$("helpDialog").addEventListener("click", event => { if (event.target === $("helpDialog")) { const rect = event.target.getBoundingClientRect(); if (event.clientX < rect.left || event.clientX > rect.right || event.clientY < rect.top || event.clientY > rect.bottom) event.target.close(); } });
document.querySelector(".skip-link").addEventListener("click", event => {
  event.preventDefault(); $("main").tabIndex = -1; $("main").focus();
});
window.addEventListener("hashchange", () => {
  const requested = location.hash.slice(1);
  if ((requested === "input" || !Object.hasOwn(views, requested)) && state.result) reset();
  else route(Object.hasOwn(views, requested) ? requested : "input");
});
window.addEventListener("pagehide", () => reset({ navigate: false }));
window.addEventListener("pageshow", event => { if (event.persisted) { reset(); route("input", false); } });
route("input", false); count(); refreshStatus();

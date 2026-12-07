/** 같은 FastAPI 서버의 기존 API만 호출한다. 키·입력·응답을 저장/로그하지 않는다. */
export class ApiError extends Error {
  constructor(message, status = 0, code = "REQUEST_FAILED") {
    super(message); this.name = "ApiError"; this.status = status; this.code = code;
  }
}
async function request(path, { signal, timeout = 60000, ...options } = {}) {
  const controller = new AbortController();
  const abort = () => controller.abort();
  signal?.addEventListener("abort", abort, { once: true });
  if (signal?.aborted) controller.abort();
  const timer = setTimeout(() => controller.abort(), timeout);
  try {
    const response = await fetch(path, { ...options, signal: controller.signal, cache: "no-store", credentials: "same-origin" });
    const body = await response.json().catch(() => null);
    if (!response.ok) {
      if (response.status === 501) throw new ApiError("이전 버전 서버에 연결됐습니다. 백엔드를 재시작해 주세요.", 501, "SERVER_OUTDATED");
      if (response.status === 502) throw new ApiError("AI 응답을 생성하거나 근거를 확인하지 못했습니다. 모델·API 키·한도를 확인하거나 잠시 후 재시도해 주세요.", 502, "AI_PROVIDER_FAILED");
      if (response.status === 504) throw new ApiError("분석 시간이 초과됐습니다. 잠시 후 다시 요청해 주세요.", 504, "TIMEOUT");
      if (response.status === 503) throw new ApiError("자료를 준비 중이거나 등록을 완료하지 못했습니다. 잠시 후 다시 확인해 주세요.", 503, "NOT_READY");
      if (response.status === 422) throw new ApiError("입력 형식을 확인한 뒤 다시 요청해 주세요.", 422, "INVALID_INPUT");
      throw new ApiError("서버가 요청을 처리하지 못했습니다. 잠시 후 다시 시도해 주세요.", response.status);
    }
    if (!body || typeof body !== "object") throw new ApiError("서버 응답을 확인할 수 없습니다.", response.status, "INVALID_RESPONSE");
    return body;
  } catch (error) {
    if (error instanceof ApiError) throw error;
    if (error.name === "AbortError") {
      if (signal?.aborted) throw error;
      throw new ApiError("응답 시간이 길어지고 있습니다. 잠시 후 다시 시도해 주세요.", 0, "TIMEOUT");
    }
    throw new ApiError("서버에 연결할 수 없습니다. 백엔드 실행 상태를 확인해 주세요.", 0, "NETWORK_ERROR");
  } finally {
    clearTimeout(timer); signal?.removeEventListener("abort", abort);
  }
}
export function requestAnalysis(story, signal) {
  return request("/analyses", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ story }), signal, timeout: 165000 });
}
export function getRegistrationStatus(signal) {
  return request("/documents/status", { signal });
}

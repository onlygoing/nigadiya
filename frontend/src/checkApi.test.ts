import { beforeEach, describe, expect, it, vi } from "vitest";

import {
  checkSpelling,
  demoResponse,
  downloadChatContract,
  fromBackend,
  getChatMessages,
  getModelsStatus,
  getPromptAssets,
  getSpellingMetrics,
  sendChatContract,
  sendChatText,
  submitCheck,
} from "./checkApi";

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

describe("checkApi", () => {
  beforeEach(() => {
    vi.unstubAllGlobals();
  });

  it("keeps only verified sources and normalizes their location", () => {
    const result = fromBackend({
      check_id: "abc",
      status: "completed",
      findings: [
        {
          what_is_wrong: "Разные сроки",
          why_it_matters: "Нужна проверка",
          suggested_fix: "Уточнить",
          sources: [
            { file_name: "contract.txt", page: 2, quote: "30 дней", verified: true },
            { file_name: "draft.txt", quote: "выдумка", verified: false },
          ],
        },
      ],
    });

    expect(result.id).toBe("abc");
    expect(result.findings?.[0].sources).toEqual([
      { file: "contract.txt", location: "стр. 2", quote: "30 дней" },
    ]);
  });

  it("rejects a response without a known status", () => {
    expect(() => fromBackend({ check_id: "x", status: "unknown" })).toThrow(
      "Неизвестный статус",
    );
  });

  it("returns an honest demo comparison without criteria", () => {
    const response = demoResponse("gis");

    expect(response.status).toBe("completed");
    expect(response.findings).toHaveLength(1);
    expect(response.example_comparison?.status).toBe("no_criteria");
    expect(response.example_comparison?.disclaimer).toContain(
      "Демо-режим не выполняет сверку",
    );
  });

  it("uses the same-origin /api root even when base already ends with /api", async () => {
    const fetchMock = vi.fn().mockResolvedValue(jsonResponse({ local: true, global: false }));
    vi.stubGlobal("fetch", fetchMock);

    await getModelsStatus("/api");

    expect(fetchMock).toHaveBeenCalledWith("/api/models/status");
  });

  it("does not duplicate /api in nested paths", async () => {
    const fetchMock = vi.fn().mockResolvedValue(jsonResponse([]));
    vi.stubGlobal("fetch", fetchMock);

    await getPromptAssets("http://127.0.0.1:8080/api");

    expect(fetchMock).toHaveBeenCalledWith(
      "http://127.0.0.1:8080/api/prompts",
    );
  });

  it("sends every option as form data and applies a completed POST result", async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      jsonResponse({
        check_id: "check-1",
        status: "completed",
        findings: [],
      }),
    );
    vi.stubGlobal("fetch", fetchMock);
    const file = new File(["contract"], "contract.txt", { type: "text/plain" });
    const criteria = new File(["набор: demo"], "criteria.txt", {
      type: "text/plain",
    });

    const result = await submitCheck("/api", [file], {
      mode: "local",
      privacyLevel: "strict",
      localBaseUrl: "http://ollama:11434/v1",
      localModel: "qwen2.5:3b",
      promptAssetId: "lawyer",
      systemPrompt: "Проверь только сроки.",
      criteriaFile: criteria,
    });

    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    const form = init.body as FormData;
    expect(url).toBe("/api/checks");
    expect(form.get("mode")).toBe("local");
    expect(form.get("privacy_level")).toBe("strict");
    expect(form.get("local_base_url")).toBe("http://ollama:11434/v1");
    expect(form.get("local_model")).toBe("qwen2.5:3b");
    expect(form.get("prompt_asset_id")).toBe("lawyer");
    expect(form.get("system_prompt")).toBe("Проверь только сроки.");
    expect(form.get("criteria")).toBeInstanceOf(File);
    expect((form.get("criteria") as File).name).toBe("criteria.txt");
    expect(result.id).toBe("check-1");
    expect(result.status).toBe("completed");
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });

  it("returns a queued id without polling when POST is not complete", async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValue(jsonResponse({ check_id: "queued-1", status: "queued" }));
    vi.stubGlobal("fetch", fetchMock);

    const result = await submitCheck("/api", [], {
      mode: "global",
      privacyLevel: "balanced",
    });

    expect(result).toEqual({ id: "queued-1", status: "queued" });
  });

  it("round-trips chat text and contract messages", async () => {
    const message = {
      id: "m-1",
      thread_id: "demo-thread",
      sender_role: "buyer",
      kind: "text",
      text: "Привет",
      file_name: null,
      size: 0,
      created_at: "2026-11-29T00:00:00Z",
    };
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(jsonResponse([message]))
      .mockResolvedValueOnce(jsonResponse(message))
      .mockResolvedValueOnce(jsonResponse({ ...message, kind: "contract" }));
    vi.stubGlobal("fetch", fetchMock);
    const file = new File(["terms"], "contract.txt");

    const listed = await getChatMessages("/api");
    const text = await sendChatText("/api", "buyer", "Привет");
    const contract = await sendChatContract(
      "/api",
      "supplier",
      "Контракт",
      file,
    );

    expect(listed[0].id).toBe("m-1");
    expect(text.sender_role).toBe("buyer");
    expect(contract.kind).toBe("contract");
    const contractForm = fetchMock.mock.calls[2][1].body as FormData;
    expect(contractForm.get("sender_role")).toBe("supplier");
    expect(contractForm.get("file")).toBeInstanceOf(File);
    expect((contractForm.get("file") as File).name).toBe("contract.txt");
  });

  it("downloads a contract using the server file name", async () => {
    const createObjectURL = vi.fn(() => "blob:contract");
    const revokeObjectURL = vi.fn();
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(
      new Response("terms", {
        status: 200,
        headers: {
          "Content-Disposition": 'attachment; filename="contract.txt"',
        },
      }),
    ));
    vi.stubGlobal("URL", { ...URL, createObjectURL, revokeObjectURL });
    const click = vi
      .spyOn(HTMLAnchorElement.prototype, "click")
      .mockImplementation(() => {});

    await downloadChatContract("/api", "m-1");

    expect(click).toHaveBeenCalled();
    expect(createObjectURL).toHaveBeenCalled();
    expect(revokeObjectURL).toHaveBeenCalledWith("blob:contract");
    click.mockRestore();
  });

  it("surfaces spelling and metrics endpoints", async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(
        jsonResponse({ issues: [], text_unchanged: true, disclaimer: "d" }),
      )
      .mockResolvedValueOnce(
        jsonResponse({
          runs: 3,
          letters: 140,
          precision: 1,
          recall: 1,
          f1: 1,
          median_seconds_per_page: 0.0001,
          tp: 1,
          fp: 0,
          fn: 0,
        }),
      )
      .mockResolvedValueOnce(jsonResponse({}, 500));
    vi.stubGlobal("fetch", fetchMock);

    const spelling = await checkSpelling("/api", "письмо");
    const metrics = await getSpellingMetrics("/api");

    expect(spelling.text_unchanged).toBe(true);
    expect(metrics.letters).toBe(140);
    await expect(getSpellingMetrics("/api")).rejects.toThrow("Сервис метрик");
  });

  it("keeps the fail-fast error, model_called and warnings from a failed POST", async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      jsonResponse({
        check_id: "check-failed",
        status: "failed",
        mode: "local",
        model_called: false,
        error: "ИИ-проверка не выполнена. Модель недоступна",
        warnings: ["Локальная модель недоступна: connect error"],
        findings: [],
      }),
    );
    vi.stubGlobal("fetch", fetchMock);

    const result = await submitCheck("/api", [new File(["x"], "contract.txt")], {
      mode: "local",
      privacyLevel: "balanced",
    });

    expect(result).toEqual({
      id: "check-failed",
      status: "failed",
      mode: "local",
      modelCalled: false,
      warnings: ["Локальная модель недоступна: connect error"],
      error: "ИИ-проверка не выполнена. Модель недоступна",
      procurementLaw: undefined,
      findings: [],
      example_comparison: undefined,
    });
  });

  it("normalizes warnings and mode from a GET response", () => {
    const result = fromBackend({
      check_id: "check-1",
      status: "completed",
      mode: "local",
      model_called: true,
      warnings: ["Файл прочитан, но текста нет"],
      findings: [],
    });

    expect(result.mode).toBe("local");
    expect(result.warnings).toEqual(["Файл прочитан, но текста нет"]);
    expect(result.modelCalled).toBe(true);
  });
});

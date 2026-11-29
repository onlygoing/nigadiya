export type ProcurementLaw = "44-ФЗ" | "223-ФЗ";
export type CheckStatus = "queued" | "processing" | "completed" | "failed";
export type ModelMode = "local" | "global" | "hybrid";
export type PrivacyLevel = "off" | "balanced" | "strict";

export interface ModelOptions {
  mode: ModelMode;
  procurementLaw?: ProcurementLaw;
  privacyLevel: PrivacyLevel;
  globalApiKey?: string;
  globalBaseUrl?: string;
  globalModel?: string;
  localBaseUrl?: string;
  localModel?: string;
  promptAssetId?: string;
  systemPrompt?: string;
  criteriaFile?: File;
}

export interface PromptAsset {
  id: string;
  label: string;
  description: string;
  system_prompt: string;
}

export interface ModelsStatus {
  local_model?: string;
  local: boolean;
  global: boolean;
}

export interface SpellingIssue {
  start: number;
  end: number;
  original: string;
  suggestion: string;
  kind: string;
  source: string;
}

export interface SpellingResponse {
  issues: SpellingIssue[];
  text_unchanged: boolean;
  disclaimer: string;
}

export type ChatRole = "buyer" | "supplier";

export interface ChatMessage {
  id: string;
  thread_id: string;
  sender_role: ChatRole;
  kind: "text" | "contract";
  text: string;
  file_name: string | null;
  size: number;
  created_at: string;
}

export interface SpellingMetrics {
  runs: number;
  letters: number;
  precision: number;
  recall: number;
  f1: number;
  median_seconds_per_page: number;
  tp: number;
  fp: number;
  fn: number;
}

function apiRoot(base: string): string {
  const root = base.replace(/\/$/, "");
  return root.endsWith("/api") ? root : `${root}/api`;
}

export async function getModelsStatus(base: string): Promise<ModelsStatus> {
  const response = await fetch(`${apiRoot(base)}/models/status`);
  if (!response.ok) throw new Error(`Сервис статуса моделей вернул ошибку ${response.status}`);
  return response.json();
}

export async function getPromptAssets(base: string): Promise<PromptAsset[]> {
  const response = await fetch(`${apiRoot(base)}/prompts`);
  if (!response.ok) throw new Error(`Сервис промптов вернул ошибку ${response.status}`);
  return response.json();
}

export async function getChatMessages(base: string): Promise<ChatMessage[]> {
  const response = await fetch(`${apiRoot(base)}/chat`);
  if (!response.ok) throw new Error(`Сервис переписки вернул ошибку ${response.status}`);
  return response.json();
}

export async function sendChatText(
  base: string,
  role: ChatRole,
  text: string,
): Promise<ChatMessage> {
  const response = await fetch(`${apiRoot(base)}/chat/text`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ sender_role: role, text }),
  });
  if (!response.ok) throw new Error(`Не удалось отправить сообщение: ${response.status}`);
  return response.json();
}

export async function sendChatContract(
  base: string,
  role: ChatRole,
  text: string,
  file: File,
): Promise<ChatMessage> {
  const form = new FormData();
  form.append("sender_role", role);
  form.append("text", text);
  form.append("file", file, file.name);
  const response = await fetch(`${apiRoot(base)}/chat/contract`, {
    method: "POST",
    body: form,
  });
  if (!response.ok) throw new Error(`Не удалось отправить контракт: ${response.status}`);
  return response.json();
}

export async function downloadChatContract(base: string, id: string): Promise<void> {
  const response = await fetch(`${apiRoot(base)}/chat/contract/${encodeURIComponent(id)}`);
  if (!response.ok) throw new Error(`Не удалось скачать контракт: ${response.status}`);
  const blob = await response.blob();
  const name = response.headers.get("content-disposition")?.match(/filename="?([^";]+)"?/)?.[1] ?? "contract";
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = name;
  anchor.click();
  URL.revokeObjectURL(url);
}

export async function checkSpelling(
  base: string,
  text: string,
): Promise<SpellingResponse> {
  const response = await fetch(`${apiRoot(base)}/spellcheck`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ text }),
  });
  if (!response.ok) throw new Error(`Сервис правописания вернул ошибку ${response.status}`);
  return response.json();
}

export async function getSpellingMetrics(
  base: string,
): Promise<SpellingMetrics> {
  const response = await fetch(`${apiRoot(base)}/spellcheck/evaluation`);
  if (!response.ok) throw new Error(`Сервис метрик вернул ошибку ${response.status}`);
  return response.json();
}

export interface Source {
  file: string;
  location: string;
  quote: string;
}

export interface Analog {
  title: string;
  explanation: string;
  url?: string;
  basis?: string;
}

export interface Finding {
  issue: string;
  reason: string;
  suggestion: string;
  sources: Source[];
  analogs: Analog[];
}

export interface ExampleFact {
  origin: string;
  role: string;
  value: number;
  unit: string;
  source: {
    document_id: string;
    document_type: string;
    page: number;
    fragment: string;
  };
}

export interface ExampleDiscrepancy {
  kind: string;
  criterion_id: string;
  title: string;
  role: string;
  detail: string;
  sources: ExampleFact[];
}

export interface ExampleObservation {
  criterion_id: string;
  title: string;
  role: string;
  unit: string;
  uploaded_values: number[];
  status: string;
  examples: { document_id: string; values: number[]; status: string }[];
}

export interface ExampleComparison {
  status: string;
  archive?: string;
  examples_count?: number;
  observations?: ExampleObservation[];
  discrepancies: ExampleDiscrepancy[];
  disclaimer: string;
}

export interface CheckResponse {
  modelCalled?: boolean;
  mode?: string;
  warnings?: string[];
  procurementLaw?: ProcurementLaw;
  id: string;
  status: CheckStatus;
  findings?: Finding[];
  example_comparison?: ExampleComparison;
  error?: string;
}

export type DemoScenario = "gis" | "clean" | "error";

export const DEMO_SCENARIOS: { id: DemoScenario; label: string; hint: string }[] = [
  { id: "gis", label: "ГИС: разные сроки", hint: "учебное расхождение из ТЗ и контракта" },
  { id: "clean", label: "Без замечаний", hint: "список замечаний пуст" },
  { id: "error", label: "Ошибка чтения", hint: "нечитаемый файл ТЗ.pdf" },
];

const gisFinding: Finding = {
  issue: "Для этапа 1 указаны разные сроки",
  reason: "Начало отсчёта совпадает, но даты сдачи могут различаться.",
  suggestion: "Уточнить единицу срока и согласовать формулировки.",
  sources: [
    {
      file: "ТЗ.docx",
      location: "п. 4.2",
      quote: "Этап 1 — 10 рабочих дней с даты подписания контракта.",
    },
    {
      file: "Контракт.docx",
      location: "п. 3.1",
      quote: "Этап 1 — 10 календарных дней с даты подписания контракта.",
    },
  ],
  analogs: [
    {
      title: "Пример аналогичной закупки (демо-подборка)",
      explanation:
        "В похожей закупке расхождение возникло из-за разных единиц срока; приведены обе цитаты.",
      basis: "Для внутреннего расхождения приведены обе цитаты.",
    },
  ],
};

const demoExampleComparison: ExampleComparison = {
  status: "no_criteria",
  discrepancies: [],
  disclaimer:
    "Демо-режим не выполняет сверку с архивом примеров. Загрузите критерии TXT или JSON и запустите реальную проверку.",
};

export function demoResponse(scenario: DemoScenario): CheckResponse {
  if (scenario === "error") {
    return {
      id: "demo-01",
      status: "failed",
      error: "Не удалось прочитать файл ТЗ.pdf",
    };
  }
  if (scenario === "clean") {
    return {
      id: "demo-01",
      status: "completed",
      findings: [],
      example_comparison: demoExampleComparison,
    };
  }
  return {
    id: "demo-01",
    status: "completed",
    findings: [gisFinding],
    example_comparison: demoExampleComparison,
  };
}

export function wait(ms: number) {
  return new Promise<void>((resolve) => window.setTimeout(resolve, ms));
}

interface BackendSource {
  file_name?: string;
  file?: string;
  location?: string;
  anchor?: string;
  page?: number;
  quote?: string;
  verified?: boolean;
}

interface BackendFinding {
  fragment?: string;
  what_is_wrong?: string;
  issue?: string;
  why_it_matters?: string;
  reason?: string;
  suggested_fix?: string;
  suggestion?: string;
  sources?: BackendSource[];
  analogs?: Analog[];
  analog?: { note?: string; title?: string; url?: string } | null;
}

function mapSource(source: BackendSource): Source | null {
  // The backend marks unverified quotes; they must never be shown as evidence.
  if (!source || source.verified === false) return null;
  const location = source.anchor
    ? String(source.anchor)
    : source.page
      ? `стр. ${source.page}`
      : String(source.location ?? "—");
  return {
    file: String(source.file_name ?? source.file ?? "документ"),
    location,
    quote: String(source.quote ?? ""),
  };
}

function mapFinding(finding: BackendFinding): Finding {
  const sources = (finding.sources ?? [])
    .map(mapSource)
    .filter((item): item is Source => item !== null);
  const analogs: Analog[] = Array.isArray(finding.analogs)
    ? finding.analogs
    : finding.analog
      ? [
          {
            title: String(finding.analog.title ?? "Аналог из практики"),
            explanation: String(finding.analog.note ?? ""),
            url: finding.analog.url,
          },
        ]
      : [];
  return {
    issue: String(finding.what_is_wrong ?? finding.issue ?? ""),
    reason: String(finding.why_it_matters ?? finding.reason ?? ""),
    suggestion: String(finding.suggested_fix ?? finding.suggestion ?? ""),
    sources,
    analogs,
  };
}

/** Convert the fixed backend response into the shape used by the interface. */
export function fromBackend(value: unknown): CheckResponse {
  const item = value as Record<string, unknown> & {
    findings?: BackendFinding[];
    example_comparison?: ExampleComparison;
  };
  if (!item || typeof item.status !== "string") {
    throw new Error("Некорректный ответ сервера: нет status");
  }
  const status = item.status as CheckStatus;
  if (!["queued", "processing", "completed", "failed"].includes(status)) {
    throw new Error(`Неизвестный статус: ${status}`);
  }
  return {
    modelCalled: typeof item.model_called === "boolean" ? item.model_called : undefined,
    mode: typeof item.mode === "string" ? item.mode : undefined,
    warnings: Array.isArray(item.warnings)
      ? item.warnings.map((warning) => String(warning))
      : undefined,
    procurementLaw: item.procurement_law === "44-ФЗ" || item.procurement_law === "223-ФЗ" ? item.procurement_law : undefined,
    id: String(item.check_id ?? item.id ?? ""),
    status,
    findings: Array.isArray(item.findings) ? item.findings.map(mapFinding) : [],
    example_comparison: item.example_comparison,
    error: item.error ? String(item.error) : undefined,
  };
}

export async function submitCheck(
  base: string,
  files: File[],
  options: ModelOptions,
): Promise<CheckResponse> {
  const form = new FormData();
  files.forEach((file) => form.append("files", file, file.name));
  form.append("mode", options.mode);
  form.append("procurement_law", options.procurementLaw ?? "44-ФЗ");
  form.append("privacy_level", options.privacyLevel);
  if (options.criteriaFile) form.append("criteria", options.criteriaFile, options.criteriaFile.name);
  if (options.globalApiKey) form.append("global_api_key", options.globalApiKey);
  if (options.globalBaseUrl) form.append("global_base_url", options.globalBaseUrl);
  if (options.globalModel) form.append("global_model", options.globalModel);
  if (options.localBaseUrl) form.append("local_base_url", options.localBaseUrl);
  if (options.localModel) form.append("local_model", options.localModel);
  if (options.promptAssetId) form.append("prompt_asset_id", options.promptAssetId);
  if (options.systemPrompt) form.append("system_prompt", options.systemPrompt);
  const response = await fetch(`${apiRoot(base)}/checks`, {
    method: "POST",
    body: form,
  });
  // The fixed backend answers 200 with check_id; older drafts used 202/id.
  if (response.status !== 200 && response.status !== 202) {
    throw new Error(`Сервис проверки вернул ошибку ${response.status}`);
  }
  const created = (await response.json()) as Record<string, unknown>;
  const id = String(created.check_id ?? created.id ?? "");
  if (!id) throw new Error("В ответе нет check_id");
  const rawStatus = String(created.status ?? "queued");
  const status = (["queued", "processing", "completed", "failed"].includes(rawStatus)
    ? rawStatus
    : "queued") as CheckStatus;
  // POST already returns the full result, so apply it immediately instead of
  // waiting for the polling GET. A failed check is a result too: its error,
  // model_called and warnings must not be dropped on the way to the UI.
  if (
    status === "completed" ||
    status === "failed" ||
    Array.isArray(created.findings) ||
    "error" in created
  ) {
    return fromBackend(created);
  }
  return { id, status };
}

export async function getCheck(base: string, id: string): Promise<CheckResponse> {
  const response = await fetch(
    `${apiRoot(base)}/checks/${encodeURIComponent(id)}`,
  );
  if (!response.ok) {
    const body = (await response.json().catch(() => null)) as { error?: string } | null;
    throw new Error(body?.error ?? `Сервис проверки вернул ошибку ${response.status}`);
  }
  return fromBackend(await response.json());
}

export const normalizeResponse = fromBackend;

export function findingText(finding: Finding): string {
  const sources = finding.sources
    .map((source) => `— ${source.file}, ${source.location}: «${source.quote}»`)
    .join("\n");
  return [
    finding.issue,
    `Почему это ошибка: ${finding.reason}`,
    `Предложение: ${finding.suggestion}`,
    sources,
  ]
    .filter(Boolean)
    .join("\n");
}

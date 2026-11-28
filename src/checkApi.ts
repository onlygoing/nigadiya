export type CheckStatus = "queued" | "processing" | "completed" | "failed";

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

export interface CheckResponse {
  id: string;
  status: CheckStatus;
  findings?: Finding[];
  error?: string;
}

export type DemoScenario = "gis" | "clean" | "error";

export const DEMO_SCENARIOS: { id: DemoScenario; label: string; hint: string }[] = [
  { id: "gis", label: "ГИС: разные сроки", hint: "учебное расхождение из ТЗ и контракта" },
  { id: "clean", label: "Без замечаний", hint: "пустой массив findings" },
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

export function demoResponse(scenario: DemoScenario): CheckResponse {
  if (scenario === "error") {
    return {
      id: "demo-01",
      status: "failed",
      error: "Не удалось прочитать файл ТЗ.pdf",
    };
  }
  if (scenario === "clean") {
    return { id: "demo-01", status: "completed", findings: [] };
  }
  return { id: "demo-01", status: "completed", findings: [gisFinding] };
}

export function wait(ms: number) {
  return new Promise<void>((resolve) => window.setTimeout(resolve, ms));
}

export async function submitCheck(
  base: string,
  files: File[],
): Promise<CheckResponse> {
  const form = new FormData();
  files.forEach((file) => form.append("files", file, file.name));
  const response = await fetch(`${base.replace(/\/$/, "")}/api/checks`, {
    method: "POST",
    body: form,
  });
  if (response.status !== 202) {
    throw new Error(`POST /api/checks вернул ${response.status}`);
  }
  const created = (await response.json()) as { id: string; status?: string };
  if (!created.id) throw new Error("В ответе нет поля id");
  return { id: created.id, status: "queued" };
}

export async function getCheck(base: string, id: string): Promise<CheckResponse> {
  const response = await fetch(
    `${base.replace(/\/$/, "")}/api/checks/${encodeURIComponent(id)}`,
  );
  if (!response.ok) {
    throw new Error(`GET /api/checks/${id} вернул ${response.status}`);
  }
  return (await response.json()) as CheckResponse;
}

export function normalizeResponse(value: unknown): CheckResponse {
  const item = value as Partial<CheckResponse>;
  if (!item || typeof item.status !== "string") {
    throw new Error("Некорректный ответ сервера: нет status");
  }
  const status = item.status as CheckStatus;
  if (!["queued", "processing", "completed", "failed"].includes(status)) {
    throw new Error(`Неизвестный статус: ${status}`);
  }
  return {
    id: String(item.id ?? ""),
    status,
    findings: Array.isArray(item.findings) ? item.findings : [],
    error: item.error ? String(item.error) : undefined,
  };
}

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

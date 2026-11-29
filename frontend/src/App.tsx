import { useEffect, useMemo, useRef, useState } from "react";
import type { ChangeEvent, DragEvent } from "react";
import Logo from "./Logo";
import {
  DEMO_SCENARIOS,
  demoResponse,
  findingText,
  checkSpelling,
  downloadChatContract,
  getChatMessages,
  getCheck,
  getModelsStatus,
  getPromptAssets,
  getSpellingMetrics,
  sendChatContract,
  sendChatText,
  submitCheck,
  wait,
} from "./checkApi";
import type {
  Analog,
  ChatMessage,
  ChatRole,
  CheckResponse,
  CheckStatus,
  DemoScenario,
  ExampleComparison,
  Finding,
  ModelMode,
  ModelsStatus,
  PrivacyLevel,
  PromptAsset,
  Source,
  SpellingIssue,
  SpellingMetrics,
} from "./checkApi";
import { createReportDocx } from "./docxExport";

type Section =
  | "upload"
  | "status"
  | "findings"
  | "examples"
  | "spelling"
  | "prompts"
  | "chat"
  | "export";

const SECTIONS: { id: Section; number: string; label: string; hint: string }[] = [
  { id: "upload", number: "01", label: "Загрузка", hint: "комплект документов" },
  { id: "findings", number: "02", label: "Замечания", hint: "ошибки в контракте" },
  { id: "export", number: "03", label: "Экспорт", hint: "отчёт в Word" },
];

const SPELLING_KIND_LABEL: Record<string, string> = {
  spelling: "Орфография",
  toponym: "Географическое название",
  organisation: "Название организации",
  fio_position: "ФИО и должность",
};

const EXAMPLE_STATUS_LABEL: Record<string, string> = {
  checked: "проверено",
  conflict: "есть расхождения",
  no_criteria: "критерии не заданы",
  empty: "документы не загружены",
};

const EXAMPLE_KIND_LABEL: Record<string, string> = {
  missing_in_uploaded_package: "Нет в загруженном комплекте",
  conflict_between_uploaded_documents: "Расхождение внутри комплекта",
  different_from_example: "Отличается от примера",
  missing_in_example: "В примере нет подтверждения роли",
};

// Native Ollama on Windows: this exact pair is handled by the backend's
// direct /api/chat path for the local model.
const DEFAULT_LOCAL_BASE_URL = "http://127.0.0.1:11434/v1";
const DEFAULT_LOCAL_MODEL = "gemma4:e4b";

function demoFiles(): File[] {
  return [
    new File(
      [
        "ТЗ\n4.1 Система должна обеспечивать совместимость.\n4.2 Этап 1 — 10 рабочих дней с даты подписания контракта.\n4.3 Приёмка по этапам.",
      ],
      "ТЗ.docx",
      { type: "application/vnd.openxmlformats-officedocument.wordprocessingml.document" },
    ),
    new File(
      [
        "Контракт\n3.1 Этап 1 — 10 календарных дней с даты подписания контракта.\n3.2 Срок действия до 31.12.2026.\n3.3 Ответственность сторон.",
      ],
      "Контракт.docx",
      { type: "application/vnd.openxmlformats-officedocument.wordprocessingml.document" },
    ),
  ];
}

function download(name: string, content: Blob | string, type = "application/octet-stream") {
  const blob = typeof content === "string" ? new Blob([content], { type }) : content;
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = name;
  document.body.appendChild(link);
  link.click();
  link.remove();
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
}

const STATUS_LABEL: Record<CheckStatus, string> = {
  queued: "В очереди",
  processing: "Проверяется",
  completed: "Завершено",
  failed: "Ошибка",
};

function StepMark({ state }: { state: "pending" | "done" | "idle" }) {
  if (state === "idle") return null;
  return (
    <span className={`step-mark is-${state}`} aria-hidden="true">
      {state === "pending" ? (
        <svg viewBox="0 0 24 24" className="step-spinner">
          <circle cx="12" cy="12" r="8" />
        </svg>
      ) : (
        <svg viewBox="0 0 24 24" className="step-check">
          <path d="M6 12.5 10.5 17 18 8" />
        </svg>
      )}
    </span>
  );
}

export default function App() {
  const [section, setSection] = useState<Section>("upload");
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [files, setFiles] = useState<File[]>([]);
  const [criteriaFile, setCriteriaFile] = useState<File | null>(null);
  const [procurementLaw, setProcurementLaw] = useState<"44-ФЗ" | "223-ФЗ">("44-ФЗ");
  const [modelCalled, setModelCalled] = useState<boolean>();
  const [modelMode, setModelMode] = useState<string>();
  const [warnings, setWarnings] = useState<string[]>([]);
  const [resultLaw, setResultLaw] = useState<CheckResponse["procurementLaw"]>();
  const [demoMode, setDemoMode] = useState(false);
  const [scenario, setScenario] = useState<DemoScenario>("gis");
  const [apiBase, setApiBase] = useState("/api");
  const [mode, setMode] = useState<ModelMode>("local");
  const [privacyLevel, setPrivacyLevel] = useState<PrivacyLevel>("balanced");
  const [localBaseUrl, setLocalBaseUrl] = useState(DEFAULT_LOCAL_BASE_URL);
  const [localModel, setLocalModel] = useState<string | null>(null);
  const [globalApiKey, setGlobalApiKey] = useState("");
  const [globalBaseUrl, setGlobalBaseUrl] = useState("");
  const [globalModel, setGlobalModel] = useState("");
  const [showKey, setShowKey] = useState(false);
  const [modelsStatus, setModelsStatus] = useState<ModelsStatus | null>(null);
  const [status, setStatus] = useState<CheckStatus | "idle">("idle");
  const [checkId, setCheckId] = useState<string | null>(null);
  const [findings, setFindings] = useState<Finding[]>([]);
  const [exampleComparison, setExampleComparison] =
    useState<ExampleComparison | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState("");
  const [source, setSource] = useState<Source | null>(null);
  const [spellingText, setSpellingText] = useState(
    "Просим соглосование договора с ООО Ромшка.\nМаршрут: Санкт-Перербург — Казань.",
  );
  const [spellingIssues, setSpellingIssues] = useState<SpellingIssue[]>([]);
  const [spellingMetrics, setSpellingMetrics] =
    useState<SpellingMetrics | null>(null);
  const [spellingNotice, setSpellingNotice] = useState("");
  const [promptAssets, setPromptAssets] = useState<PromptAsset[]>([]);
  const [promptAssetId, setPromptAssetId] = useState("procurement-officer");
  const [systemPrompt, setSystemPrompt] = useState("");
  const [promptEdited, setPromptEdited] = useState(false);
  const [promptNotice, setPromptNotice] = useState("");
  const [chatRole, setChatRole] = useState<ChatRole>("buyer");
  const [chatMessages, setChatMessages] = useState<ChatMessage[]>([]);
  const [chatText, setChatText] = useState("");
  const [chatFile, setChatFile] = useState<File | null>(null);
  const [chatNotice, setChatNotice] = useState("");
  const [dragging, setDragging] = useState(false);
  const runRef = useRef(0);
  const fileInput = useRef<HTMLInputElement>(null);
  const criteriaInput = useRef<HTMLInputElement>(null);
  const chatFileInput = useRef<HTMLInputElement>(null);

  const activeScenario = DEMO_SCENARIOS.find((item) => item.id === scenario)!;
  // The value shown in the field must be the value sent to the server.
  const effectiveLocalModel =
    localModel || modelsStatus?.local_model || DEFAULT_LOCAL_MODEL;
  const stepOrder: CheckStatus[] = ["queued", "processing", "completed"];
  const stepIndex = stepOrder.indexOf(status as CheckStatus);
  const response: CheckResponse = useMemo(
    () => ({
      modelCalled,
      mode: modelMode,
      warnings,
      procurementLaw: resultLaw,
      id: checkId ?? "",
      status: status === "idle" ? "queued" : status,
      findings,
      example_comparison: exampleComparison ?? undefined,
      error: error ?? undefined,
    }),
    [checkId, status, findings, exampleComparison, error, resultLaw, modelCalled, modelMode, warnings],
  );

  useEffect(() => {
    if (!source) return;
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") setSource(null);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [source]);

  useEffect(() => {
    if (!settingsOpen) return;
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") setSettingsOpen(false);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [settingsOpen]);

  useEffect(() => {
    let cancelled = false;
    getModelsStatus(apiBase)
      .then((next) => { if (!cancelled) setModelsStatus(next); })
      .catch(() => { if (!cancelled) setModelsStatus(null); });
    return () => { cancelled = true; };
  }, [apiBase]);

  useEffect(() => {
    let cancelled = false;
    getPromptAssets(apiBase)
      .then((next) => {
        if (cancelled) return;
        setPromptAssets(next);
        const selected =
          next.find((asset) => asset.id === "procurement-officer") ?? next[0];
        setPromptAssetId(selected?.id ?? "");
        setSystemPrompt(selected?.system_prompt ?? "");
        setPromptEdited(false);
        setPromptNotice(
          next.length ? `Доступно ролей: ${next.length}.` : "Пресеты не найдены.",
        );
      })
      .catch(() => {
        if (!cancelled) setPromptNotice("Не удалось загрузить пресеты промпта.");
      });
    return () => { cancelled = true; };
  }, [apiBase]);

  useEffect(() => {
    let cancelled = false;
    getChatMessages(apiBase)
      .then((next) => { if (!cancelled) setChatMessages(next); })
      .catch(() => {
        if (!cancelled) setChatNotice("Не удалось загрузить переписку.");
      });
    return () => { cancelled = true; };
  }, [apiBase]);

  useEffect(() => {
    if (!checkId || demoMode) return;
    let cancelled = false;
    let timer = 0;
    const poll = async () => {
      try {
        const next = await getCheck(apiBase, checkId);
        if (cancelled) return;
        apply(next);
        if (next.status === "queued" || next.status === "processing") {
          timer = window.setTimeout(poll, 900);
        }
      } catch (cause) {
        if (!cancelled) {
          setStatus("failed");
          setError((cause as Error).message);
        }
      }
    };
    timer = window.setTimeout(poll, 300);
    return () => {
      cancelled = true;
      window.clearTimeout(timer);
    };
    // apply is stable enough for this flow
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [checkId, demoMode, apiBase]);

  function apply(next: CheckResponse) {
    setModelCalled(next.modelCalled);
    setModelMode(next.mode);
    setWarnings(Array.isArray(next.warnings) ? next.warnings : []);
    setResultLaw(next.procurementLaw);
    setStatus(next.status);
    setFindings(Array.isArray(next.findings) ? next.findings : []);
    setExampleComparison(next.example_comparison ?? null);
    setError(next.error ?? null);
    if (next.status === "completed") {
      setNotice(
        next.findings?.length
          ? `Проверка завершена: замечаний ${next.findings.length}.`
          : next.modelCalled === false ? "ИИ-проверка не выполнена." : "Замечаний с подтверждёнными цитатами не найдено.",
      );
    }
    if (next.status === "failed") {
      setNotice(
        next.error
          ? `Проверка не выполнена: ${next.error}`
          : "Проверка не выполнена: причина не указана сервером.",
      );
    }
  }

  function go(id: Section) {
    setSection(id);
    document.getElementById(id)?.scrollIntoView({ behavior: "smooth", block: "start" });
  }

  function addFiles(list: FileList | File[]) {
    const incoming = Array.from(list);
    if (!incoming.length) return;
    setFiles((prev) => {
      const names = new Set(prev.map((file) => file.name));
      return [...prev, ...incoming.filter((file) => !names.has(file.name))];
    });
    setNotice(`Добавлено файлов: ${incoming.length}.`);
  }

  function onInput(event: ChangeEvent<HTMLInputElement>) {
    if (event.target.files) addFiles(event.target.files);
    event.target.value = "";
  }

  function onDrop(event: DragEvent<HTMLDivElement>) {
    event.preventDefault();
    setDragging(false);
    if (event.dataTransfer.files.length) addFiles(event.dataTransfer.files);
  }

  async function startCheck() {
    const run = ++runRef.current;
    setError(null);
    setFindings([]);
    setExampleComparison(null);
    setNotice("");
    setModelCalled(undefined);
    setModelMode(undefined);
    setWarnings([]);
    setResultLaw(undefined);
    setCheckId(null);
    setStatus(demoMode ? "queued" : "processing");
    if (!demoMode) {
      setNotice("Отправка запроса и ожидание модели…");
    }

    if (!demoMode) {
      if (!files.length) {
        setStatus("idle");
        setError("Выберите хотя бы один файл.");
        return;
      }
      try {
        const created = await submitCheck(apiBase, files, {
          mode,
          procurementLaw,
          privacyLevel,
          localBaseUrl: localBaseUrl || DEFAULT_LOCAL_BASE_URL,
          localModel: effectiveLocalModel,
          globalApiKey,
          globalBaseUrl,
          globalModel,
          promptAssetId: promptAssetId || undefined,
          systemPrompt: promptEdited ? systemPrompt : undefined,
          criteriaFile: criteriaFile ?? undefined,
        });
        if (runRef.current !== run) return;
        setCheckId(created.id);
        apply(created);
        if (created.status === "completed") go("findings");
        if (created.status === "failed") go("status");
      } catch (cause) {
        if (runRef.current !== run) return;
        setStatus("failed");
        setError((cause as Error).message);
      }
      return;
    }

    setCheckId("demo-01");
    await wait(600);
    if (runRef.current !== run) return;
    setStatus("processing");
    await wait(1000);
    if (runRef.current !== run) return;
    apply(demoResponse(scenario));
  }

  function reset() {
    runRef.current += 1;
    setStatus("idle");
    setModelCalled(undefined);
    setModelMode(undefined);
    setWarnings([]);
    setResultLaw(undefined);
    setCheckId(null);
    setFindings([]);
    setExampleComparison(null);
    setError(null);
    setNotice("");
  }

  async function exportDocx() {
    try {
      const blob = await createReportDocx(response);
      download("check-report.docx", blob);
      setNotice("Отчёт сохранён в Word (.docx).");
    } catch {
      setNotice("Не удалось сформировать Word-отчёт.");
    }
  }

  function exportText() {
    const text = findings.length
      ? findings.map(findingText).join("\n\n---\n\n")
      : modelCalled === false ? "ИИ-проверка не выполнена." : "Замечаний с подтверждёнными цитатами не найдено.";
    download("check-report.txt", text, "text/plain;charset=utf-8");
  }

  async function copyText() {
    const text = findings.length
      ? findings.map(findingText).join("\n\n---\n\n")
      : modelCalled === false ? "ИИ-проверка не выполнена." : "Замечаний с подтверждёнными цитатами не найдено.";
    try {
      await navigator.clipboard.writeText(text);
      setNotice("Текст отчёта скопирован.");
    } catch {
      setNotice("Не удалось скопировать: нет доступа к буферу.");
    }
  }

  async function runSpelling() {
    setSpellingNotice("Проверяем письмо…");
    try {
      const response = await checkSpelling(apiBase, spellingText);
      setSpellingIssues(response.issues);
      setSpellingNotice(
        response.issues.length
          ? `Найдено замечаний: ${response.issues.length}. Исходный текст не изменён.`
          : "Замечаний нет. Исходный текст не изменён.",
      );
    } catch (cause) {
      setSpellingNotice((cause as Error).message);
    }
  }

  async function runSpellingEvaluation() {
    setSpellingNotice("Считаем метрики по 140 письмам (3 прогона)…");
    try {
      const metrics = await getSpellingMetrics(apiBase);
      setSpellingMetrics(metrics);
      setSpellingNotice("Метрики получены.");
    } catch (cause) {
      setSpellingNotice((cause as Error).message);
    }
  }

  async function sendChat() {
    if (!chatText.trim() && !chatFile) {
      setChatNotice("Введите сообщение или приложите контракт.");
      return;
    }
    setChatNotice("Отправляем…");
    try {
      const created = chatFile
        ? await sendChatContract(apiBase, chatRole, chatText.trim(), chatFile)
        : await sendChatText(apiBase, chatRole, chatText.trim());
      setChatMessages((prev) => [...prev, created]);
      setChatText("");
      setChatFile(null);
      setChatNotice("Сообщение отправлено.");
    } catch (cause) {
      setChatNotice((cause as Error).message);
    }
  }

  async function downloadContract(id: string) {
    try {
      await downloadChatContract(apiBase, id);
      setChatNotice("Контракт скачан.");
    } catch (cause) {
      setChatNotice((cause as Error).message);
    }
  }

  return (
    <div className="app-shell">
      <header className="topbar">
        <div className="brand">
          <Logo />
          <span>
            <strong>Проверка комплекта</strong>
            <small>предварительная верификация документов закупки</small>
          </span>
        </div>
        <div className="topbar-actions">
          <span className="demo-flag">{demoMode ? "ДЕМО-ДАННЫЕ" : "РЕАЛЬНАЯ ПРОВЕРКА"}</span>
          <button className="top-button" onClick={() => go("export")}>Экспорт →</button>
        </div>
      </header>

      <p className="ai-disclaimer" role="note">
        <strong>Дисклеймер.</strong> Результаты сгенерированы ИИ и носят
        информационный характер. Это не юридическое заключение: итог проверяет
        специалист.
      </p>

      <div className="layout">
        <aside className="sidebar">
          <p className="eyebrow">Разделы</p>
          <nav className="side-nav">
            {SECTIONS.map((item) => (
              <button
                key={item.id}
                className={`side-link ${section === item.id ? "is-active" : ""}`}
                onClick={() => go(item.id)}
              >
                <span>{item.number}</span>
                <span><b>{item.label}</b><small>{item.hint}</small></span>
              </button>
            ))}
          </nav>
          <div className="side-card">
            <p className="eyebrow">Как это работает</p>
            <strong>Пакет документов → таблица расхождений → отчёт</strong>
            <p className="muted">Остальные разделы и настройки — в панели «Настройки» ниже.</p>
          </div>
        </aside>

        <main className="content">
          <section id="upload" className="block">
            <p className="eyebrow">Результат 01</p>
            <h1>Загрузка комплекта</h1>
            <p className="lead">
              Загрузите проект контракта, ТЗ, спецификацию и приложения одним пакетом.
              {demoMode
                ? " Интерфейс показывает учебный ответ без вызова модели."
                : " Проверка выполняется бэкендом с выбранной моделью."}
            </p>

            <div
              className={`dropzone ${dragging ? "is-dragging" : ""}`}
              onDragOver={(event) => { event.preventDefault(); setDragging(true); }}
              onDragLeave={() => setDragging(false)}
              onDrop={onDrop}
            >
              <input
                ref={fileInput}
                type="file"
                multiple
                accept=".pdf,.docx,.xlsx,.pptx,.odt,.ods,.rtf,.csv,.tsv,.txt,.md,.text,.json,.yaml,.yml,.html,.htm,.xml,.log,.ini,.cfg,.sql"
                onChange={onInput}
                hidden
              />
              <button className="drop-button" onClick={() => fileInput.current?.click()}>
                Выбрать файлы
              </button>
              <span>
                или перетащите сюда · PDF, DOCX, XLSX, PPTX, ODT, ODS, RTF, CSV,
                TXT, MD, JSON, YAML, HTML, XML и другие текстовые форматы
              </span>
              <button className="link-button" onClick={() => addFiles(demoFiles())}>
                Подставить демо-комплект
              </button>
            </div>

            {files.length > 0 && (
              <div className="file-list">
                {files.map((file, index) => (
                  <div className="file-row" key={`${file.name}-${index}`}>
                    <span className="file-index">{String(index + 1).padStart(2, "0")}</span>
                    <span>{file.name}</span>
                    <span className="muted">{Math.max(1, Math.ceil(file.size / 1024))} КБ</span>
                    <button
                      className="icon-button"
                      aria-label={`Удалить ${file.name}`}
                      onClick={() => setFiles((prev) => prev.filter((_, i) => i !== index))}
                    >
                      ×
                    </button>
                  </div>
                ))}
              </div>
            )}

            <div className="action-row">
              <button className="primary-button" onClick={startCheck} disabled={status === "queued" || status === "processing"}>
                Проверить комплект
              </button>
              <button className="ghost-button" onClick={reset} disabled={status === "idle"}>
                Сбросить
              </button>
              {notice && <span className="notice" aria-live="polite">{notice}</span>}
            </div>
          </section>

          <section id="status" className="block">
            <p className="eyebrow">Состояние</p>
            <h2>Ход проверки</h2>
            <div className="steps">
              {stepOrder.map((step, index) => {
                const done =
                  status === "completed"
                    ? true
                    : status === "failed"
                      ? index < 2
                      : index < stepIndex;
                const pending =
                  (status === "queued" || status === "processing") && index === stepIndex;
                return (
                  <div className={`step ${status === step ? "is-current" : ""} ${index < stepIndex ? "is-done" : ""}`} key={step}>
                    <span>{String(index + 1).padStart(2, "0")}</span>
                    <b>{STATUS_LABEL[step]}</b>
                    <StepMark state={pending ? "pending" : done ? "done" : "idle"} />
                  </div>
                );
              })}
            </div>
            <p className="muted">
              {status === "idle" && "Выберите файлы или демо-сценарий и нажмите «Проверить комплект»."}
              {status === "queued" && "Запрос принят, ожидает обработки."}
              {status === "processing" && "ИИ сопоставляет условия комплекта."}
              {status === "completed" && "Отчёт готов, откройте таблицу замечаний."}
              {status === "failed" && "Проверка прервана, причина указана ниже."}
            </p>
            {checkId && <p className="mono">Номер проверки: {checkId}</p>}
            {status !== "idle" && (
              <p className="mono">
                Модель вызывалась: {modelCalled === true ? "да" : modelCalled === false ? "нет" : "неизвестно"}
              </p>
            )}
            {modelMode && <p className="mono">Режим проверки: {modelMode}</p>}
          </section>

          <section id="findings" className="block">
            <p className="eyebrow">Результат 02</p>
            <h2>Замечания</h2>
            {resultLaw && (
              <p>
                Закон закупки: {resultLaw}
                {modelCalled === false && status === "completed" &&
                  " · Ответ ИИ отсутствует. Доступна только базовая сверка."}
              </p>
            )}
            <p className="lead">
              «Пункт или фрагмент» содержит все источники замечания. Ассистент не выносит
              вердикт по заявке и не выбирает «наиболее вероятное» значение.
            </p>

            <div className="result-line">
              <strong>
                {status === "idle" ? "Проверка не запускалась" : STATUS_LABEL[status as CheckStatus]}
              </strong>
              <span className="muted">
                {status === "completed"
                  ? `Замечаний: ${findings.length}.`
                  : status === "failed"
                    ? "Проверка прервана."
                    : status === "idle"
                      ? "Загрузите документы и нажмите «Проверить комплект»."
                      : "Идёт проверка комплекта."}
              </span>
            </div>
            {error && (
              <div className="error-box" role="alert">
                <b>Ошибка проверки</b>
                <p>{error}</p>
              </div>
            )}
            {warnings.length > 0 && (
              <div className="warning-box" role="status">
                <b>Предупреждения проверки</b>
                <ul>
                  {warnings.map((warning, index) => (
                    <li key={`${index}-${warning}`}>{warning}</li>
                  ))}
                </ul>
              </div>
            )}

            {status === "completed" && findings.length === 0 ? (
              <div className="empty-box">
                <b>{modelCalled === false ? "ИИ-проверка не выполнена" : "Замечаний с подтверждёнными цитатами не найдено"}</b>
                <p className="muted">{modelCalled === false ? "Проверьте настройки модели и повторите проверку." : "Сверьте результат с исходным документом."}</p>
              </div>
            ) : status === "completed" ? (
              <div className="table-wrap">
                <table className="findings-table">
                  <thead>
                    <tr>
                      <th>Пункт или фрагмент</th>
                      <th>Что не так</th>
                      <th>Почему это ошибка</th>
                      <th>Предложение по исправлению</th>
                    </tr>
                  </thead>
                  <tbody>
                    {findings.map((finding, index) => (
                      <tr key={`${finding.issue}-${index}`}>
                        <td>
                          {finding.sources.length ? (
                            <div className="source-list">
                              {finding.sources.map((item, sourceIndex) => (
                                <button
                                  key={`${item.file}-${sourceIndex}`}
                                  className="source-link"
                                  onClick={() => setSource(item)}
                                >
                                  <b>{item.file}</b>
                                  <span>{item.location}</span>
                                  <em>«{item.quote}»</em>
                                </button>
                              ))}
                            </div>
                          ) : (
                            <span className="muted">—</span>
                          )}
                        </td>
                        <td><b>{finding.issue}</b></td>
                        <td>{finding.reason}</td>
                        <td>
                          <p>{finding.suggestion}</p>
                          {finding.analogs.map((analog, analogIndex) => (
                            <AnalogLine key={analogIndex} analog={analog} />
                          ))}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : status === "failed" ? (
              <div className="empty-box">
                <b>Проверка не выполнена — замечаний нет</b>
                <p className="muted">Причина и предупреждения указаны в разделе «Состояние проверки».</p>
              </div>
            ) : (
              <div className="empty-box">
                <b>Таблица появится после завершения проверки</b>
                <p className="muted">Сначала загрузите комплект и запустите проверку.</p>
              </div>
            )}
          </section>

          {settingsOpen && (
            <div id="settings-overlay" className="settings-overlay" role="dialog" aria-modal="true" aria-label="Настройки">
              <div className="settings-panel">
                <div className="settings-head">
                  <div>
                    <p className="eyebrow">Дополнительно</p>
                    <h2>Настройки</h2>
                  </div>
                  <button
                    className="icon-button"
                    onClick={() => setSettingsOpen(false)}
                    aria-label="Закрыть настройки"
                  >
                    ×
                  </button>
                </div>

                <section className="block">
                  <p className="eyebrow">Режим проверки</p>
                  <h3>Демо и модель</h3>
                  <div className="mode-row">
                    <label className="check-line">
                      <input
                        type="checkbox"
                        checked={demoMode}
                        onChange={(event) => {
                          setDemoMode(event.target.checked);
                          reset();
                        }}
                      />
                      Использовать демоответ
                    </label>
                    {demoMode ? (
                      <label className="select-line">
                        Сценарий
                        <select
                          value={scenario}
                          onChange={(event) => {
                            setScenario(event.target.value as DemoScenario);
                            reset();
                          }}
                        >
                          {DEMO_SCENARIOS.map((item) => (
                            <option key={item.id} value={item.id}>{item.label}</option>
                          ))}
                        </select>
                      </label>
                    ) : (
                      <label className="input-line">
                        Адрес сервера
                        <input value={apiBase} onChange={(event) => setApiBase(event.target.value)} />
                      </label>
                    )}
                  </div>

                  {demoMode && <p className="muted">{activeScenario.hint}</p>}
                  {!demoMode && (
                    <label className="select-line">
                      Закон закупки
                      <select
                        value={procurementLaw}
                        onChange={(event) => {
                          reset();
                          setProcurementLaw(
                            event.target.value === "223-ФЗ" ? "223-ФЗ" : "44-ФЗ",
                          );
                        }}
                      >
                        <option>44-ФЗ</option>
                        <option>223-ФЗ</option>
                      </select>
                    </label>
                  )}

                  <div className="model-row">
                    <label className="select-line">
                      Режим моделей
                      <select value={mode} onChange={(event) => setMode(event.target.value as ModelMode)}>
                        <option value="local">только локальная</option>
                        <option value="global">только глобальная</option>
                        <option value="hybrid">локальная + глобальная</option>
                      </select>
                    </label>
                    <label className="select-line">
                      Конфиденциальность
                      <select
                        value={privacyLevel}
                        onChange={(event) => setPrivacyLevel(event.target.value as PrivacyLevel)}
                      >
                        <option value="off">выключена</option>
                        <option value="balanced">баланс</option>
                        <option value="strict">строго</option>
                      </select>
                    </label>
                    <span className="model-status muted">
                      Локальная модель: {modelsStatus?.local ? "доступна" : "недоступна"} ·
                      Глобальная модель: {modelsStatus?.global ? "доступна" : "недоступна"}
                    </span>
                    <label className="input-line">
                      Базовый URL локальной модели
                      <input
                        value={localBaseUrl}
                        placeholder={DEFAULT_LOCAL_BASE_URL}
                        onChange={(event) => setLocalBaseUrl(event.target.value)}
                      />
                    </label>
                    <label className="input-line">
                      Имя локальной модели
                      <input
                        value={effectiveLocalModel}
                        placeholder={DEFAULT_LOCAL_MODEL}
                        onChange={(event) => setLocalModel(event.target.value)}
                      />
                    </label>
                    <label className="input-line">
                      API-ключ (глобальная модель)
                      <span className="key-field">
                        <input
                          type={showKey ? "text" : "password"}
                          value={globalApiKey}
                          placeholder="••••••••"
                          onChange={(event) => setGlobalApiKey(event.target.value)}
                          autoComplete="off"
                        />
                        <button
                          type="button"
                          onClick={() => setShowKey((value) => !value)}
                          aria-label={showKey ? "Скрыть API-ключ" : "Показать API-ключ"}
                          aria-pressed={showKey}
                        >
                          {showKey ? (
                            <svg viewBox="0 0 24 24" aria-hidden="true">
                              <path d="M2 2 22 22" />
                              <path d="M6.7 6.7C3.9 8.3 2 10.6 2 12c0 2.5 4 7 10 7 1.6 0 3.1-.4 4.4-1.1" />
                              <path d="M9.9 4.2A10.6 10.6 0 0 1 12 4c6 0 10 5 10 7 0 .9-1 2.6-2.7 4.2" />
                              <path d="M9.9 9.9a3 3 0 0 0 4.2 4.2" />
                            </svg>
                          ) : (
                            <svg viewBox="0 0 24 24" aria-hidden="true">
                              <path d="M2 12s3.8-7 10-7 10 7 10 7-3.8 7-10 7-10-7-10-7Z" />
                              <circle cx="12" cy="12" r="3" />
                            </svg>
                          )}
                        </button>
                      </span>
                    </label>
                    <label className="input-line">
                      Базовый URL глобальной модели
                      <input
                        value={globalBaseUrl}
                        placeholder="https://api.openai.com/v1"
                        onChange={(event) => setGlobalBaseUrl(event.target.value)}
                      />
                    </label>
                    <label className="input-line">
                      Имя глобальной модели
                      <input
                        value={globalModel}
                        placeholder="gpt-4o-mini"
                        onChange={(event) => setGlobalModel(event.target.value)}
                      />
                    </label>
                    <p className="muted">
                      Ключ из этой формы живёт только в памяти страницы и не сохраняется на диск.
                    </p>
                  </div>

                  <div className="input-line">
                    Набор критериев для сверки с примерами (любой формат: TXT, JSON, CSV…)
                    <input
                      ref={criteriaInput}
                      type="file"
                      onChange={(event) => {
                        setCriteriaFile(event.target.files?.[0] ?? null);
                        event.target.value = "";
                      }}
                    />
                    {criteriaFile && (
                      <button className="link-button" onClick={() => setCriteriaFile(null)}>
                        Убрать: {criteriaFile.name}
                      </button>
                    )}
                  </div>
                </section>

          <section id="examples" className="block">
            <p className="eyebrow">Результат 04</p>
            <h2>Сверка с готовыми примерами</h2>
            <p className="lead">
              Сначала значения сверяются между загруженными документами, затем —
              с готовыми примерами из архива. Все расхождения показываются с источниками.
            </p>
            {status === "completed" && exampleComparison ? (
              <>
                <p className="muted">
                  Примеров: {exampleComparison.examples_count ?? "—"}. Статус:{" "}
                  {EXAMPLE_STATUS_LABEL[exampleComparison.status] ?? exampleComparison.status}.
                </p>
                {exampleComparison.status === "no_criteria" ||
                exampleComparison.status === "empty" ? (
                  <div className="empty-box">
                    <b>Сверка не выполнена</b>
                    <p className="muted">
                      {exampleComparison.status === "no_criteria"
                        ? "Загрузите набор критериев TXT или JSON, чтобы включить сверку с примерами."
                        : "Загрузите документы и критерии, затем запустите проверку."}
                    </p>
                  </div>
                ) : exampleComparison.discrepancies.length ? (
                  <div className="table-wrap">
                    <table className="findings-table">
                      <thead>
                        <tr>
                          <th>Критерий</th>
                          <th>Проверка</th>
                          <th>Что расходится</th>
                          <th>Источники</th>
                        </tr>
                      </thead>
                      <tbody>
                        {exampleComparison.discrepancies.map((item, index) => (
                          <tr key={`${item.criterion_id}-${item.role}-${index}`}>
                            <td><b>{item.criterion_id}</b><br />{item.title}</td>
                            <td>{item.role}</td>
                            <td>
                              <b>{EXAMPLE_KIND_LABEL[item.kind] ?? item.kind}</b>
                              <p>{item.detail}</p>
                            </td>
                            <td>
                              {item.sources.length ? (
                                <div className="source-list">
                                  {item.sources.map((fact, sourceIndex) => (
                                    <div key={`${fact.source.document_id}-${sourceIndex}`}>
                                      <b>
                                        {fact.origin === "example"
                                          ? "Пример"
                                          : "Загруженный документ"}
                                        : {fact.source.document_id}
                                      </b>
                                      <span>стр. {fact.source.page} · {fact.value} {fact.unit}</span>
                                      <em>«{fact.source.fragment}»</em>
                                    </div>
                                  ))}
                                </div>
                              ) : (
                                <span className="muted">—</span>
                              )}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                ) : (
                  <div className="empty-box">
                    <b>Расхождений с примерами нет</b>
                  </div>
                )}
                <p className="muted" role="note">{exampleComparison.disclaimer}</p>
              </>
            ) : (
              <div className="empty-box">
                <b>Сверка появится после проверки</b>
                <p className="muted">Загрузите комплект с критериями и запустите проверку.</p>
              </div>
            )}
          </section>

          <section id="spelling" className="block">
            <p className="eyebrow">Результат 05</p>
            <h2>Проверка правописания</h2>
            <p className="lead">
              Сервис показывает ошибки и вариант исправления рядом с оригиналом.
              Исходный текст письма не меняется.
            </p>
            <textarea
              className="spelling-input"
              value={spellingText}
              onChange={(event) => setSpellingText(event.target.value)}
              rows={6}
              aria-label="Текст письма"
            />
            <div className="action-row">
              <button className="primary-button" onClick={runSpelling}>Проверить письмо</button>
              <button className="ghost-button" onClick={runSpellingEvaluation}>
                Метрики: 140 писем × 3 прогона
              </button>
            </div>
            {spellingNotice && <p className="notice" aria-live="polite">{spellingNotice}</p>}
            {spellingIssues.length > 0 && (
              <div className="table-wrap spelling-table-wrap">
                <table className="spelling-table">
                  <thead>
                    <tr>
                      <th>Фрагмент</th>
                      <th>Вариант</th>
                      <th>Тип</th>
                      <th>Источник правила</th>
                    </tr>
                  </thead>
                  <tbody>
                    {spellingIssues.map((issue, index) => (
                      <tr key={`${issue.start}-${index}`}>
                        <td><b>{issue.original}</b></td>
                        <td>{issue.suggestion}</td>
                        <td>{SPELLING_KIND_LABEL[issue.kind] ?? issue.kind}</td>
                        <td className="muted">{issue.source}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
            {spellingMetrics && (
              <div className="metrics-grid">
                <div><span> Точность </span><b>{spellingMetrics.precision.toFixed(3)}</b></div>
                <div><span> Полнота </span><b>{spellingMetrics.recall.toFixed(3)}</b></div>
                <div><span> F1-мера </span><b>{spellingMetrics.f1.toFixed(3)}</b></div>
                <div>
                  <span> Медиана, сек/стр. </span>
                  <b>{spellingMetrics.median_seconds_per_page.toFixed(6)}</b>
                </div>
              </div>
            )}
          </section>

          <section id="prompts" className="block">
            <p className="eyebrow">Результат 06</p>
            <h2>Системный промпт</h2>
            <p className="lead">
              Выберите роль модели — готовый пресет подставит системный промпт.
              Текст можно редактировать прямо здесь; изменения уйдут в проверку.
            </p>
            <div className="prompt-controls">
              <label className="select-line">
                Роль модели
                <select
                  value={promptAssetId}
                  onChange={(event) => {
                    const nextId = event.target.value;
                    setPromptAssetId(nextId);
                    const asset = promptAssets.find((item) => item.id === nextId);
                    setSystemPrompt(asset?.system_prompt ?? "");
                    setPromptEdited(false);
                    setPromptNotice(
                      asset ? `Подставлен пресет: ${asset.label}.` : "Пресет не найден.",
                    );
                  }}
                >
                  {promptAssets.map((asset) => (
                    <option key={asset.id} value={asset.id}>{asset.label}</option>
                  ))}
                </select>
              </label>
              <label className="input-line prompt-text">
                Системный промпт
                <textarea
                  value={systemPrompt}
                  onChange={(event) => {
                    setSystemPrompt(event.target.value);
                    setPromptEdited(true);
                  }}
                  rows={12}
                  aria-label="Системный промпт"
                />
              </label>
              <div className="action-row">
                <button
                  className="ghost-button"
                  onClick={() => {
                    const asset =
                      promptAssets.find((item) => item.id === promptAssetId) ??
                      promptAssets[0];
                    setPromptAssetId(asset?.id ?? "");
                    setSystemPrompt(asset?.system_prompt ?? "");
                    setPromptEdited(false);
                    setPromptNotice(
                      asset ? `Пресет восстановлен: ${asset.label}.` : "Пресет не найден.",
                    );
                  }}
                >
                  Вернуть пресет
                </button>
              </div>
              <p className="muted" role="note" aria-live="polite">{promptNotice}</p>
            </div>
          </section>

          <section id="chat" className="block">
            <p className="eyebrow">Результат 07</p>
            <h2>Переписка закупщика и поставщика</h2>
            <p className="lead">
              Лёгкие сообщения и обмен контрактами в одном локальном треде.
              Кто пишет — выбираете переключателем роли.
            </p>
            <div className="chat-roles" role="group" aria-label="Роль отправителя">
              <button
                className={chatRole === "buyer" ? "is-active" : ""}
                onClick={() => setChatRole("buyer")}
              >
                Закупщик
              </button>
              <button
                className={chatRole === "supplier" ? "is-active" : ""}
                onClick={() => setChatRole("supplier")}
              >
                Поставщик
              </button>
            </div>
            <div className="chat-log" role="log" aria-live="polite">
              {chatMessages.length ? (
                chatMessages.map((message) => (
                  <article
                    key={message.id}
                    className={`chat-message ${message.sender_role === chatRole ? "is-mine" : ""}`}
                  >
                    <div className="chat-meta">
                      <b>{message.sender_role === "buyer" ? "Закупщик" : "Поставщик"}</b>
                      <span>{new Date(message.created_at).toLocaleString("ru-RU")}</span>
                    </div>
                    {message.text && <p>{message.text}</p>}
                    {message.kind === "contract" && (
                      <button
                        className="link-button"
                        onClick={() => downloadContract(message.id)}
                      >
                        Контракт: {message.file_name} ({Math.max(1, Math.ceil(message.size / 1024))} КБ)
                      </button>
                    )}
                  </article>
                ))
              ) : (
                <div className="empty-box">
                  <b>Сообщений пока нет</b>
                  <p className="muted">Напишите первое сообщение или приложите контракт.</p>
                </div>
              )}
            </div>
            <div className="chat-compose">
              <textarea
                aria-label="Текст сообщения"
                placeholder="Короткое сообщение…"
                value={chatText}
                onChange={(event) => setChatText(event.target.value)}
                rows={3}
              />
              <div className="action-row">
                <input
                  ref={chatFileInput}
                  type="file"
                  accept=".pdf,.docx,.xlsx,.pptx,.odt,.ods,.rtf,.csv,.tsv,.txt,.md,.text,.json,.yaml,.yml,.html,.htm,.xml,.log,.ini,.cfg,.sql"
                  onChange={(event) => {
                    setChatFile(event.target.files?.[0] ?? null);
                    event.target.value = "";
                  }}
                  hidden
                />
                <button className="ghost-button" onClick={() => chatFileInput.current?.click()}>
                  Приложить контракт
                </button>
                {chatFile && (
                  <span className="muted">Выбран: {chatFile.name}</span>
                )}
                <button className="primary-button" onClick={sendChat}>Отправить</button>
              </div>
              <p className="muted" role="note" aria-live="polite">{chatNotice}</p>
            </div>
          </section>

              </div>
            </div>
          )}

          <section id="export" className="block">
            <p className="eyebrow">Результат 03</p>
            <h2>Экспорт отчёта</h2>
            <p className="lead">Отчёт сохраняет статус, замечания, цитаты и связи с аналогами в Word.</p>
            <div className="action-row">
              <button className="primary-button" onClick={exportDocx}>Скачать Word (.docx)</button>
              <button className="ghost-button" onClick={exportText}>Скачать текст</button>
              <button className="ghost-button" onClick={copyText}>Копировать</button>
              <button className="ghost-button" onClick={() => window.print()}>Печать</button>
            </div>
          </section>
        </main>
      </div>

      <div className="settings-dock">
        <button
          className="settings-toggle"
          onClick={() => setSettingsOpen((open) => !open)}
          aria-expanded={settingsOpen}
          aria-controls="settings-overlay"
        >
          {settingsOpen ? "Скрыть настройки" : "Настройки"}
        </button>
      </div>

      {source && (
        <div className="drawer-backdrop" onMouseDown={(event) => { if (event.target === event.currentTarget) setSource(null); }}>
          <aside className="drawer" role="dialog" aria-modal="true" aria-label="Просмотр цитаты">
            <div className="drawer-head">
              <div>
                <p className="eyebrow">Просмотр цитаты</p>
                <h3>{source.file}</h3>
              </div>
              <button className="icon-button" onClick={() => setSource(null)} aria-label="Закрыть">×</button>
            </div>
            <dl className="drawer-meta">
              <div><dt>Файл</dt><dd>{source.file}</dd></div>
              <div><dt>Пункт или страница</dt><dd>{source.location}</dd></div>
            </dl>
            <blockquote>{source.quote}</blockquote>
            <p className="muted">Цитата проверяется бэкендом по тексту названного файла.</p>
          </aside>
        </div>
      )}
    </div>
  );
}

function AnalogLine({ analog }: { analog: Analog }) {
  return (
    <div className="analog">
      <span className="analog-label">Аналог</span>
      <strong>{analog.title}</strong>
      <p>{analog.explanation}</p>
      {analog.basis && <p className="muted">{analog.basis}</p>}
      {analog.url && <a href={analog.url} target="_blank" rel="noreferrer">Открыть случай</a>}
    </div>
  );
}

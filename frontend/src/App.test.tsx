import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import App from "./App";

const PROMPTS = [
  {
    id: "procurement-officer",
    label: "Специалист по закупкам",
    description: "Суммы и сроки",
    system_prompt: "Проверяй суммы и сроки.",
  },
  {
    id: "lawyer",
    label: "Юрист",
    description: "Формулировки",
    system_prompt: "Проверяй формулировки.",
  },
];

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

function mockFetch(chatPost?: unknown) {
  const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input);
    const method = init?.method ?? "GET";
    if (url.endsWith("/models/status")) {
      return jsonResponse({ local: true, global: false });
    }
    if (url.endsWith("/prompts")) return jsonResponse(PROMPTS);
    if (url.endsWith("/chat") && method === "GET") return jsonResponse([]);
    if (
      (url.endsWith("/chat/text") || url.endsWith("/chat/contract")) &&
      method === "POST"
    ) {
      return jsonResponse(chatPost ?? {
        id: "message-1",
        thread_id: "demo-thread",
        sender_role: "buyer",
        kind: "text",
        text: "Срок поставки — 30 дней.",
        file_name: null,
        size: 0,
        created_at: "2026-11-29T00:00:00Z",
      });
    }
    if (url.endsWith("/spellcheck/evaluation")) {
      return jsonResponse({
        runs: 3,
        letters: 140,
        precision: 1,
        recall: 1,
        f1: 1,
        median_seconds_per_page: 0.0001,
        tp: 1,
        fp: 0,
        fn: 0,
      });
    }
    if (url.endsWith("/spellcheck")) {
      return jsonResponse({
        issues: [],
        text_unchanged: true,
        disclaimer: "Дисклеймер",
      });
    }
    return jsonResponse({});
  });
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

function openSettings() {
  fireEvent.click(screen.getByRole("button", { name: "Настройки" }));
}

describe("App", () => {
  beforeEach(() => {
    vi.unstubAllGlobals();
  });

  afterEach(() => {
    cleanup();
  });

  it("renders only the three main sections until settings are opened", async () => {
    mockFetch();

    render(<App />);

    expect(
      screen.getByRole("heading", { name: "Загрузка комплекта" }),
    ).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Ход проверки" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Замечания" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Экспорт отчёта" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Скачать текст" })).toBeInTheDocument();
    expect(screen.queryByRole("log")).not.toBeInTheDocument();

    openSettings();

    expect(screen.getByRole("dialog", { name: "Настройки" })).toBeInTheDocument();
    expect(screen.getByRole("log")).toBeInTheDocument();
    expect(screen.queryByText("Другие способы экспорта")).not.toBeInTheDocument();
    await waitFor(() => {
      expect(screen.getByText("Доступно ролей: 2.")).toBeInTheDocument();
    });
    expect(screen.getByRole("combobox", { name: "Роль модели" })).toHaveValue(
      "procurement-officer",
    );
  });

  it("keeps the check progress before findings and export at the bottom", () => {
    mockFetch();

    const { container } = render(<App />);
    const ids = Array.from(container.querySelectorAll("main > section.block[id]")).map(
      (node) => node.id,
    );

    expect(ids).toEqual(["upload", "status", "findings", "export"]);
  });

  it("toggles the API key visibility with an icon button", () => {
    mockFetch();
    const { container } = render(<App />);

    openSettings();
    const input = container.querySelector(".key-field input") as HTMLInputElement;
    expect(input.type).toBe("password");
    fireEvent.click(screen.getByRole("button", { name: "Показать API-ключ" }));
    expect(input.type).toBe("text");
    fireEvent.click(screen.getByRole("button", { name: "Скрыть API-ключ" }));
    expect(input.type).toBe("password");
  });

  it("switches the chat sender role", async () => {
    mockFetch();
    render(<App />);

    openSettings();

    await waitFor(() => {
      expect(screen.getByText("Доступно ролей: 2.")).toBeInTheDocument();
    });
    fireEvent.click(screen.getByRole("button", { name: "Поставщик" }));

    expect(screen.getByRole("button", { name: "Поставщик" })).toHaveClass(
      "is-active",
    );
  });

  it("sends a chat message and shows it in the log", async () => {
    const fetchMock = mockFetch();
    render(<App />);

    openSettings();

    await waitFor(() => {
      expect(screen.getByText("Доступно ролей: 2.")).toBeInTheDocument();
    });
    fireEvent.change(screen.getByLabelText("Текст сообщения"), {
      target: { value: "Уточните сроки." },
    });
    fireEvent.click(screen.getByRole("button", { name: "Отправить" }));

    await waitFor(() => {
      expect(screen.getByText("Срок поставки — 30 дней.")).toBeInTheDocument();
    });
    const chatRequest = fetchMock.mock.calls.find(
      ([url, init]) =>
        String(url).endsWith("/chat/text") && init?.method === "POST",
    );
    expect(chatRequest).toBeDefined();
  });

  it("runs the built-in demo check without calling the model API", async () => {
    const fetchMock = mockFetch();
    render(<App />);

    fireEvent.click(screen.getByRole("button", { name: "Подставить демо-комплект" }));
    fireEvent.click(screen.getByRole("button", { name: "Проверить комплект" }));

    await waitFor(() => {
      expect(
        screen.getByText(/Проверка завершена: замечаний 1/),
      ).toBeInTheDocument();
    }, { timeout: 4000 });
    expect(screen.getByText(/10 рабочих дней/)).toBeInTheDocument();
    expect(
      fetchMock.mock.calls.some(([url]) => String(url).endsWith("/checks")),
    ).toBe(false);
  });
});

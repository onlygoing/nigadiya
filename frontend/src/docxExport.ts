import {
  Document,
  HeadingLevel,
  Packer,
  Paragraph,
  Table,
  TableCell,
  TableRow,
  TextRun,
  WidthType,
} from "docx";

import type { CheckResponse, Finding } from "./checkApi";

function cell(text: string, width: number): TableCell {
  return new TableCell({
    width: { size: width, type: WidthType.PERCENTAGE },
    children: [new Paragraph(text)],
  });
}

function headerRow(labels: string[]): TableRow {
  const width = 100 / labels.length;
  return new TableRow({
    tableHeader: true,
    children: labels.map(
      (label) =>
        new TableCell({
          width: { size: width, type: WidthType.PERCENTAGE },
          children: [
            new Paragraph({
              children: [new TextRun({ text: label, bold: true })],
            }),
          ],
        }),
    ),
  });
}

function sourcesText(finding: Finding): string {
  return (
    finding.sources
      .map((source) => `${source.file}, ${source.location}: «${source.quote}»`)
      .join("; ") || "—"
  );
}

function analogsText(finding: Finding): string {
  return (
    finding.analogs
      .map((analog) => {
        const details = [analog.explanation, analog.url]
          .filter(Boolean)
          .join(" ");
        return details ? `${analog.title}: ${details}` : analog.title;
      })
      .join("; ") || "—"
  );
}

export async function createReportDocx(response: CheckResponse): Promise<Blob> {
  const findings = response.findings ?? [];
  const children: (Paragraph | Table)[] = [
    new Paragraph({
      text: "Отчёт по проверке закупочных документов",
      heading: HeadingLevel.TITLE,
    }),
    ...(response.status === "completed" && response.modelCalled === false ? [new Paragraph("Ответ ИИ отсутствует. Доступна только базовая сверка.")] : []),
    ...(response.procurementLaw ? [new Paragraph({ text: `Закон закупки: ${response.procurementLaw}` })] : []),
    new Paragraph({ text: `Статус: ${response.status}` }),
    new Paragraph({
      text: "Дисклеймер: результаты сгенерированы ИИ и носят информационный характер. Это не юридическое заключение; итог проверяет специалист.",
    }),
    ...(response.error
      ? [new Paragraph({ text: `Ошибка: ${response.error}` })]
      : []),
    new Paragraph({ text: "Замечания", heading: HeadingLevel.HEADING_1 }),
  ];

  if (findings.length === 0) {
    children.push(new Paragraph({ text: response.modelCalled === false ? "ИИ-проверка не выполнена." : "Замечаний не найдено." }));
  } else {
    children.push(
      new Table({
        width: { size: 100, type: WidthType.PERCENTAGE },
        rows: [
          headerRow([
            "Пункт или фрагмент",
            "Что не так",
            "Почему это ошибка",
            "Предложение по исправлению",
          ]),
          ...findings.map(
            (finding) =>
              new TableRow({
                children: [
                  cell(sourcesText(finding), 25),
                  cell(finding.issue || "—", 25),
                  cell(finding.reason || "—", 25),
                  cell(
                    `${finding.suggestion || "—"}\nАналоги: ${analogsText(finding)}`,
                    25,
                  ),
                ],
              }),
          ),
        ],
      }),
    );
  }

  return Packer.toBlob(new Document({ sections: [{ children }] }));
}

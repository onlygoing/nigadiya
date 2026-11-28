import { expect, it } from "vitest";

import { demoResponse } from "./checkApi";
import { createReportDocx } from "./docxExport";

it("creates a Word report from a completed check", async () => {
  const blob = await createReportDocx(demoResponse("gis"));

  expect(blob.size).toBeGreaterThan(1000);
  expect(blob.type).toContain("wordprocessingml");
});

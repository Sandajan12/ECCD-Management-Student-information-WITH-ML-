import { expect, test } from "@playwright/test";
import { readFile } from "node:fs/promises";
import { mockSession, expectNoStoredCredentials } from "./helpers/session";

// Synthetic profiles evaluated by the actual artifact in the focused backend check.
interface FixturePrediction {
  predicted_post_interpretation: string;
  confidence_percentages: Record<string, number>;
}
interface RuntimeFixture {
  predictions: FixturePrediction[];
  metrics: object;
}
const fixture = JSON.parse(
  await readFile(
    new URL("./fixtures/ml-five-class.json", import.meta.url),
    "utf8",
  ),
) as RuntimeFixture;
const labels = [
  "Delay",
  "Slight Delay",
  "Average",
  "Slight Advance",
  "Highly Advance",
];

test("five-category student batch, sandbox probabilities, metrics and seven plots", async ({
  page,
}) => {
  // Messaging is outside this page check; provide a quiet synthetic socket.
  await page.routeWebSocket("**/socket.io/**", (socket) => {
    socket.send(
      '0{"sid":"synthetic-ui-session","upgrades":[],"pingInterval":25000,"pingTimeout":20000}',
    );
    socket.onMessage((message) => {
      if (message.toString().startsWith("40"))
        socket.send('40{"sid":"synthetic-ui-session"}');
    });
  });
  await page.route("**/socket.io/**", (route) =>
    route.fulfill({
      body: '0{"sid":"synthetic-ui-session","upgrades":[],"pingInterval":25000,"pingTimeout":20000}',
    }),
  );
  const errors: string[] = [];
  page.on("pageerror", (error) => errors.push(error.message));
  page.on("console", (message) => {
    if (message.type() === "error") errors.push(message.text());
  });
  let sandboxIndex = 0;
  await page.route("**/api/**", async (route) => {
    const path = new URL(route.request().url()).pathname;
    let data: object = {};
    if (path === "/api/sections/")
      data = [{ section_id: 1, section_name: "Test section" }];
    else if (path === "/api/teachers/dashboard-filters")
      data = {
        sections: ["Test section"],
        domains: [],
        schoolYears: [],
        sectionOptions: [],
        currentSchoolYear: "2026-2027",
      };
    else if (path === "/api/teachers/access-controls")
      data = {
        section_id: 1,
        section_name: "Test section",
        allow_eccd_question_management: false,
      };
    else if (path === "/api/ml/students")
      data = labels.map((_, i) => ({
        student_id: i + 1,
        student_name: `Synthetic learner ${i + 1}`,
        pre_complete: true,
        readiness_note: "Completed PRE",
      }));
    else if (path.startsWith("/api/ml/predict/student/"))
      data = fixture.predictions[Number(path.split("/").pop()) - 1];
    else if (path === "/api/ml/predict/sandbox")
      data = fixture.predictions[sandboxIndex];
    else if (path === "/api/ml/metrics") data = fixture.metrics;
    else if (path.startsWith("/api/ml/plots/")) {
      const filename = path.split("/").pop()!;
      await route.fulfill({
        contentType: "image/png",
        body: await readFile(
          new URL(
            `../../backend/ml/artifacts/plots/hybrid_1901/${filename}`,
            import.meta.url,
          ),
        ),
      });
      return;
    } else if (path === "/api/messages/contacts")
      data = { myId: 2, contacts: [] };
    else if (path === "/api/messages/unread-count") data = { unreadCount: 0 };
    else if (path.includes("home-observations")) data = [];
    await route.fulfill({ json: data });
  });
  await mockSession(page, {
    id: 2,
    role: "admin",
    first_name: "Test",
    last_name: "Teacher",
    full_name: "Test Teacher",
    email: "teacher@example.com",
    is_first_login: 0,
    section_id: 1,
    section_name: "Test section",
    allow_eccd_question_management: false,
  });
  await page.goto("/teacher/ml-insights");
  await expect(
    page.getByText("5 supported classes", { exact: true }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Predict All Students" }).click();
  for (let i = 0; i < labels.length; i++) {
    const row = page
      .getByRole("row")
      .filter({ hasText: `Synthetic learner ${i + 1}` });
    await expect(row).toContainText(labels[i]);
    await row.click();
    const prediction = page.getByLabel("Student prediction", { exact: true });
    await expect(prediction.getByRole("img")).toHaveAttribute(
      "aria-label",
      /Average:.*Slight Delay:.*Delay:.*Slight Advance:.*Highly Advance:/,
    );
    await expect(
      prediction.getByText(labels[i], { exact: true }).first(),
    ).toBeVisible();
    await prediction
      .locator("summary")
      .filter({ hasText: "Gross Motor" })
      .click();
    await expect(
      prediction.getByText("In the classroom", { exact: true }).first(),
    ).toBeVisible();
    await page
      .getByRole("button", { name: "Close student evaluation" })
      .click();
  }
  await page.getByRole("tab", { name: "Sandbox Simulator" }).click();
  for (let i = 0; i < labels.length; i++) {
    sandboxIndex = i;
    await page
      .getByRole("spinbutton", {
        name: "Age at PRE (completed months)",
        exact: true,
      })
      .fill(String(44 + i));
    for (const name of [
      "Gross Motor",
      "Fine Motor",
      "Self-Help",
      "Receptive Language",
      "Expressive Language",
      "Cognitive",
      "Socio-Emotional",
    ]) {
      await page
        .getByRole("spinbutton", { name: `${name} raw score`, exact: true })
        .fill("1");
    }
    const prediction = page.getByLabel("Sandbox prediction", { exact: true });
    await expect(
      prediction.getByText(labels[i], { exact: true }).first(),
    ).toBeVisible();
    await expect(prediction.getByRole("img")).toHaveAttribute(
      "aria-label",
      /Highly Advance:/,
    );
  }
  await page
    .getByRole("button", {
      name: "Technical Model Evaluation & Defense Diagnostics",
    })
    .click();
  await expect(page.getByLabel("Model performance summary")).toContainText(
    "76.64%",
  );
  await expect(page.getByLabel("Model performance summary")).toContainText(
    "96.26%",
  );
  await expect(page.getByLabel("Model performance summary")).toContainText(
    "71.40%",
  );
  await expect(
    page
      .getByRole("table", { name: "Per-class evaluation metrics" })
      .locator("tbody tr"),
  ).toHaveCount(5);
  await expect(
    page
      .getByRole("table", { name: "Five by five confusion matrix" })
      .locator("tbody tr"),
  ).toHaveCount(5);
  await expect(page.getByRole("button", { name: /^Expand / })).toHaveCount(7);
  await expect(
    page.getByRole("img", { name: "Five-fold accuracy", exact: true }),
  ).toBeVisible();
  await page.setViewportSize({ width: 375, height: 850 });
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
  ).toBeTruthy();
  await expectNoStoredCredentials(page);
  expect(errors).toEqual([]);
});

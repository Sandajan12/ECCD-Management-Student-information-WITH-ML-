import { expect, test } from "@playwright/test";
import type { Page } from "@playwright/test";
import type { SessionUser } from "../src/types";
import type {
  DatasetSummary,
  RegisteredModel,
  TrainingJob,
} from "../src/pages/chairman/PredictionModelConfiguration";
import { mockSession, expectNoStoredCredentials } from "./helpers/session";

const categories = [
  "Delay",
  "Slight Delay",
  "Average",
  "Slight Advance",
  "Highly Advance",
] as const;
const singleClassDetail =
  "Training failed: the uploaded dataset contains only 'Average' outcomes (1 category). Multi-class 5-category training requires examples across multiple categories. Please check 'Anchor with 1,500 DepEd-norm synthetic records' or include student records from other categories.";
const chairman: SessionUser = {
  id: 1,
  first_name: "Test",
  last_name: "Chairman",
  full_name: "Test Chairman",
  email: "chairman@example.com",
  role: "super-admin",
  is_first_login: 0,
};
const teacher: SessionUser = {
  ...chairman,
  id: 2,
  role: "admin",
  email: "teacher@example.com",
  section_id: 1,
  section_name: "Test Section",
  allow_eccd_question_management: false,
};
function summary(
  historical: boolean,
  synthetic: boolean,
  historicalAvailable = true,
): DatasetSummary {
  historical = historical && historicalAvailable;
  const category_counts = Object.fromEntries(
    categories.map((category) => {
      const newCount = category === "Average" ? 2 : 0;
      const historicalCount = historical && category === "Average" ? 401 : 0;
      const syntheticCount = synthetic ? 300 : 0;
      return [
        category,
        {
          new_db_real_count: newCount,
          historical_real_count: historicalCount,
          synthetic_count: syntheticCount,
          real_count: newCount + historicalCount,
          total_rows: newCount + historicalCount + syntheticCount,
        },
      ];
    }),
  ) as DatasetSummary["category_counts"];
  return {
    historical_401_available: historicalAvailable,
    historical_401_notice: historicalAvailable
      ? null
      : "The 401 historical student archive is stored offline on authorized school storage for data privacy and is not hosted on the public cloud server.",
    new_db_real_count: 2,
    historical_real_count: historical ? 401 : 0,
    synthetic_count: synthetic ? 1500 : 0,
    total_rows: 2 + (historical ? 401 : 0) + (synthetic ? 1500 : 0),
    skipped_incomplete_count: 3,
    skipped_duplicate_count: 1,
    category_counts,
    missing_categories: synthetic
      ? []
      : categories.filter((category) => category !== "Average"),
    single_class_warning: !synthetic,
  };
}
function model(id: string, active = false): RegisteredModel {
  return {
    model_id: id,
    model_name:
      id === "baseline"
        ? "Baseline"
        : id === "candidate"
          ? "Candidate"
          : "Research candidate",
    model_file: `${id}.joblib`,
    created_at: "2026-11-28T02:00:00+00:00",
    is_active: active,
    real_count: 401,
    synthetic_count: 1500,
    class_distribution: {
      Delay: 300,
      "Slight Delay": 300,
      Average: 701,
      "Slight Advance": 300,
      "Highly Advance": 300,
    },
    metrics: {
      overall_oof_accuracy: 0.91,
      macro_f1: 0.88,
      weighted_f1: 0.9,
      real_student_accuracy: 0.85,
      per_class: Object.fromEntries(
        categories.map((category) => [
          category,
          { precision: 0.9, recall: 0.9, f1: 0.9, support: 300 },
        ]),
      ) as RegisteredModel["metrics"]["per_class"],
      calibration: {
        brier_score: 0.1234,
        log_loss: 0.2345,
        ece_10_bins: 0.0456,
      },
    },
  };
}
function trainingJob(overrides: Partial<TrainingJob> = {}): TrainingJob {
  return {
    job_id: "test-job",
    state: "queued",
    stage: "Queued",
    percentage: 0,
    created_at: new Date().toISOString(),
    started_at: null,
    finished_at: null,
    heartbeat_at: new Date().toISOString(),
    model_id: null,
    error_message: null,
    ...overrides,
  };
}
async function setup(page: Page, user = chairman, historicalAvailable = true) {
  let models = [model("baseline", true), model("candidate")];
  let job: TrainingJob | null = null;
  const requests: { path: string; method: string; body: string }[] = [];
  const errors: string[] = [];
  page.on("pageerror", (error) => errors.push(error.message));
  await page.route("**/api/**", async (route) => {
    const request = route.request();
    const url = new URL(request.url());
    const method = request.method();
    const body = request.postData() || "";
    requests.push({ path: url.pathname + url.search, method, body });
    let json: unknown = {};
    if (url.pathname === "/api/ml/dataset/preview") {
      json = summary(
        url.searchParams.get("include_historical_401") !== "false",
        url.searchParams.get("include_synthetic_1500") !== "false",
        historicalAvailable,
      );
    } else if (url.pathname === "/api/ml/dataset/export-updated") {
      const flags = request.postDataJSON() as {
        include_historical_401: boolean;
        include_synthetic_1500: boolean;
      };
      json = {
        summary: summary(
          flags.include_historical_401,
          flags.include_synthetic_1500,
          historicalAvailable,
        ),
        filename: "ames_eccd_training_dataset.csv",
        csv_content: "source,post_interpretation\nsynthetic,Average\n",
      };
    } else if (url.pathname === "/api/ml/models/retrain") {
      expect(url.searchParams.get("background")).toBe("true");
      if (body.includes('name="include_synthetic_anchor"\r\n\r\nfalse')) {
        await route.fulfill({
          status: 400,
          json: {
            detail: singleClassDetail,
          },
        });
        return;
      }
      const trained = model("trained");
      models.push(trained);
      job = trainingJob({
        state: "succeeded",
        percentage: 100,
        stage: "Model registered (inactive)",
        model_id: trained.model_id,
        finished_at: new Date().toISOString(),
      });
      await route.fulfill({ status: 202, json: trainingJob() });
      return;
    } else if (url.pathname === "/api/ml/models/training-jobs/current") {
      json = job;
    } else if (url.pathname.endsWith("/activate")) {
      const id = url.pathname.split("/").at(-2);
      models = models.map((entry) => ({
        ...entry,
        is_active: entry.model_id === id,
      }));
      json = models.find((entry) => entry.is_active);
    } else if (
      url.pathname.startsWith("/api/ml/models/") &&
      method === "DELETE"
    ) {
      const id = url.pathname.split("/").at(-1);
      expect(models.find((entry) => entry.model_id === id)?.is_active).toBe(
        false,
      );
      models = models.filter((entry) => entry.model_id !== id);
      json = { model_id: id, deleted: true };
    } else if (url.pathname === "/api/ml/models") json = models;
    else if (url.pathname === "/api/settings")
      json = {
        system_name: "Test System",
        current_school_year: "2026-2027",
        school_year_start_month: 8,
        primary_color: "#2563eb",
        logo_url: null,
        canRevertSchoolYear: false,
      };
    else if (url.pathname === "/api/sections/")
      json = [{ section_id: 1, section_name: "Test Section" }];
    else if (url.pathname === "/api/teachers/dashboard-filters")
      json = {
        sections: ["Test Section"],
        domains: [],
        schoolYears: ["2026-2027"],
        sectionOptions: [],
        currentSchoolYear: "2026-2027",
      };
    else if (url.pathname === "/api/teachers/access-controls") json = teacher;
    else if (url.pathname === "/api/ml/students") json = [];
    else if (url.pathname === "/api/eccd/home-observations/pending") json = [];
    else if (url.pathname === "/api/messages/contacts")
      json = { myId: user.id, contacts: [] };
    else if (url.pathname === "/api/messages/unread-count")
      json = { unreadCount: 0 };
    await route.fulfill({ json });
  });
  await mockSession(page, user);
  return { requests, errors };
}

test("background progress survives ten minutes, reload, hidden tabs and offline recovery", async ({
  page,
  context,
}) => {
  const { requests, errors } = await setup(page);
  let checks = 0;
  let job = trainingJob({
    state: "running",
    percentage: 41,
    stage: "Validation fold 3 of 5",
    created_at: new Date(Date.now() - 11 * 60000).toISOString(),
  });
  await page.route("**/api/ml/models/training-jobs/current", (route) => {
    checks += 1;
    return route.fulfill({ json: job });
  });
  await page.clock.install();
  await page.goto("/chairman/settings");
  const section = page.getByRole("region", {
    name: "Prediction Model Configuration",
    exact: true,
  });
  const progress = section.getByRole("progressbar", {
    name: "Model training progress",
  });
  await expect(section.getByRole("status")).toContainText(
    "Training: 41% · Validation fold 3 of 5",
  );
  await expect(progress).toHaveAttribute("aria-valuenow", "41");
  await expect(
    section.getByRole("button", { name: "Train New Model", exact: true }),
  ).toBeDisabled();
  await page.clock.fastForward(11 * 60000);
  await expect(section.getByRole("status")).toContainText("Training: 41%");
  await expect(
    page.getByRole("dialog", { name: "Model Training Failed" }),
  ).toHaveCount(0);
  await page.reload();
  await expect(progress).toHaveAttribute("aria-valuenow", "41");
  await page.evaluate(() => {
    Object.defineProperty(document, "visibilityState", {
      configurable: true,
      value: "hidden",
    });
    document.dispatchEvent(new Event("visibilitychange"));
  });
  const hiddenChecks = checks;
  await page.clock.fastForward(15000);
  expect(checks).toBe(hiddenChecks);
  await page.evaluate(() => {
    Object.defineProperty(document, "visibilityState", {
      configurable: true,
      value: "visible",
    });
    document.dispatchEvent(new Event("visibilitychange"));
  });
  await expect.poll(() => checks).toBeGreaterThan(hiddenChecks);
  await context.setOffline(true);
  await expect(section.getByRole("status")).toContainText(
    "Progress unavailable; reconnect to check",
  );
  const offlineChecks = checks;
  await page.clock.fastForward(15000);
  expect(checks).toBe(offlineChecks);
  await expect(
    page.getByRole("dialog", { name: "Model Training Failed" }),
  ).toHaveCount(0);
  job = {
    ...job,
    state: "succeeded",
    stage: "Model registered (inactive)",
    percentage: 100,
    model_id: "candidate",
    finished_at: new Date().toISOString(),
  };
  await context.setOffline(false);
  await expect(
    page.getByRole("dialog", { name: "New Model Trained Successfully" }),
  ).toBeVisible();
  expect(requests.filter((request) => request.method === "POST")).toHaveLength(
    0,
  );
  await expectNoStoredCredentials(page);
  expect(errors).toEqual([]);
});

test("completed background job is recovered on mount without training or applying again", async ({
  page,
}) => {
  const { requests, errors } = await setup(page);
  await page.route("**/api/ml/models/training-jobs/current", (route) =>
    route.fulfill({
      json: trainingJob({
        state: "succeeded",
        percentage: 100,
        stage: "Model registered (inactive)",
        model_id: "candidate",
        finished_at: new Date().toISOString(),
      }),
    }),
  );
  await page.goto("/chairman/settings");
  const dialog = page.getByRole("dialog", {
    name: "New Model Trained Successfully",
  });
  await expect(dialog).toContainText("Inactive");
  await dialog
    .getByRole("button", { name: "Keep Inactive", exact: true })
    .click();
  await expect(
    page.getByRole("region", { name: "Model details inspector" }),
  ).toContainText("Candidate");
  expect(requests.filter((request) => request.method === "POST")).toHaveLength(
    0,
  );
  await expectNoStoredCredentials(page);
  expect(errors).toEqual([]);
});

test("offline historical archive disables only its source and keeps five-category CSV export available", async ({
  page,
}) => {
  const { requests, errors } = await setup(page, chairman, false);
  await page.goto("/chairman/settings");
  const section = page.getByRole("region", {
    name: "Prediction Model Configuration",
    exact: true,
  });
  const historical = section.getByRole("checkbox", {
    name: "Include 401 historical real student records",
    exact: true,
  });
  const downloadButton = section.getByRole("button", {
    name: "Add Students & Download Updated CSV",
  });
  await expect(historical).not.toBeChecked();
  await expect(historical).toBeDisabled();
  await expect(
    section.getByText("Stored offline for data privacy", { exact: true }),
  ).toBeVisible();
  await expect(
    section.getByText(
      "The 401 historical student archive is stored offline on authorized school storage for data privacy and is not hosted on the public cloud server.",
      { exact: true },
    ),
  ).toBeVisible();
  await expect(section.getByRole("alert")).toHaveCount(0);
  const table = section.getByRole("table", {
    name: "Live 5-Category Count Table",
  });
  for (const category of categories)
    await expect(
      table.getByRole("rowheader", { name: category, exact: true }),
    ).toBeVisible();
  await expect(table.getByRole("row", { name: /^Total / })).toHaveText(
    "Total2015001502",
  );
  await expect(downloadButton).toBeEnabled();
  const download = page.waitForEvent("download");
  await downloadButton.click();
  expect((await download).suggestedFilename()).toBe(
    "ames_eccd_training_dataset.csv",
  );
  const exports = requests.filter(
    (request) => request.path === "/api/ml/dataset/export-updated",
  );
  expect(exports).toHaveLength(1);
  expect(JSON.parse(exports[0].body)).toEqual({
    include_historical_401: false,
    include_synthetic_1500: true,
  });
  await page.reload();
  await expect(historical).not.toBeChecked();
  await expect(historical).toBeDisabled();
  await expect(downloadButton).toBeEnabled();
  expect(
    requests.filter(
      (request) => request.path === "/api/ml/dataset/export-updated",
    ),
  ).toHaveLength(1);
  await expectNoStoredCredentials(page);
  expect(errors).toEqual([]);
});

for (const identity of ["id", "name", "both"] as const) {
  test(`original baseline stays protected after switching models (${identity})`, async ({
    page,
  }) => {
    const { requests, errors } = await setup(page);
    const original: RegisteredModel = {
      ...model("hybrid_1901_5class", true),
      model_id: identity === "name" ? "legacy-original" : "hybrid_1901_5class",
      model_name:
        identity === "id"
          ? "Renamed original"
          : "Original Hybrid 1901 Five-Class Random Forest",
    };
    let models = [original, model("candidate")];
    await page.route("**/api/ml/models", (route) =>
      route.fulfill({ json: models }),
    );
    await page.route("**/api/ml/models/*/activate", (route) => {
      const id = new URL(route.request().url()).pathname.split("/").at(-2);
      models = models.map((entry) => ({
        ...entry,
        is_active: entry.model_id === id,
      }));
      return route.fulfill({ json: models.find((entry) => entry.is_active) });
    });
    await page.goto("/super-admin/settings");
    const list = page.getByRole("list", { name: "Saved models" });
    const inspector = page.getByRole("region", {
      name: "Model details inspector",
    });
    await list.getByRole("button", { name: "Candidate", exact: true }).click();
    await inspector
      .getByRole("button", { name: "Apply This Model", exact: true })
      .click();
    await expect(
      inspector.getByRole("button", {
        name: "This Model is Currently Applied",
      }),
    ).toBeDisabled();
    await expect(
      list.getByRole("button", {
        name: `Delete ${original.model_name}`,
        exact: true,
      }),
    ).toHaveCount(0);
    await list
      .getByRole("button", { name: original.model_name, exact: true })
      .click();
    await expect(
      inspector.getByRole("button", { name: "Delete Model", exact: true }),
    ).toHaveCount(0);
    await inspector
      .getByRole("button", { name: "Apply This Model", exact: true })
      .click();
    await expect(
      inspector.getByRole("button", {
        name: "This Model is Currently Applied",
      }),
    ).toBeDisabled();
    await expect(
      list.getByRole("button", { name: "Delete Candidate", exact: true }),
    ).toBeEnabled();
    expect(
      models.filter((entry) => entry.is_active).map((entry) => entry.model_id),
    ).toEqual([original.model_id]);
    expect(requests.filter((entry) => entry.method === "DELETE")).toHaveLength(
      0,
    );
    expect(errors).toEqual([]);
    await expectNoStoredCredentials(page);
  });
}

test("Chairman prediction configuration exports, trains, inspects, applies and confirms inactive deletion", async ({
  page,
}, info) => {
  const { requests, errors } = await setup(page);
  await page.goto("/chairman/settings");
  const section = page.getByRole("region", {
    name: "Prediction Model Configuration",
    exact: true,
  });
  const table = section.getByRole("table", {
    name: "Live 5-Category Count Table",
  });
  const historical = section.getByRole("checkbox", {
    name: "Include 401 historical real student records",
    exact: true,
  });
  const synthetic = section.getByRole("checkbox", {
    name: /^Include 1,500 DepEd-norm/,
  });
  const anchor = section.getByRole("checkbox", { name: /^Anchor with 1,500/ });
  await expect(historical).toBeChecked();
  await expect(synthetic).toBeChecked();
  await expect(anchor).toBeChecked();
  for (const category of categories)
    await expect(
      table.getByRole("rowheader", { name: category, exact: true }),
    ).toBeVisible();
  await expect(table.getByRole("row", { name: /^Total / })).toHaveText(
    "Total240115001903",
  );
  await expect(table.getByRole("row", { name: /^Average / })).toHaveText(
    "Average2401300703",
  );
  await expect(
    section.getByText("Skipped incomplete: 3 · Skipped duplicates: 1"),
  ).toBeVisible();
  await historical.uncheck();
  await expect(table.getByRole("row", { name: /^Total / })).toHaveText(
    "Total2015001502",
  );
  await synthetic.uncheck();
  await expect(table.getByRole("row", { name: /^Total / })).toHaveText(
    "Total2002",
  );
  await expect(
    section.getByRole("alert").filter({ hasText: "Single-class dataset" }),
  ).toContainText("100% Average records will fail validation");
  await expect(
    section.getByRole("alert").filter({ hasText: "Single-class dataset" }),
  ).toContainText("Keep the 1,500 synthetic records included");
  await historical.check();
  await expect(table.getByRole("row", { name: /^Total / })).toHaveText(
    "Total24010403",
  );
  await synthetic.check();
  await expect(table.getByRole("row", { name: /^Total / })).toHaveText(
    "Total240115001903",
  );
  await expect(section.getByText("Single-class dataset.")).toHaveCount(0);
  const downloadEvent = page.waitForEvent("download");
  await section
    .getByRole("button", { name: "Add Students & Download Updated CSV" })
    .click();
  const download = await downloadEvent;
  expect(download.suggestedFilename()).toBe("ames_eccd_training_dataset.csv");
  expect(await download.failure()).toBeNull();
  await expect(
    section.getByRole("alert").filter({ hasText: "CSV download prepared" }),
  ).toContainText("1903 rows");
  expect(
    requests.find(
      (request) => request.path === "/api/ml/dataset/export-updated",
    )?.body,
  ).toBe('{"include_historical_401":true,"include_synthetic_1500":true}');

  const list = section.getByRole("list", { name: "Saved models" });
  const inspector = section.getByRole("region", {
    name: "Model details inspector",
  });
  await expect(
    list
      .getByRole("listitem")
      .filter({ hasText: "Baseline" })
      .getByText("Applied"),
  ).toBeVisible();
  await expect(
    list.getByRole("button", { name: "Delete Baseline", exact: true }),
  ).toHaveCount(0);
  await expect(
    inspector.getByRole("button", { name: "This Model is Currently Applied" }),
  ).toBeDisabled();
  await expect(
    inspector.getByRole("button", { name: "Delete Model", exact: true }),
  ).toHaveCount(0);
  await list.getByRole("button", { name: "Candidate", exact: true }).click();
  for (const text of [
    "Overall OOF Accuracy",
    "91.00%",
    "Macro F1",
    "0.8800",
    "Real-Student Accuracy",
    "85.00%",
    "Brier Score",
    "0.1234",
    "Log Loss",
    "0.2345",
    "10-bin ECE",
    "0.0456",
    "401 real / 1500 synthetic",
    "Philippine Time",
  ])
    await expect(
      inspector.getByText(text, { exact: text !== "Philippine Time" }),
    ).toBeVisible();
  await expect(inspector.getByText("701", { exact: true })).toBeVisible();
  await inspector.getByRole("button", { name: "Apply This Model" }).click();
  await expect(
    inspector.getByRole("button", { name: "This Model is Currently Applied" }),
  ).toBeDisabled();
  await expect(
    list
      .getByRole("listitem")
      .filter({ hasText: "Candidate" })
      .getByText("Applied"),
  ).toBeVisible();
  await expect(
    list.getByRole("button", { name: "Delete Candidate", exact: true }),
  ).toHaveCount(0);
  await expect(
    inspector.getByRole("button", { name: "Delete Model", exact: true }),
  ).toHaveCount(0);
  await expect(
    list.getByRole("button", { name: "Delete Baseline", exact: true }),
  ).toBeEnabled();
  await list
    .getByRole("button", { name: "Delete Baseline", exact: true })
    .click();
  const dialog = page.getByRole("dialog", { name: "Delete Model" });
  await expect(dialog).toContainText(
    "Are you sure you want to delete Baseline? This will permanently remove the saved model file and cannot be undone.",
  );
  expect(
    requests.filter((request) => request.method === "DELETE"),
  ).toHaveLength(0);
  await dialog.getByRole("button", { name: "Cancel", exact: true }).click();
  await list.getByRole("button", { name: "Baseline", exact: true }).click();
  await inspector
    .getByRole("button", { name: "Delete Model", exact: true })
    .click();
  await dialog.getByRole("button", { name: "Yes, Delete Model" }).click();
  await expect(dialog).toHaveCount(0);
  await expect(
    list.getByRole("button", { name: "Baseline", exact: true }),
  ).toHaveCount(0);
  expect(
    requests
      .filter((request) => request.method === "DELETE")
      .map((request) => request.path),
  ).toEqual(["/api/ml/models/baseline"]);

  await section
    .getByLabel("Drop a .csv dataset here or choose a file")
    .setInputFiles({
      name: "average.csv",
      mimeType: "text/csv",
      buffer: Buffer.from("source,post_interpretation\nreal,Average\n"),
    });
  await section
    .getByRole("textbox", { name: "Custom model label (optional)" })
    .fill("Research candidate");
  await anchor.uncheck();
  await page.reload();
  await expect(anchor).not.toBeChecked();
  await expect(historical).toBeChecked();
  await expect(synthetic).toBeChecked();
  await expect(
    section.getByText("Selected dataset: average.csv"),
  ).toBeVisible();
  await expect(
    section.getByRole("textbox", { name: "Custom model label (optional)" }),
  ).toHaveValue("Research candidate");
  const train = section.getByRole("button", {
    name: "Train New Model",
    exact: true,
  });
  await train.click();
  const errorDialog = page.getByRole("dialog", {
    name: "Model Training Failed",
  });
  await expect(errorDialog.getByRole("alert").first()).toHaveText(
    singleClassDetail,
  );
  await errorDialog
    .getByRole("button", { name: "Enable 1,500 Synthetic Anchor" })
    .click();
  await expect(
    section.getByText("Selected dataset: average.csv"),
  ).toBeVisible();
  await expect(anchor).toBeChecked();
  await train.click();
  await page
    .getByRole("dialog", { name: "New Model Trained Successfully" })
    .getByRole("button", { name: "Keep Inactive", exact: true })
    .click();
  await expect(
    list.getByRole("button", { name: "Research candidate", exact: true }),
  ).toBeVisible();
  await expect(
    inspector.getByRole("button", { name: "Apply This Model" }),
  ).toBeEnabled();
  expect(
    requests.filter((request) =>
      request.path.startsWith("/api/ml/models/retrain"),
    ),
  ).toHaveLength(2);
  expect(
    requests.find((request) =>
      request.path.startsWith("/api/ml/models/retrain"),
    )?.body,
  ).toContain('name="model_name"\r\n\r\nResearch candidate');
  for (const width of info.project.name === "mobile" ? [320, 768] : [1280]) {
    await page.setViewportSize({ width, height: 900 });
    expect(
      await section.evaluate(
        (element) => element.getBoundingClientRect().right <= window.innerWidth,
      ),
    ).toBeTruthy();
    expect(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= window.innerWidth,
      ),
    ).toBeTruthy();
  }
  await section.screenshot({
    path: info.outputPath("prediction-model-configuration.png"),
  });
  await expectNoStoredCredentials(page);
  expect(errors).toEqual([]);
  expect(
    requests.filter((request) =>
      request.path.startsWith("/api/ml/dataset/preview"),
    ),
  ).toHaveLength(7);
});

for (const scenario of [
  {
    name: "single category",
    action: "train",
    status: 400,
    detail: singleClassDetail,
    expected: singleClassDetail,
  },
  {
    name: "oversized CSV",
    action: "train",
    status: 413,
    detail: "CSV exceeds the 5 MiB limit.",
    expected: "CSV exceeds the 5 MiB limit.",
  },
  {
    name: "invalid form",
    action: "train",
    status: 422,
    detail: [
      { msg: "include_synthetic_anchor: Input should be a valid boolean" },
    ],
    expected: "include_synthetic_anchor: Input should be a valid boolean",
  },
  {
    name: "export failure",
    action: "export",
    status: 422,
    detail: "Invalid base CSV. Check the allowed columns.",
    expected: "Invalid base CSV. Check the allowed columns.",
  },
  {
    name: "network failure",
    action: "train",
    status: 0,
    detail: "",
    expected: "Your draft is saved on this device. Reconnect and submit again.",
  },
]) {
  test(`retraining error modal: ${scenario.name}`, async ({ page }) => {
    const { requests, errors } = await setup(page);
    let attempts = 0;
    const path =
      scenario.action === "export"
        ? "/api/ml/dataset/export-updated"
        : "/api/ml/models/retrain";
    await page.route(
      `**${path}${scenario.action === "train" ? "?*" : ""}`,
      async (route) => {
        attempts += 1;
        if (!scenario.status) await route.abort("failed");
        else
          await route.fulfill({
            status: scenario.status,
            json: { message: "Generic error", detail: scenario.detail },
          });
      },
    );
    await page.goto("/super-admin/settings");
    const section = page.getByRole("region", {
      name: "Prediction Model Configuration",
      exact: true,
    });
    await section
      .getByLabel("Drop a .csv dataset here or choose a file")
      .setInputFiles({
        name: "average.csv",
        mimeType: "text/csv",
        buffer: Buffer.from("source,post_interpretation\nreal,Average\n"),
      });
    await section
      .getByRole("textbox", { name: "Custom model label (optional)" })
      .fill("Retained label");
    const anchor = section.getByRole("checkbox", { name: /Anchor with 1,500/ });
    await anchor.uncheck();
    await section
      .getByRole("button", {
        name:
          scenario.action === "export"
            ? "Add Students & Download Updated CSV"
            : "Train New Model",
        exact: true,
      })
      .click();
    const dialog = page.getByRole("dialog", { name: "Model Training Failed" });
    await expect(dialog).toBeVisible();
    await expect(dialog.getByRole("alert").first()).toHaveText(
      scenario.expected,
    );
    await expect(
      dialog.getByRole("button", { name: "Close", exact: true }),
    ).toBeFocused();
    if (scenario.status === 400) {
      await expect(dialog).toContainText("Tip: enable the synthetic anchor.");
      expect(
        await dialog
          .getByRole("button", { name: "Enable 1,500 Synthetic Anchor" })
          .evaluate((element) => element.scrollWidth <= element.clientWidth),
      ).toBeTruthy();
      await dialog
        .getByRole("button", { name: "Enable 1,500 Synthetic Anchor" })
        .click();
      await expect(anchor).toBeChecked();
      expect(attempts).toBe(1);
      expect(
        requests.filter((request) =>
          request.path.startsWith("/api/ml/models/retrain"),
        ),
      ).toHaveLength(0);
    } else {
      await expect(
        dialog.getByRole("button", { name: "Enable 1,500 Synthetic Anchor" }),
      ).toHaveCount(0);
      await dialog.getByRole("button", { name: "Close", exact: true }).click();
    }
    await expect(dialog).toHaveCount(0);
    await page.reload();
    expect(attempts).toBe(1);
    await expect(
      section.getByText("Selected dataset: average.csv"),
    ).toBeVisible();
    await expect(
      section.getByRole("textbox", { name: "Custom model label (optional)" }),
    ).toHaveValue("Retained label");
    if (scenario.status === 400) await expect(anchor).toBeChecked();
    await expectNoStoredCredentials(page);
    expect(errors).toEqual([]);
  });
}

for (const action of [
  "Keep Inactive",
  "Apply This Model Now",
  "activation error",
]) {
  test(`retraining success modal: ${action}`, async ({ page }) => {
    const { requests, errors } = await setup(page);
    if (action === "activation error") {
      await page.route("**/api/ml/models/trained/activate", (route) =>
        route.fulfill({
          status: 400,
          json: {
            message: "Generic error",
            detail:
              "Model artifact is unavailable; the applied model was preserved.",
          },
        }),
      );
    }
    await page.goto("/super-admin/settings");
    const section = page.getByRole("region", {
      name: "Prediction Model Configuration",
      exact: true,
    });
    await section
      .getByLabel("Drop a .csv dataset here or choose a file")
      .setInputFiles({
        name: "research.csv",
        mimeType: "text/csv",
        buffer: Buffer.from("source,post_interpretation\nreal,Average\n"),
      });
    await section
      .getByRole("button", { name: "Train New Model", exact: true })
      .click();
    const dialog = page.getByRole("dialog", {
      name: "New Model Trained Successfully",
    });
    await expect(dialog).toBeVisible();
    for (const text of [
      "Research candidate",
      "Real student records",
      "401",
      "Synthetic anchor records",
      "1,500",
      "Overall OOF Accuracy",
      "91.00%",
      "Macro F1",
      "0.8800",
      "Real-Student Accuracy",
      "85.00%",
      "Live predictions remain unchanged until you apply it.",
    ]) {
      await expect(
        dialog.getByText(text, {
          exact:
            text !== "Live predictions remain unchanged until you apply it.",
        }),
      ).toBeVisible();
    }
    const modelHeader = dialog.getByRole("group", {
      name: "Trained model summary",
    });
    await expect(
      modelHeader.getByText("Research candidate", { exact: true }),
    ).toBeVisible();
    await expect(
      modelHeader.getByText("Inactive", { exact: true }),
    ).toBeVisible();
    const title = dialog.getByRole("heading", {
      name: "New Model Trained Successfully",
    });
    const badge = title
      .locator('[aria-hidden="true"]')
      .filter({ has: page.locator("svg") });
    await expect(badge).toHaveCSS("background-color", "rgb(220, 252, 231)");
    await expect(badge).toHaveCSS("color", "rgb(22, 163, 74)");
    await expect(badge).toHaveCSS("border-radius", "50%");
    const badgeBounds = await badge.boundingBox();
    const titleBounds = await title
      .getByText("New Model Trained Successfully", { exact: true })
      .boundingBox();
    expect(
      badgeBounds &&
        titleBounds &&
        badgeBounds.x + badgeBounds.width <= titleBounds.x,
    ).toBeTruthy();
    const headerBounds = await modelHeader.boundingBox();
    const metricsBounds = await dialog.locator("dl").boundingBox();
    expect(
      headerBounds &&
        metricsBounds &&
        headerBounds.y + headerBounds.height <= metricsBounds.y,
    ).toBeTruthy();
    expect(
      requests.filter((request) => request.path.endsWith("/activate")),
    ).toHaveLength(0);
    expect(
      await dialog.evaluate(
        (element) => element.getBoundingClientRect().right <= window.innerWidth,
      ),
    ).toBeTruthy();
    await dialog
      .getByRole("button", {
        name: action === "activation error" ? "Apply This Model Now" : action,
        exact: true,
      })
      .click();
    await expect(dialog).toHaveCount(0);
    const inspector = section.getByRole("region", {
      name: "Model details inspector",
    });
    await expect(
      inspector.getByRole("heading", {
        name: "Research candidate",
        exact: true,
      }),
    ).toBeVisible();
    if (action === "activation error") {
      const errorDialog = page.getByRole("dialog", {
        name: "Model Training Failed",
      });
      await expect(errorDialog.getByRole("alert")).toHaveText(
        "Model artifact is unavailable; the applied model was preserved.",
      );
      await errorDialog
        .getByRole("button", { name: "Close", exact: true })
        .click();
    } else if (action === "Apply This Model Now") {
      await expect(
        inspector.getByRole("button", {
          name: "This Model is Currently Applied",
        }),
      ).toBeDisabled();
      expect(
        requests
          .filter((request) => request.path.endsWith("/activate"))
          .map((request) => request.path),
      ).toEqual(["/api/ml/models/trained/activate"]);
    } else {
      await expect(
        inspector.getByRole("button", { name: "Apply This Model" }),
      ).toBeEnabled();
      expect(
        requests.filter((request) => request.path.endsWith("/activate")),
      ).toHaveLength(0);
    }
    await expect(
      section.getByText("Selected dataset: research.csv"),
    ).toBeVisible();
    await expectNoStoredCredentials(page);
    expect(errors).toEqual([]);
  });
}

test("duplicate custom model labels block training only while idle", async ({
  page,
}) => {
  const { requests, errors } = await setup(page);
  const duplicateMessage =
    "A saved model with this name already exists. Enter a different label or leave blank.";
  let currentJob: TrainingJob | null = null;
  let includeNewModel = false;
  let finishUpload = () => {};
  const upload = new Promise<void>((resolve) => {
    finishUpload = resolve;
  });
  await page.route("**/api/ml/models/retrain?*", async (route) => {
    await upload;
    currentJob = trainingJob({
      state: "running",
      stage: "Training",
      percentage: 10,
    });
    await route.fulfill({ status: 202, json: currentJob });
  });
  await page.route("**/api/ml/models/training-jobs/current", (route) =>
    route.fulfill({ json: currentJob }),
  );
  await page.route("**/api/ml/models", (route) =>
    route.fulfill({
      json: [
        model("baseline", true),
        model("candidate"),
        ...(includeNewModel
          ? [{ ...model("trained"), model_name: "Unique label" }]
          : []),
      ],
    }),
  );
  await page.goto("/chairman/settings");
  const section = page.getByRole("region", {
    name: "Prediction Model Configuration",
    exact: true,
  });
  const label = section.getByRole("textbox", {
    name: "Custom model label (optional)",
  });
  const train = section.getByRole("button", {
    name: "Train New Model",
    exact: true,
  });
  await expect(
    section.getByRole("button", { name: "Candidate", exact: true }),
  ).toBeVisible();
  await section
    .getByLabel("Drop a .csv dataset here or choose a file")
    .setInputFiles({
      name: "research.csv",
      mimeType: "text/csv",
      buffer: Buffer.from("source,post_interpretation\nreal,Average\n"),
    });
  for (const value of ["Baseline", "  bAsElInE  ", "CANDIDATE"]) {
    await label.fill(value);
    await expect(label).toHaveAttribute("aria-invalid", "true");
    await expect(section.getByText(duplicateMessage)).toBeVisible();
    await expect(train).toBeDisabled();
    await label.press("Enter");
  }
  expect(
    requests.filter((request) =>
      request.path.startsWith("/api/ml/models/retrain"),
    ),
  ).toHaveLength(0);
  for (const value of ["", "   ", "Unique label"]) {
    await label.fill(value);
    await expect(label).toHaveAttribute("aria-invalid", "false");
    await expect(section.getByText(duplicateMessage)).toHaveCount(0);
    await expect(train).toBeEnabled();
  }
  await train.click();
  await expect(
    section.getByRole("button", { name: "Submitting…", exact: true }),
  ).toBeDisabled();
  await expect(label).toHaveAttribute("aria-invalid", "false");
  await expect(section.getByText(duplicateMessage)).toHaveCount(0);
  finishUpload();
  await expect(section.getByRole("status")).toContainText("Training: 10%");
  includeNewModel = true;
  await section
    .getByRole("button", { name: "Refresh models", exact: true })
    .click();
  await expect(
    section.getByRole("button", { name: "Unique label", exact: true }),
  ).toBeVisible();
  await expect(label).toHaveAttribute("aria-invalid", "false");
  await expect(section.getByText(duplicateMessage)).toHaveCount(0);
  await expect(train).toBeDisabled();
  currentJob = null;
  await page.reload();
  await expect(label).toHaveValue("Unique label");
  await expect(label).toHaveAttribute("aria-invalid", "true");
  await expect(train).toBeDisabled();
  await label.clear();
  await expect(train).toBeEnabled();
  await expectNoStoredCredentials(page);
  expect(errors).toEqual([]);
});

test("teacher ML insights loads cleanly", async ({ page }) => {
  const { errors } = await setup(page, teacher);
  await page.goto("/teacher/ml-insights");
  await expect(
    page.getByRole("heading", {
      name: "Early Performance ML Insights & Prescription Guides",
    }),
  ).toBeVisible();
  await expect(
    page.getByRole("tab", { name: "Student Evaluation" }),
  ).toBeVisible();
  await expect(
    page.getByText("No active learners in this section yet."),
  ).toBeVisible();
  await expectNoStoredCredentials(page);
  expect(errors).toEqual([]);
});

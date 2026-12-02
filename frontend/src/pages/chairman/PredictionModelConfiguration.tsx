import { useEffect, useRef, useState } from "react";
import axios from "axios";
import CloudUploadOutlined from "@mui/icons-material/CloudUploadOutlined";
import DescriptionOutlined from "@mui/icons-material/DescriptionOutlined";
import Check from "@mui/icons-material/Check";
import {
  Alert,
  Box,
  Checkbox,
  Chip,
  CircularProgress,
  DialogTitle,
  FormControlLabel,
  LinearProgress,
  Stack,
  Table,
  TableBody,
  TableCell,
  TableContainer,
  TableHead,
  TableFooter,
  TableRow,
  TextField,
} from "@mui/material";
import API, { errorMessage } from "../../services/api";
import { useDurableForm } from "../../utils/drafts";
import { useDurableFile } from "../../utils/fileDrafts";
import { Button, Modal } from "../../components/chairman/ui";

const categories = [
  "Delay",
  "Slight Delay",
  "Average",
  "Slight Advance",
  "Highly Advance",
] as const;
type Category = (typeof categories)[number];
interface CategoryCounts {
  new_db_real_count: number;
  historical_real_count: number;
  synthetic_count: number;
  real_count: number;
  total_rows: number;
}
export interface DatasetSummary {
  historical_401_available: boolean;
  historical_401_notice: string | null;
  new_db_real_count: number;
  historical_real_count: number;
  synthetic_count: number;
  total_rows: number;
  skipped_incomplete_count: number;
  skipped_duplicate_count: number;
  category_counts: Record<Category, CategoryCounts>;
  missing_categories: Category[];
  single_class_warning: boolean;
}
interface DatasetExport {
  summary: DatasetSummary;
  filename: "ames_eccd_training_dataset.csv";
  csv_content: string;
}
export interface RegisteredModel {
  model_id: string;
  model_name: string;
  model_file: string;
  created_at: string;
  is_active: boolean;
  real_count: number;
  synthetic_count: number;
  class_distribution: Record<Category, number>;
  metrics: {
    overall_oof_accuracy: number;
    macro_f1: number;
    weighted_f1: number;
    real_student_accuracy: number | null;
    per_class: Record<
      Category,
      { precision: number; recall: number; f1: number; support: number }
    >;
    calibration: { brier_score: number; log_loss: number; ece_10_bins: number };
  };
}
interface ConfigurationDraft {
  include_historical_401: boolean;
  include_synthetic_1500: boolean;
  include_synthetic_anchor: boolean;
  model_name: string;
}
const isOriginalBaseline = (model: RegisteredModel): boolean =>
  model.model_id === "hybrid_1901_5class" ||
  model.model_name === "Original Hybrid 1901 Five-Class Random Forest";

export interface TrainingJob {
  job_id: string;
  state: "queued" | "running" | "succeeded" | "failed" | "interrupted";
  stage: string;
  percentage: number;
  created_at: string;
  started_at: string | null;
  finished_at: string | null;
  heartbeat_at: string;
  model_id: string | null;
  error_message: string | null;
}
const percent = (value: number | null) =>
  value === null
    ? "Not available (no real rows)"
    : `${(value * 100).toFixed(2)}%`;

export default function PredictionModelConfiguration() {
  const { values, change } = useDurableForm<ConfigurationDraft>(
    "chairman_prediction_model",
    {
      include_historical_401: true,
      include_synthetic_1500: true,
      include_synthetic_anchor: true,
      model_name: "",
    },
  );
  const dataset = useDurableFile("chairman_prediction_dataset");
  const fileInput = useRef<HTMLInputElement>(null);
  const [preview, setPreview] = useState<DatasetSummary | null>(null);
  const [previewError, setPreviewError] = useState<string>("");
  const [previewLoading, setPreviewLoading] = useState<boolean>(true);
  const [previewRefresh, setPreviewRefresh] = useState<number>(0);
  const [exportSummary, setExportSummary] = useState<DatasetSummary | null>(
    null,
  );
  const [models, setModels] = useState<RegisteredModel[]>([]);
  const [modelsLoading, setModelsLoading] = useState<boolean>(true);
  const [modelsError, setModelsError] = useState<string>("");
  const [modelsRefresh, setModelsRefresh] = useState<number>(0);
  const [selectedId, setSelectedId] = useState<string>("");
  const [deleteId, setDeleteId] = useState<string | null>(null);
  const [busy, setBusy] = useState<
    "export" | "train" | "activate" | "delete" | null
  >(null);
  const processing = useRef<boolean>(false);
  const [error, setError] = useState<string>("");
  const [message, setMessage] = useState<string>("");
  const [trainedModel, setTrainedModel] = useState<RegisteredModel | null>(
    null,
  );
  const [job, setJob] = useState<TrainingJob | null>(null);
  const [jobRefresh, setJobRefresh] = useState<number>(0);
  const [jobUnavailable, setJobUnavailable] = useState<boolean>(
    !navigator.onLine,
  );
  const [clock, setClock] = useState<number>(() => Date.now());
  const notifiedJob = useRef<string>("");
  const trainingActive = job?.state === "queued" || job?.state === "running";
  const controlsDisabled = busy !== null || trainingActive;
  const normalizedLabel = values.model_name.trim().toLowerCase();
  const duplicateLabel =
    busy !== "train" &&
    !trainingActive &&
    normalizedLabel !== "" &&
    models.some(
      (model) => model.model_name.trim().toLowerCase() === normalizedLabel,
    );

  useEffect(() => {
    const controller = new AbortController();
    let pending = false;
    let watching = true;
    const check = async () => {
      if (!navigator.onLine) {
        setJobUnavailable(true);
        return;
      }
      if (document.visibilityState !== "visible" || pending || !watching)
        return;
      pending = true;
      setClock(Date.now());
      try {
        const { data } = await API.get<TrainingJob | null>(
          "/api/ml/models/training-jobs/current",
          { signal: controller.signal },
        );
        if (controller.signal.aborted) return;
        setJob(data);
        setJobUnavailable(false);
        if (!data) {
          watching = false;
        } else if (data.state === "succeeded" && data.model_id) {
          const listing = await API.get<RegisteredModel[]>("/api/ml/models", {
            signal: controller.signal,
          });
          if (controller.signal.aborted) return;
          setModels(listing.data);
          const candidate = listing.data.find(
            (entry) => entry.model_id === data.model_id,
          );
          if (candidate && notifiedJob.current !== data.job_id) {
            notifiedJob.current = data.job_id;
            setSelectedId(candidate.model_id);
            if (!candidate.is_active) setTrainedModel(candidate);
          }
          watching = false;
        } else if (data.state === "failed" || data.state === "interrupted") {
          if (notifiedJob.current !== data.job_id) {
            notifiedJob.current = data.job_id;
            setError(
              data.error_message ||
                "Training could not complete. Submit again manually.",
            );
          }
          watching = false;
        }
      } catch {
        if (!controller.signal.aborted) setJobUnavailable(true);
      } finally {
        pending = false;
      }
    };
    const wake = () => {
      watching = true;
      void check();
    };
    const offline = () => setJobUnavailable(true);
    void check();
    const timer = window.setInterval(() => void check(), 5000);
    window.addEventListener("online", wake);
    window.addEventListener("offline", offline);
    document.addEventListener("visibilitychange", wake);
    return () => {
      controller.abort();
      window.clearInterval(timer);
      window.removeEventListener("online", wake);
      window.removeEventListener("offline", offline);
      document.removeEventListener("visibilitychange", wake);
    };
  }, [jobRefresh]);
  const singleClassError =
    /single[- ]class|100% Average|only '.+' outcomes \(1 category\)|at least (?:two|2) categories|requires (?:examples across )?multiple categories/i.test(
      error,
    );
  const historicalUnavailable = preview?.historical_401_available === false;
  const includeHistorical401 =
    values.include_historical_401 && !historicalUnavailable;

  useEffect(() => {
    const controller = new AbortController();
    setPreviewLoading(true);
    setPreviewError("");
    API.get<DatasetSummary>("/api/ml/dataset/preview", {
      params: {
        include_historical_401: includeHistorical401,
        include_synthetic_1500: values.include_synthetic_1500,
      },
      signal: controller.signal,
    })
      .then(({ data }) => {
        if (!controller.signal.aborted) setPreview(data);
      })
      .catch((err: unknown) => {
        if (!controller.signal.aborted) setPreviewError(errorMessage(err));
      })
      .finally(() => {
        if (!controller.signal.aborted) setPreviewLoading(false);
      });
    return () => controller.abort();
  }, [includeHistorical401, values.include_synthetic_1500, previewRefresh]);

  useEffect(() => {
    const controller = new AbortController();
    setModelsLoading(true);
    setModelsError("");
    API.get<RegisteredModel[]>("/api/ml/models", { signal: controller.signal })
      .then(({ data }) => {
        if (!controller.signal.aborted) setModels(data);
      })
      .catch((err: unknown) => {
        if (!controller.signal.aborted) setModelsError(errorMessage(err));
      })
      .finally(() => {
        if (!controller.signal.aborted) setModelsLoading(false);
      });
    return () => controller.abort();
  }, [modelsRefresh]);

  const selected =
    models.find((model) => model.model_id === selectedId) ||
    models.find((model) => model.is_active) ||
    models[0];
  const deleting = models.find(
    (model) =>
      model.model_id === deleteId &&
      !model.is_active &&
      !isOriginalBaseline(model),
  );
  const registryDisabled =
    controlsDisabled || modelsLoading || Boolean(modelsError);

  const run = async (action: NonNullable<typeof busy>) => {
    if (processing.current || trainingActive) return;
    if (action === "train" && duplicateLabel) return;
    if (!navigator.onLine) {
      setTrainedModel(null);
      setError(
        "Your draft is saved on this device. Reconnect and submit again.",
      );
      return;
    }
    processing.current = true;
    setBusy(action);
    setError("");
    setMessage("");
    try {
      if (action === "export") {
        setExportSummary(null);
        const { data } = await API.post<DatasetExport>(
          "/api/ml/dataset/export-updated",
          {
            include_historical_401: includeHistorical401,
            include_synthetic_1500: values.include_synthetic_1500,
          },
          { timeout: 120000 },
        );
        const url = URL.createObjectURL(
          new Blob([data.csv_content], { type: "text/csv;charset=utf-8" }),
        );
        const link = document.createElement("a");
        link.href = url;
        link.download = data.filename;
        link.click();
        window.setTimeout(() => URL.revokeObjectURL(url), 1000);
        setExportSummary(data.summary);
        setPreviewRefresh((value) => value + 1);
      } else if (action === "train") {
        if (!dataset.file) throw new Error("Choose a .csv dataset first.");
        const form = new FormData();
        form.append("file", dataset.file);
        if (values.model_name.trim())
          form.append("model_name", values.model_name.trim());
        form.append(
          "include_synthetic_anchor",
          String(values.include_synthetic_anchor),
        );
        const { data } = await API.post<TrainingJob>(
          "/api/ml/models/retrain",
          form,
          { params: { background: true } },
        );
        setJob(data);
        setJobUnavailable(!navigator.onLine);
        setJobRefresh((value) => value + 1);
      } else if (action === "activate") {
        const target = trainedModel || selected;
        if (!target || target.is_active || registryDisabled) return;
        const { data } = await API.post<RegisteredModel>(
          `/api/ml/models/${encodeURIComponent(target.model_id)}/activate`,
        );
        setModels((current) =>
          current.map((model) =>
            model.model_id === data.model_id
              ? data
              : { ...model, is_active: false },
          ),
        );
        setModelsRefresh((value) => value + 1);
        setSelectedId(data.model_id);
        setTrainedModel(null);
        setMessage(`${data.model_name} is now applied.`);
      } else {
        if (!deleting || registryDisabled) return;
        await API.delete(
          `/api/ml/models/${encodeURIComponent(deleting.model_id)}`,
        );
        setModels((current) =>
          current.filter((model) => model.model_id !== deleting.model_id),
        );
        setDeleteId(null);
        setModelsRefresh((value) => value + 1);
        setMessage(`${deleting.model_name} was deleted.`);
      }
    } catch (err) {
      const detail = axios.isAxiosError<{ detail?: unknown }>(err)
        ? err.response?.data?.detail
        : undefined;
      setError(
        typeof detail === "string" && detail.trim()
          ? detail
          : errorMessage(err),
      );
      setTrainedModel(null);
      if (action === "train") setJobRefresh((value) => value + 1);
      if (action === "activate" || action === "delete")
        setModelsRefresh((value) => value + 1);
    } finally {
      processing.current = false;
      setBusy(null);
    }
  };
  const chooseDataset = (file: File | undefined) => {
    if (!file) return;
    if (
      !file.name.toLowerCase().endsWith(".csv") ||
      file.size > 5 * 1024 * 1024
    ) {
      setError(
        "Choose a .csv dataset no larger than 5 MiB. Your previous selection has been kept.",
      );
      return;
    }
    setError("");
    dataset.choose(file);
  };

  return (
    <Stack
      component="section"
      aria-labelledby="prediction-configuration-title"
      className="chairman-settings-section"
      sx={{ minWidth: 0, gap: 3 }}
    >
      <Box>
        <h2
          id="prediction-configuration-title"
          className="chairman-section-title mb-1"
        >
          Prediction Model Configuration
        </h2>
        <p className="text-sm text-gray-500">
          Prepare a private research dataset, compare saved models, and choose
          the model used for predictions.
        </p>
      </Box>
      {message && <Alert severity="success">{message}</Alert>}
      <Stack className="chairman-card" sx={{ minWidth: 0, gap: 3 }}>
        <Stack sx={{ gap: 1.5, alignItems: "flex-start" }}>
          <Chip
            label="Step 1 · Dataset Preparation"
            size="small"
            sx={{ bgcolor: "#eff6ff", color: "#1e40af", fontWeight: 600 }}
          />
          <h3 className="text-lg font-semibold">
            Student Data Encoding &amp; Configurable Dataset Export
          </h3>
          <p className="text-sm leading-relaxed text-gray-600">
            Export completed PRE + POST research records, skipping incomplete
            assessments and keeping official records unchanged.
          </p>
          <Stack direction="row" sx={{ gap: 1, flexWrap: "wrap" }}>
            {["Zero PII", "7 Official DepEd Domains", "Auto-Deduplicated"].map(
              (label) => (
                <Chip
                  key={label}
                  label={label}
                  size="small"
                  sx={{
                    bgcolor: "#f1f5f9",
                    color: "#475569",
                    fontSize: "0.75rem",
                  }}
                />
              ),
            )}
          </Stack>
        </Stack>
        <Stack>
          <FormControlLabel
            control={
              <Checkbox
                checked={includeHistorical401}
                disabled={busy === "export" || historicalUnavailable}
                onChange={(_, checked) =>
                  change({ ...values, include_historical_401: checked })
                }
              />
            }
            label="Include 401 historical real student records"
          />
          {historicalUnavailable && (
            <Box sx={{ color: "text.secondary", fontSize: "0.75rem", mb: 1 }}>
              <p>Stored offline for data privacy</p>
              <p>{preview.historical_401_notice}</p>
            </Box>
          )}
          <FormControlLabel
            control={
              <Checkbox
                checked={values.include_synthetic_1500}
                disabled={busy === "export"}
                onChange={(_, checked) =>
                  change({ ...values, include_synthetic_1500: checked })
                }
              />
            }
            label="Include 1,500 DepEd-norm synthetic records (300 per category for 5-class coverage)"
          />
        </Stack>
        {previewError && (
          <Alert
            severity="error"
            action={
              <Button
                variant="text"
                onClick={() => setPreviewRefresh((value) => value + 1)}
              >
                Retry preview
              </Button>
            }
          >
            {previewError}
          </Alert>
        )}
        {previewLoading && (
          <Stack
            direction="row"
            role="status"
            sx={{ gap: 1, alignItems: "center" }}
          >
            <CircularProgress size={18} />
            Refreshing dataset preview…
          </Stack>
        )}
        {!previewLoading && !previewError && preview && (
          <>
            {(preview.single_class_warning ||
              preview.missing_categories.length > 0) && (
              <Alert
                severity={preview.single_class_warning ? "error" : "warning"}
              >
                <strong>
                  {preview.single_class_warning
                    ? "Single-class dataset. "
                    : "Missing category coverage. "}
                </strong>
                Retraining on 100% Average records will fail validation; a
                single-class model would predict Average only. Keep the 1,500
                synthetic records included for five-class coverage.
                {preview.missing_categories.length > 0 &&
                  ` Missing categories: ${preview.missing_categories.join(", ")}.`}
              </Alert>
            )}
            <TableContainer
              tabIndex={0}
              role="region"
              aria-label="Dataset category counts"
              sx={{ borderRadius: 3 }}
            >
              <Table
                size="small"
                aria-label="Live 5-Category Count Table"
                sx={{
                  "& th, & td": { borderBottom: "1px solid #e2e8f0", py: 1.5 },
                  "& td": { fontVariantNumeric: "tabular-nums" },
                  "& thead": { bgcolor: "#f8fafc" },
                }}
              >
                <TableHead>
                  <TableRow>
                    {[
                      "Category",
                      "New System Students",
                      "401 Historical Real",
                      "1,500 Synthetic",
                      "Total Exported Rows",
                    ].map((label, index) => (
                      <TableCell
                        key={label}
                        align={index ? "right" : "left"}
                        sx={{ fontWeight: 600 }}
                      >
                        {label}
                      </TableCell>
                    ))}
                  </TableRow>
                </TableHead>
                <TableBody>
                  {categories.map((category) => (
                    <TableRow key={category} hover>
                      <TableCell component="th" scope="row">
                        {category}
                      </TableCell>
                      <TableCell align="right">
                        {preview.category_counts[category].new_db_real_count}
                      </TableCell>
                      <TableCell align="right">
                        {
                          preview.category_counts[category]
                            .historical_real_count
                        }
                      </TableCell>
                      <TableCell align="right">
                        {preview.category_counts[category].synthetic_count}
                      </TableCell>
                      <TableCell align="right">
                        {preview.category_counts[category].total_rows}
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
                <TableFooter>
                  <TableRow
                    sx={{
                      bgcolor: "#eff6ff",
                      "& th, & td": {
                        color: "#1e3a8a",
                        fontSize: "0.875rem",
                        fontWeight: 600,
                        borderBottom: 0,
                      },
                    }}
                  >
                    <TableCell component="th" scope="row">
                      Total
                    </TableCell>
                    {[
                      preview.new_db_real_count,
                      preview.historical_real_count,
                      preview.synthetic_count,
                      preview.total_rows,
                    ].map((count, index) => (
                      <TableCell
                        key={index}
                        align="right"
                        sx={{ fontWeight: 600 }}
                      >
                        {count}
                      </TableCell>
                    ))}
                  </TableRow>
                </TableFooter>
              </Table>
            </TableContainer>
            <p className="text-sm text-gray-500">
              Skipped incomplete: {preview.skipped_incomplete_count} · Skipped
              duplicates: {preview.skipped_duplicate_count}
            </p>
          </>
        )}
        <Box>
          <Button
            disabled={
              controlsDisabled || previewLoading || Boolean(previewError)
            }
            onClick={() => void run("export")}
            startIcon={
              busy === "export" ? (
                <CircularProgress size={16} color="inherit" />
              ) : undefined
            }
          >
            {busy === "export"
              ? "Preparing CSV…"
              : "Add Students & Download Updated CSV"}
          </Button>
          <p className="mt-2 text-xs text-gray-500">
            No names, LRNs, or birthdates are exported; private learner hashes
            and research features remain sensitive and are for authorized
            researchers only.
          </p>
        </Box>
        {exportSummary && (
          <Alert severity="success">
            CSV download prepared: {exportSummary.total_rows} rows (
            {exportSummary.new_db_real_count} new system students,{" "}
            {exportSummary.historical_real_count} historical real,{" "}
            {exportSummary.synthetic_count} synthetic). Skipped incomplete:{" "}
            {exportSummary.skipped_incomplete_count}; duplicates:{" "}
            {exportSummary.skipped_duplicate_count}.
          </Alert>
        )}
      </Stack>
      <Stack className="chairman-card" sx={{ minWidth: 0, gap: 3 }}>
        <Stack sx={{ gap: 1.5, alignItems: "flex-start" }}>
          <Chip
            label="Step 2 · Model Lifecycle"
            size="small"
            sx={{ bgcolor: "#eff6ff", color: "#1e40af", fontWeight: 600 }}
          />
          <h3 className="text-lg font-semibold">
            Model Training &amp; Version Registry
          </h3>
        </Stack>
        <Box
          onDragOver={(event) => event.preventDefault()}
          onDrop={(event) => {
            event.preventDefault();
            if (!busy) chooseDataset(event.dataTransfer.files[0]);
          }}
          sx={{
            position: "relative",
            p: { xs: 2, sm: 3 },
            borderRadius: 3,
            bgcolor: "#f8fafc",
            border: "2px dashed #cbd5e1",
            overflowWrap: "anywhere",
            transition: "background-color 150ms, border-color 150ms",
            "&:hover": busy
              ? {}
              : { bgcolor: "#eff6ff", borderColor: "#93c5fd" },
            "&:focus-within": {
              outline: "2px solid #2563eb",
              outlineOffset: 3,
            },
          }}
        >
          <input
            ref={fileInput}
            id="model-dataset-upload"
            type="file"
            aria-label="Drop a .csv dataset here or choose a file"
            accept=".csv,text/csv"
            disabled={controlsDisabled}
            onChange={(event) => {
              chooseDataset(event.target.files?.[0]);
              event.target.value = "";
            }}
            className="hidden"
          />
          <Box
            component="button"
            type="button"
            aria-label={
              dataset.file
                ? "Replace selected CSV file"
                : "Drag and drop your encoded .csv file here, or click to browse"
            }
            aria-describedby="model-dataset-format"
            disabled={controlsDisabled}
            onClick={() => fileInput.current?.click()}
            sx={{
              position: "absolute",
              inset: 0,
              width: "100%",
              borderRadius: "inherit",
              cursor: busy ? "default" : "pointer",
              "&:focus-visible": { outline: "none" },
            }}
          />
          {dataset.file ? (
            <Stack
              direction={{ xs: "column", sm: "row" }}
              sx={{
                gap: 2,
                alignItems: { xs: "stretch", sm: "center" },
                p: 2,
                borderRadius: 3,
                bgcolor: "white",
                boxShadow: "0 2px 8px #0f172a08",
                pointerEvents: "none",
              }}
            >
              <Stack
                direction="row"
                sx={{ gap: 1.5, alignItems: "center", flex: 1, minWidth: 0 }}
              >
                <DescriptionOutlined
                  sx={{ color: "#2563eb", fontSize: "2rem" }}
                />
                <Box sx={{ minWidth: 0 }}>
                  <p className="text-sm font-semibold">
                    Selected dataset: {dataset.file.name}
                  </p>
                  <p className="text-xs text-gray-500">
                    CSV ·{" "}
                    {dataset.file.size >= 1024 * 1024
                      ? `${(dataset.file.size / (1024 * 1024)).toFixed(2)} MB`
                      : `${(dataset.file.size / 1024).toFixed(1)} KB`}
                  </p>
                </Box>
              </Stack>
              <Button
                small
                variant="secondary"
                disabled={controlsDisabled}
                className="relative pointer-events-auto self-end sm:self-auto"
                onClick={() => {
                  void dataset
                    .confirm(dataset.revision.current)
                    .catch(() =>
                      setError(
                        "The selected file could not be removed. Please try again.",
                      ),
                    );
                }}
              >
                Remove
              </Button>
            </Stack>
          ) : (
            <Stack
              sx={{
                gap: 1,
                alignItems: "center",
                textAlign: "center",
                pointerEvents: "none",
              }}
            >
              <CloudUploadOutlined
                sx={{ color: "#64748b", fontSize: "2.5rem" }}
              />
              <p className="text-sm font-semibold">
                Drag and drop your encoded .csv file here, or click to browse
              </p>
            </Stack>
          )}
          <p
            id="model-dataset-format"
            className="mt-3 text-center text-xs text-gray-500"
          >
            UTF-8 CSV · Max 5 MiB
          </p>
        </Box>
        <p className="text-xs text-gray-500">
          Your selected file and inputs stay saved on this device. Submission is
          manual.
        </p>
        <TextField
          label="Custom model label (optional)"
          value={values.model_name}
          slotProps={{ htmlInput: { maxLength: 120 } }}
          size="small"
          disabled={controlsDisabled}
          error={duplicateLabel}
          helperText={
            duplicateLabel
              ? "A saved model with this name already exists. Enter a different label or leave blank."
              : undefined
          }
          onChange={(event) =>
            change({ ...values, model_name: event.target.value })
          }
          sx={{ "& .MuiOutlinedInput-root": { borderRadius: 3 } }}
        />
        <FormControlLabel
          control={
            <Checkbox
              checked={values.include_synthetic_anchor}
              disabled={controlsDisabled}
              onChange={(_, checked) =>
                change({ ...values, include_synthetic_anchor: checked })
              }
            />
          }
          label="Anchor with 1,500 DepEd-norm synthetic records if not already in CSV (Recommended)"
        />
        <Stack
          direction={{ xs: "column", md: "row" }}
          sx={{ gap: 2, alignItems: { md: "center" } }}
        >
          <Button
            disabled={!dataset.file || controlsDisabled || duplicateLabel}
            onClick={() => void run("train")}
            startIcon={
              busy === "train" ? (
                <CircularProgress size={16} color="inherit" />
              ) : undefined
            }
          >
            {busy === "train" ? "Submitting…" : "Train New Model"}
          </Button>
          {(job || jobUnavailable) && (
            <Stack sx={{ gap: 1, flex: 1, minWidth: 0 }}>
              <p role="status" className="text-sm text-gray-500">
                {jobUnavailable
                  ? "Progress unavailable; reconnect to check"
                  : `Training: ${job?.percentage}% · ${job?.stage}`}
                {job && (
                  <>
                    {" "}
                    ·{" "}
                    {Math.floor(
                      Math.max(
                        0,
                        (job.finished_at
                          ? Date.parse(job.finished_at)
                          : clock) - Date.parse(job.created_at),
                      ) / 60000,
                    )}
                    m elapsed
                  </>
                )}
              </p>
              {job && (
                <LinearProgress
                  variant="determinate"
                  value={job.percentage}
                  aria-label="Model training progress"
                  sx={{ borderRadius: 3 }}
                />
              )}
            </Stack>
          )}
        </Stack>
        {trainingActive && (
          <p className="text-sm text-gray-500">
            Training continues after you leave this page. The applied model
            stays in use until you apply a saved candidate.
          </p>
        )}
        <p className="text-xs text-gray-500">
          Research measurements support instructional planning; they are not
          clinical confidence or external validation.
        </p>
        <Stack
          direction={{ xs: "column", lg: "row" }}
          sx={{ minWidth: 0, gap: 3 }}
        >
          <Stack sx={{ flex: 1, minWidth: 0, gap: 2 }}>
            <Stack
              direction="row"
              sx={{
                alignItems: "center",
                justifyContent: "space-between",
                gap: 1,
              }}
            >
              <h4 className="font-semibold">Saved Models</h4>
              <Button
                variant="text"
                disabled={busy !== null || modelsLoading}
                onClick={() => setModelsRefresh((value) => value + 1)}
              >
                Refresh models
              </Button>
            </Stack>
            {modelsLoading && <p role="status">Loading saved models…</p>}
            {modelsError && <Alert severity="error">{modelsError}</Alert>}
            {!modelsLoading && !modelsError && models.length === 0 && (
              <p className="text-sm text-gray-500">
                No saved models. Train a new model to get started.
              </p>
            )}
            <Stack component="ul" sx={{ gap: 1 }} aria-label="Saved models">
              {models.map((model) => (
                <Stack
                  component="li"
                  key={model.model_id}
                  direction="row"
                  sx={{
                    alignItems: "center",
                    gap: 1,
                    p: 1.5,
                    borderRadius: 3,
                    bgcolor:
                      selected?.model_id === model.model_id
                        ? "#eff6ff"
                        : "#f8fafc",
                    flexWrap: "wrap",
                  }}
                >
                  <button
                    type="button"
                    aria-pressed={selected?.model_id === model.model_id}
                    onClick={() => setSelectedId(model.model_id)}
                    className="min-w-0 flex-1 rounded-lg text-left text-sm font-semibold break-words focus-visible:outline-2 focus-visible:outline-blue-600"
                  >
                    {model.model_name}
                  </button>
                  {model.is_active ? (
                    <Chip label="Applied" color="success" size="small" />
                  ) : !isOriginalBaseline(model) ? (
                    <Button
                      small
                      variant="danger"
                      disabled={registryDisabled}
                      aria-label={`Delete ${model.model_name}`}
                      onClick={() => {
                        setError("");
                        setDeleteId(model.model_id);
                      }}
                    >
                      Delete
                    </Button>
                  ) : null}
                </Stack>
              ))}
            </Stack>
          </Stack>
          {selected && (
            <Stack
              component="section"
              aria-label="Model details inspector"
              sx={{
                gap: 2,
                flex: 1.5,
                minWidth: 0,
                p: { xs: 2, sm: 3 },
                borderRadius: 3,
                bgcolor: "#f8fafc",
                overflowWrap: "anywhere",
              }}
            >
              <h4 className="font-semibold">{selected.model_name}</h4>
              <p className="text-xs text-gray-500">
                Created:{" "}
                {new Date(selected.created_at).toLocaleString("en-PH", {
                  timeZone: "Asia/Manila",
                  dateStyle: "medium",
                  timeStyle: "short",
                })}{" "}
                (Philippine Time)
              </p>
              <Stack
                component="dl"
                direction={{ xs: "column", sm: "row" }}
                sx={{ gap: 1.5 }}
              >
                {[
                  [
                    "Overall OOF Accuracy",
                    percent(selected.metrics.overall_oof_accuracy),
                  ],
                  [
                    "Real-Student Accuracy",
                    percent(selected.metrics.real_student_accuracy),
                  ],
                  ["Macro F1", selected.metrics.macro_f1.toFixed(4)],
                ].map(([label, value]) => (
                  <Stack
                    key={label}
                    sx={{
                      flex: 1,
                      minWidth: 0,
                      gap: 1,
                      p: 2,
                      borderRadius: 3,
                      bgcolor: "white",
                      boxShadow: "0 2px 8px #0f172a08",
                    }}
                  >
                    <dt className="text-xs font-medium text-gray-500">
                      {label}
                    </dt>
                    <Box
                      component="dd"
                      sx={{
                        mt: "auto",
                        fontSize: value.includes("Not available")
                          ? "0.875rem"
                          : { xs: "1.5rem", sm: "1.25rem", xl: "1.5rem" },
                        fontWeight: 700,
                        color: "#1e3a8a",
                        fontVariantNumeric: "tabular-nums",
                      }}
                    >
                      {value}
                    </Box>
                  </Stack>
                ))}
              </Stack>
              <h5 className="text-sm font-semibold">
                Calibration &amp; Dataset Summary
              </h5>
              <Box
                component="dl"
                sx={{
                  display: "grid",
                  gridTemplateColumns: "repeat(2, minmax(0, 1fr))",
                  columnGap: 2,
                }}
              >
                {[
                  [
                    "Brier Score",
                    selected.metrics.calibration.brier_score.toFixed(4),
                  ],
                  [
                    "Log Loss",
                    selected.metrics.calibration.log_loss.toFixed(4),
                  ],
                  [
                    "10-bin ECE",
                    selected.metrics.calibration.ece_10_bins.toFixed(4),
                  ],
                  [
                    "Dataset Rows",
                    `${selected.real_count} real / ${selected.synthetic_count} synthetic`,
                  ],
                ].map(([label, value]) => (
                  <Stack
                    key={label}
                    sx={{
                      gap: 0.5,
                      py: 1.5,
                      borderBottom: "1px solid #e2e8f0",
                    }}
                  >
                    <dt className="text-sm text-gray-500">{label}</dt>
                    <dd className="text-sm font-semibold">{value}</dd>
                  </Stack>
                ))}
              </Box>
              <h5 className="text-sm font-semibold">
                Category support (dataset rows)
              </h5>
              <Stack
                component="dl"
                direction="row"
                sx={{ gap: 1, flexWrap: "wrap" }}
              >
                {categories.map((category) => (
                  <Stack
                    key={category}
                    direction="row"
                    sx={{
                      alignItems: "center",
                      gap: 1,
                      px: 1.5,
                      py: 0.75,
                      borderRadius: 6,
                      bgcolor: "#e2e8f0",
                      color: "#334155",
                      fontSize: "0.75rem",
                      flexWrap: "wrap",
                    }}
                  >
                    <dt>{category}</dt>
                    <dd className="font-semibold">
                      {selected.class_distribution[category]}
                      {!selected.class_distribution[category] &&
                        " (unsupported)"}
                    </dd>
                  </Stack>
                ))}
              </Stack>
              <Stack
                direction={{ xs: "column", sm: "row" }}
                sx={{
                  mt: "auto",
                  pt: 2,
                  gap: 1.5,
                  flexWrap: "wrap",
                  borderTop: "1px solid #e2e8f0",
                }}
              >
                {selected.is_active ? (
                  <Button disabled>This Model is Currently Applied</Button>
                ) : (
                  <>
                    <Button
                      disabled={registryDisabled}
                      onClick={() => void run("activate")}
                    >
                      {busy === "activate" ? "Applying…" : "Apply This Model"}
                    </Button>
                    {!isOriginalBaseline(selected) && (
                      <Button
                        variant="danger"
                        disabled={registryDisabled}
                        onClick={() => {
                          setError("");
                          setDeleteId(selected.model_id);
                        }}
                      >
                        Delete Model
                      </Button>
                    )}
                  </>
                )}
              </Stack>
            </Stack>
          )}
        </Stack>
      </Stack>
      {error && !deleting && (
        <Modal
          title="Model Training Failed"
          onClose={() => setError("")}
          className="rounded-2xl"
        >
          <Stack sx={{ gap: 3, overflowWrap: "anywhere" }}>
            <Box
              component="span"
              aria-hidden="true"
              sx={{ color: "warning.main", fontSize: "3rem", lineHeight: 1 }}
            >
              ⚠
            </Box>
            <p role="alert" className="text-sm leading-relaxed">
              {error}
            </p>
            {singleClassError && (
              <Alert severity="warning" sx={{ borderRadius: 3 }}>
                <strong>Tip: enable the synthetic anchor.</strong> The 1,500
                DepEd-norm records provide 300 examples per category. A dataset
                containing only Average outcomes cannot train a multi-class
                model. Enable the anchor, then manually select Train New Model
                again.
              </Alert>
            )}
            <Stack
              direction={{ xs: "column", sm: "row" }}
              sx={{ justifyContent: "flex-end", gap: 2 }}
            >
              <Button
                variant="secondary"
                data-chairman-autofocus
                onClick={() => setError("")}
              >
                Close
              </Button>
              {singleClassError && (
                <Button
                  onClick={() => {
                    change({ ...values, include_synthetic_anchor: true });
                    setError("");
                  }}
                >
                  Enable 1,500 Synthetic Anchor
                </Button>
              )}
            </Stack>
          </Stack>
        </Modal>
      )}
      {trainedModel && (
        <Modal
          title={
            <DialogTitle
              component="span"
              sx={{
                p: 0,
                display: "flex",
                alignItems: "center",
                gap: 1.5,
                font: "inherit",
              }}
            >
              <Box
                component="span"
                aria-hidden="true"
                sx={{
                  display: "inline-flex",
                  p: 1,
                  borderRadius: "50%",
                  bgcolor: "#dcfce7",
                  color: "#16a34a",
                  flexShrink: 0,
                }}
              >
                <Check />
              </Box>
              <span>New Model Trained Successfully</span>
            </DialogTitle>
          }
          locked={busy !== null}
          onClose={() => {
            setSelectedId(trainedModel.model_id);
            setTrainedModel(null);
          }}
          className="rounded-2xl"
        >
          <Stack sx={{ gap: 3, overflowWrap: "anywhere" }}>
            <Stack
              direction="row"
              role="group"
              aria-label="Trained model summary"
              sx={{
                p: 2,
                borderRadius: 3,
                bgcolor: "#f8fafc",
                alignItems: "center",
                justifyContent: "space-between",
                gap: 1,
                flexWrap: "wrap",
              }}
            >
              <p className="min-w-0 font-semibold">{trainedModel.model_name}</p>
              <Chip label="Inactive" size="small" />
            </Stack>
            <Stack component="dl" sx={{ gap: 2 }}>
              {[
                [
                  "Real student records",
                  trainedModel.real_count.toLocaleString(),
                ],
                [
                  "Synthetic anchor records",
                  trainedModel.synthetic_count.toLocaleString(),
                ],
                [
                  "Overall OOF Accuracy",
                  percent(trainedModel.metrics.overall_oof_accuracy),
                ],
                ["Macro F1", trainedModel.metrics.macro_f1.toFixed(4)],
                [
                  "Real-Student Accuracy",
                  percent(trainedModel.metrics.real_student_accuracy),
                ],
              ].map(([label, value]) => (
                <Stack
                  key={label}
                  direction="row"
                  sx={{
                    justifyContent: "space-between",
                    gap: 2,
                    flexWrap: "wrap",
                  }}
                >
                  <dt className="text-sm text-gray-500">{label}</dt>
                  <dd className="text-sm font-semibold">{value}</dd>
                </Stack>
              ))}
            </Stack>
            <Alert severity="info" sx={{ borderRadius: 3 }}>
              This model is saved in the registry as <strong>Inactive</strong>.
              Live predictions remain unchanged until you apply it.
            </Alert>
            <Stack
              direction={{ xs: "column", sm: "row" }}
              sx={{ justifyContent: "flex-end", gap: 2 }}
            >
              <Button
                variant="secondary"
                data-chairman-autofocus
                disabled={busy !== null}
                onClick={() => {
                  setSelectedId(trainedModel.model_id);
                  setTrainedModel(null);
                }}
              >
                Keep Inactive
              </Button>
              <Button
                disabled={registryDisabled}
                onClick={() => void run("activate")}
              >
                {busy === "activate" ? "Applying…" : "Apply This Model Now"}
              </Button>
            </Stack>
          </Stack>
        </Modal>
      )}
      {deleting && (
        <Modal
          title="Delete Model"
          locked={busy !== null}
          onClose={() => setDeleteId(null)}
        >
          <Stack sx={{ gap: 3 }}>
            <p className="text-sm leading-relaxed">
              Are you sure you want to delete {deleting.model_name}? This will
              permanently remove the saved model file and cannot be undone.
            </p>
            {error && <Alert severity="error">{error}</Alert>}
            <Stack
              direction="row"
              sx={{ justifyContent: "flex-end", gap: 2, flexWrap: "wrap" }}
            >
              <Button
                variant="secondary"
                disabled={busy !== null}
                onClick={() => setDeleteId(null)}
              >
                Cancel
              </Button>
              <Button
                variant="danger"
                disabled={registryDisabled}
                onClick={() => void run("delete")}
              >
                {busy === "delete" ? "Deleting…" : "Yes, Delete Model"}
              </Button>
            </Stack>
          </Stack>
        </Modal>
      )}
    </Stack>
  );
}

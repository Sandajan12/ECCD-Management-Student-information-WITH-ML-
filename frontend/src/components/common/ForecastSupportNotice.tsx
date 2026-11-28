import { Typography } from "@mui/material";

export interface ForecastState {
  prediction_status: "available";
  support_reason: null;
  predicted_post_interpretation: string | null;
  confidence_percentage: number | null;
  confidence_percentages: Record<string, number>;
  pre_interpretation: string | null;
}

export default function ForecastSupportNotice() {
  return (
    <Typography variant="body2" sx={{ mt: 2, color: "text.secondary" }}>
      The research model covers five POST outcomes: Delay, Slight Delay,
      Average, Slight Advance and Highly Advance. Real delay/advanced
      sensitivity remains unmeasured. Overall PRE interpretation is calculated
      separately and need not match POST.
    </Typography>
  );
}

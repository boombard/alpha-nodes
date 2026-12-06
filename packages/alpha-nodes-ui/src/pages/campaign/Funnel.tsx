/** The stage funnel of a campaign: one bar per stage, sized by how many companies entered it. */
import Box from "@mui/material/Box";
import Stack from "@mui/material/Stack";
import Typography from "@mui/material/Typography";
import type { StageCount } from "../../generic/types/contracts";

/** Funnel bars (the first stage is the widest) with the entered / passed / rejected counts. */
export function Funnel({ funnel }: { funnel: StageCount[] }) {
  const widest = Math.max(1, ...funnel.map((s) => s.entered));
  return (
    <Stack spacing={1} aria-label="Stage funnel">
      {funnel.map((s) => (
        <Box key={s.stage} data-testid={`funnel-${s.stage}`}>
          <Typography variant="body2">
            <strong>{s.stage}</strong>: {s.entered} entered · {s.passed} passed · {s.rejected} rejected
          </Typography>
          <Box sx={{ height: 10, borderRadius: 1, bgcolor: "action.hover" }}>
            <Box sx={{ height: "100%", width: `${(100 * s.entered) / widest}%`, bgcolor: "primary.main", borderRadius: 1, display: "flex", overflow: "hidden" }}>
              <Box sx={{ width: `${s.entered ? (100 * s.rejected) / s.entered : 0}%`, bgcolor: "error.main", ml: "auto" }} />
            </Box>
          </Box>
        </Box>
      ))}
    </Stack>
  );
}

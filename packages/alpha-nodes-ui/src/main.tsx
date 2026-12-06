/** Entry point: render the themed app; pages fetch their own data from the API. */
import CssBaseline from "@mui/material/CssBaseline";
import { ThemeProvider } from "@mui/material/styles";
import { createRoot } from "react-dom/client";
import { App } from "./App";
import { useAppTheme } from "./generic/theme";

function Root() {
  return (
    <ThemeProvider theme={useAppTheme()}>
      <CssBaseline />
      <App />
    </ThemeProvider>
  );
}

createRoot(document.getElementById("root")!).render(<Root />);

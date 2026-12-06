import { ThemeProvider, createTheme } from "@mui/material/styles";
import { render } from "@testing-library/react";
import type { ReactElement } from "react";
import { createAppTheme } from "@/generic/theme";
import type { RunView } from "@/generic/types/contracts";
import type { ListState } from "@/generic/listState";
import { parseHash, routeList, useRoute } from "@/router";
import { loadToyRun } from "./fixture";

/** The app theme, with DataGrid virtualisation off because jsdom has no layout to measure. */
export const testTheme = createTheme(createAppTheme("light"), {
  components: { MuiDataGrid: { defaultProps: { disableVirtualization: true } } },
});

/** Render `ui` inside the test theme. */
export function renderThemed(ui: ReactElement) {
  return render(<ThemeProvider theme={testTheme}>{ui}</ThemeProvider>);
}

/**
 * Render a page inside the test theme, given the run it shows (default: the toy run).
 * `ui` is the element, or a function of the run (so a test can pass a modified run once).
 */
export function renderWithRun(ui: ReactElement | ((run: RunView) => ReactElement), run: RunView = loadToyRun()) {
  return renderThemed(typeof ui === "function" ? ui(run) : ui);
}

/** The list state carried by the current hash, as the app shell would pass it to a page. */
export function hashList(): ListState {
  return routeList(parseHash(window.location.hash));
}

/** Stands in for the app shell: re-renders `children` with the list state of the hash as it changes. */
export function WithHashList({ children }: { children: (list: ListState) => ReactElement }) {
  return children(routeList(useRoute()));
}

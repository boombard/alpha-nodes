import { screen } from "@testing-library/react";
import { SourceChip, sourceText } from "@/generic/SourceChip";
import type { SourceNote } from "@/generic/types/contracts";
import { renderThemed } from "../helpers/render";

const note = (over: Partial<SourceNote>): SourceNote => ({
  origin: "index", live: false, stalled: false, last_activity: null, note: null, ...over,
});

test("live shows 'live'", () => {
  renderThemed(<SourceChip source={note({ origin: "log", live: true })} />);
  expect(screen.getByText("live")).toBeInTheDocument();
});

test("stalled shows the last activity and wins over live", () => {
  const text = sourceText(note({ live: true, stalled: true, last_activity: "2026-01-01T10:00:00Z" }));
  expect(text).toBe("stalled (last activity 2026-01-01T10:00:00Z)");
});

test("otherwise the note text is shown, and nothing when there is none", () => {
  renderThemed(<SourceChip source={note({ origin: "index", note: "an explanatory note" })} />);
  expect(screen.getByText("an explanatory note")).toBeInTheDocument();
  expect(sourceText(note({}))).toBeNull();
});

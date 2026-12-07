import { screen } from "@testing-library/react";
import { GlossaryMarkdown } from "@/generic/glossary/markdown";
import { renderThemed } from "../helpers/render";

test("a $…$ formula renders KaTeX markup", () => {
  const { container } = renderThemed(<GlossaryMarkdown text={"Ratio $\\text{debt} / \\text{equity}$ today."} />);
  expect(container.querySelector(".katex")).not.toBeNull();
});

test("raw HTML in a section is not rendered", () => {
  const { container } = renderThemed(<GlossaryMarkdown text={'Hello <b id="x">bold</b><script>window.__pwned = 1</script>'} />);
  expect(container.querySelector("b")).toBeNull();
  expect(container.querySelector("script")).toBeNull();
  expect(container.innerHTML).not.toContain("<b");
});

test("a relative .md link becomes a glossary route, in the campaign's glossary when there is one", () => {
  renderThemed(<GlossaryMarkdown text="See [FCF](fcf.md) and [x](other.md#frag)." />);
  expect(screen.getByRole("link", { name: "FCF" })).toHaveAttribute("href", "#/glossary/fcf");
  renderThemed(<GlossaryMarkdown campaignId="c 1" text="See [period](period-window.md)." />);
  expect(screen.getByRole("link", { name: "period" })).toHaveAttribute("href", "#/campaigns/c%201/glossary/period-window");
});

test("an external link is kept and opens safely", () => {
  renderThemed(<GlossaryMarkdown text="[site](https://example.com/a)" />);
  const a = screen.getByRole("link", { name: "site" });
  expect(a).toHaveAttribute("href", "https://example.com/a");
  expect(a).toHaveAttribute("rel", expect.stringContaining("noopener"));
});

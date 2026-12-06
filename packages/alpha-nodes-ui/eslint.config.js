// Lint rules. The one that matters structurally: `src/generic` imports nothing from `src/pages`
// (or from the app shell), so the generic code can be extracted later by moving it.
// `tests/unit/boundaries.test.ts` runs this config on `src/generic` as part of `pnpm test`.
import tseslint from "typescript-eslint";

export const GENERIC_BOUNDARY = {
  patterns: [
    {
      group: ["**/pages/**", "**/pages", "@/pages/**", "**/App", "**/router", "**/main"],
      message: "src/generic must not import from src/pages or the app shell.",
    },
  ],
};

export default tseslint.config(
  { ignores: ["dist/**", "node_modules/**", "src/generic/types/contracts.ts"] },
  {
    files: ["src/**/*.{ts,tsx}"],
    languageOptions: { parser: tseslint.parser },
  },
  {
    files: ["src/generic/**/*.{ts,tsx}"],
    rules: { "no-restricted-imports": ["error", GENERIC_BOUNDARY] },
  },
);

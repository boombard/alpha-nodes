// Generate src/generic/types/contracts.ts from the Python contract (`alpha_nodes.web.finance`).
//
//   pnpm -C packages/alpha-nodes-ui gen:types
//
// `uv run python -m alpha_nodes.web.finance` prints {hash, schema}: one JSON Schema entry per
// contract model plus the shared `$defs`. json-schema-to-typescript runs through `pnpm dlx`, so
// nothing is installed. The first line of the output carries the schema hash, which a Python test
// (`test_generated_types_hash_matches_schema`) compares with the current schema (no Node in CI).
import { execFileSync } from "node:child_process";
import { mkdtempSync, readFileSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const J2TS = "json-schema-to-typescript@15.0.4";
const here = dirname(fileURLToPath(import.meta.url));
const uiRoot = resolve(here, "..");
const repoRoot = resolve(uiRoot, "..", "..");
const out = join(uiRoot, "src", "generic", "types", "contracts.ts");

const raw = execFileSync("uv", ["run", "python", "-m", "alpha_nodes.web.finance"], {
  cwd: repoRoot,
  encoding: "utf8",
  maxBuffer: 64 * 1024 * 1024,
});
const { hash, schema } = JSON.parse(raw);

// One root type per model: every model entry becomes a definition, and a wrapper object
// references them all so each is reachable (the wrapper's own type, `Contract`, is unused).
const { $defs, ...models } = schema;
const names = Object.keys(models);
const wrapper = {
  title: "Contract",
  type: "object",
  properties: Object.fromEntries(names.map((n) => [n, { $ref: `#/$defs/${n}` }])),
  required: names,
  additionalProperties: false,
  $defs: { ...$defs, ...models },
};

const tmp = mkdtempSync(join(tmpdir(), "contracts-"));
const schemaFile = join(tmp, "contracts.schema.json");
const tsFile = join(tmp, "contracts.ts");
writeFileSync(schemaFile, JSON.stringify(wrapper));
execFileSync("pnpm", ["dlx", J2TS, "--input", schemaFile, "--output", tsFile, "--no-additionalProperties"], {
  cwd: tmp,
  stdio: "inherit",
});

const header = `// schema-hash: ${hash}\n// Generated from alpha_nodes.web.finance (CONTRACT_MODELS) by scripts/gen-types.mjs. Do not edit.\n`;
const body = readFileSync(tsFile, "utf8").replace(/^\/\* eslint-disable \*\/\n/, "");
writeFileSync(out, header + body);
console.log(`wrote ${out} (schema-hash ${hash})`);

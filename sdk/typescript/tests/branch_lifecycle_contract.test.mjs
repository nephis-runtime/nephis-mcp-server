import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const srcDir = path.resolve(__dirname, "../src");

test("TypeScript SDK types declare branch lifecycle, billing rates, and BranchDeleteResult", () => {
  const typesSrc = fs.readFileSync(path.join(srcDir, "types.ts"), "utf8");
  for (const field of [
    "autoDelete?: boolean;",
    "auto_delete?: boolean;",
    "ttlSeconds?: number;",
    "ttl_seconds?: number;",
    "branch_kind?:",
    "opened_at?: string;",
    "expires_at?: string | null;",
    "branch_active_cr_per_min?: number;",
    "branch_persistent_frozen_cr_per_min?: number;",
    "export interface BranchDeleteResult",
  ]) {
    assert.ok(typesSrc.includes(field), `types.ts missing ${field}`);
  }
  const indexSrc = fs.readFileSync(path.join(srcDir, "index.ts"), "utf8");
  assert.ok(indexSrc.includes("BranchDeleteResult"), "index.ts must export BranchDeleteResult");
});

test("TypeScript SDK validation and labs helpers validate ttl_seconds and deleteLabBranch", () => {
  const valSrc = fs.readFileSync(path.join(srcDir, "client/validation.ts"), "utf8");
  assert.ok(valSrc.includes("payload.auto_delete = Boolean(autoDelete)"), "validation.ts must forward auto_delete");
  assert.ok(valSrc.includes("ttl_seconds must be a non-negative integer"), "validation.ts must validate ttl_seconds");

  const labsSrc = fs.readFileSync(path.join(srcDir, "client/labs.ts"), "utf8");
  assert.ok(labsSrc.includes("export async function deleteLabBranch"), "labs.ts must export deleteLabBranch");
  assert.ok(labsSrc.includes('cleanBranch.toLowerCase() === "main"'), "deleteLabBranch must reject main");
  assert.ok(labsSrc.includes('"DELETE"'), "deleteLabBranch must issue HTTP DELETE");

  const clientSrc = fs.readFileSync(path.join(srcDir, "client.ts"), "utf8");
  assert.ok(clientSrc.includes("async deleteLabBranch("), "ThanatonClient must expose deleteLabBranch");
});

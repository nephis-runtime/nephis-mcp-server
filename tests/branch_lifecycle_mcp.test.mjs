import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const srcDir = path.resolve(__dirname, "../src");

test("MCP course-labs request builders support auto_delete, ttl_seconds>=0, and buildDeleteLabBranchRequest", () => {
  const courseLabsSrc = fs.readFileSync(path.join(srcDir, "course-labs.ts"), "utf8");
  assert.ok(
    courseLabsSrc.includes("if (args.auto_delete !== undefined && typeof args.auto_delete !== \"boolean\")"),
    "buildCreateLabBranchRequest must validate auto_delete boolean"
  );
  assert.ok(
    courseLabsSrc.includes("validateBoundedInteger(args.ttl_seconds, \"ttl_seconds\", 0, 2592000)"),
    "buildCreateLabBranchRequest must allow ttl_seconds starting at 0"
  );
  assert.ok(
    courseLabsSrc.includes("if (args.auto_delete !== undefined) body.auto_delete = args.auto_delete;"),
    "buildCreateLabBranchRequest must forward auto_delete"
  );
  assert.ok(
    courseLabsSrc.includes("export function buildDeleteLabBranchRequest("),
    "course-labs.ts must export buildDeleteLabBranchRequest"
  );
  assert.ok(
    courseLabsSrc.includes('method: "DELETE"'),
    "buildDeleteLabBranchRequest must use DELETE"
  );
  assert.ok(
    courseLabsSrc.includes("cannot delete primary 'main' branch"),
    "buildDeleteLabBranchRequest must reject main"
  );
});

test("MCP server registers thanaton_delete_lab_branch and auto_delete schema across all registries", () => {
  const thanatonSrc = fs.readFileSync(path.join(srcDir, "tools/thanaton.ts"), "utf8");
  assert.ok(thanatonSrc.includes("auto_delete: {"), "thanaton_create_lab_branch schema must include auto_delete");
  assert.ok(thanatonSrc.includes('name: "thanaton_delete_lab_branch"'), "thanaton.ts must define thanaton_delete_lab_branch tool");
  assert.ok(thanatonSrc.includes('case "thanaton_delete_lab_branch":'), "thanaton.ts must handle thanaton_delete_lab_branch");

  for (const rel of [
    "tools/annotations.ts",
    "tools/course-labs.ts",
    "tools/index.ts",
    "tools/tool-filter.ts",
    "index.ts",
  ]) {
    const content = fs.readFileSync(path.join(srcDir, rel), "utf8");
    assert.ok(
      content.includes("thanaton_delete_lab_branch"),
      `${rel} must register thanaton_delete_lab_branch`
    );
  }
});

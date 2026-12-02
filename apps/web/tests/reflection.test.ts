import test from "node:test";
import assert from "node:assert/strict";
import { quoteMatches } from "../src/lib/reflection";
test("citations retain repeated occurrences and Unicode code point offsets", () => {
  assert.deepEqual(quoteMatches("😀重复；重复", "重复"), [1, 4]);
  assert.deepEqual(quoteMatches("一一一", "一一"), [0, 1]);
  assert.deepEqual(quoteMatches("😀原文", ""), []);
});

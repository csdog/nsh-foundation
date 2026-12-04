import assert from "node:assert/strict";
import { classifyStatus } from "./control/status.ts";

const nonce = "0192aabbccddeeff";
const attempt = "ab".repeat(16);
const epoch = 1780000000000;
const firstFrameBudgetMs = 350;
const ready = (received = 35, committed = 37, launchBy = firstFrameBudgetMs) =>
  `ready ${nonce} ${attempt} ${epoch} ${epoch + received} ${epoch + committed} ${epoch + launchBy}\n`;
const classify = (body, elapsed, session = nonce, invocation = attempt) =>
  classifyStatus(body, session, invocation, epoch + elapsed, firstFrameBudgetMs);

assert.equal(classify(ready(), 70), "ready");
assert.equal(classify(ready(284, 287), 289), "ready");
assert.equal(classify(ready(349, 350), 350), "ready");
assert.equal(classify(ready(349, 350), 351), "late");
// The ready file carries a pre-link stamp. A later host read still fails the deadline.
assert.equal(classify(ready(200, 202), 355), "late");
assert.equal(classify(ready(), 20), "early");
assert.equal(classify(ready(), Number.NaN), "early");
assert.equal(classify(ready(351, 352), 352), "late");
assert.equal(classify(ready(-1), 70), "clock-order");
assert.equal(classify(ready(40, 39), 70), "clock-order");
assert.equal(classify(ready(35, 37, 250), 70), "clock-order");
assert.equal(classify(ready(35, 37, 351), 70), "clock-order");
assert.equal(classify(ready().replace("ready", "started"), 70), "format");
assert.equal(classify(ready().trimEnd(), 70), "format");
assert.equal(classify(ready(), 70, "1192aabbccddeeff", attempt), "identity");
assert.equal(classify(ready(), 70, nonce, "ac".repeat(16)), "identity");

import assert from "node:assert/strict";
import { classifyStatus } from "./control/status.ts";

const nonce = "0192aabbccddeeff";
const attempt = "ab".repeat(16);
const epoch = 1780000000000;
const ready = (received = 35, committed = 37, launchBy = 250) =>
  `ready ${nonce} ${attempt} ${epoch} ${epoch + received} ${epoch + committed} ${epoch + launchBy}\n`;
assert.equal(classifyStatus(ready(), nonce, attempt, epoch + 70), "ready");
assert.equal(classifyStatus(ready(), nonce, attempt, epoch + 250), "ready");
assert.equal(classifyStatus(ready(), nonce, attempt, epoch + 251), "late");
// The observer prepared at +202 ms, but its atomic link returned at +260 ms.
assert.equal(classifyStatus(ready(200, 202), nonce, attempt, epoch + 260), "late");
assert.equal(classifyStatus(ready(237, 240), nonce, attempt, epoch + 242), "ready");
assert.equal(classifyStatus(ready(237, 240), nonce, attempt, epoch + 259), "late");
assert.equal(classifyStatus(ready(), nonce, attempt, epoch + 20), "early");
assert.equal(classifyStatus(ready(), nonce, attempt, Number.NaN), "early");
assert.equal(classifyStatus(ready(251, 252), nonce, attempt, epoch + 252), "late");
assert.equal(classifyStatus(ready(-1), nonce, attempt, epoch + 70), "clock-order");
assert.equal(classifyStatus(ready(40, 39), nonce, attempt, epoch + 70), "clock-order");
assert.equal(classifyStatus(ready(35, 37, 251), nonce, attempt, epoch + 70), "clock-order");
assert.equal(classifyStatus(ready().replace("ready", "started"), nonce, attempt, epoch + 70), "format");
assert.equal(classifyStatus(ready().trimEnd(), nonce, attempt, epoch + 70), "format");
assert.equal(classifyStatus(ready(), "1192aabbccddeeff", attempt, epoch + 70), "identity");
assert.equal(classifyStatus(ready(), nonce, "ac".repeat(16), epoch + 70), "identity");

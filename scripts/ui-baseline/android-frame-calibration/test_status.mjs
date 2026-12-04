import assert from "node:assert/strict";
import { acceptStatus } from "./control/status.ts";

const nonce = "0192aabbccddeeff";
const attempt = "ab".repeat(16);
const epoch = 1780000000000;
const ready = (received = 35, committed = 37, launchBy = 250) =>
  `ready ${nonce} ${attempt} ${epoch} ${epoch + received} ${epoch + committed} ${epoch + launchBy}\n`;
assert.equal(acceptStatus(ready(), nonce, attempt, epoch + 70), true);
assert.equal(acceptStatus(ready(), nonce, attempt, epoch + 250), true);
assert.equal(acceptStatus(ready(), nonce, attempt, epoch + 251), false);
// The observer prepared at +202 ms, but its atomic link returned at +260 ms.
assert.equal(acceptStatus(ready(200, 202), nonce, attempt, epoch + 260), false);
assert.equal(acceptStatus(ready(), nonce, attempt, epoch + 20), false);
assert.equal(acceptStatus(ready(251, 252), nonce, attempt, epoch + 252), false);
assert.equal(acceptStatus(ready(40, 39), nonce, attempt, epoch + 70), false);
assert.equal(acceptStatus(ready(35, 37, 251), nonce, attempt, epoch + 70), false);
assert.equal(acceptStatus(ready().replace("ready", "started"), nonce, attempt, epoch + 70), false);
assert.equal(acceptStatus(ready(), "1192aabbccddeeff", attempt, epoch + 70), false);
assert.equal(acceptStatus(ready(), nonce, "ac".repeat(16), epoch + 70), false);

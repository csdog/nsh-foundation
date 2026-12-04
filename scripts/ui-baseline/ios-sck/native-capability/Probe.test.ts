import { expect, open, test } from "nsh/test";

test("stock native simulator capability", async () => {
  const app = await open("./App.tsx");
  await app.waitFor("Native Simulator capability");
  expect(app.texts()).toContain("Native Simulator capability");
  await app.screenshot("native.png");
});

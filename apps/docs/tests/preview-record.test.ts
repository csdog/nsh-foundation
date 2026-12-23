import {open, test} from "nsh/test";
import {cases, windowSize} from "./ui-baseline-cases";
const {platform, output} = cases[0];
test("Preview recording", async () => {
  const app = await open("../apps/docs/tests/preview-record.tsx", {...windowSize, reducedMotion:false, locale:"en-US"});
  const wait = (n:number) => new Promise<void>(resolve => setTimeout(resolve,n));
  const shot = (name:string) => app.screenshot(output.replace("ready.png",name+".png"));
  const trigger = "id:note-trigger";
  await app.waitFor(trigger);
  await wait(1200);
  console.log("Trigger",JSON.stringify(app.layout(trigger)));
  await shot("ready");
  if (platform === "ios") {
    await wait(300000);
  } else {
    const show = async () => {
      if (platform === "windows") await app.rightClick(trigger);
      else await app.longPress(trigger);
      await wait(1800);
    };
    await wait(2700);
    await show();
    await shot("open");
    await app.press("role:menuitem[Pin note]");
    await wait(1500);
    await shot("pinned");
    await show();
    await app.press("id:note-preview");
    await wait(1600);
    if (platform === "android") {
      await wait(12000);
      await show();
      await app.press("role:menuitem[Pin note]");
      await wait(1500);
      await show();
      await app.press("id:note-preview");
      await wait(1600);
    }
  }
  await shot("end");
  await wait(1200);
}, 370000);

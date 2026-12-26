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
  await wait(2300);
  for(let i=0;i<31;i++){
    if(i===3) await wait(7000);
    await app.longPress(trigger);
    await wait(1200);
    if(i<3)await shot("open"+i);
    await app.press("id:note-preview");
    await wait(1100);
    if(i<30) {
      await app.press("id:next-mode");
      await wait(500);
      await app.waitFor(trigger);
    }
  }
  await shot("end");
  await wait(1200);
},370000);

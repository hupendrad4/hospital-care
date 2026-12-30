import {open,dump} from "./step.mjs"; const {p,bad}=await open();
await p.getByRole("button",{name:"Select Bed"}).click(); await p.waitForTimeout(2000); await dump(p,"2-bed-sheet",bad); process.exit(0);

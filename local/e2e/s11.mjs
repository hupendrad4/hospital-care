import {open,dump} from "./step.mjs"; const {p,bad}=await open(); try{
await p.getByRole("button",{name:/^Bill Selected/}).click(); await p.waitForURL(/medication_dispense\/order\//,{timeout:15000}); await p.waitForTimeout(3500);
}catch(e){console.log("FAIL",e.message.slice(0,400))} await dump(p,"11-dispense-order",bad); process.exit(0);

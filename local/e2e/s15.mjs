import {open,dump,B,F} from "./step.mjs"; const {p,bad}=await open(); try{
await p.goto(`${B}${F}/locations/d1dc55e8-e2a7-4576-bbc8-b946e6ba95dc/service_requests/46e4a498-822b-4696-852c-d95a2f0cad73`); await p.waitForTimeout(3500);
}catch(e){console.log("FAIL",e.message.slice(0,400))} await dump(p,"15-lab-request",bad); process.exit(0);

import {open,dump,B,F,PID} from "./step.mjs"; const {p,bad}=await open(); try{
await p.goto(`${B}${F}/locations/6c84fb29-3c7c-4944-846b-461a3951c072/medication_requests/patient/${PID}/bill/prescriptions/${process.argv[2]}`); await p.waitForTimeout(3500);
}catch(e){console.log("FAIL",e.message.slice(0,400))} await dump(p,"10-pharmacy-bill",bad); process.exit(0);

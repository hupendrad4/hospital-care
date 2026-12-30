import {open,dump,B,F,PID} from "./step.mjs"; const {p,bad}=await open(); try{ await p.goto(`${B}${F}/insurance/patients/${PID}`); await p.waitForTimeout(2500);
const n=p.getByRole("button",{name:/new claim|add claim|start claim|create claim/i}).or(p.getByRole("link",{name:/new claim|add claim|start claim|create claim/i})); await n.first().click(); await p.waitForTimeout(2500);
}catch(e){console.log("FAIL",e.message.slice(0,500))} await dump(p,"27-claim-form",bad); process.exit(0);

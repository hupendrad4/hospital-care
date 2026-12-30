import {open,dump,B,F,EID} from "./step.mjs"; const {p,bad}=await open(); try{ await p.goto(`${B}${F}/theatre/new/${EID}`); await p.waitForTimeout(3500);
}catch(e){console.log("FAIL",e.message.slice(0,500))} await dump(p,"18-surgery-form",bad);
console.log(await p.locator("main select").evaluateAll(x=>x.map(s=>s.name+"|"+s.id+": "+[...s.options].map(o=>o.text).slice(0,14).join("; ")))); process.exit(0);

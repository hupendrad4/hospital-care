import {open,dump,B,F,PID,ENC} from "./step.mjs"; const {p,bad}=await open(); try{
const c=p.getByRole("combobox",{name:"Charge definition"}); await c.scrollIntoViewIfNeeded(); await c.click(); await p.waitForTimeout(1200); const o=p.getByRole("option"); const t=await o.allInnerTexts(); console.log("charges",t.slice(0,25)); const k=t.findIndex(x=>/surg|theatre|operation|proced/i.test(x)); await o.nth(k<0?0:k).click();
await p.getByRole("button",{name:"Create charge item"}).click(); await p.waitForTimeout(2500); console.log("billing:",(await p.locator("main").innerText()).match(/Billing[\s\S]{0,200}/)?.[0].replace(/\n/g," | "));
await p.goto(`${B}${F}/insurance/patients/${PID}`); await p.waitForTimeout(3000);
}catch(e){console.log("FAIL",e.message.slice(0,500))} await dump(p,"23-insurance-patient",bad); process.exit(0);

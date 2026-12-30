import {open,dump} from "./step.mjs"; const {p,bad}=await open(); try{
await p.getByRole("option",{name:"Paracetamol 500 mg tablet"}).click(); await p.waitForTimeout(1500);
}catch(e){console.log("FAIL",e.message.slice(0,400))} await dump(p,"8-dose-fields",bad);
console.log(await p.locator("main input:visible, main button[role=combobox]:visible").evaluateAll(x=>x.map(e=>[e.tagName,e.getAttribute("aria-label"),e.placeholder,e.innerText].join("|")))); process.exit(0);

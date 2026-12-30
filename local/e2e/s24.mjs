import {open,dump} from "./step.mjs"; const {p,bad}=await open(); try{ await p.getByRole("button",{name:"Add policy"}).click(); await p.waitForTimeout(1500); const d=p.getByRole("dialog");
for(const c of await d.getByRole("combobox").all()){const n=await c.getAttribute("aria-label")||await c.innerText(); await c.click(); await p.waitForTimeout(600); console.log(n,await p.getByRole("option").allInnerTexts()); await p.keyboard.press("Escape"); await p.waitForTimeout(300);}
}catch(e){console.log("FAIL",e.message.slice(0,500))} await dump(p,"24-policy-form",bad); process.exit(0);

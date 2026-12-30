import {open,dump} from "./step.mjs"; const {p,bad}=await open(); try{
await p.getByRole("combobox").filter({hasText:/Add Medication/}).first().click(); await p.waitForTimeout(1200); await p.keyboard.type("Paracetamol",{delay:60}); await p.waitForTimeout(3000);
}catch(e){console.log("FAIL",e.message.slice(0,400))} await dump(p,"7-medicine-search",bad); process.exit(0);

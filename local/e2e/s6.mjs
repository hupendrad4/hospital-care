import {open,dump,ENC} from "./step.mjs"; const {p,bad}=await open(); try{
await p.getByRole("button",{name:"Done"}).click(); await p.waitForTimeout(500);
await p.getByRole("button",{name:/^(Save Changes|Submit|Save)/}).first().click(); await p.waitForTimeout(3500); console.log("after save",p.url().split("/").slice(-2).join("/"), await p.locator("[data-sonner-toast]").allInnerTexts());
await p.goto(ENC+"/questionnaire/medication_request?return_page=handover"); await p.waitForTimeout(2500);
}catch(e){console.log("FAIL",e.message.slice(0,400))} await dump(p,"6-prescribe",bad); process.exit(0);

// Pay with PF, ESI and taxes: settings, a person, the month, and what to pay to each office.
import {as,B,F} from "./b0.mjs";
await as("care-payroll",async(q,T,shot)=>{
  await q.goto(B+F+"/payroll"); await q.getByRole("button",{name:"Pay settings"}).click();
  await q.getByText("Income tax (TDS)").first().waitFor(); await shot("legal",true);
  console.log((await q.locator("section").first().innerText()).replace(/\n+/g," | "));
  await q.getByRole("button",{name:/^Bank and tax: /}).first().click(); await q.getByLabel("Bank account number").waitFor(); await shot("person-bank");
  await q.getByRole("dialog").getByRole("button",{name:"Income tax this year"}).click(); await shot("person-tax");
  console.log((await q.getByRole("dialog").innerText()).replace(/\n+/g," | ").slice(0,900)); await q.keyboard.press("Escape");
  await q.getByRole("button",{name:"Monthly pay"}).click(); await q.getByRole("button",{name:"Month before"}).click();
  await q.getByText("November 2026").first().waitFor(); await q.waitForTimeout(1000);
  if(await q.getByRole("button",{name:"Make final"}).count()){ await q.getByRole("button",{name:"Make final"}).click(); const d=q.getByRole("dialog"); const n=d.getByRole("textbox"); if(await n.count()) await n.fill("Checked with the ward"); await d.getByRole("button",{name:/make final$/i}).click(); await q.waitForTimeout(1500); console.log("final",await T()); }
  await q.getByText("To pay for this month").waitFor(); await shot("returns",true);
  console.log((await q.locator("section",{hasText:"To pay for this month"}).last().innerText()).replace(/\n+/g," | "));
  const [file]=await Promise.all([q.waitForEvent("download"),q.getByRole("button",{name:"File for the PF website"}).click()]);
  const fs=await import("fs"); console.log(file.suggestedFilename(),fs.readFileSync(await file.path(),"utf8").split("\n").slice(0,3));
  await q.getByRole("button",{name:/Open payslip: .*/}).first().click(); await q.getByText("Payslip for").waitFor(); await shot("payslip",true);
  console.log((await q.locator("#section-to-print").innerText()).replace(/\n+/g," | "));
  await q.setViewportSize({width:390,height:844}); await shot("payslip-phone",true);
  console.log("too wide",await q.evaluate(()=>document.documentElement.scrollWidth>innerWidth));
});
process.exit(0);

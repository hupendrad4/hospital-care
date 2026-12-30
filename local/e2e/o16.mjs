// Causes each kind of failure on purpose and shows what the person sees.
import {as,B,F} from "./b0.mjs"; import {root} from "./step.mjs"; const P="a02c2e35-e537-4de6-b9de-038d32be5988", N="00000000-0000-4000-8000-000000000000";
const see=async(q,name)=>{await q.waitForTimeout(2600);const a=(await q.locator("[role=alert]").allInnerTexts()).join(" / ");const s=(await q.locator("[data-sonner-toast]").allInnerTexts()).join(" / ");console.log(`${name}: ${a} || ${s}`.replace(/\n+/g," | ").slice(0,520));await q.screenshot({path:`${root}docs/screenshots/error-${name}.png`})};
const fail=(status,body)=>r=>status?r.fulfill({status,contentType:"application/json",body:JSON.stringify(body??{})}):r.abort();
await Promise.all([as("care-reception",async q=>{
 await q.goto(`${B}${F}/patient/${P}/edit`);await see(q,"wrong-address");
 await q.getByRole("button",{name:"Go to home page"}).click();await q.waitForTimeout(2500);console.log("home button ->",q.url());
 await q.goto(`${B}${F}/users/nobody-here`);await see(q,"missing-user");
 await q.goto(`${B}${F}/patient/${N}/update`);await see(q,"missing-patient");
 const api=u=>u.pathname.startsWith("/api/")&&!/\/(auth|users\/getcurrentuser|plug_config)/.test(u.pathname);
 for(const [n,s,d] of [["no-internet",0],["server-fault",500,{detail:"boom"}],["server-away",502]]){await q.goto(`${B}${F}/overview`);await q.waitForTimeout(1500);await q.route(api,fail(s,d));await q.getByRole("link",{name:"OPD today"}).first().click();await see(q,n+"-opd");await q.getByRole("link",{name:"Appointments"}).first().click();await see(q,n+"-core");await q.unroute(api)}
 await q.goto(`${B}/session-expired`);await see(q,"signed-out");await q.setViewportSize({width:390,height:800});await q.goto(`${B}${F}/nothing`);await see(q,"phone");
}),as("care-nurse",async q=>{for(const l of ["hi","mr"]){await q.evaluate(l=>localStorage.setItem("i18nextLng",l),l);await q.goto(`${B}${F}/nothing`);await see(q,"wrong-address-"+l)}})]);process.exit(0);

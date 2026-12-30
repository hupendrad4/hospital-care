// The usual pages still open, and a page that breaks lets the person move on.
import {as,B,F} from "./b0.mjs"; import {root} from "./step.mjs"; const P="a02c2e35-e537-4de6-b9de-038d32be5988";
await as("care-doctor",async q=>{const r=await q.evaluate(async p=>{const t=localStorage.getItem("care_access_token");return (await(await fetch(`http://localhost:9010/api/v1/encounter/?patient=${p}&limit=1`,{headers:{Authorization:"Bearer "+t}})).json()).results[0].id},P);
 // break one page's data so that drawing it fails
 await q.route(u=>u.pathname.startsWith("/api/v1/")&&u.pathname.includes("/users/"),x=>x.fulfill({status:200,contentType:"application/json",body:'{"results":[null,1],"count":2}'}));
 await q.goto(`${B}${F}/users`);await q.waitForTimeout(2600);console.log("broken page:",(await q.locator("[role=alert]").allInnerTexts()).join().replace(/\n+/g," | "));
 await q.screenshot({path:root+"docs/screenshots/error-last-resort.png"});await q.unrouteAll();
 // break one page only; the menu must stay and work
 let asked=0;await q.route(u=>u.pathname.endsWith("/src/pages/Appointments/AppointmentsPage.tsx"),x=>{asked++;return x.fulfill({status:200,contentType:"text/javascript",body:"export default function P(){throw new Error('broken on purpose')}; export const AppointmentsPage=P;"})});
 await q.goto(`${B}${F}/appointments`);await q.waitForTimeout(2600);console.log("broken page, menu there:",asked,(await q.locator("[role=alert]").allInnerTexts()).join().replace(/\n+/g," | "));
 await q.getByRole("link",{name:"OPD today"}).first().click();await q.waitForTimeout(2000);console.log("menu afterwards:",(await q.locator("[data-cui-page]").last().innerText()).replace(/\n+/g," | ").slice(0,80));
});process.exit(0);

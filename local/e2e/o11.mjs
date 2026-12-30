// UPI on the bill (screen and paper, English and Hindi) and the WhatsApp button.
import {as,B,F} from "./b0.mjs"; import {root} from "./step.mjs"; import {read} from "./qr.mjs"; const pic=(q,n)=>q.screenshot({path:`${root}docs/screenshots/${n}.png`});
const bill="3fe17ac6-24a8-4805-b383-fff3d30027b1", back="d367d942-f0b7-4d0d-9a38-8df37c058078";
const go=async(q,lang,p)=>{await q.evaluate(l=>localStorage.setItem("i18nextLng",l),lang);await q.goto(B+F+p);await q.waitForTimeout(3000)};
await Promise.all([
as("care-billing",async q=>{for(const l of ["en","hi"]){await go(q,l,`/billing/invoices/${bill}`);await q.getByRole("button",{name:/UPI/}).click();await q.waitForTimeout(700);console.log("screen",l,await read(await pic(q,"upi-screen-"+l)));}
 await go(q,"en",`/billing/invoices/${back}`);console.log("refund bill has UPI button:",await q.getByRole("button",{name:/UPI/}).count())}),
as("admin",async q=>{await q.setViewportSize({width:1000,height:1500});for(const l of ["en","hi","mr","en","hi"]){await go(q,l,`/billing/invoice/${bill}/print`);await q.waitForTimeout(5000);console.log("paper",l,q.url().slice(-60),await read(await pic(q,"upi-paper-"+l)))}}),
as("care-reception",async q=>{await go(q,"hi","/opd");const a=q.locator('a[href^="https://wa.me"]');console.log("whatsapp",await a.count(),decodeURIComponent(await a.first().getAttribute("href").catch(()=>"none")).replace(/me\/\d+/,"me/…"))}),
as("admin",async q=>{await go(q,"hi","/books");await q.getByText("हिसाब की सेटिंग").first().click();await q.waitForTimeout(800);await pic(q,"upi-settings")})]);process.exit(0);

// What is printed: a payslip, the kitchen list and tray labels. window.print is replaced so no print box opens.
import {as,B,F} from "./b0.mjs"; import {root} from "./step.mjs"; const W=(q,n=1300)=>q.waitForTimeout(n);
const paper=async(q,n)=>{await q.emulateMedia({media:"print"});await W(q,500);await q.screenshot({path:`${root}docs/screenshots/new-${n}.png`});await q.emulateMedia({media:"screen"})};
const quiet=q=>q.addInitScript(()=>{window.print=()=>{console.log("print")}});
await Promise.all([
as("care-nurse",async q=>{await quiet(q);await q.goto(B+F+"/payroll");await q.getByRole("button",{name:"Open payslip"}).click();await W(q);await q.screenshot({path:`${root}docs/screenshots/new-pay-slip.png`});await paper(q,"pay-print")}),
as("care-kitchen",async q=>{await quiet(q);await q.goto(B+F+"/kitchen");await W(q,2000);await q.screenshot({path:`${root}docs/screenshots/new-kitchen-top.png`});await q.getByRole("button",{name:"Print list"}).click();await W(q,800);await paper(q,"print-list");await q.getByRole("button",{name:"Print tray labels"}).click();await W(q,800);await paper(q,"print-labels")})]);process.exit(0);

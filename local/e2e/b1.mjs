import {as,B,F} from "./b0.mjs";
await Promise.all([
as("admin",async(q,T,shot)=>{await q.goto(B+F+"/beds");await q.getByRole("heading",{name:"Beds",exact:true}).waitFor();await q.getByRole("heading",{name:/Male Medical/}).waitFor();await q.waitForTimeout(1000);await shot("board");await shot("board-full",true);
 console.log("overflow",await q.evaluate(()=>document.documentElement.scrollWidth-innerWidth));
 await q.getByRole("button",{name:/PVT-01/}).click();await q.getByRole("dialog").waitFor();await q.waitForTimeout(1500);await shot("free-bed");
 await q.keyboard.press("Escape");await q.goto(B+F+"/beds/setup");await q.getByText("Which beds are in").waitFor();await q.waitForTimeout(800);await shot("setup");}),
as("care-reception",async(q,T,shot)=>{await q.goto(B+F+"/beds");await q.getByRole("button",{name:/PVT-02/}).waitFor();await q.getByRole("button",{name:/PVT-02/}).click();await q.getByRole("dialog").waitFor();await q.waitForTimeout(1500);await shot("reception-dialog");console.log("reception dialog:",(await q.getByRole("dialog").innerText()).replace(/\n+/g," | ").slice(0,700));await q.keyboard.press("Escape");await q.waitForTimeout(500);console.log("reception tile:",(await q.getByRole("button",{name:/MMW-01/}).innerText()).replace(/\n/g," | "));})
]);process.exit(0);

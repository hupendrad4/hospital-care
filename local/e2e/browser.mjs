// Opens a visible test browser that later steps connect to. Local only.
import { createRequire } from "module"; const root=new URL("../../",import.meta.url).pathname;
const { chromium }=createRequire(root+"care_fe/package.json")("@playwright/test");
const b=await chromium.launch({headless:false,args:["--remote-debugging-port=9333","--remote-debugging-address=127.0.0.1","--window-size=1400,900","--window-position=40,40"]});
b.on("disconnected",()=>process.exit(0)); await new Promise(()=>{});

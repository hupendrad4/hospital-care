// Reads a QR code out of a screenshot, the way a phone would.
import {readFileSync} from "fs"; import {root} from "./step.mjs";
const d=root+"care_fe/node_modules/zxing-wasm/dist/"; const z=await import(d+"es/reader/index.js"); z.prepareZXingModule({overrides:{wasmBinary:readFileSync(d+"reader/zxing_reader.wasm")}});
export const read=async png=>(await z.readBarcodes(new Blob([png]),{formats:["QRCode"],tryHarder:true})).map(x=>x.text);

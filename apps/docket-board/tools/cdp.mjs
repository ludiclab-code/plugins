// node cdp.mjs <port> [--shot out.png] [--file script.js | code]
import {readFileSync, writeFileSync} from "node:fs";
const [port, ...a] = process.argv.slice(2); let shot, code;
while (a.length) { const x = a.shift(); if (x === "--shot") shot = a.shift(); else if (x === "--file") code = readFileSync(a.shift(), "utf8"); else code = x; }
const l = await (await fetch(`http://127.0.0.1:${port}/json`)).json(), t = l.find(x => x.type === "page"); const ws = new WebSocket(t.webSocketDebuggerUrl); await new Promise(r => ws.onopen = r);
let n = 0; const wait = new Map(); ws.onmessage = e => { const m = JSON.parse(e.data); wait.get(m.id)?.(m); };
const send = (method, params = {}) => new Promise(r => { wait.set(++n, r); ws.send(JSON.stringify({id: n, method, params})); });
if (code) { const r = await send("Runtime.evaluate", {expression: `(async()=>{const zz=ms=>new Promise(r=>setTimeout(r,ms));${code}\n})()`, awaitPromise: true, returnByValue: true, userGesture: true}); const v = r.result?.result?.value; console.log(r.result?.exceptionDetails ? "ERR " + JSON.stringify(r.result.exceptionDetails.exception?.description) : typeof v === "string" ? v : JSON.stringify(v, null, 1)); }
if (shot) { const r = await send("Page.captureScreenshot", {format: "png"}); writeFileSync(shot, Buffer.from(r.result.data, "base64")); }
ws.close();

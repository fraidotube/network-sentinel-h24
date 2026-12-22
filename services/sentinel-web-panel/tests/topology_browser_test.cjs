const assert = require("node:assert/strict");
const fs = require("node:fs");
const http = require("node:http");
const net = require("node:net");
const os = require("node:os");
const path = require("node:path");
const { spawn } = require("node:child_process");

const webRoot = path.resolve(__dirname, "..");
const topologyJs = fs.readFileSync(path.join(webRoot, "static", "topology.js"), "utf8");
const style = fs.readFileSync(path.join(webRoot, "static", "style.css"), "utf8");
const state = { assigned: false, failNext: false, posts: 0 };
const newMac = "02:00:00:00:00:51";
const retryMac = "02:00:00:00:00:52";

function fixtureData() {
  const nodes = [
    { id: "host-fixture", name: "Sentinel sintetico", type: "sentinel_host", device_status: "up", ports: 0 },
    { id: "switch-fixture", name: "Switch sintetico", type: "switch", device_status: "up", ports: 30 },
    { id: "ap-fixture", name: "Access point sintetico", type: "access_point", device_status: "up", ports: 0 },
  ];
  const port_assignments = [];
  const devices = [];
  const wireless_assignments = [];
  for (let i = 1; i <= 25; i += 1) {
    const mac = `02:00:00:01:${String(i).padStart(2, "0")}:01`;
    const kinds = ["PC", "Smartphone", "Telecamera", "NAS", "Client"];
    devices.push({ mac, name: `${kinds[(i - 1) % kinds.length]} cablato ${String(i).padStart(2, "0")}`, type: kinds[(i - 1) % kinds.length], final_status: i % 7 ? "up" : "down", attachment_type: "wired", parent_node_id: "switch-fixture", parent_port: i, assignment_source: "manual" });
    port_assignments.push({ node_id: "switch-fixture", port: i, role: "access", device_id: mac, assignment_source: "manual", label: `Access ${i}` });
  }
  for (let i = 1; i <= 25; i += 1) {
    const mac = `02:00:00:02:${String(i).padStart(2, "0")}:01`;
    const kinds = ["Smartphone", "PC", "Telecamera", "NAS", "Client"];
    devices.push({ mac, name: `${kinds[(i - 1) % kinds.length]} Wi-Fi ${String(i).padStart(2, "0")}`, type: kinds[(i - 1) % kinds.length], final_status: i % 8 ? "up" : "pending", attachment_type: "wifi", parent_node_id: "ap-fixture", assignment_source: "manual" });
    wireless_assignments.push({ device_id: mac, parent_node_id: "ap-fixture", assignment_source: "manual" });
  }
  port_assignments.push({ node_id: "switch-fixture", port: 26, role: "access", assignment_source: "unknown", label: "Porta libera" });
  port_assignments.push({ node_id: "switch-fixture", port: 27, role: "uplink", assignment_source: "unknown", label: "Uplink" });
  port_assignments.push({ node_id: "switch-fixture", port: 28, role: "ignored", assignment_source: "unknown", label: "Ignorata" });
  port_assignments.push({ node_id: "switch-fixture", port: 29, role: "downlink", assignment_source: "unknown", label: "Downlink" });
  port_assignments.push({ node_id: "switch-fixture", port: 30, role: "sensor", assignment_source: "unknown", label: "SPAN" });
  const newDevice = { mac: newMac, name: "Nuova telecamera", type: "camera", final_status: "pending", attachment_type: state.assigned ? "wired" : "none", parent_node_id: state.assigned ? "switch-fixture" : "", parent_port: state.assigned ? 26 : null, assignment_source: state.assigned ? "manual" : "unknown" };
  const retryDevice = { mac: retryMac, name: "Client retry", type: "pc", final_status: "up", attachment_type: "none" };
  devices.push(newDevice, retryDevice);
  if (state.assigned) port_assignments.find((item) => item.port === 26).device_id = newMac;
  const metrics = Array.from({ length: 30 }, (_, index) => ({ node_id: "switch-fixture", port_number: index + 1, name: `Porta ${index + 1}`, oper_status: index < 25 ? 1 : 2 }));
  return {
    topology: { nodes, links: [
      { from_node: "host-fixture", to_node: "switch-fixture", from_port: 1, to_port: 27, enabled: true },
      { from_node: "host-fixture", to_node: "ap-fixture", from_port: 2, to_port: null, enabled: true },
    ], port_assignments, wireless_assignments, passive_assignments: [] },
    devices, ports: metrics,
  };
}

function pageHtml() {
  const payload = JSON.stringify(fixtureData()).replace(/</g, "\\u003c");
  const cards = state.assigned ? "" : [newMac, retryMac].map((mac) => {
    const name = mac === newMac ? "Nuova telecamera" : "Client retry";
    return `<article class="topology-device-card" draggable="true" data-topology-device="${mac}"><span class="topology-device-mini-icon">${name[0]}</span><span class="topology-device-mini-name">${name}</span><i class="topology-legend-dot pending"></i><details class="topology-assignment-options"><summary>Associa</summary><form data-assignment-form><input type="hidden" name="device_mac" value="${mac}"><select name="attachment_type"><option value="wired">LAN cablata</option></select><select name="parent_node_id"><option value="switch-fixture">Switch sintetico</option></select><input name="parent_port"><p data-assignment-preview></p><label><input type="checkbox" name="confirm_assignment" required> Confermo</label><button type="submit">Salva</button></form></details></article>`;
  }).join("");
  return `<!doctype html><meta charset="utf-8"><title>Fixture topologia sintetica</title><style>:root{--text:#e1ebf8;--soft:#91a7c2;--border:#30435e;--card:#12243c;--card-alt:#0f2036}body{margin:0;padding:16px;background:#081326;color:#e1ebf8;font:14px Arial,sans-serif}</style><style>${style}</style><main class="topology-stage"><div class="topology-toolbar"><div class="topology-legend"><span>LAN</span><span>Wi-Fi</span></div><div class="topology-actions"><button data-topology-zoom="out">−</button><button data-topology-zoom="in">+</button><button data-topology-zoom="fit">Adatta</button><button data-topology-auto-layout>Layout automatico</button><button data-topology-fullscreen>Schermo intero</button></div></div><p class="topology-hint">Sposta nodi e usa zoom/pan</p><div class="topology-map-frame"><svg id="network-topology-canvas" class="topology-canvas" tabindex="0"><g data-topology-world></g></svg><aside class="topology-detail-panel" id="topology-detail-panel" hidden><button data-topology-details-close>×</button><div id="topology-details"></div></aside></div><details class="topology-unassigned-drawer"><summary>Dispositivi non assegnati <span class="count-chip">2</span></summary><div class="topology-unassigned-list">${cards}</div></details></main><script id="network-topology-data" type="application/json">${payload}</script><script>${topologyJs}</script><script>document.querySelectorAll('[data-assignment-form]').forEach(form=>form.addEventListener('submit',async e=>{e.preventDefault();const p=form.querySelector('[data-assignment-preview]');const r=await fetch('/test/assign',{method:'POST',headers:{'content-type':'application/json'},body:JSON.stringify({mac:form.elements.device_mac.value,port:Number(form.elements.parent_port.value),confirmed:form.elements.confirm_assignment.checked,role:'access'})});const j=await r.json();p.textContent=r.ok?'Associazione salvata':'Errore: '+j.error;p.dataset.result=r.ok?'ok':'error'}))</script>`;
}

const server = http.createServer((request, response) => {
  if (request.method === "GET" && request.url === "/fixture") {
    response.writeHead(200, { "content-type": "text/html; charset=utf-8" }); response.end(pageHtml()); return;
  }
  if (request.method === "POST" && request.url === "/test/assign") {
    let body = ""; request.on("data", (part) => { body += part; }); request.on("end", () => {
      state.posts += 1;
      const input = JSON.parse(body); let code = 200; let result = { ok: true };
      if (!input.confirmed) { code = 400; result = { error: "confirmation-required" }; }
      else if (state.failNext) { state.failNext = false; code = 503; result = { error: "synthetic-storage-error" }; }
      else if (input.role !== "access" || input.port !== 26) { code = 409; result = { error: "port-not-access" }; }
      else if (state.assigned) { code = 409; result = { error: "port-occupied" }; }
      else if (input.mac === newMac) state.assigned = true;
      response.writeHead(code, { "content-type": "application/json" }); response.end(JSON.stringify(result));
    }); return;
  }
  response.writeHead(404); response.end();
});

function freePort() {
  return new Promise((resolve, reject) => {
    const probe = net.createServer();
    probe.once("error", reject);
    probe.listen(0, "127.0.0.1", () => { const port = probe.address().port; probe.close(() => resolve(port)); });
  });
}

function findBrowser() {
  const candidates = [process.env.CHROME_PATH, process.env.EDGE_PATH,
    process.env.PROGRAMFILES && path.join(process.env.PROGRAMFILES, "Google", "Chrome", "Application", "chrome.exe"),
    process.env["PROGRAMFILES(X86)"] && path.join(process.env["PROGRAMFILES(X86)"], "Microsoft", "Edge", "Application", "msedge.exe"),
    "/usr/bin/google-chrome", "/usr/bin/chromium", "/usr/bin/microsoft-edge"];
  return candidates.find((candidate) => candidate && fs.existsSync(candidate));
}

function connectCdp(url) {
  return new Promise((resolve, reject) => {
    const ws = new WebSocket(url); let sequence = 0; const pending = new Map(); const exceptions = [];
    ws.addEventListener("message", (event) => {
      const message = JSON.parse(event.data);
      if (message.method === "Runtime.exceptionThrown") exceptions.push(message.params.exceptionDetails.text || "runtime exception");
      if (!message.id || !pending.has(message.id)) return;
      const waiter = pending.get(message.id); pending.delete(message.id);
      message.error ? waiter.reject(new Error(message.error.message)) : waiter.resolve(message.result);
    });
    ws.addEventListener("open", () => resolve({ ws, exceptions, send(method, params = {}) {
      return new Promise((ok, fail) => { const id = ++sequence; pending.set(id, { resolve: ok, reject: fail }); ws.send(JSON.stringify({ id, method, params })); });
    } }));
    ws.addEventListener("error", reject);
  });
}

async function main() {
  const browserPath = findBrowser();
  assert.ok(browserPath, "Install path for Chrome/Edge not found; set CHROME_PATH");
  const profile = fs.mkdtempSync(path.join(os.tmpdir(), "sentinel-topology-chrome-"));
  const screenshot = path.join(os.tmpdir(), "NetworkSentinelTopologyV2-50-device-overview.png");
  const detailScreenshot = path.join(os.tmpdir(), "NetworkSentinelTopologyV2-selected-node-details.png");
  const cdpPort = await freePort();
  let browser; let cdp; let serverPort;
  try {
    await new Promise((resolve, reject) => server.listen(0, "127.0.0.1", (error) => error ? reject(error) : resolve()));
    serverPort = server.address().port;
    console.log(`Fixture listening on 127.0.0.1:${serverPort}`);
    browser = spawn(browserPath, [`--remote-debugging-port=${cdpPort}`, `--user-data-dir=${profile}`, "--no-first-run", "--no-default-browser-check", `http://127.0.0.1:${serverPort}/fixture`], { stdio: "ignore", windowsHide: false });
    const deadline = Date.now() + 20000; let version;
    while (Date.now() < deadline) {
      try { version = await (await fetch(`http://127.0.0.1:${cdpPort}/json/version`)).json(); break; } catch { await new Promise((resolve) => setTimeout(resolve, 200)); }
    }
    assert.ok(version?.Browser, "headed browser CDP did not start");
    console.log(`Headed browser ready: ${version.Browser}`);
    const targets = await (await fetch(`http://127.0.0.1:${cdpPort}/json/list`)).json();
    const target = targets.find((item) => item.type === "page" && item.url.includes(`/fixture`));
    assert.ok(target, "fixture page was not opened");
    cdp = await connectCdp(target.webSocketDebuggerUrl);
    console.log("Connected to isolated fixture via CDP");
    await cdp.send("Page.enable"); await cdp.send("Runtime.enable"); await cdp.send("Emulation.setDeviceMetricsOverride", { width: 1440, height: 900, deviceScaleFactor: 1, mobile: false });
    const evaluate = async (expression) => {
      const result = await cdp.send("Runtime.evaluate", { expression, returnByValue: true, awaitPromise: true });
      if (result.exceptionDetails) throw new Error(result.exceptionDetails.exception?.description || result.exceptionDetails.text);
      return result.result.value;
    };
    const wait = (ms = 150) => new Promise((resolve) => setTimeout(resolve, ms));
    const rect = async (selector) => evaluate(`(()=>{const e=document.querySelector(${JSON.stringify(selector)});if(!e)throw new Error('missing '+${JSON.stringify(selector)});const r=e.getBoundingClientRect();return{x:r.x+r.width/2,y:r.y+r.height/2}})()`);
    const click = async (selector) => { const point = await rect(selector); await cdp.send("Input.dispatchMouseEvent", { type: "mouseMoved", x: point.x, y: point.y }); await cdp.send("Input.dispatchMouseEvent", { type: "mousePressed", x: point.x, y: point.y, button: "left", clickCount: 1 }); await cdp.send("Input.dispatchMouseEvent", { type: "mouseReleased", x: point.x, y: point.y, button: "left", clickCount: 1 }); await wait(); };
    const drag = async (fromSelector, toPoint) => { const point = await rect(fromSelector); await cdp.send("Input.dispatchMouseEvent", { type: "mouseMoved", x: point.x, y: point.y }); await cdp.send("Input.dispatchMouseEvent", { type: "mousePressed", x: point.x, y: point.y, button: "left", clickCount: 1 }); await cdp.send("Input.dispatchMouseEvent", { type: "mouseMoved", x: point.x + toPoint.dx, y: point.y + toPoint.dy, button: "left", buttons: 1 }); await cdp.send("Input.dispatchMouseEvent", { type: "mouseReleased", x: point.x + toPoint.dx, y: point.y + toPoint.dy, button: "left", clickCount: 1 }); await wait(); };
    await cdp.send("Page.navigate", { url: `http://127.0.0.1:${serverPort}/fixture` });
    const loadDeadline = Date.now() + 10000;
    while (Date.now() < loadDeadline && await evaluate("document.readyState !== 'complete' || document.querySelectorAll('.topology-node').length !== 5")) await wait(100);
    assert.equal(await evaluate("document.querySelectorAll('.topology-node').length"), 5, "fixture script rendered before interaction tests");

    assert.equal(await evaluate("document.querySelectorAll('.topology-node').length"), 5, "50 attached clients render as two compact groups beside three infrastructure nodes");
    assert.equal(await evaluate("document.querySelectorAll('.topology-edge').length"), 4, "structural and grouped client links render");
    assert.equal(await evaluate("document.querySelector('#topology-detail-panel').hidden"), true, "details stay hidden until selection");
    assert.equal(await evaluate("document.querySelector('.topology-unassigned-drawer').open"), false, "unassigned list starts compact");
    assert.equal(await evaluate("getComputedStyle(document.querySelector('.topology-unassigned-list')).display"), "none", "collapsed drawer hides its list despite shared legacy styles");
    assert.ok(await evaluate("document.querySelector('.topology-unassigned-drawer').offsetHeight < 60"), "collapsed drawer does not stretch to fill the page");
    assert.equal(await evaluate("document.querySelectorAll('.topology-node[data-icon=group]').length"), 2);
    assert.equal(await evaluate("document.querySelectorAll('.topology-node[data-icon=switch]').length"), 1);
    assert.equal(await evaluate("getComputedStyle(document.querySelector('.topology-edge-lan')).strokeDasharray"), "none", "LAN line is continuous");
    assert.notEqual(await evaluate("getComputedStyle(document.querySelector('.topology-edge-wifi')).strokeDasharray"), "none", "Wi-Fi line is dashed");
    const noScroll = await evaluate("(()=>{const e=document.querySelector('.topology-map-frame');return e.scrollWidth<=e.clientWidth+1&&e.scrollHeight<=e.clientHeight+1})()");
    assert.equal(noScroll, true, "map frame does not create internal scrollbars");
    console.log("Visual frame and grouped 50-device graph verified");
    const overviewData = await cdp.send("Page.captureScreenshot", { format: "png", captureBeyondViewport: true });
    fs.writeFileSync(screenshot, Buffer.from(overviewData.data, "base64"));

    const originalView = await evaluate("document.querySelector('svg').getAttribute('viewBox')");
    await click('[data-topology-zoom="in"]');
    const zoomedView = await evaluate("document.querySelector('svg').getAttribute('viewBox')");
    assert.notEqual(zoomedView, originalView, "zoom changes viewBox");
    await click('[data-topology-zoom="fit"]');
    const beforePan = await evaluate("document.querySelector('svg').getAttribute('viewBox')");
    const panPoint = await evaluate("(()=>{const r=document.querySelector('svg').getBoundingClientRect();return{x:r.left+24,y:r.top+24}})()");
    await cdp.send("Input.dispatchMouseEvent", { type: "mousePressed", x: panPoint.x, y: panPoint.y, button: "left", clickCount: 1 });
    await cdp.send("Input.dispatchMouseEvent", { type: "mouseMoved", x: panPoint.x + 30, y: panPoint.y + 30, button: "left", buttons: 1 });
    await cdp.send("Input.dispatchMouseEvent", { type: "mouseReleased", x: panPoint.x + 30, y: panPoint.y + 30, button: "left", clickCount: 1 });
    await wait();
    assert.notEqual(await evaluate("document.querySelector('svg').getAttribute('viewBox')"), beforePan, "background pan changes viewBox");
    await click('[data-topology-zoom="fit"]');

    const hostBefore = await evaluate("document.querySelector('[data-node-id=host-fixture]').getAttribute('transform')");
    await drag('[data-node-id=host-fixture]', { dx: 54, dy: 28 });
    const saved = await evaluate("JSON.parse(localStorage.getItem('sentinel.network-topology.layout.v2'))");
    assert.notEqual(saved.positions['host-fixture'].x, 0, "individual node position saved locally");
    assert.equal(state.posts, 0, "moving a graph node does not submit topology changes");
    await cdp.send("Page.reload"); await wait(500);
    const hostAfter = await evaluate("document.querySelector('[data-node-id=host-fixture]').getAttribute('transform')");
    console.log(JSON.stringify({ hostBefore, hostAfter, stored: saved.positions["host-fixture"] }));
    assert.notEqual(await evaluate("document.querySelector('[data-node-id=host-fixture]').getAttribute('transform')"), hostBefore, "position is restored after reload");
    console.log("Node move and local persistence verified");
    await click("[data-topology-auto-layout]");
    await wait(400);
    assert.equal((await evaluate("JSON.parse(localStorage.getItem('sentinel.network-topology.layout.v2')).positions['host-fixture'].x")), 0, "automatic layout resets node positions");
    await click('[data-topology-zoom="fit"]');
    await click("[data-topology-fullscreen]");
    console.log("Automatic layout and fullscreen verified");
    assert.equal(await evaluate("document.fullscreenElement?.classList.contains('topology-stage') || false"), true, "fullscreen mode opens");
    await click("[data-topology-fullscreen]");

    await click('[data-node-id="group:switch-fixture|wired"]');
    assert.equal(await evaluate("document.querySelector('#topology-detail-panel').hidden"), false, "selecting group opens details");
    await click(".topology-detail-panel button.secondary");
    assert.equal(await evaluate("document.querySelectorAll('.topology-group-list li').length"), 25, "group expansion lists all 25 attached clients without crowding the map");
    assert.equal(await evaluate("document.querySelectorAll('.topology-node').length"), 5, "expanded group remains one compact graph node");
    const icons = await evaluate("JSON.stringify(Array.from(document.querySelectorAll('.topology-group-list li')).map(e=>e.dataset.icon))");
    for (const kind of ["pc", "smartphone", "camera", "nas"]) assert.ok(JSON.parse(icons).includes(kind), `detailed grouped icon ${kind}`);
    const positions = JSON.parse(await evaluate("JSON.stringify(Array.from(document.querySelectorAll('.topology-node')).map(e=>{const m=e.transform.baseVal.consolidate().matrix;return [m.e,m.f]}))"));
    for (let i = 0; i < positions.length; i += 1) for (let j = i + 1; j < positions.length; j += 1) assert.ok(Math.hypot(positions[i][0] - positions[j][0], positions[i][1] - positions[j][1]) >= 100, "visible radial nodes do not overlap");
    console.log("Group detail and radial separation verified");

    await click('[data-node-id="switch-fixture"]');
    assert.ok(await evaluate("!!document.querySelector('[data-drop-port=\"26\"]')"), "free access port is a drop target");
    assert.equal(await evaluate("!!document.querySelector('[data-drop-port=\"30\"]')"), false, "sensor/SPAN port is never a drop target");
    await evaluate(`(()=>{const card=document.querySelector('[data-topology-device="${newMac}"]');const target=document.querySelector('[data-drop-port="26"]');const transfer=new DataTransfer();transfer.setData('text/plain','${newMac}');card.dispatchEvent(new DragEvent('dragstart',{bubbles:true,dataTransfer:transfer}));target.dispatchEvent(new DragEvent('drop',{bubbles:true,cancelable:true,dataTransfer:transfer}));return true})()`);
    assert.equal(await evaluate("document.querySelector('[name=parent_port]').value"), "26", "drop chooses the physical access port");
    assert.match(await evaluate("document.querySelector('[data-assignment-preview]').textContent"), /Conferma/);
    await evaluate("document.querySelector('[name=confirm_assignment]').checked=true;document.querySelector('form').requestSubmit()"); await wait(200);
    assert.equal(await evaluate("document.querySelector('[data-assignment-preview]').dataset.result"), "ok", "confirmed association persists in the isolated fixture");
    assert.equal(state.assigned, true);
    state.failNext = true;
    await evaluate(`(()=>{const card=document.querySelector('[data-topology-device="${retryMac}"]');const target=document.querySelector('[data-drop-port="26"]');const transfer=new DataTransfer();transfer.setData('text/plain','${retryMac}');card.dispatchEvent(new DragEvent('dragstart',{bubbles:true,dataTransfer:transfer}));target.dispatchEvent(new DragEvent('drop',{bubbles:true,cancelable:true,dataTransfer:transfer}));card.querySelector('[name=confirm_assignment]').checked=true;card.querySelector('form').requestSubmit();return true})()`);
    await wait(200);
    assert.equal(await evaluate(`document.querySelector('[data-topology-device="${retryMac}"] [data-assignment-preview]').dataset.result`), "error", "storage failure is surfaced to the user");
    const sensorResponse = await evaluate(`fetch('/test/assign',{method:'POST',headers:{'content-type':'application/json'},body:JSON.stringify({mac:'${retryMac}',port:30,role:'sensor',confirmed:true})}).then(r=>r.status)`);
    assert.equal(sensorResponse, 409, "isolated server rejects sensor port");

    await evaluate("document.querySelector('.topology-unassigned-drawer').open=false");
    const screenshotData = await cdp.send("Page.captureScreenshot", { format: "png", captureBeyondViewport: true });
    fs.writeFileSync(detailScreenshot, Buffer.from(screenshotData.data, "base64"));
    assert.equal(cdp.exceptions.length, 0, `browser runtime exceptions: ${cdp.exceptions.join(" | ")}`);
    console.log(JSON.stringify({ status: "PASS", browser: version.Browser, fixture: "50 assigned + 2 unassigned synthetic devices", checks: ["radial separation", "typed compact icons", "LAN/Wi-Fi styles", "fit/zoom/pan", "fullscreen", "node drag/local persistence", "auto layout", "group detail 25 clients", "manual drop/confirm", "sensor guard", "storage error"], overviewScreenshot: screenshot, detailScreenshot }));
  } finally {
    if (cdp?.ws?.readyState === WebSocket.OPEN) {
      try { await Promise.race([cdp.send("Browser.close"), new Promise((resolve) => setTimeout(resolve, 1200))]); } catch { /* browser may already have exited */ }
      cdp.ws.close();
    }
    if (browser && browser.exitCode === null) {
      if (process.platform === "win32") {
        const killer = spawn("taskkill", ["/PID", String(browser.pid), "/T", "/F"], { stdio: "ignore", windowsHide: true });
        await new Promise((resolve) => killer.once("exit", resolve));
      } else browser.kill();
      await Promise.race([new Promise((resolve) => browser.once("exit", resolve)), new Promise((resolve) => setTimeout(resolve, 1500))]);
    }
    server.closeAllConnections?.();
    await new Promise((resolve) => server.close(() => resolve()));
    try { fs.rmSync(profile, { recursive: true, force: true, maxRetries: 5, retryDelay: 200 }); }
    catch { console.warn("Browser profile cleanup deferred; it is a new isolated temporary directory."); }
  }
}

main().catch((error) => { console.error(error.stack || error); process.exitCode = 1; });

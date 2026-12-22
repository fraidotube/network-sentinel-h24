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
const state = { assigned: false, failNext: false, posts: 0, wifiAllOffline: false, wifiRecovered: false };
const newMac = "02:00:00:00:00:51";
const retryMac = "02:00:00:00:00:52";

function fixtureData() {
  const nodes = [
    { id: "host-fixture", name: "Sentinel sintetico", type: "sentinel_host", host_local_status: "up", host_external_status: "down", host_external_source: "watchdog fixture", ports: 0 },
    { id: "switch-fixture", name: "Switch sintetico", type: "switch", device_status: null, snmp_status: "verified", snmp_observed: true, telemetry_status: "Stato SNMP osservato negli ultimi 10 minuti", ports: 30 },
    { id: "ap-fixture", name: "Access point sintetico", type: "access_point", device_status: "up", ports: 0 },
    { id: "gs105-fixture", name: "GS105 sintetico", type: "unmanaged_switch", device_status: "unknown", ports: 0, physical_ports: 5, physical_port_labels: { "5": "Porta PS4" } },
  ];
  const port_assignments = [];
  const devices = [];
  const wireless_assignments = [];
  for (let i = 1; i <= 24; i += 1) {
    const mac = `02:00:00:01:${String(i).padStart(2, "0")}:01`;
    const kinds = ["PC", "Smartphone", "Telecamera", "NAS", "Client"];
    devices.push({ mac, name: `${kinds[(i - 1) % kinds.length]} cablato ${String(i).padStart(2, "0")}`, type: kinds[(i - 1) % kinds.length], final_status: i % 7 ? "up" : "down", attachment_type: "wired", parent_node_id: "switch-fixture", parent_port: i, assignment_source: "manual" });
    port_assignments.push({ node_id: "switch-fixture", port: i, role: "access", device_id: mac, assignment_source: "manual", label: `Access ${i}` });
  }
  for (let i = 1; i <= 25; i += 1) {
    const mac = `02:00:00:02:${String(i).padStart(2, "0")}:01`;
    const kinds = ["Smartphone", "PC", "Telecamera", "NAS", "Client"];
    devices.push({ mac, name: `${kinds[(i - 1) % kinds.length]} Wi-Fi ${String(i).padStart(2, "0")}`, type: kinds[(i - 1) % kinds.length], final_status: state.wifiRecovered ? "up" : state.wifiAllOffline || i % 8 === 0 ? "offline" : "up", attachment_type: "wifi", parent_node_id: "ap-fixture", assignment_source: "manual" });
    wireless_assignments.push({ device_id: mac, parent_node_id: "ap-fixture", assignment_source: "manual" });
  }
  port_assignments.push({ node_id: "switch-fixture", port: 26, role: "access", assignment_source: "unknown", label: "Porta libera" });
  port_assignments.push({ node_id: "switch-fixture", port: 27, role: "uplink", assignment_source: "unknown", label: "Uplink" });
  port_assignments.push({ node_id: "switch-fixture", port: 28, role: "ignored", assignment_source: "unknown", label: "Ignorata" });
  port_assignments.push({ node_id: "switch-fixture", port: 29, role: "downlink", assignment_source: "unknown", label: "Downlink" });
  port_assignments.push({ node_id: "switch-fixture", port: 30, role: "sensor", sensor_target_device_id: "02:00:00:03:00:01", sensor_host_node_id: "host-fixture", assignment_source: "manual", label: "SPAN" });
  const newDevice = { mac: newMac, name: "Nuova telecamera", type: "camera", final_status: "pending", attachment_type: state.assigned ? "wired" : "none", parent_node_id: state.assigned ? "switch-fixture" : "", parent_port: state.assigned ? 26 : null, assignment_source: state.assigned ? "manual" : "unknown" };
  const retryDevice = { mac: retryMac, name: "Client retry", type: "pc", final_status: "up", attachment_type: "none" };
  devices.push(newDevice, retryDevice, { mac: "02:00:00:03:00:01", name: "NAS Mirror fixture", category: "server", type: "nas", final_status: "pending", attachment_type: "none", is_security_sensor_endpoint: true }, { mac: "02:00:00:04:00:01", name: "PlayStation4 fixture", category: "multimedia", type: "device", final_status: "up", attachment_type: "passive", parent_node_id: "gs105-fixture", parent_port: 5, assignment_source: "manual" });
  if (state.assigned) port_assignments.find((item) => item.port === 26).device_id = newMac;
  const metrics = Array.from({ length: 30 }, (_, index) => ({ node_id: "switch-fixture", port_number: index + 1, name: `Porta ${index + 1}`, oper_status: index < 25 ? 1 : 2 }));
  return {
    topology: { nodes, links: [
      { from_node: "host-fixture", to_node: "switch-fixture", from_port: 1, to_port: 27, enabled: true },
      { from_node: "host-fixture", to_node: "ap-fixture", from_port: 2, to_port: null, enabled: true },
    ], port_assignments, wireless_assignments, passive_assignments: [{ device_id: "02:00:00:04:00:01", parent_node_id: "gs105-fixture", parent_port: 5, assignment_source: "manual" }] },
    devices, ports: metrics, security_sensor: { snapshot_available: true, eve_present: true, last_stats_available: true },
  };
}

function pageHtml() {
  const payload = JSON.stringify(fixtureData()).replace(/</g, "\\u003c");
  const cards = state.assigned ? "" : [newMac, retryMac].map((mac) => {
    const name = mac === newMac ? "Nuova telecamera" : "Client retry";
    const type = mac === newMac ? "camera" : "pc";
    return `<article class="topology-device-card" draggable="true" data-topology-device="${mac}" data-device-type="${type}" data-device-name="${name}"><span class="topology-device-mini-icon" aria-hidden="true"></span><span class="topology-device-mini-name">${name}</span><i class="topology-legend-dot pending"></i><button type="button" data-association-open data-device-mac="${mac}">Associa</button></article>`;
  }).join("");
  return `<!doctype html><meta charset="utf-8"><title>Fixture topologia sintetica</title><style>:root{--text:#e1ebf8;--soft:#91a7c2;--border:#30435e;--card:#12243c;--card-alt:#0f2036}body{margin:0;padding:16px;background:#081326;color:#e1ebf8;font:14px Arial,sans-serif}</style><style>${style}</style><main class="topology-stage"><div class="topology-toolbar"><div class="topology-legend"><span>LAN</span><span>Wi-Fi</span><i class="topology-legend-dot snmp_available"></i>SNMP osservato<i class="topology-legend-dot mixed"></i>Stato misto/parziale</div><div class="topology-actions"><label><input type="checkbox" data-hide-offline-wifi> Nascondi Wi-Fi offline</label><span data-topology-visible-count></span><button data-topology-zoom="out">−</button><button data-topology-zoom="in">+</button><button data-topology-zoom="fit">Adatta</button><button data-topology-auto-layout>Layout automatico</button><button data-topology-fullscreen>Schermo intero</button></div></div><p class="topology-hint">Sposta nodi e usa zoom/pan</p><div class="topology-map-frame"><svg id="network-topology-canvas" class="topology-canvas" tabindex="0"><g data-topology-world></g></svg><aside class="topology-detail-panel" id="topology-detail-panel" hidden><button data-topology-details-close>×</button><div id="topology-details"></div></aside></div><details class="topology-unassigned-drawer"><summary>Dispositivi non assegnati <span class="count-chip">2</span></summary><div class="topology-unassigned-list">${cards}</div><form class="topology-assignment-module" data-topology-assignment-form hidden><input type="hidden" name="csrf_token" value="fixture"><input type="hidden" name="device_mac"><label>Collegamento<select name="attachment_type" required><option value="">Scegli tipo</option><option value="wired">LAN cablata</option><option value="wifi">Wi-Fi manuale</option><option value="passive">Segmento unmanaged</option><option value="infrastructure">Apparato</option></select></label><label>Apparato<select name="parent_node_id" required><option value="">Scegli apparato</option><option data-node-type="switch" value="switch-fixture">Switch sintetico</option><option data-node-type="access_point" value="ap-fixture">Access point sintetico</option><option data-node-type="unmanaged_switch" value="gs105-fixture">GS105 sintetico</option></select></label><label>Porta<select name="parent_port"><option value="">Porta non specificata</option><option data-node-id="switch-fixture" data-port-kind="wired" value="26">Switch ? 26</option><option data-node-id="gs105-fixture" data-port-kind="passive" value="5">GS105 ? 5</option></select></label><p data-assignment-preview></p><label><input type="checkbox" name="confirm_assignment" required> Confermo</label><div class="topology-assignment-actions"><button type="button" data-assignment-cancel>Annulla</button><button type="submit">Salva</button></div></form></details></main><script id="network-topology-data" type="application/json">${payload}</script><script>${topologyJs}</script><script>document.querySelector('[data-topology-assignment-form]').addEventListener('submit',async e=>{e.preventDefault();const p=e.currentTarget.querySelector('[data-assignment-preview]');const f=e.currentTarget;const r=await fetch('/test/assign',{method:'POST',headers:{'content-type':'application/json'},body:JSON.stringify({mac:f.elements.device_mac.value,port:Number(f.elements.parent_port.value),confirmed:f.elements.confirm_assignment.checked,role:'access'})});const j=await r.json();p.textContent=r.ok?'Associazione salvata':'Errore: '+j.error;p.dataset.result=r.ok?'ok':'error'})</script>`;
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
  if (request.method === "POST" && request.url === "/test/wifi-state") {
    let body = ""; request.on("data", (part) => { body += part; }); request.on("end", () => {
      const input = JSON.parse(body); state.wifiAllOffline = input.mode === "offline"; state.wifiRecovered = input.mode === "recovered";
      response.writeHead(200, { "content-type": "application/json" }); response.end(JSON.stringify({ ok: true }));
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
      const waiter = pending.get(message.id); pending.delete(message.id); clearTimeout(waiter.timer);
      message.error ? waiter.reject(new Error(message.error.message)) : waiter.resolve(message.result);
    });
    ws.addEventListener("open", () => resolve({ ws, exceptions, send(method, params = {}) {
      return new Promise((ok, fail) => { const id = ++sequence; const timer = setTimeout(() => { pending.delete(id); fail(new Error(`CDP timeout: ${method}`)); }, 5000); pending.set(id, { resolve: ok, reject: fail, timer }); ws.send(JSON.stringify({ id, method, params })); });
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
    const target = targets.find((item) => item.type === "page" && item.url === `http://127.0.0.1:${serverPort}/fixture`);
    assert.ok(target, "isolated fixture page was not opened");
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
    const loadDeadline = Date.now() + 10000;
    while (Date.now() < loadDeadline && await evaluate("document.readyState !== 'complete' || document.querySelectorAll('.topology-node').length !== 8")) await wait(100);
    assert.equal(await evaluate("document.querySelectorAll('.topology-node').length"), 8, "fixture script rendered before interaction tests");

    assert.equal(await evaluate("document.querySelectorAll('.topology-node').length"), 8, "50 attached clients render as two compact groups beside three infrastructure nodes");
    assert.equal(await evaluate("document.querySelectorAll('.topology-edge').length"), 6, "structural and grouped client links render");
    const visibleBeforeFilter = await evaluate("document.querySelector('[data-topology-visible-count]').textContent");
    assert.match(visibleBeforeFilter, /50 client/, `visible counter includes all graph clients before filtering: ${visibleBeforeFilter}`);
    await evaluate("(()=>{const e=document.querySelector('[data-hide-offline-wifi]');e.checked=true;e.dispatchEvent(new Event('change',{bubbles:true}))})()");
    assert.equal(await evaluate("document.querySelectorAll('.topology-node').length"), 8, "filter hides offline Wi-Fi clients inside their group without hiding live peers");
    assert.match(await evaluate("document.querySelector('[data-topology-visible-count]').textContent"), /47 client/, "visible count excludes exactly the three offline Wi-Fi fixture clients");
    assert.equal(await evaluate("localStorage.getItem('sentinel.network-topology.hide-offline-wifi.v1')"), "true", "filter preference persists locally");
    assert.ok(await evaluate("!!document.querySelector('[data-node-id=\"group:ap-fixture|wifi\"] .topology-status-mixed')"), "mixed client group is distinguished from unknown");
    await evaluate("fetch('/test/wifi-state',{method:'POST',headers:{'content-type':'application/json'},body:JSON.stringify({mode:'offline'})})");
    await cdp.send("Page.reload"); await wait(300);
    assert.equal(await evaluate("document.querySelectorAll('.topology-node').length"), 7, "all-offline Wi-Fi group and its edge are hidden");
    assert.match(await evaluate("document.querySelector('[data-topology-visible-count]').textContent"), /25 client/, "offline Wi-Fi filter leaves LAN/passive clients visible");
    assert.equal(await evaluate("document.querySelector('[data-hide-offline-wifi]').checked"), true, "filter preference survives data refresh");
    await evaluate("fetch('/test/wifi-state',{method:'POST',headers:{'content-type':'application/json'},body:JSON.stringify({mode:'recovered'})})");
    await cdp.send("Page.reload"); await wait(300);
    assert.equal(await evaluate("document.querySelectorAll('.topology-node').length"), 8, "Wi-Fi clients return after the next data refresh");
    assert.match(await evaluate("document.querySelector('[data-topology-visible-count]').textContent"), /50 client/, "recovered clients are visible while filter remains enabled");
    await evaluate("(()=>{const e=document.querySelector('[data-hide-offline-wifi]');e.checked=false;e.dispatchEvent(new Event('change',{bubbles:true}))})()");
    assert.match(await evaluate("document.querySelector('[data-topology-visible-count]').textContent"), /50 client/, "restoring filter shows clients again");
    assert.equal(await evaluate("document.querySelector('#topology-detail-panel').hidden"), true, "details stay hidden until selection");
    assert.equal(await evaluate("document.querySelector('.topology-unassigned-drawer').open"), false, "unassigned list starts compact");
    assert.equal(await evaluate("getComputedStyle(document.querySelector('.topology-unassigned-list')).display"), "none", "collapsed drawer hides its list despite shared legacy styles");
    assert.ok(await evaluate("document.querySelector('.topology-unassigned-drawer').offsetHeight < 60"), "collapsed drawer does not stretch to fill the page");
    assert.ok(await evaluate("document.querySelector('.topology-stage').getBoundingClientRect().bottom-document.querySelector('.topology-unassigned-drawer').getBoundingClientRect().bottom < 48"), "topology stage height follows its content instead of leaving a blank lower region");
    assert.equal(await evaluate("document.querySelectorAll('.topology-node[data-icon=group]').length"), 2);
    assert.equal(await evaluate("document.querySelectorAll('.topology-node[data-icon=switch]').length"), 2, "managed and unmanaged switches use the switch icon");
    assert.match(await evaluate("document.querySelector('[data-node-id=\\\"switch-fixture\\\"]').getAttribute('aria-label')"), /SNMP osservato di recente/, "fresh SNMP port observations are distinct from Reachability");
    assert.match(await evaluate("document.querySelector('[data-node-id=\\\"gs105-fixture\\\"]').getAttribute('aria-label')"), /Non verificabile/, "unmanaged switch remains unknown without direct telemetry");
    assert.match(await evaluate("document.querySelector('[data-node-id=\\\"host-fixture\\\"]').getAttribute('aria-label')"), /Runtime locale attivo/, "Sentinel host uses its local runtime state, distinct from Reachability");
    assert.match(await evaluate("document.querySelector('.topology-legend').textContent"), /SNMP osservato.*Stato misto/, "legend explains SNMP evidence and mixed group state");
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
    assert.notEqual(await evaluate("document.querySelector('[data-node-id=host-fixture]').getAttribute('transform')"), hostBefore, "position is restored after reload");
    console.log("Node move and local persistence verified");
    await click("[data-topology-auto-layout]");
    await wait(400);
    assert.equal((await evaluate("JSON.parse(localStorage.getItem('sentinel.network-topology.layout.v2')).positions['host-fixture'].x")), 0, "automatic layout resets node positions");
    await click('[data-topology-zoom="fit"]');
    await click("[data-topology-fullscreen]");
    console.log("Automatic layout verified");
    const fullscreenDeadline = Date.now() + 2000;
    while (Date.now() < fullscreenDeadline && !(await evaluate("document.fullscreenElement?.classList.contains('topology-stage') || document.querySelector('.topology-stage')?.classList.contains('topology-fullscreen-fallback') || false"))) await wait(100);
    const fullscreenPass = await evaluate("document.fullscreenElement?.classList.contains('topology-stage') || document.querySelector('.topology-stage')?.classList.contains('topology-fullscreen-fallback') || false");
    assert.equal(fullscreenPass, true, "fullscreen API or viewport fallback opens");
    assert.ok(await evaluate("(()=>{const r=document.querySelector('.topology-stage').getBoundingClientRect();return r.width>=window.innerWidth-1&&r.height>=window.innerHeight-1})()"), "fullscreen mode covers the browser viewport");
    await click("[data-topology-fullscreen]");
    assert.equal(await evaluate("!!document.fullscreenElement || document.querySelector('.topology-stage')?.classList.contains('topology-fullscreen-fallback') || false"), false, "fullscreen mode closes with the same control");

    await click('[data-node-id="group:switch-fixture|wired"]');
    assert.equal(await evaluate("document.querySelector('#topology-detail-panel').hidden"), false, "selecting group opens details");
    assert.equal(await evaluate("(()=>{const a=document.querySelector('.topology-detail-panel').getBoundingClientRect();const b=document.querySelector('.topology-node.is-selected').getBoundingClientRect();return a.right<=b.left||b.right<=a.left||a.bottom<=b.top||b.bottom<=a.top})()"), true, "details panel does not cover the selected node");
    await click(".topology-detail-panel .topology-group-toggle");
    assert.equal(await evaluate("document.querySelectorAll('.topology-node').length"), 31, "expanded wired group renders 24 individual clients on the canvas");
    assert.equal(await evaluate("document.querySelectorAll('.topology-node[data-icon=group]').length"), 1, "unexpanded Wi-Fi group remains aggregated");
    const wiredIcons = JSON.parse(await evaluate("JSON.stringify(Array.from(document.querySelectorAll('.topology-node[data-node-id^=\\\"device:\\\"]')).map(e=>e.dataset.icon))"));
    for (const kind of ["pc", "smartphone", "camera", "nas", "device"]) assert.ok(wiredIcons.includes(kind), `expanded clients use typed icon ${kind}`);
    assert.ok(await evaluate("Array.from(document.querySelectorAll('.topology-node')).every(e=>e.querySelector('.topology-status'))"), "each expanded client has an individual status dot");
    assert.match(await evaluate("Array.from(document.querySelectorAll('.topology-edge-label')).map(e=>e.textContent).join(' ' )"), /P1.*P27/, "configured structural ports are labeled on the link");
    const wiredPositions = JSON.parse(await evaluate("JSON.stringify(Array.from(document.querySelectorAll('.topology-node')).map(e=>{const m=e.transform.baseVal.consolidate().matrix;return [m.e,m.f]}))"));
    for (let i=0;i<wiredPositions.length;i+=1) for (let j=i+1;j<wiredPositions.length;j+=1) assert.ok(Math.hypot(wiredPositions[i][0]-wiredPositions[j][0],wiredPositions[i][1]-wiredPositions[j][1])>=112,"expanded nodes do not overlap");
    const childMac="02:00:00:01:01:01"; const childSelector=`[data-node-id="device:${childMac}"]`;
    await click(childSelector);
    assert.match(await evaluate("document.querySelector('.topology-detail-title').textContent"),/PC cablato 01/,"individual client details open on selection");
    assert.ok(await evaluate("(()=>{const n=document.querySelector('[data-node-id=\\\"device:02:00:00:01:01:01\\\"]'),d=document.querySelector('#topology-detail-panel'),a=n.getBoundingClientRect(),b=d.getBoundingClientRect();return a.right<=b.left||b.right<=a.left||a.bottom<=b.top||b.bottom<=a.top})()"),"detail panel is positioned away from the selected node");
    const childBefore=JSON.parse(await evaluate("JSON.stringify(JSON.parse(localStorage.getItem('sentinel.network-topology.layout.v2')).positions['device:02:00:00:01:01:01'])"));
    const outward=JSON.parse(await evaluate("(()=>{const a=document.querySelector('[data-node-id=\\\"device:02:00:00:01:01:01\\\"]').getBoundingClientRect(),b=document.querySelector('[data-node-id=\\\"switch-fixture\\\"]').getBoundingClientRect(),x=a.left+a.width/2-b.left-b.width/2,y=a.top+a.height/2-b.top-b.height/2,l=Math.hypot(x,y)||1;return JSON.stringify({dx:140*x/l,dy:140*y/l})})()"));
    await drag(childSelector,outward);
    const childMoved=JSON.parse(await evaluate("JSON.stringify(JSON.parse(localStorage.getItem('sentinel.network-topology.layout.v2')).positions['device:02:00:00:01:01:01'])"));
    assert.notDeepEqual(childMoved,childBefore,"expanded client can move and saves only its local position");
    assert.equal(state.posts,0,"client movement does not alter canonical topology");
    await cdp.send("Page.reload"); await wait(500);
    assert.equal(await evaluate("document.querySelectorAll('.topology-node[data-node-id^=\\\"device:\\\"]').length"),26,"expanded state survives reload");
    assert.equal((await evaluate("JSON.parse(localStorage.getItem('sentinel.network-topology.layout.v2')).positions['device:02:00:00:01:01:01'].x")),childMoved.x,"individual position survives reload");
    await click('[data-node-id="group:ap-fixture|wifi"]');
    await click(".topology-detail-panel .topology-group-toggle");
    assert.equal(await evaluate("document.querySelectorAll('.topology-node[data-node-id^=\\\"device:\\\"]').length"),51,"multiple groups can stay expanded together");
    const allPositions=JSON.parse(await evaluate("JSON.stringify(Array.from(document.querySelectorAll('.topology-node')).map(e=>{const m=e.transform.baseVal.consolidate().matrix;return {id:e.dataset.nodeId,x:m.e,y:m.f}}))"));
    let nearest={distance:Infinity}; for(let i=0;i<allPositions.length;i+=1) for(let j=i+1;j<allPositions.length;j+=1){const distance=Math.hypot(allPositions[i].x-allPositions[j].x,allPositions[i].y-allPositions[j].y);if(distance<nearest.distance)nearest={distance,a:allPositions[i].id,b:allPositions[j].id}}
    assert.ok(nearest.distance>=112,"simultaneous groups remain separated");
    const overlappingLabels = JSON.parse(await evaluate("JSON.stringify((()=>{const rows=Array.from(document.querySelectorAll('.topology-edge-label')).map(e=>{const r=e.getBoundingClientRect();return {text:e.textContent,x:r.x,y:r.y,right:r.right,bottom:r.bottom}});const overlaps=[];for(let i=0;i<rows.length;i++)for(let j=i+1;j<rows.length;j++)if(rows[i].x<rows[j].right&&rows[i].right>rows[j].x&&rows[i].y<rows[j].bottom&&rows[i].bottom>rows[j].y)overlaps.push([rows[i].text,rows[j].text]);return overlaps})())"));
    assert.equal(overlappingLabels.length,0,`edge labels do not overlap: ${JSON.stringify(overlappingLabels)}`);
    await click('[data-topology-zoom="fit"]');
    await click(".topology-detail-close");
    await click(childSelector);
    assert.match(await evaluate("document.querySelector('.topology-detail-title').textContent"),/PC cablato 01/,"selecting wired individual after expanding both groups");
    await click(".topology-detail-panel .topology-group-toggle");
    assert.equal(await evaluate("document.querySelectorAll('.topology-node[data-node-id^=\\\"device:\\\"]').length"),27,"Raggruppa client collapses only the selected group");
    assert.equal(await evaluate("document.querySelectorAll('.topology-node[data-icon=group]').length"),1,"collapsed group returns to one aggregate node");
    await click('[data-node-id="group:switch-fixture|wired"]');
    assert.match(await evaluate("document.querySelector('[data-node-id=\\\"group:switch-fixture|wired\\\"]').getAttribute('aria-label')"), /Stato misto/, "mixed client group is not conflated with unknown");
    await click('[data-node-id="group:switch-fixture|wired"]');
    assert.match(await evaluate("document.querySelector('.topology-detail-facts').textContent"), /Online.*Offline/, "group details expose online and offline counts");
    await click(".topology-detail-panel .topology-group-toggle");
    await click('[data-node-id="device:02:00:00:03:00:01"]');
    const sensorFacts = await evaluate("document.querySelector('.topology-detail-facts').textContent");
    assert.match(sensorFacts, /Link SPAN fisico down.*Stato runtime Suricata.*Non esposto/, `sensor details separate physical SPAN from unavailable Suricata runtime status: ${sensorFacts}`);
    await click(".topology-detail-close");
    assert.equal(await evaluate("document.querySelectorAll('.topology-node[data-node-id^=\\\"device:\\\"]').length"),51,"saved individual layout restores on re-expansion");
    console.log("Multi-group expansion, individual movement, persistence, collapse and port labels verified");

    await click('.topology-unassigned-drawer > summary');
    await click('[data-association-open][data-device-mac="02:00:00:00:00:51"]');
    assert.equal(await evaluate("document.querySelectorAll('[data-topology-assignment-form]').length"),1,"all unassigned cards share one association module");
    assert.equal(await evaluate("document.querySelector('[data-topology-assignment-form]').hidden"),false,"Associa opens the dedicated module");
    assert.equal(await evaluate("document.querySelectorAll('.topology-device-card form').length"),0,"association module does not deform device cards");
    assert.ok(await evaluate("(()=>{const f=document.querySelector('[data-topology-assignment-form]');return f.scrollWidth<=f.clientWidth+1&&f.scrollHeight<=f.clientHeight+1})()"),"association module has no internal scrollbars or clipped fields");
    await click('[data-assignment-cancel]');
    assert.equal(await evaluate("document.querySelector('[data-topology-assignment-form]').hidden"),true,"Annulla closes the module");

    await click('[data-node-id="switch-fixture"]');
    assert.ok(await evaluate("!!document.querySelector('[data-drop-port=\\\"26\\\"]')"),"free access port is a drop target");
    assert.equal(await evaluate("!!document.querySelector('[data-drop-port=\\\"30\\\"]')"),false,"sensor/SPAN port is never a drop target");
    await evaluate(`(()=>{const card=document.querySelector('[data-topology-device="${newMac}"]');const target=document.querySelector('[data-drop-port="26"]');const transfer=new DataTransfer();transfer.setData('text/plain','${newMac}');card.dispatchEvent(new DragEvent('dragstart',{bubbles:true,dataTransfer:transfer}));target.dispatchEvent(new DragEvent('drop',{bubbles:true,cancelable:true,dataTransfer:transfer}));return true})()`);
    assert.equal(await evaluate("document.querySelector('[name=parent_port]').value"),"26","drop selects verified access port in shared form");
    assert.equal(await evaluate("document.querySelector('[data-topology-assignment-form]').hidden"),false,"drop opens the shared module");
    await evaluate("document.querySelector('[name=confirm_assignment]').checked=true;document.querySelector('[data-topology-assignment-form]').requestSubmit()"); await wait(200);
    assert.equal(await evaluate("document.querySelector('[data-assignment-preview]').dataset.result"),"ok","confirmed association persists in the isolated fixture");
    assert.equal(state.assigned,true);
    state.failNext=true;
    await evaluate(`(()=>{const card=document.querySelector('[data-topology-device="${retryMac}"]');const target=document.querySelector('[data-drop-port="26"]');const transfer=new DataTransfer();transfer.setData('text/plain','${retryMac}');card.dispatchEvent(new DragEvent('dragstart',{bubbles:true,dataTransfer:transfer}));target.dispatchEvent(new DragEvent('drop',{bubbles:true,cancelable:true,dataTransfer:transfer}));document.querySelector('[name=confirm_assignment]').checked=true;document.querySelector('[data-topology-assignment-form]').requestSubmit();return true})()`);
    await wait(200);
    assert.equal(await evaluate("document.querySelector('[data-assignment-preview]').dataset.result"),"error","storage failure is surfaced to the user");
    const sensorResponse=await evaluate(`fetch('/test/assign',{method:'POST',headers:{'content-type':'application/json'},body:JSON.stringify({mac:'${retryMac}',port:30,role:'sensor',confirmed:true})}).then(r=>r.status)`);
    assert.equal(sensorResponse,409,"isolated server rejects sensor port");
    await evaluate("document.querySelector('.topology-unassigned-drawer').open=false");
    await cdp.send("Emulation.setDeviceMetricsOverride", { width: 390, height: 844, deviceScaleFactor: 1, mobile: true }); await wait(250);
    assert.ok(await evaluate("document.querySelector('.topology-stage').getBoundingClientRect().width<=window.innerWidth+1"), "responsive topology stage fits a narrow viewport");
    assert.ok(await evaluate("document.documentElement.scrollWidth<=window.innerWidth+1"), "responsive page does not introduce a horizontal scrollbar");
    assert.ok(await evaluate("document.querySelector('.topology-stage').getBoundingClientRect().bottom-document.querySelector('.topology-unassigned-drawer').getBoundingClientRect().bottom<48"), "responsive stage height still follows the drawer");
    await evaluate("document.querySelector('.topology-unassigned-drawer').setAttribute('data-empty','true')");
    assert.equal(await evaluate("getComputedStyle(document.querySelector('.topology-unassigned-drawer')).display"), "none", "empty unassigned drawer consumes no layout space");
    await cdp.send("Emulation.setDeviceMetricsOverride", { width: 1440, height: 900, deviceScaleFactor: 1, mobile: false }); await wait(150);
    const screenshotData = await cdp.send("Page.captureScreenshot", { format: "png", captureBeyondViewport: true });
    fs.writeFileSync(detailScreenshot, Buffer.from(screenshotData.data, "base64"));
    assert.equal(cdp.exceptions.length, 0, `browser runtime exceptions: ${cdp.exceptions.join(" | ")}`);
    console.log(JSON.stringify({ status: "PASS", browser: version.Browser, fixture: "50 assigned + 2 unassigned synthetic devices", checks: ["radial separation", "typed compact icons", "LAN/Wi-Fi styles", "fit/zoom/pan", "fullscreen and viewport fallback", "node drag/local persistence", "auto layout", "group details", "manual drop/confirm", "sensor guard", "storage error"], overviewScreenshot: screenshot, detailScreenshot }));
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

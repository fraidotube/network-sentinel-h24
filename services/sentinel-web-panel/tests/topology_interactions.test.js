const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
const path = require("node:path");

class Element {
  constructor(name) {
    this.name = name; this.dataset = {}; this.children = []; this.attributes = {};
    this.listeners = {}; this.className = ""; this._text = "";
    this.classList = {
      add: (value) => { if (!this.className.split(" ").includes(value)) this.className = `${this.className} ${value}`.trim(); },
      remove: (value) => { this.className = this.className.split(" ").filter((item) => item !== value).join(" "); },
    };
  }
  setAttribute(name, value) { this.attributes[name] = String(value); if (name === "class") this.className = String(value); }
  getAttribute(name) { return this.attributes[name]; }
  append(...items) { for (const item of items) { item.parent = this; this.children.push(item); } }
  replaceChildren(...items) { this.children = []; this.append(...items); }
  addEventListener(name, callback) { (this.listeners[name] ||= []).push(callback); }
  closest(selector) {
    if (selector === ".topology-node" && this.className.includes("topology-node")) return this;
    if (selector === "[data-topology-device]" && this.dataset.topologyDevice) return this;
    if (selector === "[data-drop-node]" && this.dataset.dropNode) return this;
    return this.parent?.closest(selector) || null;
  }
  querySelector(selector) { return selector === "[data-assignment-form]" ? this.form : selector === "[data-assignment-preview]" ? this.preview : null; }
  scrollIntoView() {}
  focus() {}
  setPointerCapture() {}
  getBoundingClientRect() { return { width: 900, height: 500 }; }
  get textContent() { return this._text + this.children.map((item) => item.textContent).join(""); }
  set textContent(value) { this._text = String(value); this.children = []; }
}

const svg = new Element("svg");
const world = new Element("g");
const details = new Element("section");
const source = new Element("script");
source.textContent = JSON.stringify({
  topology: {
    nodes: [
      { id: "gateway-fixture", name: "Gateway fixture", type: "router", ports: 0 },
      { id: "switch-fixture", name: "Switch fixture", type: "switch", ports: 1 },
    ],
    links: [],
    port_assignments: [{ node_id: "switch-fixture", port: 1, role: "access", assignment_source: "unknown" }],
    wireless_assignments: [], passive_assignments: [],
  },
  devices: [{ mac: "02:00:00:00:00:41", name: "Fixture client", final_status: "up", attachment_type: "none" }],
  ports: [{ node_id: "switch-fixture", port_number: 1, name: "Port 1", oper_status: 1 }],
});

const form = { elements: { attachment_type: { value: "" }, parent_node_id: { value: "" }, parent_port: { value: "" }, confirm_assignment: { focus() {} } }, querySelector() { return preview; } };
const preview = new Element("p");
const card = new Element("article"); card.dataset.topologyDevice = "02:00:00:00:00:41"; card.form = form;
const zoomIn = new Element("button"); zoomIn.dataset.topologyZoom = "in";
const buttons = [zoomIn];
const documentListeners = {};
const document = {
  getElementById: (id) => ({ "network-topology-canvas": svg, "network-topology-data": source, "topology-details": details })[id] || null,
  createElement: (name) => new Element(name),
  createElementNS: (_ns, name) => new Element(name),
  querySelectorAll: (selector) => selector === "[data-topology-device]" ? [card] : selector === "[data-topology-zoom]" ? buttons : [],
  addEventListener: (name, callback) => { (documentListeners[name] ||= []).push(callback); },
};
svg.querySelector = () => world;
global.document = document;
global.setTimeout = () => 0;
const script = fs.readFileSync(path.join(__dirname, "..", "static", "topology.js"), "utf8");
vm.runInThisContext(script);

const nodes = world.children.filter((item) => item.className.includes("topology-node"));
assert.equal(nodes.length, 2, "infrastructure nodes render; unassigned clients remain in the assignment list");
assert.equal(document.querySelectorAll("[data-topology-device]").length, 1, "unassigned client remains available for manual assignment");
nodes[0].listeners.click[0]();
assert.match(details.textContent, /Gateway fixture/);
zoomIn.listeners.click[0]();
assert.match(world.getAttribute("transform"), /scale\(1\.15\)/);
svg.listeners.pointerdown[0]({ target: svg, pointerId: 7, clientX: 10, clientY: 20 });
svg.listeners.pointermove[0]({ clientX: 40, clientY: 50 });
assert.match(world.getAttribute("transform"), /translate\(30 30\)/);
svg.listeners.pointerup[0]();

nodes[1].listeners.click[0]();
const portTarget = details.children.flatMap((item) => item.children || []).find((item) => item.dataset.dropPort === "1");
assert.ok(portTarget, "configured physical port is a drop target");
const drop = new Event("drop", { bubbles: true, cancelable: true });
Object.defineProperty(drop, "dataTransfer", { value: { getData: () => "02:00:00:00:00:41" } });
Object.defineProperty(drop, "target", { value: portTarget });
documentListeners.drop[0](drop);
assert.equal(form.elements.attachment_type.value, "wired");
assert.equal(form.elements.parent_node_id.value, "switch-fixture");
assert.equal(form.elements.parent_port.value, "1");
assert.match(preview.textContent, /Conferma/);
console.log("Topology DOM interaction smoke: PASS (node selection, zoom, pan, port drop/form mapping)");

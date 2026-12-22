(() => {
  "use strict";
  const svg = document.getElementById("network-topology-canvas");
  const source = document.getElementById("network-topology-data");
  if (!svg || !source) return;

  let data;
  try { data = JSON.parse(source.textContent || "{}"); } catch { return; }
  const topology = data.topology || {};
  const infra = Array.isArray(topology.nodes) ? topology.nodes : [];
  const devices = Array.isArray(data.devices) ? data.devices : [];
  const ports = Array.isArray(data.ports) ? data.ports : [];
  const assignments = Array.isArray(topology.port_assignments) ? topology.port_assignments : [];
  const world = svg.querySelector("[data-topology-world]");
  const details = document.getElementById("topology-details");
  if (!world || !details) return;

  const ns = "http://www.w3.org/2000/svg";
  const typeNames = { sentinel_host: "Host Sentinel", router: "Gateway / router", switch: "Switch managed", unmanaged_switch: "Switch unmanaged", access_point: "Access point", device: "Dispositivo" };
  const attachmentNames = { wired: "Cablato", wifi: "Wi‑Fi", passive: "Segmento unmanaged", infrastructure: "Apparato", none: "Non assegnato" };
  const sourceNames = { automatic: "Automatica", manual: "Manuale confermata", suggested: "Suggerita — da confermare", unknown: "Origine sconosciuta" };
  const statusNames = { up: "Operativo", online: "Operativo", down: "Non raggiungibile", offline: "Non raggiungibile", pending: "In attesa", power_saving: "Risparmio energetico", unknown: "Non verificabile" };
  const nodeById = new Map(infra.map((node) => [String(node.id), node]));
  const deviceByMac = new Map(devices.map((device) => [String(device.mac).toUpperCase(), device]));
  const graphNodes = infra.map((node) => ({ id: String(node.id), kind: "infrastructure", node }));
  const graphById = new Map(graphNodes.map((item) => [item.id, item]));
  const graphEdges = [];
  const representedDevices = new Set();

  for (const link of (Array.isArray(topology.links) ? topology.links : [])) {
    const from = String(link.from_node || "");
    const to = String(link.to_node || "");
    if (nodeById.has(from) && nodeById.has(to)) {
      graphEdges.push({ from, to, kind: "structural", label: link.from_port ? `Porta ${link.from_port}` : (link.to_port ? `Porta ${link.to_port}` : "Link configurato"), enabled: link.enabled !== false });
    }
  }

  for (const device of devices) {
    const kind = String(device.attachment_type || "none");
    const mac = String(device.mac || "").toUpperCase();
    if (!mac || kind === "none" || kind === "infrastructure") continue;
    const id = `device:${mac}`;
    const parent = String(device.parent_node_id || "");
    graphNodes.push({ id, kind: "device", device });
    graphById.set(id, graphNodes[graphNodes.length - 1]);
    representedDevices.add(mac);
    if (nodeById.has(parent)) graphEdges.push({ from: parent, to: id, kind, label: kind === "wired" && device.parent_port ? `Porta ${device.parent_port}` : attachmentNames[kind] || "Associazione configurata", enabled: true });
  }

  for (const assignment of assignments) {
    const mac = String(assignment.device_id || "").toUpperCase();
    if (!mac || representedDevices.has(mac)) continue;
    const id = `device:${mac}`;
    const device = deviceByMac.get(mac) || { mac, name: String(assignment.label || "Dispositivo registrato"), final_status: "unknown", attachment_type: "wired", assignment_source: assignment.assignment_source || "unknown" };
    graphNodes.push({ id, kind: "device", device });
    graphById.set(id, graphNodes[graphNodes.length - 1]);
    representedDevices.add(mac);
    const parent = String(assignment.node_id || "");
    if (nodeById.has(parent)) graphEdges.push({ from: parent, to: id, kind: "wired", label: `Porta ${assignment.port}`, enabled: true });
  }

  for (const collection of [topology.wireless_assignments || [], topology.passive_assignments || []]) {
    for (const assignment of collection) {
      const mac = String(assignment.device_id || "").toUpperCase();
      if (!mac || representedDevices.has(mac)) continue;
      const kind = collection === topology.wireless_assignments ? "wifi" : "passive";
      const id = `device:${mac}`;
      const device = deviceByMac.get(mac) || { mac, name: "Dispositivo registrato", final_status: "unknown", attachment_type: kind, assignment_source: assignment.assignment_source || "unknown" };
      graphNodes.push({ id, kind: "device", device });
      graphById.set(id, graphNodes[graphNodes.length - 1]);
      representedDevices.add(mac);
      const parent = String(assignment.parent_node_id || "");
      if (nodeById.has(parent)) graphEdges.push({ from: parent, to: id, kind, label: attachmentNames[kind], enabled: true });
    }
  }

  const level = new Map(graphNodes.map((item) => [item.id, 0]));
  for (let pass = 0; pass < graphNodes.length; pass += 1) {
    let changed = false;
    for (const edge of graphEdges) {
      const next = Math.min(graphNodes.length, (level.get(edge.from) || 0) + 1);
      if ((level.get(edge.to) || 0) < next) { level.set(edge.to, next); changed = true; }
    }
    if (!changed) break;
  }
  const columns = new Map();
  for (const item of graphNodes) {
    const rank = level.get(item.id) || 0;
    if (!columns.has(rank)) columns.set(rank, []);
    columns.get(rank).push(item);
  }
  const positions = new Map();
  let maxCount = 1;
  for (const list of columns.values()) maxCount = Math.max(maxCount, list.length);
  const height = Math.max(420, maxCount * 145 + 50);
  for (const [rank, list] of columns) {
    list.forEach((item, index) => positions.set(item.id, { x: 45 + rank * 285, y: 35 + index * 145 }));
  }
  const width = Math.max(900, (Math.max(0, ...columns.keys()) + 1) * 285 + 300);
  svg.setAttribute("viewBox", `0 0 ${width} ${height}`);
  svg.setAttribute("width", String(width));
  svg.setAttribute("height", String(height));
  world.replaceChildren();

  const makeSvg = (name, attrs = {}) => {
    const element = document.createElementNS(ns, name);
    for (const [key, value] of Object.entries(attrs)) element.setAttribute(key, String(value));
    return element;
  };
  const makeHtml = (name, text, className) => {
    const element = document.createElement(name);
    if (className) element.className = className;
    element.textContent = text;
    return element;
  };
  const sourceLabel = (value) => sourceNames[value] || sourceNames.unknown;
  const stateLabel = (value) => statusNames[value] || statusNames.unknown;

  for (const edge of graphEdges) {
    const a = positions.get(edge.from);
    const b = positions.get(edge.to);
    if (!a || !b) continue;
    const line = makeSvg("path", { d: `M ${a.x + 212} ${a.y + 44} C ${a.x + 250} ${a.y + 44}, ${b.x - 35} ${b.y + 44}, ${b.x} ${b.y + 44}`, class: `topology-edge topology-edge-${edge.kind}${edge.enabled ? "" : " topology-edge-disabled"}` });
    line.setAttribute("aria-label", edge.label);
    world.append(line);
    const label = makeSvg("text", { x: (a.x + 212 + b.x) / 2, y: (a.y + b.y) / 2 + 34, class: "topology-edge-label" });
    label.textContent = edge.label;
    world.append(label);
  }

  function showNode(item) {
    details.replaceChildren();
    const node = item.node;
    const heading = makeHtml("h3", String(node.name || node.id), "topology-detail-title");
    details.append(heading);
    const facts = document.createElement("dl");
    facts.className = "topology-detail-facts";
    const values = [["Tipo", typeNames[node.type] || node.type || "Non specificato"], ["Stato apparato", node.device_status ? stateLabel(node.device_status) : "Non verificabile da Reachability"], ["Modello", node.model || "Non specificato"], ["Posizione", node.location || "Non specificata"], ["SNMP", node.snmp_status || "Non verificato"], ["Porte dichiarate", node.ports ?? "Non specificate"]];
    if (node.device_binding_configured || node.binding_source) values.push(["Provenienza binding dispositivo", sourceLabel(node.binding_source)]);
    for (const [label, value] of values) { const wrap = document.createElement("div"); wrap.append(makeHtml("dt", label), makeHtml("dd", String(value))); facts.append(wrap); }
    details.append(facts);

    const physical = ports.filter((port) => String(port.node_id) === String(node.id));
    const byPort = new Map(physical.map((port) => [Number(port.port_number), port]));
    const configured = assignments.filter((assignment) => String(assignment.node_id) === String(node.id));
    if (Number(node.ports) > 0) {
      const heading = makeHtml("h4", "Porte e stato osservato"); details.append(heading);
      const list = document.createElement("div"); list.className = "topology-port-list";
      for (let number = 1; number <= Math.min(Number(node.ports), 256); number += 1) {
        const row = document.createElement("div"); row.className = "topology-port-row";
        const config = configured.find((assignment) => Number(assignment.port) === number) || {};
        if (String(config.role || "access") === "access") { row.dataset.dropNode = String(node.id); row.dataset.dropPort = String(number); }
        const observed = byPort.get(number);
        const label = String(config.label || observed?.name || `Porta ${number}`);
        row.append(makeHtml("strong", `${number} · ${label}`));
        const relation = config.device_id || config.downstream_node_id || config.upstream_node_id || "Nessuna associazione";
        row.append(makeHtml("span", String(relation), "muted"));
        row.append(makeHtml("span", observed ? (observed.oper_status === 1 ? "Link up" : observed.oper_status === 2 ? "Link down" : "Stato non verificabile") : "Telemetria non disponibile", "topology-port-state"));
        if (config.assignment_source || config.device_id || config.downstream_node_id || config.upstream_node_id) row.append(makeHtml("small", sourceLabel(config.assignment_source)));
        const link = document.createElement("a"); link.className = "button-link"; link.href = `/network/ports/${encodeURIComponent(node.id)}/${number}/configure`; link.textContent = "Configura"; row.append(link);
        list.append(row);
      }
      details.append(list);
    }
    if (["router", "access_point"].includes(String(node.type))) {
      const drop = makeHtml("p", "Trascina qui per proporre un’associazione Wi‑Fi manuale a questo apparato; verrà richiesta conferma.", "topology-drop-target");
      drop.dataset.dropNode = String(node.id); drop.dataset.dropType = "wifi"; details.append(drop);
    }
    if (String(node.type) === "unmanaged_switch") {
      const drop = makeHtml("p", "Trascina qui per proporre un’associazione manuale al segmento unmanaged; verrà richiesta conferma.", "topology-drop-target");
      drop.dataset.dropNode = String(node.id); drop.dataset.dropType = "passive"; details.append(drop);
    }
  }

  function showDevice(item) {
    const device = item.device;
    details.replaceChildren(makeHtml("h3", String(device.name || device.mac), "topology-detail-title"));
    const facts = document.createElement("dl"); facts.className = "topology-detail-facts";
    const values = [["Stato dispositivo", stateLabel(device.final_status)], ["Associazione", attachmentNames[device.attachment_type] || "Configurata"], ["Provenienza", sourceLabel(device.assignment_source)], ["Apparato padre", device.parent_node_name || device.parent_node_id || "Non specificato"], ["Porta", device.parent_port || "Non applicabile"], ["Identificativo", device.mac || "Non disponibile"]];
    for (const [label, value] of values) { const wrap = document.createElement("div"); wrap.append(makeHtml("dt", label), makeHtml("dd", String(value))); facts.append(wrap); }
    details.append(facts);
  }

  for (const item of graphNodes) {
    const point = positions.get(item.id);
    const group = makeSvg("g", { transform: `translate(${point.x} ${point.y})`, class: `topology-node topology-node-${item.kind}`, tabindex: 0, role: "button", "aria-label": item.kind === "device" ? String(item.device.name || item.device.mac) : String(item.node.name || item.node.id) });
    const rect = makeSvg("rect", { x: 0, y: 0, width: 215, height: 88, rx: 12, class: "topology-node-box" }); group.append(rect);
    const title = makeSvg("text", { x: 12, y: 25, class: "topology-node-title" }); title.textContent = String(item.kind === "device" ? (item.device.name || item.device.mac) : (item.node.name || item.node.id)); group.append(title);
    const subtype = makeSvg("text", { x: 12, y: 47, class: "topology-node-subtitle" }); subtype.textContent = item.kind === "device" ? attachmentNames[item.device.attachment_type] || "Dispositivo" : typeNames[item.node.type] || String(item.node.type || "Apparato"); group.append(subtype);
    const state = makeSvg("text", { x: 12, y: 68, class: "topology-node-state" }); state.textContent = item.kind === "device" ? stateLabel(item.device.final_status) : (item.node.device_status ? stateLabel(item.node.device_status) : `SNMP · ${item.node.snmp_status || "non verificato"}`); group.append(state);
    const select = () => item.kind === "device" ? showDevice(item) : showNode(item);
    group.addEventListener("click", select); group.addEventListener("keydown", (event) => { if (event.key === "Enter" || event.key === " ") { event.preventDefault(); select(); } });
    if (item.kind === "infrastructure" && ["router", "access_point"].includes(String(item.node.type))) { group.dataset.dropNode = item.id; group.dataset.dropType = "wifi"; }
    if (item.kind === "infrastructure" && String(item.node.type) === "unmanaged_switch") { group.dataset.dropNode = item.id; group.dataset.dropType = "passive"; }
    world.append(group);
  }

  const cards = new Map(Array.from(document.querySelectorAll("[data-topology-device]")).map((card) => [String(card.dataset.topologyDevice).toUpperCase(), card]));
  document.addEventListener("dragstart", (event) => {
    if (event.target.closest?.("form,button,input,select,label")) return;
    const card = event.target.closest?.("[data-topology-device]");
    if (!card || !event.dataTransfer) return;
    event.dataTransfer.setData("text/plain", String(card.dataset.topologyDevice));
    event.dataTransfer.effectAllowed = "link";
    card.classList.add("topology-dragging");
  });
  document.addEventListener("dragend", (event) => event.target.closest?.("[data-topology-device]")?.classList.remove("topology-dragging"));
  function setTarget(target, mac, kind, nodeId, portNumber = "") {
    const card = cards.get(String(mac).toUpperCase());
    const form = card?.querySelector("[data-assignment-form]");
    if (!form) return;
    form.elements.attachment_type.value = kind;
    form.elements.parent_node_id.value = nodeId;
    form.elements.parent_port.value = portNumber;
    const preview = form.querySelector("[data-assignment-preview]");
    if (preview) preview.textContent = `Associazione ${attachmentNames[kind]} selezionata su ${nodeById.get(nodeId)?.name || nodeId}${portNumber ? `, porta ${portNumber}` : ""}. Conferma prima di salvare.`;
    card.scrollIntoView({ behavior: "smooth", block: "nearest" });
    form.elements.confirm_assignment.focus();
    target.classList.add("topology-drop-complete");
    setTimeout(() => target.classList.remove("topology-drop-complete"), 1200);
  }
  document.addEventListener("dragover", (event) => {
    const target = event.target.closest?.("[data-drop-node]");
    if (target) { event.preventDefault(); target.classList.add("topology-drop-active"); if (event.dataTransfer) event.dataTransfer.dropEffect = "link"; }
  });
  document.addEventListener("dragleave", (event) => event.target.closest?.("[data-drop-node]")?.classList.remove("topology-drop-active"));
  document.addEventListener("drop", (event) => {
    const target = event.target.closest?.("[data-drop-node]");
    if (!target) return;
    event.preventDefault(); target.classList.remove("topology-drop-active");
    const mac = event.dataTransfer?.getData("text/plain") || "";
    if (target.dataset.dropPort) setTarget(target, mac, "wired", target.dataset.dropNode, target.dataset.dropPort);
    else if (target.dataset.dropType) setTarget(target, mac, target.dataset.dropType, target.dataset.dropNode);
    else { showNode(graphById.get(target.dataset.dropNode)); }
  });

  let scale = 1; let panX = 0; let panY = 0; let panStart = null;
  const applyTransform = () => world.setAttribute("transform", `translate(${panX} ${panY}) scale(${scale})`);
  const zoom = (direction) => { scale = Math.max(0.45, Math.min(2.4, scale * direction)); applyTransform(); };
  document.querySelectorAll("[data-topology-zoom]").forEach((button) => button.addEventListener("click", () => {
    const action = button.dataset.topologyZoom;
    if (action === "reset") { scale = 1; panX = 0; panY = 0; } else zoom(action === "in" ? 1.15 : 1 / 1.15);
    applyTransform();
  }));
  svg.addEventListener("wheel", (event) => { event.preventDefault(); zoom(event.deltaY < 0 ? 1.08 : 1 / 1.08); }, { passive: false });
  svg.addEventListener("pointerdown", (event) => {
    if (event.target.closest?.(".topology-node")) return;
    panStart = { x: event.clientX, y: event.clientY, panX, panY };
    svg.setPointerCapture(event.pointerId); svg.classList.add("topology-panning");
  });
  svg.addEventListener("pointermove", (event) => {
    if (!panStart) return;
    const bounds = svg.getBoundingClientRect();
    const ratio = width / Math.max(bounds.width, 1);
    panX = panStart.panX + (event.clientX - panStart.x) * ratio;
    panY = panStart.panY + (event.clientY - panStart.y) * ratio;
    applyTransform();
  });
  const stopPan = () => { panStart = null; svg.classList.remove("topology-panning"); };
  svg.addEventListener("pointerup", stopPan); svg.addEventListener("pointercancel", stopPan);
})();

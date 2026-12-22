(() => {
  "use strict";

  const svg = document.getElementById("network-topology-canvas");
  const source = document.getElementById("network-topology-data");
  const world = svg?.querySelector("[data-topology-world]");
  const details = document.getElementById("topology-detail-panel");
  if (!svg || !source || !world || !details) return;

  let data;
  try { data = JSON.parse(source.textContent || "{}"); } catch { return; }
  const topology = data.topology || {};
  const infra = Array.isArray(topology.nodes) ? topology.nodes : [];
  const devices = Array.isArray(data.devices) ? data.devices : [];
  const ports = Array.isArray(data.ports) ? data.ports : [];
  const portAssignments = Array.isArray(topology.port_assignments) ? topology.port_assignments : [];
  const nodeById = new Map(infra.map((node) => [String(node.id), node]));
  const deviceByMac = new Map(devices.filter((item) => item?.mac).map((item) => [String(item.mac).toUpperCase(), item]));
  const layoutKey = "sentinel.network-topology.layout.v2";
  const wifiFilterKey = "sentinel.network-topology.hide-offline-wifi.v1";
  const statusNames = { up: "Raggiungibile", online: "Raggiungibile", down: "Non raggiungibile", offline: "Non raggiungibile", pending: "In attesa", power_saving: "Risparmio energetico", snmp_available: "SNMP osservato di recente", snmp_unavailable: "SNMP non disponibile", mixed: "Stato misto/parziale", runtime_up: "Runtime locale attivo", runtime_down: "Runtime locale non operativo", runtime_partial: "Runtime locale parziale", grace: "Heartbeat esterno in ritardo", new: "Heartbeat esterno mai confermato", paused: "Heartbeat esterno in pausa", unknown: "Non verificabile" };
  const typeNames = { sentinel_host: "Host Sentinel", router: "Router", switch: "Switch", unmanaged_switch: "Switch unmanaged", access_point: "Access point", nas: "NAS", pc: "Computer", smartphone: "Smartphone", camera: "Telecamera", device: "Dispositivo" };
  const attachmentNames = { wired: "LAN", wifi: "Wi-Fi", passive: "Segmento unmanaged", sensor: "Collegamento SPAN passivo", infrastructure: "Binding infrastrutturale", none: "Non assegnato" };
  const sourceNames = { automatic: "Automatica", manual: "Manuale confermata", suggested: "Suggerita", unknown: "Origine sconosciuta" };
  const normalizeStatus = (value) => {
    const raw = String(value || "unknown").trim().toLowerCase().replace(/[ -]+/g, "_");
    return ({ online: "up", healthy: "up", ok: "up", operational: "up", offline: "down", unreachable: "down", failed: "down", error: "down", critical: "down", warning: "mixed", degraded: "mixed", disabled: "unknown", unavailable: "unknown", not_available: "unknown", no_data: "unknown", stale: "unknown", unknown: "unknown" })[raw] || (["up", "down", "pending", "power_saving", "mixed"].includes(raw) ? raw : "unknown");
  };
  const statusKey = (value) => ["snmp_available", "snmp_unavailable", "runtime_up", "runtime_down", "runtime_partial"].includes(String(value)) ? String(value) : normalizeStatus(value);
  const infrastructureStatus = (node) => {
    if (node.type === "sentinel_host") {
      const local = normalizeStatus(node.host_local_status);
      return local === "up" ? "runtime_up" : local === "down" ? "runtime_down" : local === "mixed" ? "runtime_partial" : "unknown";
    }
    if (node.type === "unmanaged_switch") return "unknown";
    const reachability = normalizeStatus(node.device_status);
    if (["up", "down"].includes(reachability)) return reachability;
    if (node.type === "switch" && node.snmp_observed === true) return "snmp_available";
    if (node.device_status) return reachability;
    return "unknown";
  };
  const statusLabel = (value) => statusNames[String(value || "").trim().toLowerCase().replace(/[ -]+/g, "_")] || statusNames[statusKey(value)] || statusNames.unknown;
  const sourceLabel = (value) => sourceNames[value] || sourceNames.unknown;
  const safeMac = (value) => String(value || "").toUpperCase();
  const attachmentPortLabel = (kind, value) => {
    const port = Number(value);
    if (!Number.isInteger(port) || port < 1) return "";
    if (kind === "wired") return `Porta ${port}`;
    if (kind === "passive") return `Porta fisica dichiarata ${port}`;
    if (kind === "sensor") return `SPAN · porta ${port} configurata`;
    return "";
  };
  const positions = new Map();
  const expandedGroups = new Set();
  const hideOfflineWifi = (() => { try { return localStorage.getItem(wifiFilterKey) === "true"; } catch { return false; } })();
  let filterOfflineWifi = hideOfflineWifi;
  let savedLayout = { positions: {}, expanded: [] };
  try {
    const stored = JSON.parse(localStorage.getItem(layoutKey) || "{}");
    if (stored && stored.version === 2) savedLayout = stored;
  } catch { /* local layout is optional; the backend topology remains authoritative */ }
  for (const [id, point] of Object.entries(savedLayout.positions || {})) {
    if (Number.isFinite(point?.x) && Number.isFinite(point?.y)) positions.set(id, { x: point.x, y: point.y });
  }
  for (const id of Array.isArray(savedLayout.expanded) ? savedLayout.expanded : []) expandedGroups.add(String(id));

  const entries = new Map();
  function registerDevice(mac, parentId, kind, sourceName, port = null, label = "") {
    const id = safeMac(mac);
    if (!id || !nodeById.has(String(parentId))) return;
    const device = deviceByMac.get(id) || { mac: id, name: label || "Dispositivo registrato", final_status: "unknown" };
    entries.set(id, { id: `device:${id}`, mac: id, device, parentId: String(parentId), kind, source: sourceName || "unknown", port, label });
  }
  for (const device of devices) {
    const kind = String(device.attachment_type || "none");
    if (["wired", "wifi", "passive"].includes(kind)) registerDevice(device.mac, device.parent_node_id, kind, device.assignment_source, device.parent_port, device.name);
    if (device.is_security_sensor_endpoint) {
      const sensor = portAssignments.find((assignment) => safeMac(assignment.sensor_target_device_id) === safeMac(device.mac));
      if (sensor) registerDevice(device.mac, sensor.node_id, "sensor", "manual", sensor.port, device.name);
    }
  }
  for (const item of portAssignments) if (item.device_id) registerDevice(item.device_id, item.node_id, "wired", item.assignment_source, item.port, item.label);
  for (const item of (topology.wireless_assignments || [])) registerDevice(item.device_id, item.parent_node_id, "wifi", item.assignment_source);
  for (const item of (topology.passive_assignments || [])) registerDevice(item.device_id, item.parent_node_id, "passive", item.assignment_source);

  const structuralEdges = [];
  const incoming = new Set();
  for (const link of (Array.isArray(topology.links) ? topology.links : [])) {
    const from = String(link.from_node || "");
    const to = String(link.to_node || "");
    if (nodeById.has(from) && nodeById.has(to)) {
      const fromPort = Number(link.from_port); const toPort = Number(link.to_port);
      const verifiedPorts = [Number.isInteger(fromPort) && fromPort > 0 ? `P${fromPort}` : "", Number.isInteger(toPort) && toPort > 0 ? `P${toPort}` : ""].filter(Boolean);
      structuralEdges.push({ from, to, kind: "lan", enabled: link.enabled !== false, title: verifiedPorts.length ? `Porte ${verifiedPorts.join(" ↔ ")}` : "Collegamento configurato", label: verifiedPorts.join(" ↔ ") });
      incoming.add(to);
    }
  }

  const infraLevel = new Map();
  const roots = infra.filter((node) => String(node.type) === "sentinel_host");
  const startNodes = roots.length ? roots : infra.filter((node) => !incoming.has(String(node.id)));
  for (const node of (startNodes.length ? startNodes : infra.slice(0, 1))) infraLevel.set(String(node.id), 0);
  for (let pass = 0; pass < infra.length; pass += 1) {
    let changed = false;
    for (const edge of structuralEdges) {
      if (infraLevel.has(edge.from) && !infraLevel.has(edge.to)) { infraLevel.set(edge.to, infraLevel.get(edge.from) + 1); changed = true; }
    }
    if (!changed) break;
  }
  for (const node of infra) if (!infraLevel.has(String(node.id))) infraLevel.set(String(node.id), 1);

  const groups = new Map();
  for (const entry of entries.values()) {
    const key = `${entry.parentId}|${entry.kind}`;
    if (!groups.has(key)) groups.set(key, []);
    groups.get(key).push(entry);
  }
  const baseGraphNodes = infra.map((node) => ({ id: String(node.id), kind: "infrastructure", node, level: infraLevel.get(String(node.id)) || 0 }));
  const baseGraphEdges = structuralEdges.slice();
  const groupItems = new Map();
  for (const [key, children] of groups) {
    children.sort((a, b) => String(a.device.name || a.mac).localeCompare(String(b.device.name || b.mac), "it"));
    const parentLevel = infraLevel.get(children[0].parentId) || 0;
    if (children.length > 1) {
      const id = `group:${key}`;
      const item = { id, kind: "group", children, parentId: children[0].parentId, linkKind: children[0].kind, level: parentLevel + 1, key };
      baseGraphNodes.push(item); groupItems.set(key, item);
      baseGraphEdges.push({ from: children[0].parentId, to: id, kind: children[0].kind, enabled: true, title: `${children.length} client` });
    } else {
      for (const child of children) {
        baseGraphNodes.push({ ...child, kind: "device", linkKind: child.kind, level: parentLevel + 1 });
        const label = attachmentPortLabel(child.kind, child.port);
        baseGraphEdges.push({ from: child.parentId, to: child.id, kind: child.kind, enabled: true, title: label || attachmentNames[child.kind], label });
      }
    }
  }
  const knownNodeIds = new Set(baseGraphNodes.map((item) => item.id));
  for (const group of groupItems.values()) for (const child of group.children) knownNodeIds.add(child.id);
  let graphNodes = [];
  let graphEdges = [];
  function refreshVisibleGraph() {
    const visibleChildren = (group) => group.children.filter((child) => !(filterOfflineWifi && child.kind === "wifi" && normalizeStatus(child.device.final_status) === "down"));
    graphNodes = baseGraphNodes.flatMap((item) => {
      if (item.kind !== "group") return [item];
      const children = visibleChildren(item);
      if (!children.length) return [];
      const visible = { ...item, children };
      return expandedGroups.has(item.key) ? [] : [visible];
    });
    graphEdges = baseGraphEdges.flatMap((edge) => {
      const item = baseGraphNodes.find((node) => node.id === edge.to && node.kind === "group");
      if (!item) return [edge];
      const count = visibleChildren(item).length;
      return !expandedGroups.has(item.key) && count > 0 ? [{ ...edge, title: `${count} client visibili` }] : [];
    });
    for (const group of groupItems.values()) {
      if (!expandedGroups.has(group.key)) continue;
      const children = visibleChildren(group);
      if (!children.length) continue;
      for (const child of children) {
        graphNodes.push({ ...child, kind: "device", level: group.level, parentId: group.parentId, linkKind: group.linkKind, groupKey: group.key });
        const label = attachmentPortLabel(child.kind, child.port);
        graphEdges.push({ from: child.parentId, to: child.id, kind: child.kind, enabled: true, title: label || attachmentNames[child.kind], label });
      }
    }
  }

  function automaticLayout() {
    const rings = new Map();
    for (const item of baseGraphNodes) {
      if (!rings.has(item.level)) rings.set(item.level, []);
      rings.get(item.level).push(item);
    }
    for (const [level, list] of rings) {
      list.sort((a, b) => a.id.localeCompare(b.id));
      if (level === 0 && list.length === 1) { positions.set(list[0].id, { x: 0, y: 0 }); continue; }
      const radius = Math.max(230 * Math.max(level, 1), list.length * 118 / (2 * Math.PI));
      const offset = level % 2 ? -Math.PI / 2 : -Math.PI / 2 + Math.PI / Math.max(list.length, 2);
      list.forEach((item, index) => {
        const angle = offset + index * (Math.PI * 2 / list.length);
        positions.set(item.id, { x: Math.cos(angle) * radius, y: Math.sin(angle) * radius });
      });
    }
  }
  automaticLayout();
  for (const [id, point] of Object.entries(savedLayout.positions || {})) {
    if (knownNodeIds.has(id) && Number.isFinite(point?.x) && Number.isFinite(point?.y)) positions.set(id, { x: point.x, y: point.y });
  }
  for (const id of [...positions.keys()]) if (!knownNodeIds.has(id)) positions.delete(id);
  refreshVisibleGraph();
  initializeExpandedPositions();

  const ns = "http://www.w3.org/2000/svg";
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
  function persistLayout() {
    try {
      localStorage.setItem(layoutKey, JSON.stringify({ version: 2, positions: Object.fromEntries(positions), expanded: [...expandedGroups] }));
    } catch { /* keep interaction usable when browser storage is unavailable */ }
  }
  function initializeExpandedPositions() {
    const occupied = graphNodes.map((node) => positions.get(node.id)).filter(Boolean).map((point) => ({ ...point }));
    const groupList = [...groupItems.values()];
    for (const group of groupList) {
      if (!expandedGroups.has(group.key)) continue;
      const parent = positions.get(group.parentId) || { x: 0, y: 0 };
      const parentAngle = Math.hypot(parent.x, parent.y) > 80 ? Math.atan2(parent.y, parent.x) : (Array.from(group.key).reduce((sum, char) => sum + char.charCodeAt(0), 0) % 360) * Math.PI / 180;
      const sameParent = groupList.filter((item) => item.parentId === group.parentId);
      const groupOffset = sameParent.indexOf(group) * (210 + Math.ceil(group.children.length / 10) * 145 + 150);
      group.children.forEach((child, index) => {
        if (positions.has(child.id)) return;
        const ring = Math.floor(index / 10);
        const ringIndex = index % 10;
        const ringCount = Math.min(10, group.children.length - ring * 10);
        const radius = 210 + ring * 145 + groupOffset;
        const angle = parentAngle + (ringIndex * Math.PI * 2 / ringCount);
        let candidate = { x: parent.x + Math.cos(angle) * radius, y: parent.y + Math.sin(angle) * radius };
        for (let attempt = 0; attempt < 96 && occupied.some((point) => Math.hypot(point.x - candidate.x, point.y - candidate.y) < 112); attempt += 1) {
          const turn = (attempt + 1) * 2.399963229728653;
          const extraRadius = Math.floor((attempt + 1) / 16) * 48;
          candidate = { x: parent.x + Math.cos(angle + turn) * (radius + extraRadius), y: parent.y + Math.sin(angle + turn) * (radius + extraRadius) };
        }
        positions.set(child.id, candidate); occupied.push(candidate);
      });
    }
  }
  function screenPoint(event) {
    const point = svg.createSVGPoint();
    point.x = event.clientX; point.y = event.clientY;
    return point.matrixTransform(svg.getScreenCTM().inverse());
  }
  function nodeIcon(item) {
    if (item.kind === "group") return "group";
    const text = String(item.kind === "infrastructure" ? item.node.type : item.device.category || item.device.type || "other").toLowerCase();
    if (item.kind === "infrastructure") {
      if (text.includes("access_point")) return "access_point";
      if (text.includes("switch") || text.includes("unmanaged")) return "switch";
      if (text.includes("sentinel_host")) return "server";
      if (text.includes("router")) return "router";
    }
    if (["camera", "telecamera"].includes(text)) return "camera";
    if (["server", "nas"].includes(text)) return "nas";
    if (["computer", "pc"].includes(text)) return "pc";
    if (["mobile", "smartphone", "tablet", "telefono", "telefono / tablet"].includes(text)) return "smartphone";
    return "device";
  }
  function addIcon(group, icon) {
    const glyph = makeSvg("g", { class: `topology-glyph topology-glyph-${icon}`, "data-icon": icon, "aria-hidden": "true" });
    if (icon === "router" || icon === "access_point") {
      glyph.append(makeSvg("path", { d: "M-19 4 H19 M-12 11 H12", class: "glyph-stroke" }));
      glyph.append(makeSvg("circle", { cx: -12, cy: 4, r: 2, class: "glyph-led" }), makeSvg("circle", { cx: 0, cy: 4, r: 2, class: "glyph-led" }), makeSvg("circle", { cx: 12, cy: 4, r: 2, class: "glyph-led" }));
      if (icon === "access_point") glyph.append(makeSvg("path", { d: "M-11-8 Q0-18 11-8 M-7-5 Q0-11 7-5", class: "glyph-stroke" }));
      else glyph.append(makeSvg("path", { d: "M-8-10 L0-16 8-10", class: "glyph-stroke" }));
    } else if (icon === "switch") {
      glyph.append(makeSvg("rect", { x: -20, y: -11, width: 40, height: 23, rx: 5, class: "glyph-fill" }));
      for (let x = -12; x <= 12; x += 8) glyph.append(makeSvg("circle", { cx: x, cy: 1, r: 1.8, class: "glyph-on-fill" }));
      glyph.append(makeSvg("path", { d: "M-10-5 H10", class: "glyph-detail" }));
    } else if (icon === "nas" || icon === "server") {
      for (let y = -13; y <= 7; y += 10) {
        glyph.append(makeSvg("rect", { x: -17, y, width: 34, height: 8, rx: 2, class: "glyph-fill" }));
        glyph.append(makeSvg("circle", { cx: 11, cy: y + 4, r: 1.5, class: "glyph-on-fill" }));
      }
    } else if (icon === "pc") {
      glyph.append(makeSvg("rect", { x: -17, y: -14, width: 34, height: 24, rx: 3, class: "glyph-fill" }));
      glyph.append(makeSvg("path", { d: "M0 10 V15 M-9 16 H9", class: "glyph-stroke" }));
    } else if (icon === "smartphone") {
      glyph.append(makeSvg("rect", { x: -11, y: -17, width: 22, height: 35, rx: 5, class: "glyph-fill" }));
      glyph.append(makeSvg("circle", { cx: 0, cy: 13, r: 1.4, class: "glyph-on-fill" }));
    } else if (icon === "camera") {
      glyph.append(makeSvg("path", { d: "M-18-8 H-7 L-3-13 H8 L12-8 H18 V12 H-18 Z", class: "glyph-fill" }));
      glyph.append(makeSvg("circle", { cx: 1, cy: 2, r: 7, class: "glyph-stroke" }));
    } else if (icon === "group") {
      glyph.append(makeSvg("circle", { cx: -8, cy: -6, r: 7, class: "glyph-fill" }), makeSvg("circle", { cx: 8, cy: -6, r: 7, class: "glyph-fill" }));
      glyph.append(makeSvg("path", { d: "M-20 14 Q-18 2-8 2 Q0 2 0 14 M0 14 Q2 2 10 2 Q19 2 20 14", class: "glyph-stroke" }));
    } else {
      glyph.append(makeSvg("path", { d: "M0-19 16-10 16 9 0 18-16 9-16-10 Z", class: "glyph-fill" }));
      glyph.append(makeSvg("circle", { cx: 0, cy: 0, r: 4, class: "glyph-on-fill" }));
    }
    group.append(glyph);
  }
  function detailHeading(label) {
    const header = makeHtml("div", "", "topology-detail-header");
    header.append(makeHtml("h3", label, "topology-detail-title"));
    const close = makeHtml("button", "×", "topology-detail-close");
    close.type = "button"; close.setAttribute("aria-label", "Chiudi dettagli");
    close.addEventListener("click", () => { details.hidden = true; svg.querySelectorAll(".topology-node.is-selected").forEach((node) => node.classList.remove("is-selected")); });
    header.append(close); details.replaceChildren(header); details.hidden = false;
  }
  function detailFacts(rows) {
    const list = document.createElement("dl"); list.className = "topology-detail-facts";
    for (const [label, value] of rows) {
      const row = document.createElement("div");
      row.append(makeHtml("dt", label), makeHtml("dd", String(value ?? "Non specificato")));
      list.append(row);
    }
    details.append(list);
  }
  function showNode(item) {
    const node = item.node;
    detailHeading(String(node.name || node.id));
    const snmpConfig = node.snmp_status === "verified" ? "Configurazione verificata" : node.snmp_status === "not_verified" ? "Configurazione non verificata" : node.snmp_status || "Non dichiarato";
    const facts = [["Tipo", typeNames[node.type] || node.type || "Apparato"]];
    if (node.type === "sentinel_host") {
      const local = normalizeStatus(node.host_local_status);
      const localLabel = local === "up" ? statusNames.runtime_up : local === "down" ? statusNames.runtime_down : local === "mixed" ? statusNames.runtime_partial : statusNames.unknown;
      facts.push(["Stato locale Sentinel", localLabel], ["Verifica esterna", `${statusLabel(node.host_external_status)} · ${node.host_external_source || "watchdog"}`]);
    } else {
      facts.push(["Reachability", node.device_status ? statusLabel(node.device_status) : "Non disponibile per questo apparato"]);
    }
    if (node.type === "switch") facts.push(["Stato SNMP operativo", node.snmp_observed ? statusLabel("snmp_available") : "Nessuna osservazione recente; stato non verificabile"]);
    facts.push(["Configurazione SNMP", snmpConfig], ["Telemetria porte", node.telemetry_status || "Non disponibile"], ["Modello", node.model || "Non specificato"], ["Posizione", node.location || "Non specificata"], ["Provenienza binding", sourceLabel(node.binding_source)], ["Porte dichiarate", node.ports ?? "Non specificate"]);
    detailFacts(facts);
    const configured = portAssignments.filter((assignment) => String(assignment.node_id) === String(node.id));
    const observed = ports.filter((port) => String(port.node_id) === String(node.id));
    if (configured.length || observed.length || Number(node.ports) > 0) {
      details.append(makeHtml("h4", "Porte e stato osservato"));
      const list = document.createElement("div"); list.className = "topology-port-list";
      const count = Math.min(Number(node.ports) || 0, 256);
      for (let number = 1; number <= count; number += 1) {
        const cfg = configured.find((row) => Number(row.port) === number) || {};
        const metric = observed.find((row) => Number(row.port_number) === number);
        const row = makeHtml("div", "", "topology-port-row");
        row.dataset.nodeId = String(node.id); row.dataset.port = String(number);
        row.append(makeHtml("strong", `${number} · ${cfg.label || metric?.name || `Porta ${number}`}`));
        const sensorEndpoint = devices.find((device) => safeMac(device.mac) === safeMac(cfg.sensor_target_device_id));
        row.append(makeHtml("span", sensorEndpoint ? `SPAN passivo → ${sensorEndpoint.name} · interfaccia sensore` : cfg.device_id || cfg.downstream_node_id || cfg.upstream_node_id || "Nessuna associazione"));
        row.append(makeHtml("span", metric ? (metric.oper_status === 1 ? "Link up" : metric.oper_status === 2 ? "Link down" : "Stato non verificabile") : "Telemetria non disponibile", "topology-port-state"));
        row.append(makeHtml("small", sourceLabel(cfg.assignment_source)));
        if (String(cfg.role || "access") === "access" && !cfg.device_id && !cfg.downstream_node_id && !cfg.upstream_node_id) { row.dataset.dropNode = String(node.id); row.dataset.dropPort = String(number); row.dataset.dropType = "wired"; }
        const link = document.createElement("a"); link.className = "button-link"; link.href = `/network/ports/${encodeURIComponent(node.id)}/${number}/configure`; link.textContent = "Configura"; row.append(link);
        list.append(row);
      }
      details.append(list);
    }
    if (String(node.type) === "unmanaged_switch") {
      const count = Math.max(0, Math.min(Number(node.physical_ports) || 0, 256));
      details.append(makeHtml("h4", `Porte fisiche dichiarate · ${count} · non monitorate`));
      const passive = (topology.passive_assignments || []).filter((item) => String(item.parent_node_id) === String(node.id));
      const list = document.createElement("div"); list.className = "topology-port-list";
      for (let number = 1; number <= count; number += 1) {
        const assignment = passive.find((item) => Number(item.parent_port) === number);
        const client = assignment && deviceByMac.get(safeMac(assignment.device_id));
        const row = makeHtml("div", "", "topology-port-row");
        row.append(makeHtml("strong", `${number} · ${node.physical_port_labels?.[String(number)] || `Porta ${number}`}`));
        row.append(makeHtml("span", client?.name || "Associazione fisica non dichiarata"));
        row.append(makeHtml("span", "Stato link non acquisito", "topology-port-state"));
        row.append(makeHtml("small", assignment ? sourceLabel(assignment.assignment_source) : "Disponibile"));
        if (!assignment) { row.dataset.dropNode = String(node.id); row.dataset.dropPort = String(number); row.dataset.dropType = "passive"; }
        list.append(row);
      }
      details.append(list);
      const configure = document.createElement("a"); configure.className = "button-link"; configure.href = `/network/nodes/${encodeURIComponent(node.id)}/configure`; configure.textContent = "Configura apparato e porte dichiarate"; details.append(configure);
    }
    if (["router", "access_point"].includes(String(node.type))) {
      const drop = makeHtml("p", "Associazione Wi-Fi manuale: trascina un dispositivo non assegnato qui e conferma.", "topology-drop-target");
      drop.dataset.dropNode = String(node.id); drop.dataset.dropType = "wifi"; details.append(drop);
    }
    if (String(node.type) === "unmanaged_switch") {
      const drop = makeHtml("p", "Associazione manuale al segmento unmanaged: trascina un dispositivo e conferma.", "topology-drop-target");
      drop.dataset.dropNode = String(node.id); drop.dataset.dropType = "passive"; details.append(drop);
    }
  }
  function showDevice(item) {
    const device = item.device;
    const attachmentType = item.linkKind || device.attachment_type || item.kind;
    detailHeading(String(device.name || device.mac));
    const facts = attachmentType === "sensor" || device.is_security_sensor_endpoint
      ? [["Endpoint NIC", "Rappresentato per la configurazione SPAN; Reachability non usata come stato del sensore"], ["Associazione", attachmentNames.sensor], ["Apparato padre", nodeById.get(item.parentId)?.name || item.parentId], ["Porta", item.port || "Non applicabile"], ["Identificativo", device.mac || item.mac]]
      : [["Stato dispositivo", statusLabel(device.final_status)], ["Associazione", attachmentNames[attachmentType] || "Configurata"], ["Provenienza", sourceLabel(item.source)], ["Apparato padre", nodeById.get(item.parentId)?.name || item.parentId], ["Porta", item.port || "Non applicabile"], ["Identificativo", device.mac || item.mac]];
    if (attachmentType === "sensor" || device.is_security_sensor_endpoint) {
      const sensorPort = portAssignments.find((assignment) => safeMac(assignment.sensor_target_device_id) === safeMac(device.mac));
      const physical = sensorPort && ports.find((port) => String(port.node_id) === String(sensorPort.node_id) && Number(port.port_number) === Number(sensorPort.port));
      const linkStatus = physical?.oper_status === 1 ? "Link SPAN fisico up (SNMP)" : physical?.oper_status === 2 ? "Link SPAN fisico down (SNMP)" : "Link SPAN fisico non verificabile";
      const sensor = data.security_sensor || {};
      facts.push(["Link fisico SPAN", linkStatus], ["Stato runtime Suricata", "Non esposto dalle fonti disponibili; non dedotto dal link o dalla reachability NIC"], ["Snapshot Collector", sensor.snapshot_available ? `Disponibile · EVE ${sensor.eve_present ? "presente" : "non rilevato"} · ${sensor.last_stats_available ? "statistiche presenti" : "statistiche non disponibili"}` : "Non disponibile"]);
    }
    detailFacts(facts);
    const group = groupItems.get(item.groupKey || `${item.parentId}|${item.linkKind || item.kind}`);
    if (group && expandedGroups.has(group.key)) {
      const collapse = makeHtml("button", "Raggruppa client", "secondary topology-group-toggle");
      collapse.type = "button"; collapse.addEventListener("click", () => toggleGroup(group)); details.append(collapse);
    }
  }
  function showGroup(item) {
    const expanded = expandedGroups.has(item.key);
    detailHeading(`${item.children.length} client · ${nodeById.get(item.parentId)?.name || "apparato"}`);
    details.append(makeHtml("p", expanded ? "Client visibili singolarmente sulla mappa; associazioni invariate." : "Espandi i client sulla mappa senza modificare le associazioni."));
    const states = item.children.map((child) => normalizeStatus(child.device.final_status));
    const counts = new Map();
    for (const state of states) counts.set(state, (counts.get(state) || 0) + 1);
    detailFacts([["Online", counts.get("up") || 0], ["Offline", counts.get("down") || 0], ...["pending", "power_saving", "unknown", "mixed"].filter((state) => counts.has(state)).map((state) => [statusLabel(state), counts.get(state)])]);
    const toggle = makeHtml("button", expanded ? "Raggruppa client" : "Espandi client sulla mappa", "secondary topology-group-toggle");
    toggle.type = "button";
    toggle.addEventListener("click", () => toggleGroup(item));
    details.append(toggle);
  }
  function selectItem(item, element) {
    svg.querySelectorAll(".topology-node.is-selected").forEach((node) => node.classList.remove("is-selected"));
    element.classList.add("is-selected");
    const frame = svg.getBoundingClientRect(); const node = element.getBoundingClientRect();
    details.dataset.side = node.left + node.width / 2 > frame.left + frame.width / 2 ? "left" : "right";
    if (item.kind === "group") showGroup(item);
    else if (item.kind === "device") showDevice(item);
    else showNode(item);
  }

  const edgeLayer = makeSvg("g", { class: "topology-edge-layer", "aria-hidden": "true" });
  const nodeLayer = makeSvg("g", { class: "topology-node-layer" });
  world.replaceChildren(edgeLayer, nodeLayer);
  const nodeElements = new Map();
  function renderEdges() {
    edgeLayer.replaceChildren();
    for (const edge of graphEdges) {
      const a = positions.get(edge.from); const b = positions.get(edge.to);
      if (!a || !b) continue;
      const dx = b.x - a.x; const dy = b.y - a.y;
      const bend = Math.max(-65, Math.min(65, dx * 0.12));
      const path = makeSvg("path", { d: `M ${a.x} ${a.y} C ${a.x + dx * 0.34 + bend} ${a.y + dy * 0.16}, ${a.x + dx * 0.66 + bend} ${b.y - dy * 0.16}, ${b.x} ${b.y}`, class: `topology-edge topology-edge-${edge.kind}${edge.enabled ? "" : " topology-edge-disabled"}` });
      path.append(makeSvg("title"));
      path.querySelector("title").textContent = edge.title || "Collegamento configurato";
      edgeLayer.append(path);
      if (edge.label) {
        const dx = b.x - a.x; const dy = b.y - a.y; const length = Math.max(1, Math.hypot(dx, dy));
        const labelOffset = edge.kind === "sensor" ? 26 : edge.kind === "passive" ? -18 : 0;
        const label = makeSvg("text", { x: (a.x + b.x) / 2 + (-dy / length) * labelOffset, y: (a.y + b.y) / 2 + (dx / length) * labelOffset - 7, class: "topology-edge-label", "text-anchor": "middle" });
        label.textContent = edge.label; edgeLayer.append(label);
      }
    }
  }
  function renderNodes() {
    nodeLayer.replaceChildren(); nodeElements.clear();
    for (const item of graphNodes) {
      const point = positions.get(item.id);
      if (!point) continue;
      const label = item.kind === "infrastructure" ? String(item.node.name || item.node.id) : item.kind === "group" ? `${item.children.length} client` : String(item.device.name || item.mac);
      const status = item.kind === "infrastructure" ? infrastructureStatus(item.node) : item.kind === "group" ? aggregateGroupStatus(groupItems.get(item.key)?.children || item.children) : item.device.is_security_sensor_endpoint ? "unknown" : item.device.final_status;
      const icon = nodeIcon(item);
      const group = makeSvg("g", { transform: `translate(${point.x} ${point.y})`, class: `topology-node topology-node-${item.kind}`, tabindex: 0, role: "button", "aria-label": `${label}, ${statusLabel(status)}`, "data-node-id": item.id, "data-icon": icon });
      const halo = makeSvg("circle", { cx: 0, cy: 0, r: item.kind === "group" ? 33 : 29, class: "topology-node-halo" }); group.append(halo);
      addIcon(group, icon);
      const dot = makeSvg("circle", { cx: 23, cy: -21, r: 5, class: `topology-status topology-status-${statusKey(status)}` });
      dot.append(makeSvg("title")); dot.querySelector("title").textContent = statusLabel(status); group.append(dot);
      const text = makeSvg("text", { x: 0, y: 49, class: "topology-node-name", "text-anchor": "middle" });
      text.textContent = label.length > 22 ? `${label.slice(0, 21)}…` : label; group.append(text);
      if (item.kind === "group") {
        const count = makeSvg("text", { x: 20, y: 24, class: "topology-group-count", "text-anchor": "middle" }); count.textContent = String(item.children.length); group.append(count);
      }
      const activate = () => selectItem(item, group);
      group.addEventListener("click", (event) => { if (!group.dataset.dragged) activate(); delete group.dataset.dragged; });
      group.addEventListener("keydown", (event) => { if (event.key === "Enter" || event.key === " ") { event.preventDefault(); activate(); } });
      let drag = null;
      group.addEventListener("pointerdown", (event) => {
        if (event.button !== 0) return;
        event.stopPropagation();
        const current = positions.get(item.id);
        drag = { start: screenPoint(event), original: { ...current }, moved: false };
        group.setPointerCapture(event.pointerId);
      });
      group.addEventListener("pointermove", (event) => {
        if (!drag) return;
        const pointNow = screenPoint(event);
        const dx = pointNow.x - drag.start.x; const dy = pointNow.y - drag.start.y;
        if (!drag.moved && Math.hypot(dx, dy) < 4) return;
        const candidate = { x: drag.original.x + dx, y: drag.original.y + dy };
        if (graphNodes.some((other) => other.id !== item.id && positions.has(other.id) && Math.hypot(positions.get(other.id).x - candidate.x, positions.get(other.id).y - candidate.y) < 112)) return;
        drag.moved = true;
        positions.set(item.id, candidate);
        group.setAttribute("transform", `translate(${drag.original.x + dx} ${drag.original.y + dy})`);
        renderEdges();
      });
      group.addEventListener("pointerup", () => {
        if (drag?.moved) { group.dataset.dragged = "true"; persistLayout(); }
        drag = null;
      });
      group.addEventListener("pointercancel", () => { drag = null; });
      if (item.kind === "infrastructure" && ["router", "access_point"].includes(String(item.node.type))) { group.dataset.dropNode = item.id; group.dataset.dropType = "wifi"; }
      if (item.kind === "infrastructure" && String(item.node.type) === "unmanaged_switch") { group.dataset.dropNode = item.id; group.dataset.dropType = "passive"; }
      nodeLayer.append(group); nodeElements.set(item.id, group);
    }
    renderEdges();
    updateVisibleCount();
  }
  function updateVisibleCount() {
    const target = document.querySelector("[data-topology-visible-count]");
    if (!target) return;
    const visibleMacs = new Set(graphNodes.flatMap((item) => item.kind === "device" ? (item.device.is_security_sensor_endpoint ? [] : [item.mac]) : item.kind === "group" ? item.children.filter((child) => !child.device.is_security_sensor_endpoint).map((child) => child.mac) : []));
    const linked = graphEdges.length;
    target.textContent = `Vista: ${graphNodes.filter((item) => item.kind === "infrastructure").length} apparati · ${visibleMacs.size} client · ${linked} collegamenti`;
  }
  function aggregateGroupStatus(children) {
    const states = children.map((child) => normalizeStatus(child.device.final_status));
    if (!states.length) return "unknown";
    return new Set(states).size === 1 ? states[0] : "mixed";
  }
  function toggleGroup(item) {
    const key = `${item.parentId}|${item.linkKind}`;
    const opening = !expandedGroups.has(key);
    if (opening) expandedGroups.add(key); else expandedGroups.delete(key);
    refreshVisibleGraph(); initializeExpandedPositions(); renderNodes();
    if (opening) fitGroup(item); else fitToView();
    persistLayout(); showGroup(item);
  }
  function currentViewBox() {
    const values = String(svg.getAttribute("viewBox") || "-600 -400 1200 800").trim().split(/[ ,]+/).map(Number);
    return { x: values[0], y: values[1], width: values[2], height: values[3] };
  }
  function setViewBox(view) { svg.setAttribute("viewBox", `${view.x} ${view.y} ${view.width} ${view.height}`); }
  function fitPoints(points) {
    if (!points.length) { setViewBox({ x: -500, y: -350, width: 1000, height: 700 }); return; }
    const minX = Math.min(...points.map((point) => point.x)) - 100;
    const maxX = Math.max(...points.map((point) => point.x)) + 100;
    const minY = Math.min(...points.map((point) => point.y)) - 90;
    const maxY = Math.max(...points.map((point) => point.y)) + 100;
    let width = Math.max(520, maxX - minX); let height = Math.max(420, maxY - minY);
    const rect = svg.getBoundingClientRect(); const aspect = rect.width / Math.max(rect.height, 1);
    if (width / height < aspect) width = height * aspect; else height = width / aspect;
    const centerX = (minX + maxX) / 2; const centerY = (minY + maxY) / 2;
    setViewBox({ x: centerX - width / 2, y: centerY - height / 2, width, height });
  }
  function fitToView() { fitPoints(graphNodes.map((item) => positions.get(item.id)).filter(Boolean)); }
  function fitGroup(group) {
    const points = [positions.get(group.parentId), ...group.children.map((child) => positions.get(child.id))].filter(Boolean);
    fitPoints(points);
  }
  function zoomAt(event, factor) {
    const view = currentViewBox();
    const point = screenPoint(event);
    const width = Math.max(240, Math.min(8000, view.width * factor));
    const height = Math.max(180, Math.min(6000, view.height * factor));
    const rx = (point.x - view.x) / view.width; const ry = (point.y - view.y) / view.height;
    setViewBox({ x: point.x - rx * width, y: point.y - ry * height, width, height });
  }
  function autoLayout() {
    for (const id of knownNodeIds) positions.delete(id);
    automaticLayout(); refreshVisibleGraph(); initializeExpandedPositions(); persistLayout(); renderNodes(); fitToView();
  }
  renderNodes(); fitToView();

  const wifiFilter = document.querySelector("[data-hide-offline-wifi]");
  if (wifiFilter) {
    wifiFilter.checked = filterOfflineWifi;
    wifiFilter.addEventListener("change", () => {
      filterOfflineWifi = wifiFilter.checked;
      try { localStorage.setItem(wifiFilterKey, String(filterOfflineWifi)); } catch { /* preference is optional */ }
      refreshVisibleGraph(); initializeExpandedPositions(); renderNodes(); fitToView();
    });
  }
  document.querySelectorAll("[data-topology-zoom]").forEach((button) => button.addEventListener("click", () => {
    const action = button.dataset.topologyZoom;
    if (action === "fit") fitToView();
    else zoomAt({ clientX: svg.getBoundingClientRect().left + svg.clientWidth / 2, clientY: svg.getBoundingClientRect().top + svg.clientHeight / 2 }, action === "in" ? 0.82 : 1.22);
  }));
  document.querySelector("[data-topology-auto-layout]")?.addEventListener("click", autoLayout);
  document.querySelector("[data-topology-fullscreen]")?.addEventListener("click", () => {
    const target = document.querySelector(".topology-stage");
    if (!target) return;
    if (document.fullscreenElement) { document.exitFullscreen?.(); return; }
    if (target.classList.contains("topology-fullscreen-fallback")) {
      target.classList.remove("topology-fullscreen-fallback");
      fitToView();
      return;
    }
    if (typeof target.requestFullscreen === "function") {
      target.requestFullscreen().catch(() => {
        target.classList.add("topology-fullscreen-fallback");
        fitToView();
      });
    } else {
      target.classList.add("topology-fullscreen-fallback");
      fitToView();
    }
  });
  document.addEventListener("fullscreenchange", () => {
    document.querySelector(".topology-stage")?.classList.remove("topology-fullscreen-fallback");
    fitToView();
  });
  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape") {
      document.querySelector(".topology-stage.topology-fullscreen-fallback")?.classList.remove("topology-fullscreen-fallback");
      fitToView();
    }
  });
  svg.addEventListener("wheel", (event) => { event.preventDefault(); zoomAt(event, event.deltaY < 0 ? 0.9 : 1.1); }, { passive: false });
  let pan = null;
  svg.addEventListener("pointerdown", (event) => {
    if (event.target.closest?.(".topology-node")) return;
    pan = { x: event.clientX, y: event.clientY, view: currentViewBox() };
    svg.setPointerCapture(event.pointerId); svg.classList.add("is-panning");
  });
  svg.addEventListener("pointermove", (event) => {
    if (!pan) return;
    const rect = svg.getBoundingClientRect();
    setViewBox({ ...pan.view, x: pan.view.x - (event.clientX - pan.x) * pan.view.width / Math.max(rect.width, 1), y: pan.view.y - (event.clientY - pan.y) * pan.view.height / Math.max(rect.height, 1) });
  });
  const stopPan = () => { pan = null; svg.classList.remove("is-panning"); };
  svg.addEventListener("pointerup", stopPan); svg.addEventListener("pointercancel", stopPan);

  document.querySelectorAll("[data-topology-details-close]").forEach((button) => button.addEventListener("click", () => { details.hidden = true; svg.querySelectorAll(".topology-node.is-selected").forEach((node) => node.classList.remove("is-selected")); }));
  const cards = new Map(Array.from(document.querySelectorAll("[data-topology-device]")).map((card) => [safeMac(card.dataset.topologyDevice), card]));
  const assignmentForm = document.querySelector("[data-topology-assignment-form]");
  const assignmentDrawer = document.querySelector(".topology-unassigned-drawer");
  for (const card of cards.values()) {
    const icon = card.querySelector(".topology-device-mini-icon");
    if (!icon) continue;
    const type = card.dataset.deviceType || "device";
    const device = { type, name: card.dataset.deviceName || card.querySelector(".topology-device-mini-name")?.textContent || "" };
    const glyph = nodeIcon({ kind: "device", device });
    const graphic = makeSvg("svg", { viewBox: "-24 -24 48 48", "aria-hidden": "true", focusable: "false" });
    addIcon(graphic, glyph); icon.replaceChildren(graphic); icon.dataset.icon = glyph;
  }
  function openAssociation(mac) {
    const card = cards.get(safeMac(mac));
    if (!card || !assignmentForm) return;
    assignmentForm.reset(); assignmentForm.elements.device_mac.value = safeMac(mac);
    updateAssociationOptions();
    assignmentForm.hidden = false;
    if (assignmentDrawer) assignmentDrawer.open = true;
    assignmentForm.scrollIntoView({ behavior: "smooth", block: "nearest" });
    assignmentForm.elements.attachment_type.focus();
  }
  function updateAssociationOptions() {
    if (!assignmentForm) return;
    const kind = assignmentForm.elements.attachment_type.value;
    const parent = assignmentForm.elements.parent_node_id;
    const port = assignmentForm.elements.parent_port;
    const allowed = { wired: ["router", "switch", "access_point"], wifi: ["router", "access_point"], passive: ["unmanaged_switch"], infrastructure: ["router", "switch", "access_point"] }[kind] || [];
    Array.from(parent.options).forEach((option) => { if (option.dataset.nodeType) option.hidden = !allowed.includes(option.dataset.nodeType); });
    Array.from(port.options).forEach((option) => {
      if (!option.dataset.nodeId) return;
      option.hidden = option.dataset.nodeId !== parent.value || option.dataset.portKind !== kind;
      let occupied = false;
      if (kind === "wired") {
        const row = portAssignments.find((item) => String(item.node_id) === option.dataset.nodeId && Number(item.port) === Number(option.value));
        occupied = Boolean(row && (row.device_id || row.downstream_node_id || row.upstream_node_id || String(row.role || "access") !== "access" || row.enabled === false));
      } else if (kind === "passive") {
        occupied = (topology.passive_assignments || []).some((item) => String(item.parent_node_id) === option.dataset.nodeId && Number(item.parent_port) === Number(option.value) && safeMac(item.device_id) !== safeMac(assignmentForm.elements.device_mac.value));
      }
      option.disabled = option.hidden || occupied;
    });
    port.disabled = !["wired", "passive"].includes(kind);
    port.required = kind === "wired";
    if (kind === "wired" && port.value === "") port.value = "";
    if (kind !== "passive" && kind !== "wired") port.value = "";
  }
  assignmentForm?.elements.attachment_type.addEventListener("change", () => { assignmentForm.elements.parent_node_id.value = ""; assignmentForm.elements.parent_port.value = ""; updateAssociationOptions(); });
  assignmentForm?.elements.parent_node_id.addEventListener("change", () => { assignmentForm.elements.parent_port.value = ""; updateAssociationOptions(); });
  document.querySelectorAll("[data-association-open]").forEach((button) => button.addEventListener("click", () => openAssociation(button.dataset.deviceMac)));
  document.querySelector("[data-assignment-cancel]")?.addEventListener("click", () => {
    assignmentForm?.reset(); if (assignmentForm) assignmentForm.hidden = true;
  });
  document.querySelectorAll("[data-temporary-status]").forEach((message) => window.setTimeout(() => message.remove(), 5000));
  document.addEventListener("dragstart", (event) => {
    if (event.target.closest?.("form,button,input,select,label,summary")) return;
    const card = event.target.closest?.("[data-topology-device]");
    if (!card || !event.dataTransfer) return;
    event.dataTransfer.setData("text/plain", String(card.dataset.topologyDevice));
    event.dataTransfer.effectAllowed = "link"; card.classList.add("topology-dragging");
  });
  document.addEventListener("dragend", (event) => event.target.closest?.("[data-topology-device]")?.classList.remove("topology-dragging"));
  function setAssignmentTarget(target, mac, kind, nodeId, portNumber = "") {
    const form = assignmentForm;
    if (!cards.has(safeMac(mac)) || !form) return;
    openAssociation(mac);
    form.elements.attachment_type.value = kind; form.elements.parent_node_id.value = nodeId; updateAssociationOptions(); form.elements.parent_port.value = portNumber;
    const preview = form.querySelector("[data-assignment-preview]");
    if (preview) preview.textContent = `Associazione ${attachmentNames[kind]} selezionata su ${nodeById.get(nodeId)?.name || nodeId}${portNumber ? `, porta ${portNumber}` : ""}. Conferma prima di salvare.`;
    assignmentDrawer?.setAttribute("open", ""); form.scrollIntoView({ behavior: "smooth", block: "nearest" });
    target.classList.add("topology-drop-complete");
    window.setTimeout(() => target.classList.remove("topology-drop-complete"), 1200);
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
    if (target.dataset.dropPort) setAssignmentTarget(target, mac, target.dataset.dropType || "wired", target.dataset.dropNode, target.dataset.dropPort);
    else if (target.dataset.dropType) setAssignmentTarget(target, mac, target.dataset.dropType, target.dataset.dropNode);
  });
})();

const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");

const source = fs.readFileSync(path.join(__dirname, "..", "static", "topology.js"), "utf8");
const template = fs.readFileSync(path.join(__dirname, "..", "templates", "network.html"), "utf8");
const style = fs.readFileSync(path.join(__dirname, "..", "static", "style.css"), "utf8");

test("radial layout, auto-fit, fullscreen and independent position persistence are wired", () => {
  assert.match(source, /automaticLayout\(\)/);
  assert.match(source, /fitToView\(\)/);
  assert.match(source, /requestFullscreen/);
  assert.match(source, /sentinel\.network-topology\.layout\.v2/);
  assert.match(source, /localStorage\.setItem/);
  assert.doesNotMatch(source, /fetch\s*\(/, "graphic positions must not call topology APIs");
});

test("client groups expand radially on the map and typed nodes expose compact icons", () => {
  assert.match(source, /function showGroup/);
  assert.match(source, /Espandi client sulla mappa/);
  assert.match(source, /Raggruppa client/);
  assert.match(source, /function refreshVisibleGraph/);
  assert.match(source, /function initializeExpandedPositions/);
  assert.match(source, /function aggregateGroupStatus/);
  assert.doesNotMatch(source, /item\.kind === "group" \? "up"/, "group state must reflect its clients");
  for (const kind of ["router", "switch", "access_point", "nas", "pc", "smartphone", "camera", "group"]) {
    assert.ok(source.includes(`topology-glyph-${kind}`) || source.includes(`"${kind}"`), `icon ${kind}`);
  }
  assert.match(template, /topology-detail-panel[^]*?hidden/);
});

test("map uses LAN/Wi-Fi line styles, dotted dark surface and compact assignment drawer", () => {
  assert.match(style, /topology-edge-wifi[^}]*stroke-dasharray/);
  assert.match(style, /topology-edge\{[^}]*#4d9bea/);
  assert.match(style, /topology-unassigned-drawer/);
  assert.match(style, /radial-gradient\(rgba\(108,142,184/);
  assert.match(template, /topology-unassigned-drawer/);
  assert.match(template, /data-hide-offline-wifi/);
  assert.match(source, /sentinel\.network-topology\.hide-offline-wifi\.v1/);
  assert.match(source, /child\.kind === "wifi" && normalizeStatus\(child\.device\.final_status\) === "down"/);
  assert.match(style, /topology-unassigned-drawer\[data-empty="true"\]\{display:none\}/);
  assert.match(style, /topology-status-unknown\{fill:#8998ab\}/);
  assert.match(style, /topology-legend-dot\.snmp_available[^}]*background:#54d39a/);
  assert.match(style, /topology-legend-dot\.mixed[^}]*background:#e8bc5b/);
  assert.match(style, /topology-legend-dot\.runtime_up[^}]*background:#54d39a/);
});

test("manual assignment drag/drop remains distinct from node movement", () => {
  assert.match(source, /addEventListener\("dragstart"/);
  assert.match(source, /addEventListener\("drop"/);
  assert.match(source, /setAssignmentTarget/);
  assert.match(template, /confirm_assignment/);
  assert.match(source, /addEventListener\("pointerdown"/);
  assert.equal((template.match(/data-topology-assignment-form/g) || []).length, 1);
  assert.match(template, /data-association-open/);
  assert.match(template, /data-assignment-cancel/);
  assert.match(source, /data-temporary-status/);
  assert.match(source, /SNMP non disponibile/);
  assert.match(source, /node\.telemetry_status/);
  assert.match(source, /snmp_available/);
});

import * as THREE from "three";
import { OrbitControls } from "three/addons/OrbitControls.js";
import { STLLoader } from "three/addons/STLLoader.js";
import { initKit, fatal, spreadLabels } from "./kit/kit.js";
import { initPlanner, gridToXY, xyToGrid } from "./planner.js";

const $ = (id) => document.getElementById(id);
const DEG = Math.PI / 180;
THREE.Object3D.DEFAULT_UP.set(0, 0, 1);

const VIEWS = [
  { name: "Front three-quarter", dir: [0.32, -0.84, 0.44], distMul: 1.88 },
  { name: "Top-Down Grid",       dir: [0.001, -0.04, 1.0], distMul: 1.90 },
  { name: "Front",               dir: [0.0, -1.0, 0.14],   distMul: 1.80 },
  { name: "Side",                dir: [1.0, 0.0, 0.18],    distMul: 1.75 },
  { name: "Under-Shelf",         dir: [0.34, -0.90, 0.07], distMul: 1.18, focus: "core" },
];

const state = {
  assembly: "all",
  view: 0,
  colorMode: "Reference",
  explode: 0,
  section: "none",
  labels: true,
  xray: false,
  spin: false,
  showGrid: true,
  showGear: true,
  selected: null,
  isolated: null,
  dynamicShelfActive: false,
};

const records = [];
const byName = new Map();
const stlGeoCache = new Map();
const callouts = [];

let manifest, kit, scene, camera, renderer, controls, plannerApi;
const assemblyGroup = new THREE.Group();
const benchEnvGroup = new THREE.Group();
const gridOverlayGroup = new THREE.Group();
const dynamicShelfGroup = new THREE.Group();
const dynamicItemsGroup = new THREE.Group();
const notesPinGroup = new THREE.Group();
const dragFeedbackGroup = new THREE.Group();
let cellHighlightMesh = null;
let snapGhostMesh = null;
let railGlowFront = null;
let railGlowRear = null;
let twinRebuildSeq = 0;
const clipPlane = new THREE.Plane(new THREE.Vector3(0, 1, 0), 545);

const stlLoader = new STLLoader();

async function getStlGeo(url) {
  if (stlGeoCache.has(url)) return stlGeoCache.get(url);
  const geom = await new Promise((resolve, reject) => {
    stlLoader.load(url, (g) => {
      g.computeVertexNormals();
      resolve(g);
    }, undefined, (err) => reject(new Error(`Failed to load ${url}: ${err}`)));
  });
  stlGeoCache.set(url, geom);
  return geom;
}

async function boot() {
  try {
    const resp = await fetch("manifest.json");
    if (!resp.ok) throw new Error(`manifest.json HTTP ${resp.status}`);
    manifest = await resp.json();

    if ($("hdr-summary")) $("hdr-summary").textContent = manifest.summary || "";
    if ($("eyebrow")) $("eyebrow").textContent = manifest.eyebrow || "";
    if ($("stage-title")) $("stage-title").textContent = manifest.title || "MyWork-Bench 72×30";

    setupScene();
    buildWhiteDeskEnvironment();
    build3DGridOverlay();
    buildDragFeedback();
    await loadParts();

    setupKit();
    setupCallouts();
    wireModelTab();
    wirePartsTab();
    wireChecksTab();
    wireChecklistTab();

    plannerApi = initPlanner(manifest, kit, {
      syncLayout: (layout, selId, cell) => {
        rebuildDynamicTwin(layout, selId, cell);
      },
      focusCell3D: (col, row) => {
        const [cx, cy] = gridToXY(col, row, 1, 1);
        controls.target.set(cx, cy, 120);
        controls.update();
        frame();
      },
      setViewPreset: (idx) => setView(idx),
    });

    applyLook();
    setView(0);
    frame();
    kit.ready();
    animate();
  } catch (err) {
    console.error("Viewer boot failed:", err);
    fatal(`The viewer could not start: ${err && err.message ? err.message : String(err)}`);
  }
}

function setupScene() {
  const stage = $("stage");
  const container = $("scene") || stage;
  const w = Math.max(300, container.clientWidth || stage.clientWidth || window.innerWidth - 390);
  const h = Math.max(300, container.clientHeight || stage.clientHeight || window.innerHeight - 48);

  renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true, preserveDrawingBuffer: true });
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
  renderer.setSize(w, h);
  renderer.localClippingEnabled = true;
  renderer.setClearColor(0x000000, 0);
  container.innerHTML = "";
  container.appendChild(renderer.domElement);

  scene = new THREE.Scene();
  scene.add(benchEnvGroup);
  scene.add(gridOverlayGroup);
  scene.add(assemblyGroup);
  scene.add(dynamicShelfGroup);
  scene.add(dynamicItemsGroup);
  scene.add(notesPinGroup);
  scene.add(dragFeedbackGroup);

  camera = new THREE.PerspectiveCamera(42, w / h, 2, 12000);
  camera.position.set(700, -1450, 950);

  controls = new OrbitControls(camera, renderer.domElement);
  controls.enableDamping = true;
  controls.dampingFactor = 0.08;
  controls.autoRotateSpeed = 1.2;

  scene.add(new THREE.HemisphereLight(0xe2ecf8, 0x1e2530, 0.9));
  const key = new THREE.DirectionalLight(0xfff6eb, 1.3);
  key.position.set(750, -900, 1400);
  scene.add(key);
  const rim = new THREE.DirectionalLight(0x6699dd, 0.55);
  rim.position.set(-900, 800, 600);
  scene.add(rim);

  const onResize = () => {
    const nw = Math.max(200, container.clientWidth || stage.clientWidth);
    const nh = Math.max(180, container.clientHeight || stage.clientHeight);
    renderer.setSize(nw, nh);
    camera.aspect = nw / nh;
    camera.updateProjectionMatrix();
    frame();
  };
  new ResizeObserver(onResize).observe(container);
  new ResizeObserver(onResize).observe(stage);

  setupPointerAndDrag3D(stage);
}

function buildWhiteDeskEnvironment() {
  const whiteMat = new THREE.MeshStandardMaterial({ color: 0xf1f5f9, roughness: 0.65, metalness: 0.05 });
  const steelMat = new THREE.MeshStandardMaterial({ color: 0x1e293b, roughness: 0.45, metalness: 0.6 });
  const darkMetal = new THREE.MeshStandardMaterial({ color: 0x0f172a, roughness: 0.4, metalness: 0.7 });

  const top = new THREE.Mesh(new THREE.BoxGeometry(1828.8, 762.0, 25.4), whiteMat);
  top.position.set(0, 381.0, -12.7);
  benchEnvGroup.add(top);

  const beam = new THREE.Mesh(new THREE.BoxGeometry(1560, 70, 40), steelMat);
  beam.position.set(0, 381.0, -45.4);
  benchEnvGroup.add(beam);

  for (const lx of [-720, 720]) {
    const col = new THREE.Mesh(new THREE.BoxGeometry(75, 75, 420), steelMat);
    col.position.set(lx, 381.0, -235.0);
    const foot = new THREE.Mesh(new THREE.BoxGeometry(85, 620, 24), steelMat);
    foot.position.set(lx, 381.0, -450.0);
    benchEnvGroup.add(col, foot);
  }

  const clampBase = new THREE.Mesh(new THREE.BoxGeometry(104, 100, 36), darkMetal);
  clampBase.position.set(0, 712, 14);
  const post = new THREE.Mesh(new THREE.CylinderGeometry(18, 18, 430, 24), darkMetal);
  post.rotation.x = Math.PI / 2;
  post.position.set(0, 722, 215);
  benchEnvGroup.add(clampBase, post);

  const pegMat = new THREE.MeshStandardMaterial({ color: 0x111827, roughness: 0.85, transparent: true, opacity: 0.5 });
  const peg = new THREE.Mesh(new THREE.BoxGeometry(580, 12, 460), pegMat);
  peg.position.set(-620, 768, 390);
  benchEnvGroup.add(peg);
}

function build3DGridOverlay() {
  gridOverlayGroup.clear();
  const lineMat = new THREE.LineBasicMaterial({ color: 0x38bdf8, transparent: true, opacity: 0.28 });
  const shelfZoneMat = new THREE.MeshBasicMaterial({ color: 0xf04d10, transparent: true, opacity: 0.08, side: THREE.DoubleSide });
  const rearZoneMat = new THREE.MeshBasicMaterial({ color: 0xa855f7, transparent: true, opacity: 0.08, side: THREE.DoubleSide });

  const shelfZone = new THREE.Mesh(new THREE.PlaneGeometry(1800, 200), shelfZoneMat);
  shelfZone.position.set(0, 531, 0.4);
  const rearZone = new THREE.Mesh(new THREE.PlaneGeometry(1800, 100), rearZoneMat);
  rearZone.position.set(0, 681, 0.4);
  gridOverlayGroup.add(shelfZone, rearZone);

  const pts = [];
  for (let c = 0; c <= 18; c++) {
    const x = -900 + c * 100;
    pts.push(new THREE.Vector3(x, 31, 0.6), new THREE.Vector3(x, 731, 0.6));
  }
  for (let r = 0; r <= 7; r++) {
    const y = 31 + r * 100;
    pts.push(new THREE.Vector3(-900, y, 0.6), new THREE.Vector3(900, y, 0.6));
  }
  gridOverlayGroup.add(new THREE.LineSegments(new THREE.BufferGeometry().setFromPoints(pts), lineMat));

  cellHighlightMesh = new THREE.Mesh(
    new THREE.PlaneGeometry(96, 96),
    new THREE.MeshBasicMaterial({ color: 0x38bdf8, transparent: true, opacity: 0.35, side: THREE.DoubleSide })
  );
  cellHighlightMesh.position.set(-550, 481, 0.9);
  gridOverlayGroup.add(cellHighlightMesh);
}

function buildDragFeedback() {
  dragFeedbackGroup.clear();
  snapGhostMesh = new THREE.Mesh(
    new THREE.BoxGeometry(100, 100, 60),
    new THREE.MeshBasicMaterial({ color: 0x38bdf8, transparent: true, opacity: 0.28, wireframe: false })
  );
  snapGhostMesh.visible = false;
  dragFeedbackGroup.add(snapGhostMesh);

  const glowMat = new THREE.MeshBasicMaterial({ color: 0xf04d10, transparent: true, opacity: 0.45 });
  railGlowFront = new THREE.Mesh(new THREE.CylinderGeometry(14, 14, 1220, 20), glowMat);
  railGlowFront.rotation.z = Math.PI / 2;
  railGlowFront.position.set(0, 465, 108);
  railGlowFront.visible = false;

  railGlowRear = new THREE.Mesh(new THREE.CylinderGeometry(14, 14, 1220, 20), glowMat.clone());
  railGlowRear.rotation.z = Math.PI / 2;
  railGlowRear.position.set(0, 625, 108);
  railGlowRear.visible = false;

  dragFeedbackGroup.add(railGlowFront, railGlowRear);
}

function setupPointerAndDrag3D(stage) {
  const raycaster = new THREE.Raycaster();
  const pointer = new THREE.Vector2();
  const deskPlane = new THREE.Plane(new THREE.Vector3(0, 0, 1), 0);
  const tip = $("tip");
  let downAt = null;
  let draggingItemId = null;
  let hoverSwapId = null;

  function setPointer(ev) {
    const r = renderer.domElement.getBoundingClientRect();
    pointer.set(((ev.clientX - r.left) / r.width) * 2 - 1, -((ev.clientY - r.top) / r.height) * 2 + 1);
    raycaster.setFromCamera(pointer, camera);
  }

  function pickPart(ev) {
    setPointer(ev);
    const hits = raycaster.intersectObjects(assemblyGroup.children, false).filter((h) => h.object.visible);
    return hits[0]?.object?.userData?.name || null;
  }

  function pickDynamicItem(ev, excludeId = null) {
    setPointer(ev);
    const candidates = [
      ...dynamicItemsGroup.children,
      ...assemblyGroup.children.filter((m) => m.visible && m.userData?.twinId),
    ];
    const hits = raycaster.intersectObjects(candidates, true).filter((h) => h.object.visible);
    for (const h of hits) {
      let obj = h.object;
      while (obj && !obj.userData?.twinId) obj = obj.parent;
      const tid = obj?.userData?.twinId;
      if (tid && tid !== excludeId) return tid;
    }
    return null;
  }

  function pickDeskCell(ev, spanCols = 1, spanRows = 1) {
    setPointer(ev);
    const pt = new THREE.Vector3();
    if (!raycaster.ray.intersectPlane(deskPlane, pt)) return null;
    if (pt.x < -915 || pt.x > 915 || pt.y < 0 || pt.y > 762) return null;
    return xyToGrid(pt.x, pt.y, spanCols, spanRows);
  }

  function updateDragVisuals(item, cell, swapCandidateId) {
    if (!snapGhostMesh || !item || !cell) return;
    const [cx, cy] = gridToXY(cell[0], cell[1], item.spanCols || 1, item.spanRows || 1);
    const [w, d, h] = item.dimsMm || [100, 100, 50];
    snapGhostMesh.scale.set(Math.max(40, w) / 100, Math.max(40, d) / 100, Math.max(20, h) / 60);
    const zBase = item.layer === "vesa" ? (Number(item.zOffsetMm) || 225) : (item.layer === "on_shelf" ? 128 : 0);
    snapGhostMesh.position.set(cx, item.layer === "front_rail" ? 465 : (item.layer === "rear_rail" ? 625 : cy), zBase + Math.max(20, h) / 2);
    snapGhostMesh.material.color.setHex(swapCandidateId ? 0xfacc15 : 0x38bdf8);
    snapGhostMesh.visible = true;

    const showFront = item.layer === "front_rail" || item.layer === "under_shelf";
    const showRear = item.layer === "rear_rail" || item.layer === "under_shelf";
    if (railGlowFront) railGlowFront.visible = showFront;
    if (railGlowRear) railGlowRear.visible = showRear;
  }

  function clearDragVisuals() {
    if (snapGhostMesh) snapGhostMesh.visible = false;
    if (railGlowFront) railGlowFront.visible = false;
    if (railGlowRear) railGlowRear.visible = false;
    if (plannerApi && typeof plannerApi.setDragHint === "function") {
      plannerApi.setDragHint(null);
    }
  }

  renderer.domElement.addEventListener("pointerdown", (e) => {
    downAt = [e.clientX, e.clientY];
    if (e.button === 0 && plannerApi && plannerApi.isDrag3D()) {
      const twinId = pickDynamicItem(e);
      if (twinId) {
        draggingItemId = twinId;
        hoverSwapId = null;
        controls.enabled = false;
        plannerApi.selectItem(twinId);
      }
    }
  });

  renderer.domElement.addEventListener("pointermove", (e) => {
    if (draggingItemId && plannerApi) {
      const lay = plannerApi.getLayout();
      const it = lay.items.find((x) => x.id === draggingItemId);
      if (it) {
        const cell = pickDeskCell(e, it.spanCols || 1, it.spanRows || 1);
        const overId = pickDynamicItem(e, draggingItemId);
        hoverSwapId = overId || null;
        if (overId) {
          const other = lay.items.find((x) => x.id === overId);
          plannerApi.setDragHint(other ? `Release to SWAP with ${other.name}` : null);
        } else {
          plannerApi.setDragHint(null);
        }
        if (cell) {
          updateDragVisuals(it, cell, hoverSwapId);
          if (!hoverSwapId && (it.col !== cell[0] || it.row !== cell[1])) {
            plannerApi.moveItemTo(draggingItemId, cell[0], cell[1], { live: true });
          }
        }
      }
      return;
    }
    if (!tip) return;
    if (e.buttons) { tip.hidden = true; return; }
    const twinId = pickDynamicItem(e);
    const name = !twinId ? pickPart(e) : null;
    if (!name && !twinId) { tip.hidden = true; return; }
    if (twinId) {
      const it = plannerApi?.getLayout()?.items?.find((x) => x.id === twinId);
      const rec = byName.get(twinId);
      tip.textContent = it
        ? `${it.name} [C${it.col}·R${it.row} · ${it.layer}]${plannerApi?.isDrag3D() ? " · Drag to move" : ""}`
        : (rec ? `${rec.item.label}` : twinId);
    } else {
      const rec = byName.get(name);
      tip.textContent = rec ? `${rec.item.label} · ${rec.item.mass_g.toFixed(1)} g` : name;
    }
    const sr = stage.getBoundingClientRect();
    tip.style.left = `${e.clientX - sr.left + 12}px`;
    tip.style.top = `${e.clientY - sr.top - 10}px`;
    tip.hidden = false;
  });

  renderer.domElement.addEventListener("pointerup", (e) => {
    if (draggingItemId) {
      const movedId = draggingItemId;
      const targetSwap = hoverSwapId;
      draggingItemId = null;
      hoverSwapId = null;
      controls.enabled = true;
      clearDragVisuals();
      if (targetSwap && plannerApi) {
        plannerApi.swapItems(movedId, targetSwap);
      } else if (plannerApi && typeof plannerApi.commitLiveDrag === "function") {
        plannerApi.commitLiveDrag(movedId);
      }
      return;
    }
    if (!downAt || Math.hypot(e.clientX - downAt[0], e.clientY - downAt[1]) > 5) return;
    const twinId = pickDynamicItem(e);
    if (twinId && plannerApi) {
      plannerApi.selectItem(twinId);
      if (byName.has(twinId)) select(twinId);
      return;
    }
    const partName = pickPart(e);
    if (partName) {
      select(partName);
      return;
    }
    if (kit.activeTab === "planner" && plannerApi) {
      const cell = pickDeskCell(e, 1, 1);
      if (cell) plannerApi.selectCell(cell[0], cell[1]);
      return;
    }
    select(null);
  });

  renderer.domElement.addEventListener("pointerleave", () => {
    if (tip) tip.hidden = true;
    if (draggingItemId) {
      draggingItemId = null;
      hoverSwapId = null;
      controls.enabled = true;
      clearDragVisuals();
    }
  });
}

async function loadParts() {
  await Promise.all((manifest.parts || []).map(async (item) => {
    const geom = await getStlGeo(item.stl);
    const mat = new THREE.MeshStandardMaterial({
      color: new THREE.Color(item.color || "#64748b"),
      metalness: item.kind === "hardware" ? 0.08 : 0.18,
      roughness: item.kind === "hardware" ? 0.72 : 0.45,
    });
    const mesh = new THREE.Mesh(geom, mat);
    const pos = item.pos || [0, 0, 0];
    const rot = item.rot || [0, 0, 0];
    mesh.position.set(pos[0], pos[1], pos[2]);
    mesh.rotation.set(rot[0] * DEG, rot[1] * DEG, rot[2] * DEG);
    mesh.userData = {
      name: item.name,
      twinId: item.assembly === "addons" ? item.name : null,
      item,
    };
    assemblyGroup.add(mesh);

    const rec = {
      item,
      mesh,
      basePos: new THREE.Vector3(pos[0], pos[1], pos[2]),
      baseRot: new THREE.Euler(rot[0] * DEG, rot[1] * DEG, rot[2] * DEG),
      explodeVec: new THREE.Vector3(...(item.explode || [0, 0, 0])),
      hidden: false,
    };
    records.push(rec);
    byName.set(item.name, rec);
  }));
}

function buildEquipmentGroup(it, isSelected) {
  const g = new THREE.Group();
  const [w, d, h] = it.dimsMm || [120, 120, 40];
  const darkMat = new THREE.MeshStandardMaterial({
    color: 0x1e293b, roughness: 0.42, metalness: 0.35,
    emissive: isSelected ? 0x382010 : 0x000000,
  });
  const screenMat = new THREE.MeshStandardMaterial({
    color: 0x0f172a, emissive: 0x0c4a6e, emissiveIntensity: 0.55, roughness: 0.2,
  });
  const accentMat = new THREE.MeshStandardMaterial({
    color: new THREE.Color(it.color || "#38bdf8"), roughness: 0.45,
    emissive: isSelected ? 0x382010 : 0x000000,
  });

  if (it.category === "monitor") {
    const bezel = new THREE.Mesh(new THREE.BoxGeometry(w, d * 0.55, h), darkMat);
    const panel = new THREE.Mesh(new THREE.BoxGeometry(w - 16, 4, h - 20), screenMat);
    panel.position.set(0, -d * 0.28, 0);
    g.add(bezel, panel);
  } else if (it.template === "pcb_rig") {
    const pcb = new THREE.Mesh(new THREE.BoxGeometry(w, d, 4), new THREE.MeshStandardMaterial({ color: 0x15803d, roughness: 0.5 }));
    const heatsink = new THREE.Mesh(new THREE.BoxGeometry(44, 44, 16), new THREE.MeshStandardMaterial({ color: 0x94a3b8, metalness: 0.75, roughness: 0.25 }));
    heatsink.position.set(0, 0, 10);
    const led = new THREE.Mesh(new THREE.SphereGeometry(4, 10, 8), new THREE.MeshStandardMaterial({ color: 0x38bdf8, emissive: 0x0284c7 }));
    led.position.set(w * 0.35, -d * 0.35, 6);
    g.add(pcb, heatsink, led);
  } else if (it.template === "custom_request") {
    const boxGeo = new THREE.BoxGeometry(w, d, h);
    const reqMat = new THREE.MeshStandardMaterial({
      color: 0xa855f7, transparent: true, opacity: 0.55, roughness: 0.35,
      emissive: isSelected ? 0x581c87 : 0x2e1065,
    });
    const reqMesh = new THREE.Mesh(boxGeo, reqMat);
    reqMesh.position.set(0, 0, h / 2);
    const edges = new THREE.LineSegments(
      new THREE.EdgesGeometry(boxGeo),
      new THREE.LineBasicMaterial({ color: 0xe9d5ff })
    );
    edges.position.copy(reqMesh.position);
    const beacon = new THREE.Mesh(
      new THREE.OctahedronGeometry(10, 0),
      new THREE.MeshStandardMaterial({ color: 0xfacc15, emissive: 0xca8a04 })
    );
    beacon.position.set(0, 0, h + 18);
    g.add(reqMesh, edges, beacon);
  } else {
    const box = new THREE.Mesh(new THREE.BoxGeometry(w, d, h), it.template === "keyboard" || it.template === "laptop" ? darkMat : accentMat);
    box.position.set(0, 0, h / 2);
    g.add(box);
  }
  return g;
}

function addonWorldPose(it) {
  const sh = manifest.specs?.shelf || { y_rail_front_mm: 465, y_rail_rear_mm: 625, z_rail_center_mm: 108, z_shelf_top_mm: 128 };
  const yFront = sh.y_rail_front_mm;
  const yMid = (sh.y_rail_front_mm + sh.y_rail_rear_mm) / 2;
  const yRear = sh.y_rail_rear_mm;
  const zRail = sh.z_rail_center_mm;
  const [cx, cy] = gridToXY(it.col, it.row, it.spanCols, it.spanRows);
  const tpl = it.template || "";
  const rotZ = Number(it.rotDeg) || 0;
  const zOff = Number(it.zOffsetMm) || 0;

  // Special print-orientation transforms for legacy vertical/side prints
  if (tpl === "addon_laptop_vertical_dock") return [[cx, yFront + 32, zRail], [90, 0, 0]];
  if (tpl === "addon_minipc_underslung_cradle") return [[cx, yMid, 40], [0, 0, rotZ]];
  if (tpl === "addon_under_drawer_tray") return [[cx, yMid, 30], [0, 0, rotZ]];
  if (tpl === "addon_headset_hanger") return [[cx - 22, yFront, zRail], [0, 90, 0]];
  if (tpl === "addon_tool_gridfinity_caddy") return [[cx, yMid, sh.z_shelf_top_mm - 3.4], [0, 0, rotZ]];
  if (tpl === "addon_deskrail_bar_200" && (it.layer === "front_rail" || it.layer === "rear_rail")) {
    return [[cx, it.layer === "front_rail" ? yFront - 24 : yRear + 24, zRail - 12], [0, 0, rotZ]];
  }

  // Exact dowel_z_in_stl lookup from catalog for all rail-clamping addons
  const catItem = (manifest.catalog?.addons || []).find((a) => a.template === tpl || a.stl === it.stl);
  const dowelZ = catItem?.dowel_z_in_stl;
  if (typeof dowelZ === "number" && (it.layer === "front_rail" || it.layer === "rear_rail")) {
    const isRear = it.layer === "rear_rail";
    return [[cx, isRear ? yRear : yFront, zRail - dowelZ], [0, 0, (isRear && tpl !== "addon_usb_hub_power_clip" && tpl !== "addon_cable_comb_raceway" ? 180 : 0) + rotZ]];
  }
  if (it.layer === "on_shelf") {
    return [[cx, yMid, sh.z_shelf_top_mm + zOff], [0, 0, rotZ]];
  }
  return [[cx, cy, zOff], [0, 0, rotZ]];
}

async function rebuildDynamicShelf(layout) {
  const cfg = layout.shelf_config || "6-bay";
  const tiles = layout.bay_tiles || [];
  dynamicShelfGroup.clear();

  if (cfg === "6-bay") {
    state.dynamicShelfActive = false;
    for (let i = 0; i < 6; i++) {
      const rec = byName.get(`core_tile_${i + 1}`);
      if (!rec) continue;
      const isGf = tiles[i] === "gridfinity";
      const wantStl = isGf ? "../../02-cad-shelf-core/stl/shelf_tile_gridfinity_200.stl" : "../../02-cad-shelf-core/stl/shelf_tile_flat_200.stl";
      if (rec.item.stl !== wantStl) {
        rec.item.stl = wantStl;
        const geom = await getStlGeo(wantStl);
        rec.mesh.geometry = geom;
        const tx = -500 + i * 200;
        rec.basePos.set(tx, 545, isGf ? 100 : 128);
        rec.baseRot.set((isGf ? 0 : 180) * DEG, 0, 0);
        rec.mesh.position.copy(rec.basePos).addScaledVector(rec.explodeVec, state.explode);
        rec.mesh.rotation.copy(rec.baseRot);
      }
    }
    return;
  }

  // Dynamic 8-Bay (1600mm) or Split Wings (2x 600mm)
  state.dynamicShelfActive = true;
  const endLegGeo = await getStlGeo("../../02-cad-shelf-core/stl/shelf_end_leg.stl");
  const midLegGeo = await getStlGeo("../../02-cad-shelf-core/stl/shelf_mid_leg.stl");
  const flatGeo = await getStlGeo("../../02-cad-shelf-core/stl/shelf_tile_flat_200.stl");
  const gfGeo = await getStlGeo("../../02-cad-shelf-core/stl/shelf_tile_gridfinity_200.stl");
  const dowelGeo = await getStlGeo("../../02-cad-shelf-core/stl/hardware_dowel_1188mm.stl");

  const legMat = new THREE.MeshStandardMaterial({ color: 0x334155, roughness: 0.45, metalness: 0.18 });
  const tileFlatMat = new THREE.MeshStandardMaterial({ color: 0x94a3b8, roughness: 0.45, metalness: 0.18 });
  const tileGfMat = new THREE.MeshStandardMaterial({ color: 0x64748b, roughness: 0.45, metalness: 0.18 });
  const dowelMat = new THREE.MeshStandardMaterial({ color: 0xc49a6c, roughness: 0.72, metalness: 0.08 });

  const addLeg = (geo, x, mirrorRight = false) => {
    const m = new THREE.Mesh(geo, legMat);
    if (mirrorRight) {
      m.position.set(x + 12, 545, 122);
      m.rotation.set(180 * DEG, -90 * DEG, 0);
    } else {
      m.position.set(x - 12, 545, 122);
      m.rotation.set(0, 90 * DEG, 0);
    }
    dynamicShelfGroup.add(m);
  };
  const addTile = (idx, x) => {
    const isGf = tiles[idx] === "gridfinity";
    const m = new THREE.Mesh(isGf ? gfGeo : flatGeo, isGf ? tileGfMat : tileFlatMat);
    m.position.set(x, 545, isGf ? 100 : 128);
    m.rotation.set((isGf ? 0 : 180) * DEG, 0, 0);
    dynamicShelfGroup.add(m);
  };
  const addDowelSpan = (xCenter, lengthMm) => {
    for (const y of [465, 625]) {
      const d = new THREE.Mesh(dowelGeo, dowelMat);
      d.scale.set(lengthMm / 1188.0, 1, 1);
      d.position.set(xCenter, y, 108 - 11.1125);
      dynamicShelfGroup.add(d);
    }
  };

  if (cfg === "8-bay") {
    addLeg(endLegGeo, -788, false);
    addLeg(midLegGeo, -400, false);
    addLeg(midLegGeo, 0, false);
    addLeg(midLegGeo, 400, false);
    addLeg(endLegGeo, 788, true);
    addDowelSpan(0, 1588);
    for (let i = 0; i < 8; i++) addTile(i, -700 + i * 200);
  } else {
    // split-wings: Left [-800, -200] & Right [+200, +800]
    addLeg(endLegGeo, -788, false);
    addLeg(endLegGeo, -212, true);
    addLeg(endLegGeo, 212, false);
    addLeg(endLegGeo, 788, true);
    addDowelSpan(-500, 588);
    addDowelSpan(500, 588);
    for (let i = 0; i < 3; i++) addTile(i, -700 + i * 200);
    for (let i = 0; i < 3; i++) addTile(3 + i, 300 + i * 200);
  }
}

async function rebuildDynamicTwin(layout, selId, cell) {
  if (!layout) return;
  const seq = ++twinRebuildSeq;

  if (cellHighlightMesh && cell) {
    const [hx, hy] = gridToXY(cell.col, cell.row, 1, 1);
    cellHighlightMesh.position.set(hx, hy, 0.9);
  }

  await rebuildDynamicShelf(layout);
  if (seq !== twinRebuildSeq) return;

  // Sync static addon records with layout
  const matchedIds = new Set();
  for (const r of records) {
    if (r.item.assembly === "addons") {
      const it = layout.items.find((x) => x.id === r.item.name);
      if (it) {
        matchedIds.add(it.id);
        const [pos, rot] = addonWorldPose(it);
        r.basePos.set(pos[0], pos[1], pos[2]);
        r.baseRot.set(rot[0] * DEG, rot[1] * DEG, rot[2] * DEG);
        r.mesh.rotation.copy(r.baseRot);
        r.mesh.position.copy(r.basePos).addScaledVector(r.explodeVec, state.explode);
        r.hidden = false;
      } else {
        r.hidden = true;
      }
    }
  }

  // Preload all dynamic addon STLs in parallel before mutating the scene graph
  const dynAddons = (layout.items || []).filter((it) => !matchedIds.has(it.id) && it.category === "addon" && it.stl);
  await Promise.all(dynAddons.map((it) => getStlGeo(`../../03-cad-rail-addons/stl/${it.stl}`)));
  if (seq !== twinRebuildSeq) return;

  dynamicItemsGroup.clear();
  for (const it of layout.items || []) {
    if (matchedIds.has(it.id)) continue;
    const isSel = it.id === selId;
    if (it.category === "addon" && it.stl) {
      const url = `../../03-cad-rail-addons/stl/${it.stl}`;
      const geom = stlGeoCache.get(url);
      const [pos, rot] = addonWorldPose(it);
      const mesh = new THREE.Mesh(geom, new THREE.MeshStandardMaterial({
        color: new THREE.Color(it.color || "#f04d10"),
        roughness: 0.45,
        metalness: 0.18,
        emissive: isSel ? 0x382010 : 0x000000,
      }));
      mesh.position.set(pos[0], pos[1], pos[2]);
      mesh.rotation.set(rot[0] * DEG, rot[1] * DEG, rot[2] * DEG);
      mesh.userData = { twinId: it.id };
      dynamicItemsGroup.add(mesh);
      continue;
    }

    const eqGroup = buildEquipmentGroup(it, isSel);
    const [cx, cy] = gridToXY(it.col, it.row, it.spanCols, it.spanRows);
    let yPos = cy;
    let zPos = Number(it.zOffsetMm) || 0;
    if (it.layer === "front_rail") {
      yPos = 465 - 28;
      zPos = it.template === "custom_request" ? 108 : Math.max(zPos, 128);
    } else if (it.layer === "rear_rail") {
      yPos = 625 + 24;
      zPos = Math.max(zPos, 108);
    } else if (it.layer === "under_shelf") {
      yPos = 545;
    } else if (it.layer === "on_shelf") {
      yPos = 545;
      zPos = 128 + zPos;
    } else if (it.layer === "vesa") {
      yPos = 660;
      zPos = (Number(it.zOffsetMm) || 225) + (it.dimsMm?.[2] || 340) / 2;
      const pA = new THREE.Vector3(0, 722, 390);
      const pB = new THREE.Vector3(cx, yPos + 24, zPos);
      const dir = new THREE.Vector3().subVectors(pB, pA);
      const len = dir.length();
      if (len > 5) {
        const arm = new THREE.Mesh(
          new THREE.CylinderGeometry(7, 7, len, 12),
          new THREE.MeshStandardMaterial({ color: 0x334155, metalness: 0.65, roughness: 0.35 })
        );
        arm.position.copy(pA).addScaledVector(dir, 0.5);
        arm.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), dir.normalize());
        dynamicItemsGroup.add(arm);
      }
    }
    eqGroup.position.set(cx, yPos, zPos);
    eqGroup.rotation.z = (Number(it.rotDeg) || 0) * DEG;
    eqGroup.userData = { twinId: it.id };
    dynamicItemsGroup.add(eqGroup);
  }

  notesPinGroup.clear();
  const pinColors = { info: 0x38bdf8, measure: 0xf59e0b, todo: 0x10b981, cable: 0xa855f7 };
  for (const n of layout.notes || []) {
    const [nx, ny] = gridToXY(n.col, n.row, 1, 1);
    const colHex = pinColors[n.color] || 0x38bdf8;
    const stem = new THREE.Mesh(
      new THREE.CylinderGeometry(2.5, 2.5, 70, 10),
      new THREE.MeshStandardMaterial({ color: 0xe2e8f0, metalness: 0.4 })
    );
    stem.rotation.x = Math.PI / 2;
    stem.position.set(nx, ny, 35);
    const head = new THREE.Mesh(
      new THREE.SphereGeometry(11, 16, 12),
      new THREE.MeshStandardMaterial({ color: colHex, emissive: colHex, emissiveIntensity: 0.35 })
    );
    head.position.set(nx, ny, 74);
    notesPinGroup.add(stem, head);
  }

  applyLook();
  frame();
}

function setupKit() {
  kit = initKit({
    project: "mywork-bench",
    title: "MyWork-Bench 72×30",
    canvas: renderer.domElement,
    overlay: $("overlay"),
    render: frame,
    tabs: ["model", "parts", ["planner", "Planner"], ["discuss", "Talk to AI"], "checks", "checklist"],
    onTab: (id) => {
      if (plannerApi) plannerApi.onTabChange(id);
    },
  });
  window.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && !e.defaultPrevented) {
      const bp = $("blueprint-overlay");
      if (bp && !bp.hidden) {
        plannerApi?.closeBlueprint();
        e.preventDefault();
        return;
      }
      if (state.selected) select(null);
    }
  });
}

function visibleRecords(filterAsm) {
  const asm = filterAsm ?? state.assembly;
  return records.filter((r) => !r.hidden && (asm === "all" || r.item.assembly === asm) && (!state.isolated || r.item.name === state.isolated));
}

function applyLook() {
  const masses = records.map((r) => r.item.mass_g || 0);
  const lo = Math.min(...masses, 0);
  const hi = Math.max(...masses, 1);

  for (const r of records) {
    const hideForDynShelf = state.dynamicShelfActive && r.item.assembly === "core" && !state.isolated;
    const visible = !r.hidden && !hideForDynShelf && (state.assembly === "all" || r.item.assembly === state.assembly) && (!state.isolated || r.item.name === state.isolated);
    r.mesh.visible = visible;
    r.mesh.position.copy(r.basePos).addScaledVector(r.explodeVec, state.explode);

    const mat = r.mesh.material;
    if (state.colorMode === "Reference") {
      mat.color.set(r.item.color || "#64748b");
    } else if (state.colorMode === "Material") {
      mat.color.set(r.item.kind === "hardware" ? "#c49a6c" : "#38bdf8");
    } else {
      const t = hi === lo ? 0.5 : (r.item.mass_g - lo) / (hi - lo);
      mat.color.setHSL(0.58 - t * 0.56, 0.78, 0.5);
    }

    const selTwin = plannerApi?.getSelectedId?.();
    const isSelected = state.selected === r.item.name || (selTwin && selTwin === r.item.name);
    mat.emissive.setHex(isSelected ? 0x382010 : 0x000000);
    mat.transparent = state.xray;
    mat.opacity = state.xray ? 0.34 : 1.0;
    mat.depthWrite = !state.xray;
    mat.clippingPlanes = state.section === "none" ? [] : [clipPlane];
    mat.needsUpdate = true;
  }

  dynamicShelfGroup.visible = state.dynamicShelfActive && (state.assembly === "all" || state.assembly === "core") && !state.isolated;
  gridOverlayGroup.visible = state.showGrid;
  dynamicItemsGroup.visible = state.showGear && (state.assembly === "all" || state.assembly === "addons");
}

function setSection(val) {
  state.section = val;
  if (val === "y545") clipPlane.set(new THREE.Vector3(0, 1, 0), -545);
  else if (val === "x0") clipPlane.set(new THREE.Vector3(1, 0, 0), 0);
  else if (val === "z108") clipPlane.set(new THREE.Vector3(0, 0, -1), 108);
  if ($("section-sel")) $("section-sel").value = val;
  applyLook();
}

function setLabels(on) {
  state.labels = !!on;
  if ($("labels")) $("labels").checked = state.labels;
  const ql = $("quick-labels");
  if (ql) {
    ql.textContent = `Labels: ${state.labels ? "ON" : "OFF"}`;
    ql.classList.toggle("active", state.labels);
  }
  frame();
}

function setView(idx) {
  state.view = ((idx % VIEWS.length) + VIEWS.length) % VIEWS.length;
  const v = VIEWS[state.view];
  const box = new THREE.Box3();
  if (v.focus === "core") {
    visibleRecords("core").forEach((r) => box.expandByObject(r.mesh));
    if (dynamicShelfGroup.visible) box.expandByObject(dynamicShelfGroup);
  } else {
    box.expandByObject(benchEnvGroup);
    visibleRecords(state.assembly).forEach((r) => box.expandByObject(r.mesh));
    if (dynamicItemsGroup.visible && dynamicItemsGroup.children.length) {
      box.expandByObject(dynamicItemsGroup);
    }
  }
  const center = new THREE.Vector3();
  const size = new THREE.Vector3();
  box.getCenter(center);
  box.getSize(size);
  const radius = Math.max(320, size.length() * 0.45);
  const dir = new THREE.Vector3(...v.dir).normalize();
  camera.position.copy(center).addScaledVector(dir, radius * (v.distMul || 1.48));
  controls.target.copy(center);
  controls.update();

  if ($("view-label")) $("view-label").textContent = v.name;
  document.querySelectorAll("#views button").forEach((b, i) => b.classList.toggle("active", i === state.view));
  frame();
}

function select(name) {
  state.selected = name;
  document.querySelectorAll("#part-list .item-btn").forEach((b) => b.classList.toggle("active", b.dataset.name === name));
  if (!name) {
    kit.inspector(null);
    applyLook();
    frame();
    return;
  }
  const rec = byName.get(name);
  if (!rec) return;
  const item = rec.item;
  kit.inspector({
    name: item.label,
    sub: item.name,
    pill: [item.material, item.kind === "hardware" ? "hold" : "info"],
    rows: [
      ["Assembly", item.group],
      ["Material", item.material],
      ["Mass", `${item.mass_g.toFixed(1)} g`],
      ["Volume", `${Number(item.volume_cm3).toFixed(2)} cm³`],
      ["Size (mm)", (item.bbox_mm || []).join(" × ")],
    ],
    note: item.note,
    isolated: state.isolated === name,
    canHide: true,
    downloads: item.download ? [["STL to print", item.download]] : [],
    onAction: (act) => {
      if (act === "close") select(null);
      else if (act === "hide") { rec.hidden = true; select(null); buildPartList(); }
      else if (act === "isolate") { state.isolated = state.isolated === name ? null : name; select(name); }
    },
  });
  applyLook();
  frame();
}

function wireModelTab() {
  const asmEl = $("assemblies");
  (manifest.assemblies || [{ id: "all", label: "All (Bench)" }]).forEach((a) => {
    const b = document.createElement("button");
    b.textContent = a.label;
    b.classList.toggle("active", a.id === state.assembly);
    b.onclick = () => {
      state.assembly = a.id;
      asmEl.querySelectorAll("button").forEach((x) => x.classList.toggle("active", x === b));
      applyLook();
      setView(state.view);
    };
    asmEl.appendChild(b);
  });

  const viewsEl = $("views");
  VIEWS.forEach((v, i) => {
    const b = document.createElement("button");
    b.textContent = v.name;
    b.classList.toggle("active", i === 0);
    b.onclick = () => setView(i);
    viewsEl.appendChild(b);
  });

  const colorsEl = $("colors");
  ["Reference", "Material", "Mass"].forEach((mode) => {
    const b = document.createElement("button");
    b.textContent = mode;
    b.classList.toggle("active", mode === state.colorMode);
    b.onclick = () => {
      state.colorMode = mode;
      colorsEl.querySelectorAll("button").forEach((x) => x.classList.toggle("active", x === b));
      applyLook();
    };
    colorsEl.appendChild(b);
  });

  $("explode").oninput = (e) => {
    state.explode = Number(e.target.value) / 100;
    $("amount").textContent = `${e.target.value}%`;
    applyLook();
  };
  $("section-sel").onchange = (e) => setSection(e.target.value);
  $("labels").onchange = (e) => setLabels(e.target.checked);
  $("quick-labels").onclick = () => setLabels(!state.labels);
  $("xray").onchange = (e) => { state.xray = e.target.checked; applyLook(); };
  $("spin").onchange = (e) => { state.spin = e.target.checked; controls.autoRotate = state.spin; };
  $("show-all-btn").onchange = (e) => {
    if (e.target.checked) {
      records.forEach((r) => { r.hidden = false; });
      state.isolated = null;
    }
    applyLook();
    buildPartList();
  };
  $("show-grid-3d").onchange = (e) => { state.showGrid = e.target.checked; applyLook(); frame(); };
  $("show-gear-3d").onchange = (e) => { state.showGear = e.target.checked; applyLook(); frame(); };

  $("reset").onclick = () => {
    state.assembly = "all";
    document.querySelectorAll("#assemblies button").forEach((b, i) => b.classList.toggle("active", i === 0));
    state.explode = 0; $("explode").value = 0; $("amount").textContent = "0%";
    state.xray = false; $("xray").checked = false;
    state.spin = false; $("spin").checked = false; controls.autoRotate = false;
    state.showGrid = true; $("show-grid-3d").checked = true;
    state.showGear = true; $("show-gear-3d").checked = true;
    state.isolated = null;
    records.forEach((r) => { r.hidden = false; });
    $("show-all-btn").checked = true;
    setSection("none");
    select(null);
    buildPartList();
    setView(0);
  };
}

let partFilter = "All";
function buildPartList() {
  const list = $("part-list");
  if (!list) return;
  const q = ($("filter")?.value || "").trim().toLowerCase();
  list.innerHTML = "";
  let count = 0;
  for (const r of records) {
    const it = r.item;
    if (partFilter !== "All" && it.group !== partFilter && it.material !== partFilter) continue;
    if (q && !`${it.name} ${it.label} ${it.material} ${it.group} ${it.note}`.toLowerCase().includes(q)) continue;
    count += 1;
    const b = document.createElement("button");
    b.className = "item-btn" + (it.name === state.selected ? " active" : "") + (r.hidden ? " dim" : "");
    b.dataset.name = it.name;
    b.innerHTML = `<span><b>${it.label}</b><br><small class="muted">${it.group} · ${it.mass_g.toFixed(1)} g</small></span><span class="pill info">${it.material}</span>`;
    b.onclick = () => select(it.name);
    list.appendChild(b);
  }
  if ($("part-count")) $("part-count").textContent = String(count);
}

function wirePartsTab() {
  const pills = $("part-filters");
  ["All", "Shelf Core (PETG + 7/8\" Dowels)", "Modular Rail & Bench Addons (PETG)", "PETG", "Hardwood 7/8\""].forEach((f) => {
    const b = document.createElement("button");
    b.className = "pill-btn" + (f === partFilter ? " active" : "");
    b.textContent = f === "Shelf Core (PETG + 7/8\" Dowels)" ? "Shelf Core" : (f === "Modular Rail & Bench Addons (PETG)" ? "Rail Addons" : f);
    b.onclick = () => {
      partFilter = f;
      pills.querySelectorAll("button").forEach((x) => x.classList.toggle("active", x === b));
      buildPartList();
    };
    pills.appendChild(b);
  });
  $("filter").oninput = buildPartList;
  buildPartList();
}

function wireChecksTab() {
  const dl = $("headline-dl");
  if (dl) {
    dl.innerHTML = (manifest.headline || []).map(([k, v]) => `<dt>${k}</dt><dd>${v}</dd>`).join("");
  }
  const checks = manifest.checks || [];
  const passed = checks.filter((c) => c.pass).length;
  if ($("gate-summary")) {
    $("gate-summary").innerHTML = `<span class="pill pass">${passed}/${checks.length} passed</span>`;
  }
  if ($("gate-list")) {
    $("gate-list").innerHTML = checks.map((c) =>
      `<div class="item-btn"><span><b>${c.title}</b><small class="muted">${c.detail}</small></span><span class="pill ${c.pass ? "pass" : "hold"}">${c.pass ? "PASS" : "CHECK"}</span></div>`
    ).join("");
  }
  kit.setTabBadge("checks", `${passed}/${checks.length}`);
}

function wireChecklistTab() {
  const list = $("checklist-list");
  if (!list) return;
  const key = "mywork-bench-checklist-v1";
  let saved = {};
  try { saved = JSON.parse(localStorage.getItem(key) || "{}"); } catch {}

  const phases = manifest.checklist || [];
  let html = "";
  for (const ph of phases) {
    html += `<h3>${ph.phase}</h3>`;
    for (const it of ph.items || []) {
      html += `<label class="chk-row"><input type="checkbox" data-id="${it.id}" ${saved[it.id] ? "checked" : ""} /> <span>${it.label || ""}</span></label>`;
    }
  }
  list.innerHTML = html;

  const update = () => {
    const boxes = [...list.querySelectorAll("input[type=checkbox]")];
    const done = boxes.filter((b) => b.checked).length;
    if ($("chk-count")) $("chk-count").textContent = `${done} / ${boxes.length} done`;
    if ($("chk-progress-bar")) $("chk-progress-bar").style.width = boxes.length ? `${(done / boxes.length) * 100}%` : "0%";
    kit.setTabBadge("checklist", `${done}/${boxes.length}`);
  };
  list.onchange = () => {
    saved = {};
    list.querySelectorAll("input[type=checkbox]").forEach((b) => { saved[b.dataset.id] = b.checked; });
    try { localStorage.setItem(key, JSON.stringify(saved)); } catch {}
    update();
  };
  if ($("chk-copy")) $("chk-copy").onclick = () => {
    const lines = [];
    for (const ph of phases) {
      lines.push(`## ${ph.phase}`);
      for (const it of ph.items || []) lines.push(`- [${saved[it.id] ? "x" : " "}] ${it.label}`);
    }
    const text = lines.join("\n");
    if ($("chk-copy-box") && $("chk-copy-text")) {
      $("chk-copy-text").value = text;
      $("chk-copy-box").hidden = false;
    }
    navigator.clipboard?.writeText(text).catch(() => {});
  };
  if ($("chk-reset")) $("chk-reset").onclick = () => {
    saved = {};
    try { localStorage.removeItem(key); } catch {}
    list.querySelectorAll("input[type=checkbox]").forEach((b) => { b.checked = false; });
    update();
  };
  update();
}

function setupCallouts() {
  const layer = $("callout-layer");
  if (!layer) return;
  layer.innerHTML = "";
  callouts.length = 0;
  for (const c of manifest.callouts || []) {
    const rec = byName.get(c.part);
    if (!rec) continue;
    const el = document.createElement("div");
    el.className = "callout-pill";
    el.dataset.part = c.part;
    el.innerHTML = `<span>${c.text}</span><span class="x-btn" title="Hide this label">×</span>`;
    el.onclick = (e) => {
      if (e.target.classList.contains("x-btn")) {
        c._dismissed = true;
        el.style.display = "none";
        frame();
        return;
      }
      select(c.part);
    };
    layer.appendChild(el);
    callouts.push({ def: c, rec, el });
  }
}

function updateCallouts() {
  const overlay = $("overlay");
  if (!overlay) return;
  const rect = renderer.domElement.getBoundingClientRect();
  const rw = Math.max(1, Math.round(rect.width));
  const rh = Math.max(1, Math.round(rect.height));
  if (overlay.width !== rw || overlay.height !== rh) {
    overlay.width = rw;
    overlay.height = rh;
  }
  const ctx = overlay.getContext("2d");
  if (ctx) ctx.clearRect(0, 0, rw, rh);
  if (!state.labels) {
    for (const c of callouts) c.el.style.display = "none";
    return;
  }

  const items = [];
  const box = new THREE.Box3();
  const center = new THREE.Vector3();
  for (const c of callouts) {
    if (c.def._dismissed || !c.rec.mesh.visible) {
      c.el.style.display = "none";
      continue;
    }
    box.setFromObject(c.rec.mesh);
    box.getCenter(center);
    center.project(camera);
    if (center.z >= 1) {
      c.el.style.display = "none";
      continue;
    }
    const ax = (center.x * 0.5 + 0.5) * rw;
    const ay = (-center.y * 0.5 + 0.5) * rh;
    c.el.style.display = "";
    items.push({ el: c.el, x: ax, y: ay - 34, ax, ay, part: c.def.part });
  }

  spreadLabels(items, { x0: 14, y0: 66, x1: rw - 14, y1: rh - 44 }, 6);

  for (const it of items) {
    it.el.style.left = `${it.x}px`;
    it.el.style.top = `${it.y}px`;
    it.el.style.transform = "translate(-50%, -50%)";
    it.el.classList.toggle("active", state.selected === it.part);
  }

  if (ctx) {
    ctx.strokeStyle = "rgba(240, 77, 16, 0.8)";
    ctx.fillStyle = "#f04d10";
    ctx.lineWidth = 1.25;
    for (const it of items) {
      const edge = it.x + (it.ax < it.x ? -1 : 1) * (it.w / 2);
      ctx.beginPath();
      ctx.moveTo(it.ax, it.ay);
      ctx.lineTo(edge, it.y);
      ctx.stroke();
      ctx.beginPath();
      ctx.arc(it.ax, it.ay, 2.5, 0, Math.PI * 2);
      ctx.fill();
    }
  }
}

function frame() {
  if (!renderer || !scene || !camera) return;
  controls.update();
  renderer.render(scene, camera);
  updateCallouts();
}

function animate() {
  requestAnimationFrame(animate);
  frame();
}

boot();

// 05-viewer/viewer/planner.js — Interactive 18x7 Digital Twin Studio + Local AI Sync

const $ = (id) => document.getElementById(id);
const STORAGE_KEY = "mywork-bench-twin-v1";

function clone(obj) {
  return JSON.parse(JSON.stringify(obj));
}

function nowIso() {
  return new Date().toISOString().replace(/\.\d{3}Z$/, "Z");
}

export function gridToXY(col, row, spanCols = 1, spanRows = 1) {
  const cx = -900 + ((Number(col) - 1) + Number(spanCols) / 2) * 100;
  const cy = 31 + ((Number(row) - 1) + Number(spanRows) / 2) * 100;
  return [Math.round(cx * 10) / 10, Math.round(cy * 10) / 10];
}

export function xyToGrid(x, y, spanCols = 1, spanRows = 1) {
  const col = Math.round((x + 900) / 100 - spanCols / 2 + 1);
  const row = Math.round((y - 31) / 100 - spanRows / 2 + 1);
  return [
    Math.max(1, Math.min(18 - spanCols + 1, col)),
    Math.max(1, Math.min(7 - spanRows + 1, row)),
  ];
}

const LAYER_FILTERS = [
  ["all", "All"],
  ["vesa", "Monitors"],
  ["on_shelf", "On Shelf"],
  ["rails", "Rails"],
  ["under_shelf", "Under"],
  ["desk", "Desk"],
];

const CAT_FILTERS = [
  ["all", "All"],
  ["equipment", "Gear & Monitors"],
  ["tech", "Tech & Charging"],
  ["creator", "Creator & Compute"],
  ["organizers", "Desk & Organizers"],
  ["rails", "Cables & Rails"],
];

function layerMatchesFilter(layer, filter) {
  if (filter === "all") return true;
  if (filter === "rails") return layer === "front_rail" || layer === "rear_rail";
  return layer === filter;
}

export function initPlanner(manifest, kit, sceneBridge) {
  const catalog = manifest.catalog || { addons: [], equipment: [], core_masses_g: {}, configs: {} };
  const defaultLayout = clone(manifest.default_layout || {
    schema_version: "1.1",
    bench: { width_mm: 1828.8, depth_mm: 762.0, thickness_mm: 25.4, grid_cols: 18, grid_rows: 7, cell_mm: 100.0 },
    shelf_config: "6-bay",
    bay_tiles: ["flat", "gridfinity", "flat", "flat", "gridfinity", "flat"],
    items: [],
    notes: [],
    messages: [],
    custom_requests: [],
    changelog: [],
    snapshots: [],
  });

  let layout = clone(defaultLayout);
  const undoStack = [];
  let selectedId = layout.items[0]?.id || null;
  let targetCell = { col: 4, row: 5 };
  let drag3DEnabled = true;
  let swapMode = false;
  let swapSourceId = null;
  let layerFilter = "all";
  let catFilter = "all";
  let catQuery = "";
  let dragHint = null;
  let repoSyncAvailable = false;
  let syncState = "checking"; // checking | synced | local | saving
  let autoSaveTimer = 0;

  function ensureCollections() {
    layout.items ||= [];
    layout.notes ||= [];
    layout.messages ||= [];
    layout.custom_requests ||= [];
    layout.changelog ||= [];
    layout.snapshots ||= [];
    layout.bay_tiles ||= ["flat", "gridfinity", "flat", "flat", "gridfinity", "flat"];
  }
  ensureCollections();

  function logChange(summary) {
    ensureCollections();
    layout.changelog.push({ ts: nowIso(), summary });
    if (layout.changelog.length > 40) layout.changelog = layout.changelog.slice(-40);
  }

  function pushUndo() {
    undoStack.push(clone(layout));
    if (undoStack.length > 35) undoStack.shift();
  }

  function saveDraft() {
    try {
      localStorage.setItem(STORAGE_KEY, JSON.stringify(layout));
    } catch {}
  }

  async function persistToRepo(silent = true) {
    if (!repoSyncAvailable) return false;
    syncState = "saving";
    renderSyncBadges();
    try {
      const resp = await fetch("/api/layout", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(layout),
      });
      if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
      syncState = "synced";
      renderSyncBadges();
      if (!silent) kit.toast("Saved Twin & AGENT_NOTES.md to repo!");
      return true;
    } catch {
      syncState = "local";
      renderSyncBadges();
      if (!silent) kit.toast("Saved locally (run serve_viewer.py to sync repo files)", 3000);
      return false;
    }
  }

  function scheduleAutoSave() {
    saveDraft();
    if (!repoSyncAvailable) return;
    clearTimeout(autoSaveTimer);
    syncState = "saving";
    renderSyncBadges();
    autoSaveTimer = setTimeout(() => { persistToRepo(true); }, 350);
  }

  function renderSyncBadges() {
    const label = syncState === "synced"
      ? "● Synced to Repo (AGENT_NOTES.md)"
      : syncState === "saving"
        ? "↻ Saving to Repo..."
        : syncState === "checking"
          ? "Checking sync..."
          : "Local Draft (serve_viewer.py off)";
    for (const id of ["p-sync-badge", "bp-sync-badge", "d-sync-badge"]) {
      const el = $(id);
      if (!el) continue;
      el.textContent = id === "p-sync-badge" && syncState === "synced" ? "● Repo Synced" : label;
      el.classList.toggle("synced", syncState === "synced");
    }
  }

  function clampItem(it) {
    it.spanCols = Math.max(1, Math.min(10, Math.round(Number(it.spanCols) || 1)));
    it.spanRows = Math.max(1, Math.min(5, Math.round(Number(it.spanRows) || 1)));
    it.col = Math.max(1, Math.min(18 - it.spanCols + 1, Math.round(Number(it.col) || 1)));
    it.row = Math.max(1, Math.min(7 - it.spanRows + 1, Math.round(Number(it.row) || 1)));
  }

  function findCollisions() {
    const conflicts = new Set();
    const items = layout.items || [];
    for (let i = 0; i < items.length; i++) {
      const a = items[i];
      for (let j = i + 1; j < items.length; j++) {
        const b = items[j];
        if (a.layer !== b.layer) continue;
        if ((a.category === "equipment" && b.category === "addon") || (a.category === "addon" && b.category === "equipment")) continue;
        const ox = a.col < b.col + b.spanCols && a.col + a.spanCols > b.col;
        const oy = a.row < b.row + b.spanRows && a.row + a.spanRows > b.row;
        if (ox && oy) {
          conflicts.add(a.id);
          conflicts.add(b.id);
        }
      }
    }
    return conflicts;
  }

  function syncAll(opts = {}) {
    ensureCollections();
    if (!opts.skipSave) scheduleAutoSave();
    renderLayerFilters();
    renderGridInto($("p-grid"), false);
    renderBlueprintStudio();
    renderEditor();
    renderShelfConfig();
    renderSnapshots();
    renderNotes();
    renderBOM();
    renderDiscussTab();
    updateHud();
    if (sceneBridge && typeof sceneBridge.syncLayout === "function") {
      sceneBridge.syncLayout(layout, selectedId, targetCell, drag3DEnabled);
    }
  }

  function updateHud() {
    const badge = $("p-target-badge");
    if (badge) badge.textContent = `Cell C${targetCell.col} · R${targetCell.row}`;
    const bpRead = $("bp-cell-readout");
    if (bpRead) {
      const [mx, my] = gridToXY(targetCell.col, targetCell.row);
      bpRead.textContent = `Cell C${targetCell.col}·R${targetCell.row} (${mx} mm, ${my} mm)`;
    }

    const conflicts = findCollisions();
    const colBadge = $("p-collision-badge");
    if (colBadge) {
      colBadge.textContent = conflicts.size ? `${conflicts.size} Overlap` : "Clear";
      colBadge.className = conflicts.size ? "warn" : "ok";
    }

    const attLabel = $("d-attach-label");
    if (attLabel) {
      const sel = layout.items.find((x) => x.id === selectedId);
      attLabel.textContent = sel ? `Attach ${sel.name} (C${sel.col}·R${sel.row})` : `Attach C${targetCell.col}·R${targetCell.row}`;
    }

    const hud = $("plan-hud");
    if (!hud) return;
    const isPlanner = kit.activeTab === "planner";
    hud.hidden = !isPlanner;
    if (!isPlanner) return;
    const sel = layout.items.find((x) => x.id === selectedId);
    const modeLabel = dragHint
      ? dragHint
      : (swapMode
        ? (swapSourceId ? "SWAP: PICK 2ND ITEM" : "SWAP: PICK 1ST ITEM")
        : (drag3DEnabled ? "3D DRAG + GRID SYNC ON" : "GRID SYNC (ORBIT ONLY)"));
    hud.innerHTML =
      `<div class="mode">BENCH PLANNER · ${modeLabel}</div>` +
      `<div><b>Target:</b> C${targetCell.col}·R${targetCell.row} (${gridToXY(targetCell.col, targetCell.row)[0]}mm, ${gridToXY(targetCell.col, targetCell.row)[1]}mm) · ` +
      `<span class="${conflicts.size ? "warn" : "ok"}">${conflicts.size ? `${conflicts.size} overlap` : "Clear"}</span></div>` +
      `<div><b>Selected:</b> ${sel ? `${sel.name} [${sel.layer}]` : "None (click item or cell)"}</div>` +
      `<div class="hud-quick">` +
      `<button class="primary" data-hud="biggrid">⊞ Big Grid</button>` +
      `<button data-hud="split">Split 3D</button>` +
      `<button data-hud="left">◀</button>` +
      `<button data-hud="back">▲</button>` +
      `<button data-hud="front">▼</button>` +
      `<button data-hud="right">▶</button>` +
      `<button data-hud="rot90">↻ 90°</button>` +
      `<button data-hud="discuss">💬 Discuss</button>` +
      `</div>`;
    hud.querySelectorAll("[data-hud]").forEach((btn) => {
      btn.onclick = () => {
        const act = btn.dataset.hud;
        if (act === "biggrid") openBlueprint("full");
        else if (act === "split") openBlueprint("split");
        else if (act === "discuss") kit.showTab("discuss");
        else if (sel) {
          if (act === "left") moveItemTo(sel.id, sel.col - 1, sel.row);
          else if (act === "right") moveItemTo(sel.id, sel.col + 1, sel.row);
          else if (act === "back") moveItemTo(sel.id, sel.col, sel.row + 1);
          else if (act === "front") moveItemTo(sel.id, sel.col, sel.row - 1);
          else if (act === "rot90") rotateItem90(sel.id);
        }
      };
    });
  }

  function renderLayerFilters() {
    for (const boxId of ["p-layer-filters", "bp-layer-filters"]) {
      const box = $(boxId);
      if (!box) continue;
      box.innerHTML = "";
      for (const [id, label] of LAYER_FILTERS) {
        const b = document.createElement("button");
        b.className = `lf-pill ${layerFilter === id ? "active" : ""}`;
        b.textContent = label;
        b.onclick = () => {
          layerFilter = id;
          syncAll({ skipSave: true });
        };
        box.appendChild(b);
      }
    }
  }

  function findTemplate(tplName) {
    return [...(catalog.equipment || []), ...(catalog.addons || [])].find((t) => t.template === tplName);
  }

  function handleGridDrop(e, col, row) {
    e.preventDefault();
    const raw = e.dataTransfer.getData("text/plain");
    if (!raw) return;
    if (raw.startsWith("tpl:")) {
      const tpl = findTemplate(raw.slice(4));
      if (tpl) {
        targetCell = { col, row };
        addFromTemplate(tpl, { col, row });
      }
      return;
    }
    moveItemTo(raw, col, row);
  }

  function renderGridInto(grid, isBig) {
    if (!grid) return;
    grid.innerHTML = "";
    const conflicts = findCollisions();

    for (let r = 7; r >= 1; r--) {
      for (let c = 1; c <= 18; c++) {
        const cell = document.createElement("div");
        const zoneCls = r === 7 ? "zone-rear" : (r >= 5 && r <= 6 ? "zone-shelf" : "");
        const selCls = targetCell.col === c && targetCell.row === r ? "selected" : "";
        cell.className = `bg-cell ${zoneCls} ${selCls}`.trim();
        cell.style.gridColumn = String(c);
        cell.style.gridRow = String(8 - r);
        cell.title = `Col ${c}, Row ${r}`;
        if (!isBig && r === 1 && c % 2 === 1) cell.textContent = String(c);

        cell.onclick = () => {
          targetCell = { col: c, row: r };
          updateHud();
          renderGridInto($("p-grid"), false);
          renderGridInto($("bp-grid"), true);
          if (sceneBridge) sceneBridge.syncLayout(layout, selectedId, targetCell, drag3DEnabled);
        };
        cell.ondragover = (e) => {
          e.preventDefault();
          cell.classList.add("drag-over");
        };
        cell.ondragleave = () => cell.classList.remove("drag-over");
        cell.ondrop = (e) => {
          cell.classList.remove("drag-over");
          handleGridDrop(e, c, r);
        };
        grid.appendChild(cell);
      }
    }

    for (const it of layout.items) {
      const matchesFilter = layerMatchesFilter(it.layer, layerFilter);
      const el = document.createElement("div");
      const isSel = it.id === selectedId;
      const isSwapSrc = it.id === swapSourceId;
      el.className = `bg-item layer-${it.layer} ${isSel ? "active" : ""} ${isSwapSrc ? "swap-src" : ""} ${matchesFilter ? "" : "dim-layer"}`.trim();
      el.style.gridColumn = `${it.col} / span ${it.spanCols}`;
      const cssRowStart = 8 - (it.row + it.spanRows - 1);
      el.style.gridRow = `${cssRowStart} / span ${it.spanRows}`;
      el.style.background = conflicts.has(it.id) ? "#dc2626" : (it.color || "#475569");
      if (isBig && it.spanCols >= 2) {
        const tag = it.layer === "vesa" ? "VESA" : (it.layer === "on_shelf" ? "SHELF" : (it.layer.includes("rail") ? "RAIL" : (it.layer === "under_shelf" ? "UNDER" : "DESK")));
        el.innerHTML = `<span>${it.name}</span><small>${tag}</small>`;
      } else {
        el.textContent = it.name;
      }
      el.title = `${it.name} · C${it.col} R${it.row} (${it.layer}) — drag to move, drop on item to swap`;
      el.draggable = matchesFilter;

      el.ondragstart = (e) => {
        e.dataTransfer.setData("text/plain", it.id);
      };
      el.ondragover = (e) => {
        e.preventDefault();
        el.style.filter = "brightness(1.3)";
      };
      el.ondragleave = () => { el.style.filter = ""; };
      el.ondrop = (e) => {
        e.preventDefault();
        e.stopPropagation();
        el.style.filter = "";
        const raw = e.dataTransfer.getData("text/plain");
        if (!raw) return;
        if (raw.startsWith("tpl:")) {
          const tpl = findTemplate(raw.slice(4));
          if (tpl) addFromTemplate(tpl, { col: it.col, row: it.row });
          return;
        }
        if (raw !== it.id) swapItems(raw, it.id);
      };
      el.onclick = (e) => {
        e.stopPropagation();
        if (swapMode) {
          if (!swapSourceId) {
            swapSourceId = it.id;
            selectedId = it.id;
            kit.toast(`Pick second item to swap with ${it.name}`);
            syncAll({ skipSave: true });
          } else if (swapSourceId !== it.id) {
            const firstId = swapSourceId;
            swapSourceId = null;
            swapMode = false;
            $("p-mode-swap")?.classList.remove("active");
            $("bp-swap-btn")?.classList.remove("active");
            swapItems(firstId, it.id);
          }
          return;
        }
        selectedId = it.id;
        targetCell = { col: it.col, row: it.row };
        syncAll({ skipSave: true });
      };
      grid.appendChild(el);
    }

    for (const n of layout.notes || []) {
      const pin = document.createElement("div");
      pin.className = "bg-note-pin";
      pin.style.gridColumn = String(n.col);
      pin.style.gridRow = String(8 - n.row);
      pin.title = `Note: ${n.title}`;
      grid.appendChild(pin);
    }
  }

  function renderBlueprintStudio() {
    const bp = $("blueprint-overlay");
    if (!bp || bp.hidden) return;
    const rx = $("bp-ruler-x");
    if (rx && !rx.children.length) {
      for (let c = 1; c <= 18; c++) {
        const d = document.createElement("div");
        d.textContent = `C${c}`;
        d.title = `Col ${c} (~${Math.round((c - 0.5) * 4)}")`;
        rx.appendChild(d);
      }
    }
    const ry = $("bp-ruler-y");
    if (ry && !ry.children.length) {
      for (let r = 7; r >= 1; r--) {
        const d = document.createElement("div");
        d.textContent = `R${r}`;
        ry.appendChild(d);
      }
    }
    renderGridInto($("bp-grid"), true);
  }

  function openBlueprint(mode = "full") {
    const bp = $("blueprint-overlay");
    const stage = $("stage");
    if (!bp || !stage) return;
    bp.hidden = false;
    stage.classList.toggle("split-mode", mode === "split");
    stage.classList.toggle("full-grid-mode", mode !== "split");
    $("bp-mode-full")?.classList.toggle("active", mode !== "split");
    $("bp-mode-split")?.classList.toggle("active", mode === "split");
    renderBlueprintStudio();
    setTimeout(() => window.dispatchEvent(new Event("resize")), 40);
  }

  function closeBlueprint() {
    const bp = $("blueprint-overlay");
    const stage = $("stage");
    if (bp) bp.hidden = true;
    if (stage) {
      stage.classList.remove("split-mode", "full-grid-mode");
    }
    setTimeout(() => window.dispatchEvent(new Event("resize")), 40);
  }

  function moveItemTo(id, col, row, opts = {}) {
    const it = layout.items.find((x) => x.id === id);
    if (!it) return;
    if (!opts.live) {
      pushUndo();
      logChange(`Moved ${it.name} to C${col}·R${row} (${it.layer})`);
    }
    it.col = col;
    it.row = row;
    clampItem(it);
    selectedId = id;
    targetCell = { col: it.col, row: it.row };
    syncAll({ skipSave: !!opts.live });
  }

  function swapItems(idA, idB) {
    const a = layout.items.find((x) => x.id === idA);
    const b = layout.items.find((x) => x.id === idB);
    if (!a || !b) return;
    pushUndo();
    const ac = a.col, ar = a.row;
    a.col = b.col;
    a.row = b.row;
    b.col = ac;
    b.row = ar;
    clampItem(a);
    clampItem(b);
    selectedId = a.id;
    targetCell = { col: a.col, row: a.row };
    logChange(`Swapped ${a.name} <-> ${b.name}`);
    kit.toast(`Swapped ${a.name} ↔ ${b.name}`);
    syncAll();
  }

  function rotateItem90(id) {
    const sel = layout.items.find((x) => x.id === id);
    if (!sel) return;
    pushUndo();
    sel.rotDeg = ((sel.rotDeg || 0) + 90) % 360;
    const sc = sel.spanCols;
    sel.spanCols = sel.spanRows;
    sel.spanRows = sc;
    clampItem(sel);
    logChange(`Rotated ${sel.name} to ${sel.rotDeg}°`);
    syncAll();
  }

  function addFromTemplate(tpl, dropCell = null) {
    pushUndo();
    const uid = `${tpl.template}_${Date.now().toString(36).slice(-4)}`;
    const cell = dropCell || targetCell;
    const item = {
      id: uid,
      name: tpl.name,
      category: tpl.category,
      template: tpl.template,
      col: cell.col,
      row: dropCell ? cell.row : (tpl.category === "monitor" || tpl.layer === "rear_rail" ? 6 : (tpl.layer === "front_rail" || tpl.layer === "under_shelf" || tpl.layer === "on_shelf" ? 5 : cell.row)),
      spanCols: tpl.spanCols || 1,
      spanRows: tpl.spanRows || 1,
      layer: tpl.layer || "desk",
      rotDeg: 0,
      zOffsetMm: tpl.zOffsetMm || 0,
      dimsMm: clone(tpl.dimsMm || [120, 120, 60]),
      color: tpl.color || "#38bdf8",
      stl: tpl.stl,
      printStatus: tpl.category === "addon" || tpl.template === "custom_request" ? "planned" : "hardware",
      note: "",
    };
    clampItem(item);
    layout.items.push(item);
    selectedId = item.id;
    targetCell = { col: item.col, row: item.row };
    logChange(`Added ${item.name} at C${item.col}·R${item.row} (${item.layer})`);
    kit.toast(`Added ${item.name} at C${item.col}·R${item.row}`);
    syncAll();
  }

  function renderEditor() {
    const sel = layout.items.find((x) => x.id === selectedId);
    const empty = $("p-editor-empty");
    const body = $("p-editor-body");
    if (!empty || !body) return;
    if (!sel) {
      empty.hidden = false;
      body.hidden = true;
      return;
    }
    empty.hidden = true;
    body.hidden = false;

    $("ed-name").value = sel.name;
    $("ed-status").value = sel.printStatus || "planned";
    $("ed-layer").value = sel.layer || "desk";
    $("ed-rot").value = sel.rotDeg || 0;
    $("ed-zoff").value = sel.zOffsetMm || 0;
    $("ed-w").value = sel.dimsMm?.[0] ?? 100;
    $("ed-d").value = sel.dimsMm?.[1] ?? 100;
    $("ed-h").value = sel.dimsMm?.[2] ?? 50;
    $("ed-sc").value = sel.spanCols || 1;
    $("ed-sr").value = sel.spanRows || 1;
    $("ed-note").value = sel.note || "";

    const swapSel = $("ed-swap-target");
    if (swapSel) {
      const prev = swapSel.value;
      swapSel.innerHTML = layout.items
        .filter((x) => x.id !== sel.id)
        .map((x) => `<option value="${x.id}">${x.name} (C${x.col}·R${x.row})</option>`)
        .join("");
      if (prev && [...swapSel.options].some((o) => o.value === prev)) swapSel.value = prev;
    }

    const dlBtn = $("ed-dl-stl");
    if (dlBtn) {
      if (sel.stl) {
        dlBtn.href = `../../03-cad-rail-addons/stl/${sel.stl}`;
        dlBtn.setAttribute("download", sel.stl);
        dlBtn.hidden = false;
      } else {
        dlBtn.hidden = true;
      }
    }
  }

  function renderShelfConfig() {
    const cfgBox = $("p-shelf-configs");
    const bayBox = $("p-bay-tiles");
    const sumEl = $("p-dowel-summary");
    if (cfgBox) {
      cfgBox.innerHTML = "";
      for (const [id, label] of [["6-bay", "6-Bay (1200mm)"], ["8-bay", "8-Bay (1600mm)"], ["split-wings", "Split Wings"]]) {
        const b = document.createElement("button");
        b.textContent = label;
        b.classList.toggle("active", (layout.shelf_config || "6-bay") === id);
        b.onclick = () => {
          pushUndo();
          layout.shelf_config = id;
          const count = id === "8-bay" ? 8 : 6;
          while (layout.bay_tiles.length < count) layout.bay_tiles.push("flat");
          layout.bay_tiles = layout.bay_tiles.slice(0, count);
          logChange(`Switched shelf layout to ${label}`);
          syncAll();
        };
        cfgBox.appendChild(b);
      }
    }
    if (bayBox) {
      bayBox.innerHTML = "";
      (layout.bay_tiles || []).forEach((t, idx) => {
        const b = document.createElement("button");
        b.className = `bay-btn ${t === "gridfinity" ? "gf" : ""}`;
        b.textContent = `B${idx + 1} ${t === "gridfinity" ? "GF" : "Flat"}`;
        b.onclick = () => {
          pushUndo();
          layout.bay_tiles[idx] = t === "gridfinity" ? "flat" : "gridfinity";
          logChange(`Toggled Bay #${idx + 1} to ${layout.bay_tiles[idx]}`);
          syncAll();
        };
        bayBox.appendChild(b);
      });
    }
    if (sumEl) {
      const cfg = catalog.configs?.[layout.shelf_config || "6-bay"];
      sumEl.textContent = cfg
        ? `Cut: ${cfg.dowel_count}× ${cfg.dowel_cut_mm} mm · ${cfg.end_legs} end + ${cfg.mid_legs} mid legs · ${cfg.stock_needed}`
        : "";
    }
  }

  function renderSnapshots() {
    const box = $("p-snaps-list");
    const cnt = $("p-snap-count");
    const snaps = layout.snapshots || [];
    if (cnt) cnt.textContent = String(snaps.length);
    if (!box) return;
    box.innerHTML = "";
    for (const s of snaps) {
      const row = document.createElement("div");
      row.className = "note-card";
      row.innerHTML = `<div><b>${s.name}</b><div class="muted">${s.shelf_config} · ${s.items.length} items</div></div><div><button data-act="load" title="Load">Load</button><button data-act="del" title="Delete">✕</button></div>`;
      row.querySelector('[data-act="load"]').onclick = (e) => {
        e.stopPropagation();
        pushUndo();
        layout.shelf_config = s.shelf_config;
        layout.bay_tiles = clone(s.bay_tiles);
        layout.items = clone(s.items);
        selectedId = layout.items[0]?.id || null;
        logChange(`Loaded snapshot "${s.name}"`);
        kit.toast(`Loaded snapshot "${s.name}"`);
        syncAll();
      };
      row.querySelector('[data-act="del"]').onclick = (e) => {
        e.stopPropagation();
        pushUndo();
        layout.snapshots = layout.snapshots.filter((x) => x.id !== s.id);
        syncAll();
      };
      box.appendChild(row);
    }
  }

  function renderNotes() {
    const list = $("p-notes-list");
    const cnt = $("p-note-count");
    const notes = layout.notes || [];
    if (cnt) cnt.textContent = String(notes.length);
    if (!list) return;
    list.innerHTML = "";
    for (const n of notes) {
      const card = document.createElement("div");
      card.className = `note-card c-${n.color || "info"}`;
      card.innerHTML = `<div><b>[C${n.col}·R${n.row}] ${n.title}</b><div class="muted">${n.text || ""}</div></div><button title="Delete note">✕</button>`;
      card.onclick = (e) => {
        if (e.target.tagName === "BUTTON") {
          pushUndo();
          layout.notes = layout.notes.filter((x) => x.id !== n.id);
          logChange(`Removed note "${n.title}"`);
          syncAll();
          return;
        }
        targetCell = { col: n.col, row: n.row };
        syncAll({ skipSave: true });
        sceneBridge?.focusCell3D?.(n.col, n.row);
      };
      list.appendChild(card);
    }
  }

  function renderBOM() {
    const box = $("p-bom");
    if (!box) return;
    const tiles = layout.bay_tiles || [];
    const nFlat = tiles.filter((t) => t !== "gridfinity").length;
    const nGf = tiles.filter((t) => t === "gridfinity").length;
    const cfg = catalog.configs?.[layout.shelf_config || "6-bay"] || { end_legs: 2, mid_legs: 2 };
    const cm = catalog.core_masses_g || {};

    const coreMass =
      (cfg.end_legs || 2) * (cm["shelf_end_leg.stl"] || 457) +
      (cfg.mid_legs || 2) * (cm["shelf_mid_leg.stl"] || 450) +
      nFlat * (cm["shelf_tile_flat_200.stl"] || 482) +
      nGf * (cm["shelf_tile_gridfinity_200.stl"] || 385);

    const addons = layout.items.filter((x) => x.category === "addon");
    const addonMeta = new Map((catalog.addons || []).map((a) => [a.stl, a.mass_g]));
    let addonMass = 0;
    const counts = { planned: 0, ready: 0, printed: 0, installed: 0 };
    for (const a of addons) {
      addonMass += addonMeta.get(a.stl) || 180;
      const st = a.printStatus in counts ? a.printStatus : "planned";
      counts[st] += 1;
    }

    const totalKg = ((coreMass + addonMass) / 1000).toFixed(2);
    const boltsM4 = ((cfg.end_legs || 2) + (cfg.mid_legs || 2)) * 2;
    box.innerHTML =
      `<div><b>Addons:</b> ${counts.planned} planned · ${counts.ready} ready · ${counts.printed} printed · ${counts.installed} installed</div>` +
      `<table>` +
      `<tr><th>Group</th><th>Qty</th><th>PETG</th></tr>` +
      `<tr><td>Shelf Core (${nFlat}F + ${nGf}GF)</td><td>${(cfg.end_legs || 2) + (cfg.mid_legs || 2) + tiles.length}</td><td>${Math.round(coreMass)} g</td></tr>` +
      `<tr><td>Placed Rail Addons</td><td>${addons.length}</td><td>${Math.round(addonMass)} g</td></tr>` +
      `<tr><td><b>Total Filament</b></td><td>—</td><td><b>${totalKg} kg</b></td></tr>` +
      `</table>` +
      `<div class="muted" style="margin-top:4px;">Hardware: ${boltsM4}× M4×20 SHCS+nuts, ~4× M5×25 bolts+nuts, ${cfg.stock_needed || '2× 48" dowels'}</div>`;
  }

  function renderDiscussTab() {
    const msgs = layout.messages || [];
    const openCount = msgs.filter((m) => m.status === "open" && m.author === "user").length;
    kit.setTabBadge("discuss", openCount > 0 ? `${openCount} open` : String(msgs.length));
    if ($("d-msg-count")) $("d-msg-count").textContent = String(msgs.length);

    const thread = $("d-thread");
    if (thread) {
      thread.innerHTML = "";
      for (const m of [...msgs].reverse()) {
        const card = document.createElement("div");
        card.className = `msg-card ${m.author === "agent" ? "agent" : ""} ${m.status !== "open" ? "resolved" : ""}`.trim();
        const cellTxt = m.attachedCell ? `C${m.attachedCell.col}·R${m.attachedCell.row}` : "Bench";
        card.innerHTML =
          `<div class="msg-top"><strong>${m.title}</strong><span class="msg-tag">${m.author} · ${m.tag}</span></div>` +
          `<div>${m.text || ""}</div>` +
          `<div class="muted" style="font-size:10px;margin-top:2px;">${cellTxt} · ${m.createdAt || ""}</div>` +
          `<div class="msg-actions">` +
          (m.attachedCell ? `<button data-m="jump">Jump to ${cellTxt}</button>` : "") +
          `<button data-m="toggle">${m.status === "open" ? "Resolve" : "Reopen"}</button>` +
          `<button data-m="del">Delete</button>` +
          `</div>`;
        card.querySelector('[data-m="jump"]')?.addEventListener("click", () => {
          if (m.attachedItemId) selectedId = m.attachedItemId;
          if (m.attachedCell) targetCell = clone(m.attachedCell);
          syncAll({ skipSave: true });
          sceneBridge?.focusCell3D?.(targetCell.col, targetCell.row);
        });
        card.querySelector('[data-m="toggle"]')?.addEventListener("click", () => {
          pushUndo();
          m.status = m.status === "open" ? "resolved" : "open";
          syncAll();
        });
        card.querySelector('[data-m="del"]')?.addEventListener("click", () => {
          pushUndo();
          layout.messages = layout.messages.filter((x) => x.id !== m.id);
          syncAll();
        });
        thread.appendChild(card);
      }
    }

    const reqs = layout.custom_requests || [];
    if ($("d-req-count")) $("d-req-count").textContent = String(reqs.length);
    const reqBox = $("d-reqs-list");
    if (reqBox) {
      reqBox.innerHTML = reqs.length ? "" : `<div class="muted" style="font-size:11px;">Use "Request Custom 3D-Printed Part" in Planner to request custom mounts.</div>`;
      for (const r of reqs) {
        const div = document.createElement("div");
        div.className = "note-card c-cable";
        div.innerHTML = `<div><b>[C${r.col}·R${r.row}] ${r.name}</b><div class="muted">${r.dimsMm.join("×")}mm · ${r.mountType} · ${r.notes}</div></div><button title="Remove">✕</button>`;
        div.onclick = (e) => {
          if (e.target.tagName === "BUTTON") {
            pushUndo();
            layout.custom_requests = layout.custom_requests.filter((x) => x.id !== r.id);
            layout.items = layout.items.filter((x) => x.id !== r.itemId);
            syncAll();
            return;
          }
          selectedId = r.itemId;
          targetCell = { col: r.col, row: r.row };
          syncAll({ skipSave: true });
        };
        reqBox.appendChild(div);
      }
    }

    const logs = layout.changelog || [];
    if ($("d-log-count")) $("d-log-count").textContent = String(logs.length);
    if ($("d-changelog")) {
      $("d-changelog").innerHTML = logs.length
        ? [...logs].reverse().map((c) => `<div>• ${c.summary}</div>`).join("")
        : `<div>No changes logged yet.</div>`;
    }
  }

  function renderCatalogLibrary() {
    const allItems = [...(catalog.equipment || []), ...(catalog.addons || [])];
    const q = catQuery.trim().toLowerCase();
    const filtered = allItems.filter((tpl) => {
      if (catFilter !== "all" && tpl.group !== catFilter) return false;
      if (q && !`${tpl.name} ${tpl.template} ${tpl.group} ${tpl.layer}`.toLowerCase().includes(q)) return false;
      return true;
    });
    if ($("p-lib-count")) $("p-lib-count").textContent = `${filtered.length}/${allItems.length}`;

    for (const pillBoxId of ["p-cat-pills", "bp-cat-pills"]) {
      const box = $(pillBoxId);
      if (!box) continue;
      box.innerHTML = "";
      for (const [id, label] of CAT_FILTERS) {
        const b = document.createElement("button");
        b.className = `cat-pill ${catFilter === id ? "active" : ""}`;
        b.textContent = label;
        b.onclick = () => {
          catFilter = id;
          renderCatalogLibrary();
        };
        box.appendChild(b);
      }
    }

    const renderList = (boxId, isBig) => {
      const box = $(boxId);
      if (!box) return;
      box.innerHTML = "";
      for (const tpl of filtered) {
        const btn = document.createElement("button");
        btn.draggable = true;
        const layerTag = tpl.layer === "vesa" ? "VESA" : (tpl.layer === "on_shelf" ? "SHELF" : (tpl.layer.includes("rail") ? "RAIL" : (tpl.layer === "under_shelf" ? "UNDER" : "DESK")));
        if (isBig) {
          btn.className = "bp-pal-item";
          btn.innerHTML = `<span>${tpl.name}</span><small>${layerTag}${tpl.mass_g ? ` · ${Math.round(tpl.mass_g)}g` : ""}</small>`;
        } else {
          btn.className = "lib-card";
          btn.innerHTML = `<b>+ ${tpl.name}</b><span>${layerTag} · ${tpl.spanCols}×${tpl.spanRows}${tpl.mass_g ? ` · ${Math.round(tpl.mass_g)}g` : ""}</span>`;
        }
        btn.ondragstart = (e) => {
          e.dataTransfer.setData("text/plain", `tpl:${tpl.template}`);
        };
        btn.onclick = () => addFromTemplate(tpl);
        box.appendChild(btn);
      }
    };
    renderList("p-add-all", false);
    renderList("bp-pal-all", true);
  }

  function wireControls() {
    renderCatalogLibrary();
    for (const sid of ["p-cat-search", "bp-cat-search"]) {
      $(sid)?.addEventListener("input", (e) => {
        catQuery = e.target.value || "";
        for (const other of ["p-cat-search", "bp-cat-search"]) {
          if (other !== sid && $(other)) $(other).value = catQuery;
        }
        renderCatalogLibrary();
      });
    }

    $("p-open-biggrid")?.addEventListener("click", () => openBlueprint("full"));
    $("p-open-split")?.addEventListener("click", () => openBlueprint("split"));
    $("bp-mode-full")?.addEventListener("click", () => openBlueprint("full"));
    $("bp-mode-split")?.addEventListener("click", () => openBlueprint("split"));
    $("bp-close-btn")?.addEventListener("click", closeBlueprint);
    $("bp-undo-btn")?.addEventListener("click", () => $("p-undo")?.click());

    const toggleSwap = () => {
      swapMode = !swapMode;
      swapSourceId = null;
      $("p-mode-swap")?.classList.toggle("active", swapMode);
      $("bp-swap-btn")?.classList.toggle("active", swapMode);
      kit.toast(swapMode ? "Swap Mode: click two items to swap" : "Swap Mode off");
      syncAll({ skipSave: true });
    };
    $("p-mode-swap")?.addEventListener("click", toggleSwap);
    $("bp-swap-btn")?.addEventListener("click", toggleSwap);

    $("p-mode-drag")?.addEventListener("click", () => {
      drag3DEnabled = !drag3DEnabled;
      const btn = $("p-mode-drag");
      btn.textContent = `3D Drag: ${drag3DEnabled ? "ON" : "OFF"}`;
      btn.classList.toggle("active", drag3DEnabled);
      syncAll({ skipSave: true });
    });

    const bindEd = (id, fn) => $(id)?.addEventListener("change", () => {
      const sel = layout.items.find((x) => x.id === selectedId);
      if (!sel) return;
      pushUndo();
      fn(sel, $(id).value);
      clampItem(sel);
      logChange(`Updated ${sel.name} (${id.replace("ed-", "")})`);
      syncAll();
    });
    bindEd("ed-name", (s, v) => { s.name = v.trim() || s.name; });
    bindEd("ed-status", (s, v) => { s.printStatus = v; });
    bindEd("ed-layer", (s, v) => { s.layer = v; });
    bindEd("ed-rot", (s, v) => { s.rotDeg = Number(v) || 0; });
    bindEd("ed-zoff", (s, v) => { s.zOffsetMm = Number(v) || 0; });
    bindEd("ed-w", (s, v) => { s.dimsMm[0] = Math.max(20, Number(v) || 100); });
    bindEd("ed-d", (s, v) => { s.dimsMm[1] = Math.max(20, Number(v) || 100); });
    bindEd("ed-h", (s, v) => { s.dimsMm[2] = Math.max(10, Number(v) || 40); });
    bindEd("ed-sc", (s, v) => { s.spanCols = Number(v) || 1; });
    bindEd("ed-sr", (s, v) => { s.spanRows = Number(v) || 1; });
    bindEd("ed-note", (s, v) => { s.note = v; });

    document.querySelectorAll("[data-nudge]").forEach((b) => {
      b.addEventListener("click", () => {
        const sel = layout.items.find((x) => x.id === selectedId);
        if (!sel) return;
        const [dc, dr] = b.dataset.nudge.split(",").map(Number);
        moveItemTo(sel.id, sel.col + dc, sel.row + dr);
      });
    });

    $("ed-rot90")?.addEventListener("click", () => { if (selectedId) rotateItem90(selectedId); });
    $("ed-swap-btn")?.addEventListener("click", () => {
      const targetId = $("ed-swap-target")?.value;
      if (selectedId && targetId) swapItems(selectedId, targetId);
    });
    $("ed-discuss")?.addEventListener("click", () => {
      const sel = layout.items.find((x) => x.id === selectedId);
      kit.showTab("discuss");
      if (sel && $("d-title")) {
        $("d-title").value = `Question about ${sel.name} (C${sel.col}·R${sel.row})`;
        $("d-title").focus();
      }
    });

    $("ed-dup")?.addEventListener("click", () => {
      const sel = layout.items.find((x) => x.id === selectedId);
      if (!sel) return;
      pushUndo();
      const copy = clone(sel);
      copy.id = `${sel.template || "item"}_${Date.now().toString(36).slice(-4)}`;
      copy.name = `${sel.name} (Copy)`;
      copy.col = Math.min(18 - copy.spanCols + 1, sel.col + 1);
      layout.items.push(copy);
      selectedId = copy.id;
      logChange(`Duplicated ${sel.name}`);
      syncAll();
    });

    $("ed-del")?.addEventListener("click", () => {
      const sel = layout.items.find((x) => x.id === selectedId);
      if (!sel) return;
      pushUndo();
      layout.items = layout.items.filter((x) => x.id !== sel.id);
      selectedId = layout.items[0]?.id || null;
      logChange(`Removed ${sel.name}`);
      kit.toast(`Removed ${sel.name}`);
      syncAll();
    });

    // Custom 3D-Printed Part Request
    $("cr-add")?.addEventListener("click", () => {
      const name = ($("cr-name")?.value || "").trim();
      if (!name) { kit.toast("Enter a name for the custom 3D part"); return; }
      const w = Math.max(20, Number($("cr-w")?.value) || 120);
      const d = Math.max(20, Number($("cr-d")?.value) || 100);
      const h = Math.max(10, Number($("cr-h")?.value) || 60);
      const mount = $("cr-mount")?.value || "front_rail";
      const notes = ($("cr-notes")?.value || "").trim();

      pushUndo();
      const itemId = `req_${Date.now().toString(36)}`;
      const spanCols = Math.max(1, Math.min(6, Math.round(w / 100)));
      const spanRows = Math.max(1, Math.min(3, Math.round(d / 100)));
      const item = {
        id: itemId,
        name: `[STL Req] ${name}`,
        category: "custom",
        template: "custom_request",
        col: targetCell.col,
        row: targetCell.row,
        spanCols,
        spanRows,
        layer: mount,
        rotDeg: 0,
        zOffsetMm: 0,
        dimsMm: [w, d, h],
        color: "#a855f7",
        printStatus: "planned",
        note: notes,
      };
      clampItem(item);
      layout.items.push(item);
      layout.custom_requests.push({
        id: `cr_${Date.now().toString(36)}`,
        itemId,
        name,
        col: item.col,
        row: item.row,
        layer: mount,
        dimsMm: [w, d, h],
        mountType: mount,
        notes,
        status: "requested",
      });
      layout.messages.push({
        id: `msg_${Date.now().toString(36)}`,
        author: "user",
        tag: "stl_request",
        title: `New STL Request: ${name}`,
        text: `${w}×${d}×${h} mm on ${mount} at C${item.col}·R${item.row}. ${notes}`,
        attachedItemId: itemId,
        attachedCell: { col: item.col, row: item.row },
        status: "open",
        createdAt: nowIso(),
      });
      if ($("cr-name")) $("cr-name").value = "";
      if ($("cr-notes")) $("cr-notes").value = "";
      selectedId = itemId;
      logChange(`Requested custom STL "${name}" at C${item.col}·R${item.row}`);
      kit.toast(`Placed custom STL request "${name}" & synced to AGENT_NOTES.md`);
      syncAll();
    });

    // Snapshots
    $("snap-save")?.addEventListener("click", () => {
      const name = ($("snap-name")?.value || "").trim() || `Layout ${layout.snapshots.length + 1}`;
      pushUndo();
      layout.snapshots.push({
        id: `snap_${Date.now().toString(36)}`,
        name,
        savedAt: nowIso(),
        shelf_config: layout.shelf_config,
        bay_tiles: clone(layout.bay_tiles),
        items: clone(layout.items),
      });
      if ($("snap-name")) $("snap-name").value = "";
      logChange(`Saved layout snapshot "${name}"`);
      kit.toast(`Saved snapshot "${name}"`);
      syncAll();
    });

    // Pinned Notes
    $("n-add")?.addEventListener("click", () => {
      const title = ($("n-title")?.value || "").trim();
      if (!title) { kit.toast("Enter a note title first"); return; }
      pushUndo();
      layout.notes.push({
        id: `note_${Date.now().toString(36)}`,
        col: targetCell.col,
        row: targetCell.row,
        title,
        text: ($("n-text")?.value || "").trim(),
        color: $("n-color")?.value || "info",
      });
      if ($("n-title")) $("n-title").value = "";
      if ($("n-text")) $("n-text").value = "";
      logChange(`Pinned note "${title}" at C${targetCell.col}·R${targetCell.row}`);
      kit.toast(`Pinned note at C${targetCell.col}·R${targetCell.row}`);
      syncAll();
    });

    // Talk to AI Composer
    $("d-send")?.addEventListener("click", async () => {
      const title = ($("d-title")?.value || "").trim();
      const text = ($("d-text")?.value || "").trim();
      if (!title && !text) { kit.toast("Write a message or question first"); return; }
      pushUndo();
      const attach = $("d-attach")?.checked;
      const sel = layout.items.find((x) => x.id === selectedId);
      layout.messages.push({
        id: `msg_${Date.now().toString(36)}`,
        author: "user",
        tag: $("d-tag")?.value || "question",
        title: title || "Note for Antigravity",
        text,
        attachedItemId: attach && sel ? sel.id : null,
        attachedCell: attach ? clone(targetCell) : null,
        status: "open",
        createdAt: nowIso(),
      });
      if ($("d-title")) $("d-title").value = "";
      if ($("d-text")) $("d-text").value = "";
      logChange(`Posted message for AI: "${title || 'Note'}"`);
      syncAll({ skipSave: true });
      await persistToRepo(false);
    });

    $("d-copy-brief")?.addEventListener("click", () => {
      const openMsgs = (layout.messages || []).filter((m) => m.status === "open" && m.author === "user");
      const lines = [
        "Please read `04-digital-twin/AGENT_NOTES.md` and `04-digital-twin/bench_layout.json` — here is what I updated in the MyWork-Bench planner:",
        `- Shelf: ${layout.shelf_config} (${(layout.bay_tiles || []).join(", ")})`,
        ...openMsgs.map((m) => `- [${m.tag}] ${m.title}: ${m.text}`),
      ];
      navigator.clipboard?.writeText(lines.join("\n")).catch(() => {});
      kit.toast("Copied chat brief pointing to AGENT_NOTES.md!");
    });

    // Persistence buttons
    $("p-undo")?.addEventListener("click", () => {
      if (!undoStack.length) { kit.toast("Nothing to undo"); return; }
      layout = undoStack.pop();
      syncAll();
    });
    $("p-save-repo")?.addEventListener("click", () => persistToRepo(false));
    $("p-export")?.addEventListener("click", () => {
      const blob = new Blob([JSON.stringify(layout, null, 2)], { type: "application/json" });
      const a = document.createElement("a");
      a.href = URL.createObjectURL(blob);
      a.download = "bench_layout.json";
      a.click();
    });
    $("p-import")?.addEventListener("change", async (e) => {
      const f = e.target.files?.[0];
      if (!f) return;
      try {
        const parsed = JSON.parse(await f.text());
        if (!Array.isArray(parsed.items)) throw new Error("Missing items[]");
        pushUndo();
        layout = parsed;
        ensureCollections();
        selectedId = layout.items[0]?.id || null;
        logChange(`Imported layout JSON (${layout.items.length} items)`);
        syncAll();
        kit.toast(`Imported ${layout.items.length} items`);
      } catch (err) {
        kit.toast(`Import failed: ${err.message}`);
      }
      e.target.value = "";
    });
    $("p-reset")?.addEventListener("click", () => {
      pushUndo();
      layout = clone(defaultLayout);
      ensureCollections();
      selectedId = layout.items[0]?.id || null;
      syncAll();
      kit.toast("Reset bench to default layout");
    });
  }

  async function hydrateFromBackendOrDraft() {
    try {
      const h = await fetch("/api/health", { cache: "no-store" });
      if (h.ok) {
        repoSyncAvailable = true;
        syncState = "synced";
      } else {
        syncState = "local";
      }
    } catch {
      syncState = "local";
    }
    renderSyncBadges();

    try {
      const resp = await fetch("/api/layout", { cache: "no-store" });
      if (resp.ok) {
        const data = await resp.json();
        if (data && Array.isArray(data.items)) {
          layout = data;
          ensureCollections();
          selectedId = layout.items[0]?.id || null;
          syncAll({ skipSave: true });
          return;
        }
      }
    } catch {}
    try {
      const raw = localStorage.getItem(STORAGE_KEY);
      if (raw) {
        const parsed = JSON.parse(raw);
        if (parsed && Array.isArray(parsed.items)) {
          layout = parsed;
          ensureCollections();
          selectedId = layout.items[0]?.id || null;
        }
      }
    } catch {}
    syncAll({ skipSave: true });
  }

  wireControls();
  hydrateFromBackendOrDraft();

  return {
    getLayout: () => layout,
    getSelectedId: () => selectedId,
    isDrag3D: () => drag3DEnabled && kit.activeTab === "planner",
    setDragHint: (txt) => { dragHint = txt; updateHud(); },
    commitLiveDrag: (id) => {
      const it = layout.items.find((x) => x.id === id);
      if (it) logChange(`Dragged ${it.name} in 3D to C${it.col}·R${it.row}`);
      scheduleAutoSave();
      renderDiscussTab();
    },
    selectItem: (id) => {
      if (swapMode && swapSourceId && id && swapSourceId !== id) {
        const a = swapSourceId;
        swapSourceId = null;
        swapMode = false;
        $("p-mode-swap")?.classList.remove("active");
        $("bp-swap-btn")?.classList.remove("active");
        swapItems(a, id);
        return;
      }
      selectedId = id;
      const it = layout.items.find((x) => x.id === id);
      if (it) targetCell = { col: it.col, row: it.row };
      syncAll({ skipSave: true });
    },
    selectCell: (col, row) => {
      targetCell = { col, row };
      syncAll({ skipSave: true });
    },
    moveItemTo,
    swapItems,
    closeBlueprint,
    onTabChange: (tabId) => {
      if (tabId !== "planner") closeBlueprint();
      syncAll({ skipSave: true });
    },
  };
}

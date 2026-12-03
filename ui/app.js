/* CoinBlock Launcher UI controller.
 * Talks to Python through window.pywebview.api (see coinblock/api.py) and
 * receives push events through window.CoinBlock.onEvent(...).
 */
(function () {
  "use strict";

  const $ = (s, el = document) => el.querySelector(s);
  const $$ = (s, el = document) => Array.from(el.querySelectorAll(s));

  const FILTER_DEFAULTS = { installed: "all", series: "all", console: "all" };
  function loadFilters() {
    // back-compat: "mariohub.*" keys are from before the rename to CoinBlock Launcher
    try { return Object.assign({}, FILTER_DEFAULTS, JSON.parse(localStorage.getItem("coinblock.filters") || localStorage.getItem("mariohub.filters") || "{}")); }
    catch (e) { return Object.assign({}, FILTER_DEFAULTS); }
  }
  function saveFilters() {
    try { localStorage.setItem("coinblock.filters", JSON.stringify(S.filters)); } catch (e) { /* private mode */ }
    call("set_settings", { library_filters: S.filters });
  }

  const TABS = [
    { id: "all", label: "All" },
    { id: "2d_classics", label: "2D Classics" },
    { id: "n64_gc", label: "N64 & GC" },
    { id: "ds_3ds", label: "DS & 3DS" },
    { id: "wii_wiiu", label: "Wii & Wii U" },
    { id: "switch", label: "Switch" },
  ];

  const S = {
    lib: null,
    games: [],
    era: "all",
    query: "",
    focus: 0,
    drawer: null,          // game id
    drawerFocus: 0,
    progress: {},          // id -> {percent, message}
    logs: {},              // id -> [lines]
    covers: {},            // id -> data url (the player's own cover.png, else downloaded box art)
    filters: loadFilters(), // library filters: installed / series / console (remembered)
    dropTarget: null,
    keysFor: null,
    running: null,
    installs: {},          // key -> {percent, message} while a one-click install runs
    update: null,          // check_update() result when a newer version exists
    updateReady: false,    // downloaded + SHA-256 checked, waiting for a restart
    app: null,             // get_app_info(): version, install mode, crash note
    setup: null,           // get_setup() payload: runners, cores, natives
    native: {},            // id -> get_native_config() payload
    wizardStep: 1,
    modalFocus: 0,
    pads: { timer: null, sig: "", wizard: null },  // Controllers window
  };

  // ------------------------------------------------------------------ API
  let api = null;
  // JavaScript errors go to CoinBlock Launcher's log (user_files/logs), so Copy diagnostics includes them
  const pendingJsErrors = [];
  function reportJsError(info) {
    try {
      if (api && typeof api.log_js_error === "function") Promise.resolve(api.log_js_error(info)).catch(() => {});
      else if (pendingJsErrors.length < 20) pendingJsErrors.push(info);
    } catch (e) { /* never let error reporting throw */ }
  }
  window.onerror = function (message, source, line, column, error) {
    reportJsError({ message: String(message), source: source || "", line: line || 0, column: column || 0, stack: error && error.stack ? String(error.stack) : "" });
    return false;
  };
  window.addEventListener("unhandledrejection", (e) => {
    const r = e.reason;
    reportJsError({ message: "Unhandled promise rejection: " + (r && r.message ? r.message : String(r)), stack: r && r.stack ? String(r.stack) : "" });
  });
  function call(name, ...args) {
    if (!api || typeof api[name] !== "function") return Promise.resolve({ ok: false, error: "API not ready" });
    return Promise.resolve(api[name](...args)).catch((e) => ({ ok: false, error: String(e) }));
  }

  function boot() {
    if (window.pywebview && window.pywebview.api) { api = window.pywebview.api; start(); return; }
    window.addEventListener("pywebviewready", () => { api = window.pywebview.api; start(); }, { once: true });
    // Dev preview in a normal browser: index.html?mock=1 loads a fake backend.
    if (/[?&]mock=1/.test(location.search)) {
      const s = document.createElement("script");
      s.src = "../tools/mock_api.js";
      s.onload = () => { api = window.CoinBlockMockApi; start(); };
      document.head.appendChild(s);
    }
  }

  async function start() {
    while (pendingJsErrors.length) reportJsError(pendingJsErrors.shift());
    // pywebview forgets localStorage between starts, so the theme and filters live in settings
    const st = ((await call("get_settings")) || {}).settings || {};
    document.body.classList.toggle("simple", !st.show_advanced);
    if (st.theme) applyTheme(st.theme);
    if (st.library_filters) S.filters = Object.assign({}, FILTER_DEFAULTS, st.library_filters);
    renderTabs();
    bindUI();
    await refresh();
    if (S.lib && S.lib.ok && (S.lib.new_games || []).length) {
      const n = S.lib.new_games.length;
      const paper = S.games.filter((g) => S.lib.new_games.includes(g.id) && g.series === "paper_mario").length;
      toast(paper === n ? `New in this version: ${n} Paper Mario games are now in your library.`
        : `New in this version: ${n} game${n === 1 ? "" : "s"} added to your library.`, "success", 9000);
    }
    call("fetch_covers", false);
    initAppInfo();
    pollGamepads();
    await loadSetup();
    // First run: nothing configured yet and the wizard was never finished/skipped.
    if (S.setup && !S.setup.setup_complete && !S.setup.any_configured) openWizard();
  }

  async function refresh() {
    const lib = await call("get_library");
    S.lib = lib;
    if (!lib.ok) {
      $("#viewStats").textContent = "Manifest error";
      toast(lib.error || "Could not load the manifest", "error", 12000);
      S.games = [];
    } else {
      S.games = lib.games;
      S.running = lib.running;
      $("#brandSub").textContent = `v${lib.version} · Bring your own files`;
      for (const g of S.games) {
        if (!(g.id in S.covers)) {
          S.covers[g.id] = null;
          call("get_cover", g.id).then((url) => {
            if (!url) return;
            S.covers[g.id] = url;
            // swap just the picture: redrawing the whole grid made the cards twitch while covers arrived
            const img = $(`#grid .card[data-id="${CSS.escape(g.id)}"] .art img`);
            if (img) img.src = coverFor(game(g.id) || g); else renderGrid();
            if (S.drawer === g.id) renderDrawer();
          });
        }
      }
    }
    renderTabs();
    renderFilters();
    renderGrid();
    if (S.drawer) { renderDrawer(); loadNative(S.drawer); }
    refreshReadyBar();
  }

  // ---- "what's missing to play my games" bar + one-press install ----
  function shortLabel(label) { const m = /\(([^)]+)\)/.exec(label); return m ? m[1] : label; }
  function joinList(L) { return L.length === 1 ? L[0] : L.slice(0, -1).join(", ") + " and " + L[L.length - 1]; }
  async function refreshReadyBar() {
    const r = await call("get_needed", "linked");
    const bar = $("#readyBar");
    const busy = Object.keys(S.installs).length > 0;
    const L = (r.ok && r.needed.labels) || [], F = (r.ok && r.needed.files) || [];
    if (!r.ok || busy || (!L.length && !F.length)) { bar.classList.add("hidden"); return; }
    const parts = [];
    if (L.length) parts.push(`Your games need ${joinList(L)} to play.`);
    const WR = (r.ok && r.needed.wrong_region) || [];
    if (WR.length) parts.push(`${joinList(WR.map((w) => w.title))} ${WR.length === 1 ? "is" : "are"} not the region ${WR.length === 1 ? "its PC version needs" : "their PC versions need"}, so ${WR.length === 1 ? "it uses" : "they use"} the emulator.`);
    if (F.length) parts.push(`${L.length ? "Also add" : "Your games still need"} ${joinList(F.map((f) => shortLabel(f.label)))} from your own console.`);
    $("#readyText").textContent = parts.join(" ");
    const inst = $("#readyInstall");
    inst.classList.toggle("hidden", !L.length);
    inst.textContent = L.length === 1 ? "Install it" : `Install all ${L.length}`;
    const fb = $("#readyFile");
    fb.classList.toggle("hidden", !F.length);
    fb.textContent = F.length === 1 ? `Add ${shortLabel(F[0].label)}…` : "Add files…";
    fb.dataset.rt = F.length ? F[0].runner_type : ""; fb.dataset.item = F.length === 1 ? F[0].id : "";
    bar.classList.remove("hidden");
  }
  // ---- system files (BIOS / keys / firmware) + controller setup ----
  function checkItemHtml(it, rt, nav) {
    const cls = it.present ? "ok" : it.needed_now ? "need" : it.need === "recommended" ? "warn" : "opt";
    const icon = it.present ? "✓" : it.needed_now ? "!" : "•";
    const tag = it.present ? "Added" : it.needed_now ? "Needed" : it.need === "recommended" ? "Recommended" :
      it.need === "optional" ? "Optional" : `Only for ${it.for_exts.join(" / ")}`;
    let btn = "";
    if (it.can_add) btn = `<button class="btn small ${it.needed_now && !it.present ? "primary" : ""}" data-act="add-sysfile" data-rt="${esc(rt)}" data-item="${esc(it.id)}" ${nav}>${it.present ? "Replace…" : "Add file…"}</button>`;
    else if (it.manual && rt === "ryujinx") btn = `<button class="btn small" data-act="open-runner" data-rt="${esc(rt)}" ${nav} ${it.runner_found ? "" : "disabled"}>Open emulator</button>`;
    return `<div class="ck ${cls}"><span class="ck-ic" aria-hidden="true">${icon}</span>
      <div class="ck-t"><b>${esc(it.label)}</b> <span class="ck-tag">${esc(tag)}</span><small>${esc(it.present ? it.why : it.why + " " + it.how)}</small></div>
      ${btn}</div>`;
  }
  function checklistHtml(r) {
    const c = r.checklist || { items: [] };
    const body = c.items.length ? c.items.map((it) => checkItemHtml(it, r.runner_type, "data-mnav")).join("") :
      `<div class="ck ok"><span class="ck-ic" aria-hidden="true">✓</span><div class="ck-t"><small>${esc(c.nothing || "Nothing extra needed.")}</small></div></div>`;
    const ctl = r.controller || {};
    const ctrl = ctl.auto
      ? `<div class="ck ctl"><span class="ck-ic" aria-hidden="true">🎮</span><div class="ck-t"><b>Controller &amp; fullscreen</b> <span class="ck-tag">Automatic</span><small>${r.found ? "Set when CoinBlock Launcher installs it. Press to apply again (your old settings are backed up)." : "Set up automatically after Install."}${ctl.layout ? " " + esc(ctl.layout) : ""}</small></div>
         <button class="btn small" data-act="setup-controller" data-rt="${esc(r.runner_type)}" data-mnav ${r.found ? "" : "disabled"}>Set up controller</button></div>`
      : `<details class="rn-adv ck-guide"><summary data-mnav tabindex="0">🎮 Controller: 1-minute setup in the emulator</summary><ol class="steps">${(ctl.steps || []).map((t) => `<li>${esc(t)}</li>`).join("")}</ol>
         ${r.found ? `<button class="btn small" data-act="open-runner" data-rt="${esc(r.runner_type)}" data-mnav>Open emulator</button>` : ""}</details>`;
    return `<div class="rn-check"><div class="rn-sub">What it needs</div>${body}${ctrl}</div>`;
  }
  async function onSysAct(b) {
    const act = b.dataset.act, rt = b.dataset.rt;
    if (act === "add-sysfile") {
      const r = await call("pick_system_file", rt, b.dataset.item);
      if (!r.ok) { if (r.error !== "cancelled") toast(r.error, "error", 8000); return true; }
      if (r.setup) { S.setup = r.setup; renderSetupLists(); }
      toast(r.added && r.added.games ? `prod.keys added for ${r.added.games} Switch games.` : "File added.", "success");
      await refresh(); refreshReadyBar();
      return true;
    }
    if (act === "open-runner") {
      const r = await call("open_runner", rt);
      toast(r.ok ? "Opened. Do the step shown in CoinBlock Launcher, then close the emulator." : r.error, r.ok ? "info" : "error", 7000);
      return true;
    }
    if (act === "setup-controller") {
      const r = await call("setup_controller", rt);
      if (!r.ok) { toast(r.error, "error", 8000); return true; }
      toast(r.result.auto ? r.result.message : "This emulator sets controllers in its own menu: follow the steps shown.", r.result.auto ? "success" : "info", 7000);
      return true;
    }
    return false;
  }
  function trustText(t) {
    let msg = "";
    if (t && !t.unknown) {
      const age = t.age_days == null ? "" : t.age_days >= 365 ? `${Math.floor(t.age_days / 365)} yr old` : `${t.age_days} days old`;
      msg += `github.com/${t.repo}: ${[age, `${t.stars} ★`].filter(Boolean).join(", ")}.`;
    }
    if (t && t.warning) msg += ` ${t.warning}`;
    if (t && t.pinned_tag) msg += ` CoinBlock Launcher installs only release ${t.pinned_tag} and checks its SHA-256.`;
    return msg.trim();
  }
  // a port's review status, shown on every port card and in the install dialogs
  function reviewBadge(p) {
    return p.vetted
      ? `<span class="pill reviewed" title="A long-standing, widely used project CoinBlock Launcher has reviewed">Reviewed</span>`
      : `<span class="pill unreviewed" title="A newer community build CoinBlock Launcher hasn't reviewed">Community build, not reviewed</span>`;
  }
  // the one-time "I understand" before an unreviewed port is installed (per port)
  function askPortWarn(gameId, idx, gate) {
    return new Promise((resolve) => {
      const box = $("#portWarn"), agree = $("#pwAgree"), go = $("#pwInstall");
      $("#pwTitle").textContent = `Install ${gate.name}?`;
      $("#pwTrust").textContent = "Checking the project on GitHub…";
      agree.checked = false;
      go.disabled = true;
      box.classList.remove("hidden");
      S.pwFocus = focusModalItem("#portWarn", "[data-pwnav]", 0);
      call("port_trust", gameId, idx).then((t) => {
        const txt = trustText(t.ok ? t.trust : null);
        $("#pwTrust").textContent = txt || `github.com/${gate.repo}`;
        $("#pwTrust").classList.toggle("warn", !!(t.ok && t.trust.warning));
      });
      const done = async (ok) => {
        box.classList.add("hidden");
        agree.onchange = go.onclick = $("#pwnCancel").onclick = null;
        if (ok) await call("ack_port", gameId, idx);
        resolve(ok);
      };
      agree.onchange = () => { go.disabled = !agree.checked; };
      go.onclick = () => { if (agree.checked) done(true); };
      $("#pwnCancel").onclick = () => done(false);
      S.portWarnDone = done;
    });
  }
  function askCommunity(need) {
    const list = (need.ports || []).filter((p) => !p.vetted);
    const n = list.length || need.unvetted;
    return new Promise((resolve) => {
      $("#cpText").textContent = `${n} of the native ports ${n === 1 ? "is a newer community build" : "are newer community builds"} that CoinBlock Launcher hasn't reviewed. CoinBlock Launcher installs only the exact release it pinned and checks its SHA-256, but it can't vouch for what the code does. Install them too, or stick with proven ports and emulators?`;
      $("#cpList").innerHTML = list.map((p) => `<li><b>${esc(p.name)}</b> <small>for ${esc(p.title)}</small></li>`).join("");
      $("#communityPrompt").classList.remove("hidden");
      const done = (v) => { $("#communityPrompt").classList.add("hidden"); resolve(v); };
      $("#cpYes").onclick = () => done(true);
      $("#cpNo").onclick = () => done(false);
      $("#cpNo").focus();  // proven only is the safe default
    });
  }
  async function installNeeded(scope) {
    const pre = await call("get_needed", scope);
    let community = false;
    if (pre.ok && pre.needed.unvetted > 0) community = await askCommunity(pre.needed);
    const r = await call("install_needed", scope, community);
    if (!r.ok) { toast(r.error, "error", 8000); return; }
    for (const k of r.keys) { S.installs[k] = { percent: 0, message: "Starting…" }; paintInstall(k); }
    for (const e of r.errors || []) toast(e, "error", 8000);
    $("#readyBar").classList.add("hidden");
    if (r.keys.length) toast(`Installing ${r.needed.labels.join(", ")}. You can keep using CoinBlock Launcher meanwhile.`, "info", 6000);
    else toast(scope === "all" ? "Everything is already set up." : "Nothing missing.", "success");
  }

  // ---- updates, crash note, diagnostics ----
  async function initAppInfo() {
    const r = await call("get_app_info");
    if (!r.ok) return;
    S.app = r;
    const u = r.after_update;
    if (u) toast(u.ok ? `Updated to ${u.version}. Your games and settings are just as you left them.`
      : `The update didn't finish (${u.error || "unknown error"}). Your previous version is still here.`, u.ok ? "success" : "error", 12000);
    $("#crashBar").classList.toggle("hidden", !r.crashed);
    if (r.check_updates) checkUpdate(false);
  }
  async function checkUpdate(manual) {
    const r = await call("check_update", !!manual);
    const u = r.ok ? r.update : null;
    if (u && u.status === "newer") { showUpdateBar(u); if (manual) closeSettings(); return u; }
    if (manual) {
      if (u && u.status === "current") toast(`You have the newest version (${u.current}).`, "success");
      else toast((u && u.message) || r.error || "Couldn't check for updates right now.", "info", 7000);
    }
    return u;
  }
  function showUpdateBar(u) {
    S.update = u;
    S.updateReady = false;
    $("#ubText").textContent = `New version ${u.latest} available`;
    $("#ubSub").textContent = u.can_self_update
      ? `You have ${u.current}. Updating keeps your games, emulators, ports and settings.`
      : `You have ${u.current}. Get it from the release page.`;
    const b = $("#ubUpdate");
    b.disabled = false;
    b.textContent = u.can_self_update ? "Update now" : "Get it";
    $("#ubProg").classList.add("hidden");
    $("#updateBar").classList.remove("hidden");
  }
  async function updateNow() {
    const u = S.update;
    if (!u) return;
    $("#notes").classList.add("hidden");
    if (S.updateReady) {
      const r = await call("restart_to_update");
      if (!r.ok) { toast(r.error, "error"); return; }
      $("#ubSub").textContent = "Closing to update. CoinBlock Launcher opens again by itself.";
      $("#ubUpdate").disabled = true;
      return;
    }
    if (!u.can_self_update) { call("open_release_page"); return; }
    const r = await call("start_update");
    if (!r.ok) { toast(r.error, "error", 8000); return; }
    const b = $("#ubUpdate");
    b.disabled = true;
    b.textContent = "Downloading…";
    $("#ubProg").classList.remove("hidden");
    $("#ubSub").textContent = "Downloading. You can keep using CoinBlock Launcher meanwhile.";
  }
  function onUpdateEvent(ev) {
    const b = $("#ubUpdate");
    if (ev.type === "update_progress") {
      $("#ubProg i").style.width = `${ev.percent || 0}%`;
      if (ev.message) $("#ubSub").textContent = ev.message;
    } else if (ev.type === "update_ready") {
      S.updateReady = true;
      $("#ubProg i").style.width = "100%";
      $("#ubText").textContent = `Version ${ev.version} is ready to install`;
      $("#ubSub").textContent = "Downloaded and its SHA-256 checked. Restart now, or it installs when you close CoinBlock Launcher.";
      b.disabled = false;
      b.textContent = "Restart now";
    } else if (ev.type === "update_failed") {
      $("#ubProg").classList.add("hidden");
      $("#ubSub").textContent = ev.message || "The update didn't download. Nothing was changed.";
      b.disabled = false;
      b.textContent = "Try again";
      toast(ev.message || "The update didn't download.", "error", 9000);
    }
  }
  function inlineMd(t) {
    return esc(t).replace(/\*\*(.+?)\*\*/g, "<b>$1</b>").replace(/`([^`]+)`/g, "<code>$1</code>")
      .replace(/\[([^\]]+)\]\((https:[^)\s]+)\)/g, "$1");
  }
  function notesHtml(md) {
    const out = [];
    let list = false;
    for (const raw of String(md || "").split(/\r?\n/)) {
      const line = raw.trimEnd();
      const li = /^\s*[-*]\s+(.*)$/.exec(line);
      if (li) { if (!list) { out.push("<ul>"); list = true; } out.push(`<li>${inlineMd(li[1])}</li>`); continue; }
      if (list) { out.push("</ul>"); list = false; }
      const h = /^#{1,4}\s+(.*)$/.exec(line);
      if (h) out.push(`<h4>${inlineMd(h[1])}</h4>`);
      else if (line.trim()) out.push(`<p>${inlineMd(line)}</p>`);
    }
    if (list) out.push("</ul>");
    return out.join("") || "<p>No notes for this release.</p>";
  }
  function openNotes() {
    const u = S.update;
    if (!u) return;
    $("#ntTitle").textContent = `What's new in ${u.latest}`;
    $("#ntBody").innerHTML = notesHtml(u.notes);
    $("#ntUpdate").textContent = S.updateReady ? "Restart now" : u.can_self_update ? "Update now" : "Get it";
    $("#ntUpdate").disabled = $("#ubUpdate").disabled;
    $("#notes").classList.remove("hidden");
    S.ntFocus = focusModalItem("#notes", "[data-ntnav]", 2);
  }
  function closeNotes() { $("#notes").classList.add("hidden"); focusCard(); }
  async function copyDiagnostics() {
    const r = await call("copy_diagnostics");
    if (!r.ok) { toast(r.error || "Couldn't collect diagnostics.", "error"); return false; }
    let copied = !!r.copied;
    if (!copied && navigator.clipboard) {
      try { await navigator.clipboard.writeText(r.text); copied = true; } catch (e) { /* not allowed here */ }
    }
    S.lastDiagnostics = r.text;
    toast(copied ? "Diagnostics copied. Paste them into a GitHub issue (Ctrl+V)." : "Couldn't reach the clipboard. Open the logs folder and attach coinblock.log instead.",
      copied ? "success" : "info", 8000);
    return copied;
  }

  // ---- Find my games: scan a folder, review matches, link them all ----
  function openFinder() {
    S.scan = null;
    renderFinder();
    $("#finder").classList.remove("hidden");
    S.finderFocus = focusModalItem("#finder", "[data-fnav]", 0);
  }
  function closeFinder() { $("#finder").classList.add("hidden"); focusCard(); }
  function fmtSize(b) { return b > 1073741824 ? (b / 1073741824).toFixed(1) + " GB" : b > 1048576 ? (b / 1048576).toFixed(1) + " MB" : Math.max(1, Math.round(b / 1024)) + " KB"; }
  function renderFinder() {
    const sc = S.scan, list = $("#fdList");
    if (!sc) {
      $("#fdSub").textContent = "Pick the folder with your own game dumps (subfolders are searched too). Nothing is linked until you confirm.";
      list.innerHTML = `<div class="fd-empty">CoinBlock Launcher reads file names like "Super Mario World (USA).sfc" or "GMSE01.iso" and matches them to the right game.</div>`;
      $("#fdLink").disabled = true;
      return;
    }
    $("#fdSub").textContent = `${sc.folder} · ${sc.files_seen} files checked${sc.truncated ? " (stopped early: big folder)" : ""}`;
    if (!sc.matches.length) {
      list.innerHTML = `<div class="fd-empty">No Mario games found by name here. Try another folder, or link a file from its card.</div>`;
    } else {
      list.innerHTML = sc.matches.map((m, i) => `
        <label class="fd-row">
          <input type="checkbox" data-fnav data-i="${i}" ${m.already_linked ? "" : "checked"} />
          <span class="fd-t"><b>${esc(m.title)}${m.already_linked ? ' <span class="pill unset">already linked</span>' : ""}</b>
          <small>${esc(m.name)} · ${fmtSize(m.size)}${m.others ? ` · ${m.others} other copy found` : ""}</small></span>
          ${matchRegionPill(m)}
        </label>`).join("") + (sc.keys.length && sc.needs_keys.length ? `
        <label class="fd-row">
          <input type="checkbox" data-fnav data-keys="1" checked />
          <span class="fd-t"><b>Your prod.keys for the Switch games</b><small>${esc(sc.keys[0])}</small></span>
        </label>` : "");
    }
    updateFinderButton();
  }
  function updateFinderButton() {
    const n = $$("#fdList input[data-i]").filter((c) => c.checked).length;
    const b = $("#fdLink");
    b.disabled = n === 0;
    b.textContent = n ? `Link ${n} game${n === 1 ? "" : "s"}` : "Link games";
  }
  async function pickScanFolder() {
    toast("Choose the folder with your game dumps…");
    const r = await call("pick_scan_folder");
    if (!r.ok) { if (r.error !== "cancelled") toast(r.error, "error"); return; }
    S.scan = r;
    renderFinder();
    S.finderFocus = focusModalItem("#finder", "[data-fnav]", r.matches.length ? 1 : 0);
  }
  async function linkFound() {
    const sc = S.scan;
    if (!sc) return;
    const items = $$("#fdList input[data-i]").filter((c) => c.checked).map((c) => ({ game_id: sc.matches[c.dataset.i].game_id, path: sc.matches[c.dataset.i].path }));
    const k = $("#fdList input[data-keys]");
    const r = await call("link_many", items, k && k.checked ? sc.keys[0] : null);
    if (!r.ok) { toast(r.error, "error"); return; }
    closeFinder();
    toast(`Linking ${r.started} game${r.started === 1 ? "" : "s"}… Each card unlocks when it's checked.`, "info", 6000);
  }

  // --------------------------------------------------------------- render
  function filtered() {
    const q = S.query.trim().toLowerCase();
    const f = S.filters;
    return S.games.filter((g) =>
      (S.era === "all" || g.era_group === S.era) &&
      matchesFilters(g, f) &&
      (!q || (g.title + " " + g.platform + " " + g.release_year + " " + g.era_label + " " + (g.series_label || "")).toLowerCase().includes(q)));
  }
  function matchesFilters(g, f) {
    return (f.installed === "all" || (f.installed === "installed" ? g.linked : f.installed === "ready" ? g.status === "ready" : !g.linked)) &&
      (f.series === "all" || (g.series || "mario") === f.series) &&
      (f.console === "all" || g.platform === f.console);
  }
  function filtersOn() { return Object.keys(FILTER_DEFAULTS).some((k) => S.filters[k] !== FILTER_DEFAULTS[k]); }
  function renderFilters() {
    const f = S.filters;
    $$("#fInstalled button").forEach((b) => b.classList.toggle("active", b.dataset.v === f.installed));
    $$("#fSeries button").forEach((b) => b.classList.toggle("active", b.dataset.v === f.series));
    // consoles in library order, each with how many games the other filters leave
    const sel = $("#fConsole");
    const consoles = [];
    for (const g of S.games) if (!consoles.includes(g.platform)) consoles.push(g.platform);
    if (f.console !== "all" && !consoles.includes(f.console)) f.console = "all";
    const base = Object.assign({}, f, { console: "all" });
    const count = (c) => S.games.filter((g) => (S.era === "all" || g.era_group === S.era) && matchesFilters(g, base) && (c === "all" || g.platform === c)).length;
    sel.innerHTML = [`<option value="all">All consoles (${count("all")})</option>`]
      .concat(consoles.map((c) => `<option value="${esc(c)}">${esc(c)} (${count(c)})</option>`)).join("");
    sel.value = f.console;
    sel.closest(".console-pick").classList.toggle("active", f.console !== "all");
    $("#fClear").classList.toggle("hidden", !filtersOn());
  }
  function setFilter(key, value) {
    S.filters[key] = value;
    S.focus = 0;
    saveFilters();
    renderFilters();
    renderGrid();
  }
  function cycleFilter(key) {
    const order = key === "installed" ? ["all", "installed", "ready", "missing"]
      : key === "series" ? ["all", "mario", "paper_mario"]
      : ["all"].concat($$("#fConsole option").map((o) => o.value).filter((v) => v !== "all"));
    const next = order[(order.indexOf(S.filters[key]) + 1) % order.length];
    setFilter(key, next);
    const label = key === "console" ? (next === "all" ? "All consoles" : next)
      : $(`#${key === "installed" ? "fInstalled" : "fSeries"} button[data-v="${next}"]`).textContent;
    toast(`Showing: ${label}`, "info", 1400);
  }

  function renderTabs() {
    const nav = $("#tabs");
    nav.innerHTML = "";
    for (const t of TABS) {
      const n = t.id === "all" ? S.games.length : S.games.filter((g) => g.era_group === t.id).length;
      const b = document.createElement("button");
      b.className = "tab" + (S.era === t.id ? " active" : "");
      b.setAttribute("role", "tab");
      b.setAttribute("aria-selected", S.era === t.id);
      b.innerHTML = `${t.label}<span class="count">${n}</span>`;
      b.tabIndex = -1;
      b.onclick = () => setEra(t.id);
      nav.appendChild(b);
    }
  }

  function setEra(id) {
    S.era = id; S.focus = 0;
    renderTabs(); renderFilters(); renderGrid();
  }

  function coverFor(g, w, h) {
    return S.covers[g.id] || window.CoinBlockCover.generate(g, { width: w || 480, height: h || 640 });
  }

  function badgesHtml(g) {
    const mode = `<span class="badge ${g.mode}">${g.mode_label}</span>`;
    if (S.progress[g.id] || g.busy) return mode + `<span class="badge busy">WORKING</span>`;
    return mode + `<span class="badge ${g.status}">${g.status_label}</span>`;
  }

  function regionList(r) { return (r || []).map((x) => x === "USA" ? "USA" : x).join(" or "); }
  function regionProblem(g) {
    return `Your file looks like the ${regionList(g.file_regions)} version, but ${g.native_port_name || "the PC version"} needs the ${regionList(g.native_regions)} version. It plays with the emulator instead.`;
  }
  function regionNoteHtml(g) {
    if (!g.native_regions || !g.native_regions.length) return "";
    const need = g.native_regions.includes("World") ? "any region" : `the ${regionList(g.native_regions)} version`;
    if (g.linked && g.region_ok === false)
      return `<div class="region-note bad"><span>⚠️</span><span><b>Wrong region for the PC version.</b> ${esc(regionProblem(g))} Link a ${esc(regionList(g.native_regions))} dump to use ${esc(g.native_port_name || "it")}.</span></div>`;
    if (g.linked && g.region_ok === true)
      return `<div class="region-note"><span>✅</span><span><b>${esc(g.native_port_name)}</b> needs ${esc(need)}. Your file matches.</span></div>`;
    return `<div class="region-note"><span>🌎</span><span><b>${esc(g.native_port_name)}</b> needs ${esc(need)} of the game.${g.linked ? " CoinBlock Launcher can't tell your file's region from its name, so check it if the PC version won't start." : ""}</span></div>`;
  }

  function renderGrid() {
    const grid = $("#grid");
    const list = filtered();
    const tab = TABS.find((t) => t.id === S.era);
    $("#viewTitle").textContent = S.era === "all" ? "All games" : tab.label;
    const linked = list.filter((g) => g.linked).length;
    const ready = list.filter((g) => g.status === "ready").length;
    $("#viewStats").textContent = `${list.length} titles · ${linked} linked · ${ready} ready to play`;
    const empty = $("#emptyState");
    empty.classList.toggle("hidden", list.length > 0);
    if (!list.length) {
      empty.innerHTML = filtersOn()
        ? `No games match these filters. <button class="link-btn" id="emptyClear">Clear filters</button>`
        : "No games match your search.";
      const ec = $("#emptyClear");
      if (ec) ec.onclick = () => { S.filters = Object.assign({}, FILTER_DEFAULTS); saveFilters(); renderFilters(); renderGrid(); };
    }
    $("#startHere").classList.toggle("hidden", S.games.some((x) => x.linked) || !!S.query);
    if (S.focus >= list.length) S.focus = Math.max(0, list.length - 1);

    grid.innerHTML = "";
    list.forEach((g, i) => {
      const card = document.createElement("article");
      card.className = "card" + (g.linked ? "" : " locked") + (i === S.focus ? " focused" : "");
      card.dataset.id = g.id;
      card.tabIndex = i === S.focus ? 0 : -1;
      card.setAttribute("aria-label", `${g.title}, ${g.platform}, ${g.status_label}`);
      const prog = S.progress[g.id];
      card.innerHTML = `
        <div class="art">
          <img alt="" src="${coverFor(g)}" draggable="false" />
          <div class="badges">${badgesHtml(g)}</div>
          ${g.linked && g.region_ok === false ? `<div class="region-flag" title="${esc(regionProblem(g))}">!</div>` : ""}
          ${g.linked ? "" : `<div class="lock"><div class="padlock qblock" data-era="${qEra(g)}" aria-hidden="true"><i class="qg"></i></div><button class="btn primary link-btn-card">Link Game File</button></div>`}
          ${prog ? `<div class="progress"><div class="bar"><span style="width:${prog.percent || 0}%"></span></div><small>${esc(prog.message || "")}</small></div>` : ""}
        </div>
        <div class="meta"><h3>${esc(g.title)}</h3><p>${esc(g.platform)} · ${g.release_year}</p></div>`;
      // the yellow outline follows the mouse; the ? block bumps once per arrival, not on redraws
      card.addEventListener("mouseenter", () => {
        document.body.classList.add("nav-on");
        if (S.focus !== i) { S.focus = i; markFocus(); }
        if (S.lastBump !== g.id) { S.lastBump = g.id; bumpCard(card); }
      });
      card.addEventListener("mouseleave", () => { S.lastBump = null; });
      card.addEventListener("click", (e) => {
        S.focus = i;
        if (e.target.closest(".link-btn-card")) { e.stopPropagation(); linkFile(g.id); return; }
        openDrawer(g.id);
      });
      // drag & drop: tell Python which card the file is over; Python's DOM
      // drop handler receives the real file path (pywebviewFullPath).
      card.addEventListener("dragenter", (e) => { e.preventDefault(); setDropTarget(g.id, card); });
      card.addEventListener("dragover", (e) => { e.preventDefault(); if (S.dropTarget !== g.id) setDropTarget(g.id, card); });
      card.addEventListener("drop", (e) => { e.preventDefault(); card.classList.remove("drop-over"); $("#dropHint").classList.add("hidden"); });
      grid.appendChild(card);
    });
  }

  function setDropTarget(id, card) {
    S.dropTarget = id;
    $$(".card.drop-over").forEach((c) => c.classList.remove("drop-over"));
    if (card) card.classList.add("drop-over");
    call("set_drop_target", id);
  }

  function game(id) { return S.games.find((g) => g.id === id); }

  // --------------------------------------------------------------- drawer
  function openDrawer(id) {
    S.drawer = id;
    S.drawerFocus = 0;
    renderDrawer();
    $("#dNative").innerHTML = "";
    loadNative(id);
    $("#scrim").classList.remove("hidden");
    const d = $("#drawer");
    d.classList.add("open");
    d.setAttribute("aria-hidden", "false");
    setTimeout(() => focusDrawerItem(0), 50);
  }

  function closeDrawer() {
    S.drawer = null;
    $("#drawer").classList.remove("open");
    $("#drawer").setAttribute("aria-hidden", "true");
    $("#scrim").classList.add("hidden");
    focusCard();
  }

  // ------------------------------------------------ game page dressing
  // each game's page borrows something from its game: a motif, a line of flavour,
  // and its accent colour, picked from the game's own cover art
  const MOTIFS = {
    overworld: { ids: ["smb1", "smb_lost_levels", "smb2_usa", "smb3", "smas", "smas_smw"], accent: "#5c94fc" },
    dinoland: { ids: ["smw", "yoshis_island"], accent: "#3fd16a" },
    gameboy: { ids: ["sml", "sml2"], accent: "#9bbc0f" },
    castle: { ids: ["sm64", "sm64ds"], accent: "#e8b84a" },
    tropical: { ids: ["sms"], accent: "#2ec4e6" },
    galaxy: { ids: ["smg", "smg2"], accent: "#ffd84a" },
    blocks: { ids: ["nsmb_ds", "nsmb_wii", "nsmbu", "nslu", "nsmbud"], accent: "#f8b800" },
    tiles: { ids: ["sm3dl", "sm3dw", "sm3dw_bf", "sm3das"], accent: "#ff7a3d" },
    cap: { ids: ["smo"], accent: "#e4002b" },
    wonder: { ids: ["smb_wonder"], accent: "#b05cff" },
    paper: { ids: ["paper_mario", "ttyd", "super_paper_mario", "sticker_star", "color_splash", "origami_king", "ttyd_nx"], accent: "#e0281d" },
  };
  const TAGLINES = {
    smb1: "World 1-1 is waiting.", smb_lost_levels: "The hard one. Watch out for poison mushrooms.", smb2_usa: "Pluck turnips, pick a hero.",
    smb3: "Eight worlds, one raccoon tail.", smw: "Dinosaur Land, cape feather ready.", yoshis_island: "Keep the baby safe.",
    smas: "Four classics, one cartridge.", smas_smw: "Four classics and Dinosaur Land.", sml: "Sarasaland in four shades of green.",
    sml2: "Six golden coins to win back.", sm64: "The castle's doors are open.", sms: "Isle Delfino needs a cleanup.",
    nsmb_ds: "Mega mushrooms, mini pipes.", sm64ds: "Four heroes, one castle.", sm3dl: "A 3D world, step by step.",
    nsmb_wii: "Four players, total chaos.", smg: "Gather the Power Stars.", smg2: "Yoshi in space.", nsmbu: "Flying squirrels over the map.",
    sm3dw: "Cat suits for everyone.", nslu: "Luigi's turn, on a tighter clock.", smo: "Throw the cap, take the shape.",
    smb_wonder: "Expect the unexpected flower.", sm3dw_bf: "Cat suits and a giant Bowser.", nsmbud: "Every U level, one cartridge.",
    sm3das: "Three 3D classics.", paper_mario: "Seven Star Spirits to rescue.", ttyd: "A door, a map, a thousand years.",
    super_paper_mario: "Flip into the third dimension.", sticker_star: "Peel it, stick it, stomp it.", color_splash: "Paint the island back.",
    origami_king: "Unfold the kingdom.", ttyd_nx: "The door opens again.",
  };
  // each locked game's ? block is drawn in its own era's style (ui/styles.css, "? blocks by era")
  const QERA_BY_PLATFORM = {
    "NES": "nes", "Famicom Disk System": "nes", "SNES": "snes", "Game Boy": "gb",
    "Nintendo 64": "n64gc", "GameCube": "n64gc",
    "Nintendo DS": "glossy", "Nintendo 3DS": "glossy", "Wii": "glossy", "Wii U": "glossy",
    "Nintendo Switch": "switch",
  };
  const QERA_BY_ID = { smas: "nes" };   // All-Stars: the NES games, so the NES block
  function qEra(g) {
    if (g.series === "paper_mario") return "paper";
    return QERA_BY_ID[g.id] || QERA_BY_PLATFORM[g.platform] || "switch";
  }
  function motifFor(id) {
    for (const [name, m] of Object.entries(MOTIFS)) if (m.ids.includes(id)) return [name, m.accent];
    return ["", ""];
  }
  const ACCENTS = {};
  function coverAccent(id, url, done) {
    if (ACCENTS[id] !== undefined) { done(ACCENTS[id]); return; }
    const img = new Image();
    img.crossOrigin = "anonymous";
    img.onload = () => {
      try {
        const c = document.createElement("canvas");
        c.width = 24; c.height = 32;
        const x = c.getContext("2d", { willReadFrequently: true });
        x.drawImage(img, 0, 0, 24, 32);
        const d = x.getImageData(0, 0, 24, 32).data;
        // the most colourful bright-ish pixels win: that's the logo or Mario's cap, not the background
        const bins = {};
        for (let i = 0; i < d.length; i += 4) {
          const r = d[i], g = d[i + 1], b = d[i + 2];
          const mx = Math.max(r, g, b), mn = Math.min(r, g, b), sat = mx ? (mx - mn) / mx : 0;
          if (sat < 0.45 || mx < 90) continue;
          const k = `${r >> 5},${g >> 5},${b >> 5}`;
          const e = bins[k] || (bins[k] = { n: 0, r: 0, g: 0, b: 0, w: 0 });
          e.n++; e.r += r; e.g += g; e.b += b; e.w += sat * mx;
        }
        const best = Object.values(bins).sort((a, b) => b.w - a.w)[0];
        ACCENTS[id] = best && best.n >= 6 ? `rgb(${Math.round(best.r / best.n)}, ${Math.round(best.g / best.n)}, ${Math.round(best.b / best.n)})` : null;
      } catch (e) { ACCENTS[id] = null; } // a cover from another origin can't be read: keep the motif colour
      done(ACCENTS[id]);
    };
    img.onerror = () => { ACCENTS[id] = null; done(null); };
    img.src = url;
  }
  function dressDrawer(g, coverUrl) {
    const d = $("#drawer");
    const [motif, fallback] = motifFor(g.id);
    if (d.dataset.motifFor === g.id) return;
    d.dataset.motifFor = g.id;
    d.dataset.motif = motif;
    d.style.setProperty("--g-accent", fallback || "var(--accent)");
    $("#dTagline").textContent = TAGLINES[g.id] || "";
    if (motif !== "gameboy" && coverUrl && !coverUrl.startsWith("data:image/svg")) {
      coverAccent(g.id, coverUrl, (c) => { if (c && S.drawer === g.id) d.style.setProperty("--g-accent", c); });
    }
  }

  // ------------------------------------------------ theme
  function applyTheme(t) {
    try { localStorage.setItem("coinblock.theme", t); } catch (e) { /* private mode */ }
    const real = t === "system" ? (matchMedia("(prefers-color-scheme: light)").matches ? "light" : "dark") : t;
    document.documentElement.dataset.theme = real;
    $$("#sTheme button").forEach((b) => b.classList.toggle("active", b.dataset.v === t));
  }
  // back-compat: falls back to the pre-rename "mariohub.theme" key
  function currentThemeSetting() { try { return localStorage.getItem("coinblock.theme") || localStorage.getItem("mariohub.theme") || "dark"; } catch (e) { return "dark"; } }
  function toggleTheme() {
    const next = document.documentElement.dataset.theme === "light" ? "dark" : "light";
    applyTheme(next);
    call("set_settings", { theme: next });
    toast(next === "light" ? "Overworld theme" : "Underground theme", "info", 1200);
  }

  function renderDrawer() {
    const g = game(S.drawer);
    if (!g) return;
    const cov = coverFor(g, 900, 1200);
    $("#dCover").src = cov;
    dressDrawer(g, cov);
    $("#dPlay").classList.toggle("pipe", g.status === "ready");
    $("#dBadges").innerHTML = badgesHtml(g);
    $("#dTitle").textContent = g.title;
    $("#dMeta").textContent = `${g.platform} · ${g.release_year} · ${g.series === "paper_mario" ? "Paper Mario" : g.era_label}`;

    const play = $("#dPlay");
    play.disabled = g.status !== "ready" || !!S.running;
    play.textContent = g.status === "ready" ? `▶ Play (${g.mode_label.toLowerCase()})` :
      g.status === "needs_setup" ? "Setup required" :
      g.status === "needs_keys" ? "prod.keys required" :
      g.status === "no_runner" ? "Runner not found" : "Link a file to play";
    $("#dLink").textContent = g.linked ? "Re-link File" : "Link Game File";
    const fix = $("#dFix");
    fix.classList.toggle("hidden", g.status !== "no_runner");
    const rn = S.setup && S.setup.runners.find((x) => x.runner_type === g.emulator.runner_type);
    const canInstall = g.mode !== "native" && rn && !rn.found && rn.info && rn.info.installable;
    fix.dataset.install = canInstall ? g.emulator.runner_type : "";
    fix.textContent = g.mode === "native" ? "Pick native port…" : canInstall ? `Install ${rn.label}` : "Set up emulator…";

    const override = g.mode_override || "auto";
    $$("#dMode button").forEach((b) => {
      b.classList.toggle("active", b.dataset.mode === override);
      b.disabled = (b.dataset.mode === "native" && !g.native.configured) || (b.dataset.mode === "emulator" && !g.emulator.configured);
    });

    const ck = g.checklist || [];
    $("#dKeysRow").classList.toggle("hidden", !g.requires_prod_keys || ck.some((i) => i.id === "prod_keys"));
    const df = $("#dFiles");
    df.classList.toggle("hidden", !ck.length);
    df.innerHTML = ck.length ? `<div class="d-label">System files</div>` + ck.map((it) => checkItemHtml(it, g.emulator.runner_type, "data-nav")).join("") : "";
    $("#dKeysState").textContent = g.keys_ok ? "Linked ✓" : "Not linked";
    $("#dKeys").textContent = g.keys_ok ? "Replace prod.keys" : "Link prod.keys";

    $("#dBypass").checked = !!g.bypass_hash_check;
    $("#dSetup").disabled = !g.native.build_tool_found || !g.linked;
    $("#dUnlink").disabled = !g.linked;

    const prog = S.progress[g.id];
    $("#dProgress").classList.toggle("hidden", !prog);
    if (prog) {
      $("#dProgressBar").style.width = (prog.percent || 0) + "%";
      $("#dProgressText").textContent = prog.message || "";
    }

    const info = [];
    if (g.file) {
      info.push(["File", g.file.path]);
      info.push(["SHA-256", g.file.sha256]);
      info.push(["Hash status", ({ match: "Verified match", no_reference: "No reference hash (recorded)", mismatch_bypassed: "Mismatch, bypassed" })[g.file.hash_status] || g.file.hash_status]);
      info.push(["Stored as", g.file.link_mode]);
    } else {
      info.push(["Accepts", g.accepted_extensions.join("  ") + "  (.zip too)"]);
    }
    info.push(["Native", `${g.native.status}${g.native.executable_found ? " · exe found" : " · exe not found"}${g.native.build_tool_found ? " · setup tool found" : ""}`]);
    info.push(["Emulator", `${g.emulator.runner_type || "none"}${g.emulator.executable_found ? " · found" : " · not found"}${g.emulator.core_found ? "" : " · core missing"}`]);
    $("#dInfo").innerHTML = info.map(([k, v]) => `<dt>${esc(k)}</dt><dd>${esc(String(v))}</dd>`).join("");

    $("#dRegion").innerHTML = regionNoteHtml(g);
    const notes = [];
    if (g.native.project_hint) notes.push(`<p class="adv"><b>Native slot:</b> ${esc(g.native.project_hint)}</p>`);
    if (g.native_notes) notes.push(`<p class="adv">${esc(g.native_notes)}</p>`);
    if (g.emulator_notes) notes.push(`<p class="adv"><b>Emulator:</b> ${esc(g.emulator_notes)}</p>`);
    if (g.notes) notes.push(`<p>${esc(g.notes)}</p>`);
    $("#dNotes").innerHTML = notes.join("");

    const log = $("#dLog");
    log.textContent = (S.logs[g.id] || []).join("\n");
    log.scrollTop = log.scrollHeight;
  }

  function drawerItems() {
    return $$("#drawer [data-nav], #drawer .close").filter((el) => !el.disabled && el.offsetParent !== null);
  }
  function focusDrawerItem(i) {
    const items = drawerItems();
    if (!items.length) return;
    S.drawerFocus = (i + items.length) % items.length;
    $$("#drawer .focused").forEach((e) => e.classList.remove("focused"));
    const el = items[S.drawerFocus];
    el.classList.add("focused");
    el.focus({ preventScroll: false });
    el.scrollIntoView({ block: "nearest" });
  }

  // --------------------------------------------------------------- actions
  function linkFile(id) {
    toast("Choose your own dump of " + game(id).title + "…");
    call("pick_game_file", id).then((r) => { if (!r.ok && r.error !== "cancelled") toast(r.error, "error"); });
  }
  function linkKeys(id) {
    call("pick_keys_file", id).then((r) => {
      if (r.ok) { toast("prod.keys linked.", "success"); refresh(); }
      else if (r.error !== "cancelled") toast(r.error, "error");
    });
  }
  async function play(id) {
    const g = game(id);
    if (!g) return;
    if (!g.linked) { linkFile(id); return; }
    if (g.status !== "ready") { openDrawer(id); toast(statusHelp(g), "error"); return; }
    const r = await call("play", id);
    if (!r.ok) { toast(r.error, "error", 9000); return; }
    const h = r.rom_hint;
    if (h) {
      const file = h.path.split(/[\\/]/).pop();
      toast(h.placed
        ? `If ${h.port} asks for your game, pick "${file}". It's already in its folder${h.copied ? ", and its path is copied: press Ctrl+V in the file box" : ""}.`
        : `If ${h.port} asks for your game${h.copied ? ", press Ctrl+V in its file box: the path is copied" : `, pick ${h.path}`}.`, "info", 14000);
    }
  }
  async function cycleMode(id) {
    const g = game(id);
    if (!g) return;
    const order = ["auto", "native", "emulator"];
    let next = order[(order.indexOf(g.mode_override || "auto") + 1) % 3];
    if (next === "native" && !g.native.configured) next = "emulator";
    if (next === "emulator" && !g.emulator.configured) next = "auto";
    await call("set_mode", id, next);
    toast(`${g.title}: mode ${next}`);
    refresh();
  }
  function statusHelp(g) {
    return ({
      needs_file: "Link your own game file first.",
      needs_keys: "Link prod.keys from your own console.",
      needs_setup: "Run the native setup step first (or switch to Emulator).",
      no_runner: g.mode === "native"
        ? "Native port not set. Open the game → Native port / recomp → Browse…, or switch to Emulator."
        : `${runnerLabel(g.emulator.runner_type)} isn't set up yet. Press the wrench (Emulators & Ports) → Browse…`,
    })[g.status] || "Not ready.";
  }

  function addLog(id, line) {
    const arr = (S.logs[id] = S.logs[id] || []);
    arr.push(line);
    if (arr.length > 2000) arr.splice(0, arr.length - 2000);
    if (S.drawer === id) {
      const log = $("#dLog");
      log.textContent = arr.join("\n");
      log.scrollTop = log.scrollHeight;
    }
  }

  // --------------------------------------------------------------- events from Python
  let refreshTimer = null;
  function scheduleRefresh() { clearTimeout(refreshTimer); refreshTimer = setTimeout(refresh, 120); }

  function onEvent(ev) {
    const id = ev.game_id;
    if (ev.type && ev.type.startsWith("update_")) { onUpdateEvent(ev); return; }
    switch (ev.type) {
      case "cover_ready":
        call("get_cover", id).then((url) => {
          if (!url) return;
          S.covers[id] = url;
          const img = $(`.card[data-id="${id}"] .art img`);
          if (img) img.src = url; else renderGrid();
          if (S.drawer === id) { $("#dCover").src = url; $("#drawer").dataset.motifFor = ""; dressDrawer(game(id), url); }
        });
        break;
      case "covers_done":
        if (S.coversAsked) { S.coversAsked = false; toast(ev.fetched ? `Got ${ev.fetched} cover${ev.fetched === 1 ? "" : "s"}.` : ev.failed ? "Couldn't reach the cover library. Check your connection." : "No new covers found.", ev.failed && !ev.fetched ? "error" : "success"); }
        break;
      case "ingest_status":
        S.progress[id] = { percent: (S.progress[id] || {}).percent || 0, message: ev.message };
        addLog(id, ev.message);
        updateCardProgress(id);
        break;
      case "ingest_progress":
        S.progress[id] = { percent: ev.percent, message: `Hashing… ${ev.percent}% of ${fmtBytes(ev.total)}` };
        updateCardProgress(id);
        break;
      case "ingest_done":
        delete S.progress[id];
        addLog(id, `✔ ${ev.message}\n  sha256 ${ev.sha256}\n  stored as ${ev.link_mode}: ${ev.path}`);
        if ($("#wizard").classList.contains("hidden")) toast(`${game(id) ? game(id).title : id}: ${ev.message}`, "success", 6000);
        scheduleRefresh();
        break;
      case "ingest_error":
        delete S.progress[id];
        addLog(id, "✖ " + ev.message);
        toast(ev.message, "error", 10000);
        scheduleRefresh();
        break;
      case "need_keys":
        S.keysFor = id;
        $("#kpText").textContent = `${game(id).title} needs prod.keys dumped from your own Switch. Drop the file on the card, or pick it now.`;
        $("#keysPrompt").classList.remove("hidden");
        setTimeout(() => $("#kpPick").focus(), 30);
        break;
      case "build_log":
        addLog(id, ev.line);
        S.progress[id] = S.progress[id] || { percent: 100, message: "Running native setup…" };
        updateCardProgress(id);
        break;
      case "build_done":
        delete S.progress[id];
        addLog(id, ev.code === 0 ? "✔ Setup finished." : `✖ Setup exited with code ${ev.code}. Log: ${ev.log}`);
        toast(ev.code === 0 ? "Native setup finished." : "Native setup failed. See the log.", ev.code === 0 ? "success" : "error");
        scheduleRefresh();
        break;
      case "game_started":
        S.running = id;
        $("#pTitle").textContent = game(id).title;
        $("#pSub").textContent = `Running in ${ev.mode} mode. CoinBlock Launcher returns when the game closes.`;
        $("#playing").classList.remove("hidden");
        break;
      case "game_exited":
        S.running = null;
        $("#playing").classList.add("hidden");
        if (ev.seconds < 5) {
          const g = game(ev.game_id);
          const why = g && g.mode === "native"
            ? "The port may need its first-start step (see the game's page), or press Emulator there to play it with the backup."
            : "Most often the emulator is missing BIOS, firmware or keys from your own console, or the dump isn't one it can read.";
          toast(`${g ? g.title : "The game"} closed right away${ev.code ? ` (code ${ev.code})` : ""}. ${why}${ev.tail ? ` Last log line: ${ev.tail}` : ""} Full log: ${ev.log}`, "error", 15000);
        }
        else if (ev.code && ev.code !== 0) toast(`Game exited with code ${ev.code}. Log: ${ev.log}`, "error", 9000);
        else toast(`Played ${Math.max(1, Math.round(ev.seconds / 60))} min.`);
        scheduleRefresh();
        break;
      case "install_progress":
        S.installs[ev.key] = { percent: ev.percent, message: ev.message };
        paintInstall(ev.key);
        if (S.qs) qsPaint();
        break;
      case "install_done":
        delete S.installs[ev.key];
        if (S.qs && S.qs.keys.includes(ev.key)) { (ev.ok ? S.qs.done : S.qs.failed)[ev.key] = true; setTimeout(qsPaint, 50); }
        if (ev.setup) { S.setup = ev.setup; renderSetupLists(); }
        if (ev.native) { S.native[ev.native.game_id] = ev.native; renderNative(); }
        if (!(S.qs && S.qs.keys.includes(ev.key) && !$("#wizard").classList.contains("hidden")))
          toast(ev.message, ev.ok ? (ev.needs_pick ? "info" : "success") : "error", 9000);
        paintInstall(ev.key);
        refresh();
        break;
      case "batch_progress":
        $("#viewStats").textContent = `Linking ${ev.index} of ${ev.total}: ${ev.title}…`;
        break;
      case "scan_result":
        S.scan = ev;
        if ($("#finder").classList.contains("hidden")) $("#finder").classList.remove("hidden");
        renderFinder();
        S.finderFocus = focusModalItem("#finder", "[data-fnav]", ev.matches.length ? 1 : 0);
        break;
      case "batch_note":
        toast(ev.message, ev.ok ? "info" : "error", 9000);
        break;
      case "batch_done":
        if (!$("#wizard").classList.contains("hidden")) { scheduleRefresh(); break; }
        toast(`Done linking ${ev.total} game${ev.total === 1 ? "" : "s"}.`, "success");
        scheduleRefresh();
        break;
      case "library_changed":
        scheduleRefresh();
        break;
    }
  }

  function updateCardProgress(id) {
    // cheap path: re-render grid (21 cards) and drawer
    renderGrid();
    if (S.drawer === id) renderDrawer();
  }

  // --------------------------------------------------------------- UI bindings
  function bindUI() {
    if (bindUI.done) return;
    bindUI.done = true;
    $("#search").addEventListener("input", (e) => { S.query = e.target.value; S.focus = 0; renderGrid(); });
    $("#fInstalled").addEventListener("click", (e) => { const b = e.target.closest("button[data-v]"); if (b) setFilter("installed", b.dataset.v); });
    $("#fSeries").addEventListener("click", (e) => { const b = e.target.closest("button[data-v]"); if (b) setFilter("series", b.dataset.v); });
    $("#fConsole").addEventListener("change", (e) => { setFilter("console", e.target.value); e.target.blur(); });
    $("#fClear").onclick = () => { S.filters = Object.assign({}, FILTER_DEFAULTS); saveFilters(); S.focus = 0; renderFilters(); renderGrid(); };
    $("#sCovers").onchange = async (e) => {
      await call("set_settings", { download_covers: e.target.checked });
      S.covers = {};
      if (e.target.checked) { S.coversAsked = true; const r = await call("fetch_covers", false); if (r.ok && !r.started) { S.coversAsked = false; } }
      refresh();
    };
    $("#sCoversAgain").onclick = async () => {
      S.coversAsked = true;
      const r = await call("fetch_covers", true);
      if (r.ok && !r.started && !r.busy) { S.coversAsked = false; toast("No games with a cover source.", "info"); }
      else toast("Getting covers…", "info");
    };
    $$("#wizard .qs-opt").forEach((b) => { b.onclick = () => qsSetHow(b.dataset.how); });
    $("#settingsBtn").onclick = openSettings;
    $("#sUpdates").onchange = (e) => call("set_settings", { check_updates: e.target.checked });
    $("#sCheckNow").onclick = async (e) => { e.target.disabled = true; await checkUpdate(true); e.target.disabled = false; };
    $("#sHideUnrev").onchange = async (e) => {
      await call("set_settings", { hide_unreviewed_ports: e.target.checked });
      await loadSetup();
      if (S.drawer) loadNative(S.drawer);
      refresh();
    };
    $("#sDiag").onclick = copyDiagnostics;
    $("#sLogs").onclick = async () => { const r = await call("open_logs_folder"); if (!r.ok) toast(r.error, "error"); };
    $("#ubUpdate").onclick = updateNow;
    $("#ubNotes").onclick = openNotes;
    $("#ubClose").onclick = () => $("#updateBar").classList.add("hidden");
    $("#ntUpdate").onclick = updateNow;
    $("#ntClose").onclick = closeNotes;
    $("#ntGithub").onclick = () => call("open_release_page");
    $("#cbCopy").onclick = async () => { await copyDiagnostics(); $("#crashBar").classList.add("hidden"); call("dismiss_crash_note"); };
    $("#cbLater").onclick = () => { $("#crashBar").classList.add("hidden"); call("dismiss_crash_note"); };
    $("#themeBtn").onclick = toggleTheme;
    $("#sTheme").addEventListener("click", (e) => { const b = e.target.closest("button[data-v]"); if (!b) return; applyTheme(b.dataset.v); call("set_settings", { theme: b.dataset.v }); });
    $("#setupBtn").onclick = () => openSetup();
    $("#dFix").onclick = () => {
      const g = game(S.drawer);
      if (!g) return;
      if ($("#dFix").dataset.install) { installNeeded("linked"); return; }
      if (g.mode === "native") { const b = $('#dNative [data-act="pick-native"][data-field="executable_path"]'); if (b) { b.scrollIntoView({ block: "center" }); b.click(); } }
      else openSetup(g.emulator.runner_type);
    };
    $("#dNative").addEventListener("click", onNativeClick);
    $("#dNative").addEventListener("keydown", (e) => { if (e.key === "Enter" && e.target.classList.contains("txt")) { e.preventDefault(); saveNativeArgs(); } });
    $("#suList").addEventListener("click", onSetupClick);
    $("#suList").addEventListener("keydown", onArgsKey);
    $("#suDetect").onclick = autoDetect;
    $("#wzHave").onclick = async () => { await haveTools(); };
    $("#suHave").onclick = haveTools;
    $("#suGetAll").onclick = () => installNeeded("linked");
    document.addEventListener("keydown", () => document.body.classList.add("nav-on"), true);
    $("#suTabs").addEventListener("click", (e) => { const b = e.target.closest("[data-sutab]"); if (b) setSetupTab(b.dataset.sutab); });
    $("#qsFind").onclick = qsFind;
    $("#wzDiy").onclick = async () => { document.body.classList.remove("simple"); await call("set_settings", { show_advanced: true }); wizardGo(4); };
    $("#diyGo").onclick = async () => { await finishWizard(false); openSetup(); };
    $("#diyLib").onclick = () => finishWizard(false);
    $("#startBtn").onclick = openWizard;
    $("#qsAgain").onclick = qsFind;
    $("#qsGo").onclick = qsGo;
    $("#qsPlay").onclick = () => finishWizard(false);
    $("#qsNeed").addEventListener("click", (e) => { const b = e.target.closest("button[data-act]"); if (b) onSysAct(b).then(() => setTimeout(qsPaint, 400)); });
    $("#findBtn").onclick = openFinder;
    $("#sFind").onclick = () => { closeSettings(); openFinder(); };
    $("#sPads").onclick = () => { closeSettings(); openPads(); };
    $("#pdClose").onclick = closePads;
    $("#pwSkip").onclick = () => call("controllers_skip");
    $("#pwCancel").onclick = () => call("controllers_cancel");
    $("#padList").addEventListener("click", onPadClick);
    $("#readyInstall").onclick = () => installNeeded("linked");
    $("#readyFile").onclick = (e) => { const b = e.currentTarget; if (b.dataset.item) onSysAct({ dataset: { act: "add-sysfile", rt: b.dataset.rt, item: b.dataset.item } }); else openSetup(b.dataset.rt); };
    $("#dFiles").addEventListener("click", (e) => { const b = e.target.closest("button[data-act]"); if (b) onSysAct(b); });
    $("#fdPick").onclick = pickScanFolder;
    $("#fdClose").onclick = closeFinder;
    $("#fdLink").onclick = linkFound;
    $("#fdList").addEventListener("change", updateFinderButton);
    $("#suClose").onclick = closeSetup;
    $("#sSetup").onclick = () => { closeSettings(); openSetup(); };
    $("#sWizard").onclick = () => { closeSettings(); openWizard(); };
    $("#wzSkip").onclick = () => finishWizard(true);
    $("#wzBack").onclick = () => wizardGo(S.wizardStep === 4 ? 1 : S.wizardStep - 1);
    $("#scrim").onclick = closeDrawer;
    $("#dClose").onclick = closeDrawer;
    $("#dPlay").onclick = () => play(S.drawer);
    $("#dLink").onclick = () => linkFile(S.drawer);
    $("#dKeys").onclick = () => linkKeys(S.drawer);
    $("#dSetup").onclick = () => { addLog(S.drawer, "Starting native setup…"); call("run_setup", S.drawer).then((r) => { if (!r.ok) toast(r.error, "error"); else scheduleRefresh(); }); };
    $("#dMods").onclick = () => call("open_mods_folder", S.drawer);
    $("#dSaves").onclick = () => call("open_saves_folder", S.drawer);
    $("#dFolder").onclick = () => call("open_game_folder", S.drawer);
    $("#dUnlink").onclick = async () => { await call("unlink", S.drawer); toast("File unlinked."); refresh(); };
    $("#dCancel").onclick = () => { call("cancel_ingest", S.drawer); call("cancel_setup", S.drawer); };
    $("#dClearLog").onclick = () => { S.logs[S.drawer] = []; renderDrawer(); };
    $("#dBypass").onchange = (e) => call("set_bypass", S.drawer, e.target.checked).then(refresh);
    $$("#dMode button").forEach((b) => b.onclick = async () => { await call("set_mode", S.drawer, b.dataset.mode); refresh(); });

    $("#sClose").onclick = closeSettings;
    $("#sReload").onclick = async () => { await call("reload_manifest"); await refresh(); toast("Manifest reloaded."); };
    $("#sBypass").onchange = (e) => saveSetting({ bypass_hash_check: e.target.checked });
    $("#sAdv").onchange = (e) => { document.body.classList.toggle("simple", !e.target.checked); saveSetting({ show_advanced: e.target.checked }); };
    $("#sNative").onchange = (e) => saveSetting({ prefer_native: e.target.checked });
    $("#sHide").onchange = (e) => saveSetting({ hide_launcher_while_playing: e.target.checked });
    $("#sLinkMode").onchange = (e) => saveSetting({ link_mode: e.target.value });
    $$("[data-folder]").forEach((b) => b.onclick = () => call("open_data_folder", b.dataset.folder));

    $("#kpLater").onclick = () => $("#keysPrompt").classList.add("hidden");
    $("#kpPick").onclick = () => { $("#keysPrompt").classList.add("hidden"); linkKeys(S.keysFor); };
    $("#pStop").onclick = () => call("stop_game");

    document.addEventListener("dragenter", () => $("#dropHint").classList.remove("hidden"));
    document.addEventListener("dragover", (e) => e.preventDefault());
    document.addEventListener("dragleave", (e) => { if (!e.relatedTarget) { $("#dropHint").classList.add("hidden"); $$(".card.drop-over").forEach((c) => c.classList.remove("drop-over")); } });
    // dragging over the library background (not a card) means "Find my games", never the last card hovered
    document.addEventListener("dragover", (e) => { e.preventDefault(); if (S.dropTarget && !(e.target.closest && e.target.closest(".card"))) setDropTarget(null, null); });
    document.addEventListener("drop", (e) => { e.preventDefault(); $("#dropHint").classList.add("hidden"); setTimeout(() => { $$(".card.drop-over").forEach((c) => c.classList.remove("drop-over")); }, 300); });

    document.addEventListener("keydown", onKey);
  }

  async function openSettings() {
    const r = await call("get_settings");
    const s = r.settings || {};
    $("#sBypass").checked = !!s.bypass_hash_check;
    $("#sAdv").checked = !!s.show_advanced;
    $("#sNative").checked = s.prefer_native !== false;
    $("#sCovers").checked = s.download_covers !== false;
    $$("#sTheme button").forEach((b) => b.classList.toggle("active", b.dataset.v === currentThemeSetting()));
    $("#sHide").checked = s.hide_launcher_while_playing !== false;
    $("#sLinkMode").value = s.link_mode || "auto";
    $("#sUpdates").checked = s.check_updates !== false;
    $("#sHideUnrev").checked = !!s.hide_unreviewed_ports;
    const app = S.app || {};
    const modeName = { installed: "installed", portable: "portable", folder: "folder build", source: "from source" }[app.mode] || "";
    $("#sVersion").textContent = `You have ${app.version || (S.lib && S.lib.version) || "?"}${modeName ? ` (${modeName})` : ""}. Asks GitHub for a newer CoinBlock Launcher; nothing is installed until you press Update now.`;
    $("#sBase").textContent = S.lib && S.lib.base_dir ? `Data folder: ${S.lib.base_dir}` : "";
    $("#settings").classList.remove("hidden");
    S.settingsFocus = 0;
    focusModalItem("#settings", "[data-snav]", 0);
  }
  function closeSettings() { $("#settings").classList.add("hidden"); focusCard(); }
  async function saveSetting(obj) { await call("set_settings", obj); refresh(); }

  function focusModalItem(root, sel, i) {
    const items = $$(`${root} ${sel}`).filter((el) => !el.disabled && el.offsetParent !== null);
    if (!items.length) return 0;
    const idx = (i + items.length) % items.length;
    $$(`${root} .focused`).forEach((e) => e.classList.remove("focused"));
    items[idx].classList.add("focused");
    items[idx].focus();
    return idx;
  }

  // --------------------------------------------------------------- emulators & ports
  const SOURCE_TEXT = {
    user: ["found", "Found", "picked by you"],
    manifest: ["found", "Found", "in CoinBlock Launcher's emulators folder"],
    runner_folder: ["found", "Found", "in RetroArch's cores folder"],
    user_missing: ["missing", "Missing", "the file you picked was moved or deleted"],
    manifest_missing: ["unset", "Not set", ""],
    none: ["unset", "Not set", ""],
  };
  function pill(source) {
    const [cls, label] = SOURCE_TEXT[source] || SOURCE_TEXT.none;
    return `<span class="pill ${cls}">${label}</span>`;
  }
  function pathLine(found, source, path) {
    const why = (SOURCE_TEXT[source] || SOURCE_TEXT.none)[2];
    if (found || source === "user_missing") return `<div class="rn-path mono adv">${esc(path)}${why ? ` <span class="muted">· ${esc(why)}</span>` : ""}</div>`;
    return `<div class="rn-path unset adv">Not set</div>`;
  }
  function runnerLabel(rt) {
    const r = S.setup && S.setup.runners.find((x) => x.runner_type === rt);
    return r ? r.label : (rt || "The emulator");
  }

  async function loadSetup() {
    const r = await call("get_setup");
    if (r.ok) { S.setup = r.setup; renderSetupLists(); }
    return r;
  }

  // ---- official links, requirements, one-click installs ----
  function reqHtml(q) {
    if (!q) return "";
    const rows = [["OS", q.os], ["CPU", q.cpu], ["GPU", q.gpu], ["RAM", q.ram]].filter(([, v]) => v);
    return `<div class="req">${rows.map(([k, v]) => `<span><b>${k}</b> ${esc(v)}</span>`).join("")}${q.notes ? `<span class="muted">${esc(q.notes)}</span>` : ""}</div>`;
  }
  function installLine(key) {
    const j = S.installs[key];
    if (!j) return `<div class="inst hidden" data-ikey="${esc(key)}"></div>`;
    const pct = j.percent == null ? "" : `<i style="width:${j.percent}%"></i>`;
    return `<div class="inst" data-ikey="${esc(key)}"><div class="bar">${pct}</div><small>${esc(j.message || "Working…")}</small></div>`;
  }
  function paintInstall(key) {
    const j = S.installs[key];
    $$(`.inst[data-ikey="${CSS.escape(key)}"]`).forEach((el) => {
      const i = el.querySelector(".bar i"), t = el.querySelector("small");
      if (j && i && t && j.percent != null) { i.style.width = `${j.percent}%`; if (t.textContent !== (j.message || "Working…")) t.textContent = j.message || "Working…"; el.classList.remove("hidden"); }
      else el.outerHTML = installLine(key);
    });
    $$(`button[data-ikey-btn="${CSS.escape(key)}"]`).forEach((b) => { b.disabled = !!S.installs[key]; if (S.installs[key]) b.textContent = "Installing…"; });
  }
  function linkBtn(url, label, nav) {
    return url ? `<button class="btn small" data-act="open-url" data-url="${esc(url)}" ${nav}>${label}</button>` : "";
  }
  async function onInstallClick(b) {
    const act = b.dataset.act;
    if (act === "open-url") { const r = await call("open_url", b.dataset.url); if (!r.ok) toast(r.error, "error"); return true; }
    let r;
    if (act === "install-runner") r = await call("install_runner", b.dataset.rt);
    else if (act === "install-core") r = await call("install_core", b.dataset.core);
    else if (act === "install-port") {
      const gameId = b.dataset.game, idx = Number(b.dataset.idx);
      const gate = await call("port_gate", gameId, idx);
      if (gate.ok && gate.hidden) { toast("Unreviewed community ports are hidden in Settings.", "info"); return true; }
      if (gate.ok && gate.needs_ack && !(await askPortWarn(gameId, idx, gate))) return true;
      r = await call("install_port", gameId, idx);
    } else return false;
    if (!r.ok) { toast(r.error, "error", 8000); return true; }
    S.installs[r.key] = { percent: 0, message: "Starting…" };
    paintInstall(r.key);
    return true;
  }

  function runnerHtml(r) {
    const cores = r.cores.map((c) => `
      <div class="rn-core" data-core="${esc(c.name)}">
        <div class="rn-head">
          ${blockIc(c.found)}
          <div class="rn-name"><b>${esc(c.label)}</b><small>${esc(c.systems.join(", "))} · ${c.game_count} game${c.game_count === 1 ? "" : "s"}</small></div>
          ${pill(c.source)}
          <div class="rn-actions">
            ${c.installable && !c.found ? `<button class="btn small primary" data-act="install-core" data-core="${esc(c.name)}" data-ikey-btn="core:${esc(c.name)}" data-mnav ${S.installs["core:" + c.name] ? "disabled" : ""}>Install core</button>` : ""}
            <button class="btn small" data-act="pick-core" data-core="${esc(c.name)}" data-mnav>${c.found ? "Change…" : "Use mine…"}</button>
            <button class="btn small adv" data-act="clear-core" data-core="${esc(c.name)}" data-mnav ${c.user_path ? "" : "disabled"}>Clear</button>
          </div>
        </div>
        ${pathLine(c.found, c.source, c.path)}
        ${installLine("core:" + c.name)}
        <div class="rn-hint">${esc(c.hint)}</div>
      </div>`).join("");
    return `
      <div class="rn ${r.ready ? "ok" : ""}" data-rt="${esc(r.runner_type)}">
        <div class="rn-head">
          ${blockIc(r.found)}
          <div class="rn-name"><b>${esc(r.label)}</b><small>${esc(r.systems.join(", "))} · ${r.game_count} game${r.game_count === 1 ? "" : "s"}</small></div>
          ${pill(r.source)}
          <div class="rn-actions">
            ${r.info && r.info.installable && !r.found ? `<button class="btn small primary" data-act="install-runner" data-rt="${esc(r.runner_type)}" data-ikey-btn="runner:${esc(r.runner_type)}" data-mnav ${S.installs["runner:" + r.runner_type] ? "disabled" : ""}>Install</button>` : ""}
            <button class="btn small ${r.found ? "" : (r.info && r.info.installable ? "" : "primary")}" data-act="pick-runner" data-rt="${esc(r.runner_type)}" data-mnav>${r.found ? "Change…" : "Use mine…"}</button>
            <button class="btn small adv" data-act="clear-runner" data-rt="${esc(r.runner_type)}" data-mnav ${r.user_path ? "" : "disabled"}>Clear</button>
          </div>
        </div>
        ${pathLine(r.found, r.source, r.path)}
        ${installLine("runner:" + r.runner_type)}
        <div class="rn-hint">${esc(r.hint)}</div>
        ${checklistHtml(r)}
        ${r.info && r.info.name ? `
        <details class="rn-adv rn-info">
          <summary data-mnav tabindex="0">${esc(r.info.name)}: setup steps &amp; system requirements</summary>
          <ol class="steps">${r.info.setup_steps.map((t) => `<li>${esc(t)}</li>`).join("")}</ol>
          ${reqHtml(r.info.requirements)}
          <div class="links">${linkBtn(r.info.download_page, "Download page", "data-mnav")}${linkBtn(r.info.homepage, "Website", "data-mnav")}${linkBtn(r.info.requirements_source, "Requirements source", "data-mnav")}</div>
          <div class="nv-tokens">Official sources, checked ${esc(r.info.verified_on)}.</div>
        </details>` : ""}
        ${cores ? `<div class="rn-cores">${cores}</div>` : ""}
        <details class="rn-adv adv" ${r.args_overridden ? "open" : ""}>
          <summary data-mnav tabindex="0">Advanced: launch arguments${r.args_overridden ? " (customised)" : ""}</summary>
          <div class="args-row">
            <input class="txt" type="text" spellcheck="false" data-args-for="${esc(r.runner_type)}" value="${esc(r.args)}" data-mnav />
            <button class="btn small" data-act="save-args" data-rt="${esc(r.runner_type)}" data-mnav>Save</button>
            <button class="btn small" data-act="reset-args" data-rt="${esc(r.runner_type)}" data-mnav ${r.args_overridden ? "" : "disabled"}>Reset</button>
          </div>
          <div class="nv-tokens">Default: <code>${esc(r.default_args)}</code> · {rom} is your game file, {core} the RetroArch core.</div>
        </details>
      </div>`;
  }

  // a ? block until it's set up, then a used block with a check: the same idea as the library cards
  function blockIc(found) {
    return found ? `<span class="su-ic done" aria-hidden="true">✓</span>` : `<span class="su-ic q" aria-hidden="true">?</span>`;
  }
  function renderSetupLists() {
    if (!S.setup) return;
    const tab = S.suTab || "ports";
    const nat = (S.setup.natives || []).filter((n) => (n.ports || []).length);
    const none = (S.setup.natives || []).filter((n) => !(n.ports || []).length);
    const runners = S.setup.runners || [];
    const natReady = nat.filter((n) => n.found).length, emuReady = runners.filter((r) => r.found).length;
    $("#suCountPorts").textContent = `${natReady}/${nat.length}`;
    $("#suCountEmus").textContent = `${emuReady}/${runners.length}`;
    const total = nat.length + runners.length, done = natReady + emuReady;
    $("#suScore").innerHTML = `<span class="su-coin" aria-hidden="true"></span><b>${done}</b><span>of ${total} set up</span>
      <div class="su-meter" role="progressbar" aria-valuemin="0" aria-valuemax="${total}" aria-valuenow="${done}"><i style="width:${total ? Math.round(done * 100 / total) : 0}%"></i></div>`;
    $$("#suTabs [data-sutab]").forEach((b) => { const on = b.dataset.sutab === tab; b.classList.toggle("active", on); b.setAttribute("aria-selected", on); });
    let html = "";
    if (tab === "ports") {
      html += `<p class="su-note">PC versions of the games themselves: the best way to play. Each one needs a dump of your own game.</p>`;
      html += nat.map((n) => `
        <div class="rn ${n.found ? "ok" : ""}" data-game="${esc(n.id)}">
          <div class="rn-head">${blockIc(n.found)}<div class="rn-name"><b>${esc(n.title)}</b><small>${esc(n.ports[0].name)}${n.ports.length > 1 ? ` · ${n.ports.length - 1} more on the game's page` : ""}</small></div>
            ${reviewBadge(n.ports[0])}
            <div class="rn-actions">${portButtons(n.id, n.ports[0], n.found, "data-mnav", true)}
              <button class="btn small" data-act="pick-native-su" data-game="${esc(n.id)}" data-mnav>${n.found ? "Change…" : "Use mine…"}</button></div></div>
          ${n.found ? pathLine(true, "user", n.path) : ""}
          ${installLine("native:" + n.id)}
        </div>`).join("") || `<p class="muted">No PC versions in the manifest.</p>`;
    } else {
      html += `<p class="su-note">The backup: plays ${none.length ? `the ${none.length} games with no PC version, ` : ""}Switch games until you have their ExeFS/RomFS folders, and any game you switch to Emulator.</p>`;
      html += runners.map(runnerHtml).join("") || `<p class="muted">The manifest lists no emulators.</p>`;
    }
    const el = $("#suList");
    const ae = document.activeElement;
    if (ae && el.contains(ae) && ae.classList.contains("txt")) return; // don't clobber typing
    const keepScroll = el.scrollTop;
    el.innerHTML = html;
    el.scrollTop = S.suTabJustChanged ? 0 : keepScroll;
    S.suTabJustChanged = false;
  }
  function setSetupTab(tab) {
    if ((S.suTab || "ports") === tab) return;
    S.suTab = tab; S.suTabJustChanged = true;
    renderSetupLists();
    const items = modalItems("#setup");
    S.modalFocus = focusIn("#setup", Math.max(0, items.indexOf($(`#suTabs [data-sutab="${tab}"]`))));
  }

  async function afterSetupChange(r, okMsg) {
    if (!r.ok) { if (r.error !== "cancelled") toast(r.error, "error", 8000); return false; }
    if (r.setup) S.setup = r.setup;
    renderSetupLists();
    if (okMsg) toast(okMsg, "success");
    await refresh();            // cards: NO RUNNER -> READY right away
    return true;
  }

  async function onSetupClick(e) {
    const b = e.target.closest("button[data-act]");
    if (!b) return;
    if (await onInstallClick(b)) return;
    if (await onSysAct(b)) return;
    const rt = b.dataset.rt, core = b.dataset.core;
    switch (b.dataset.act) {
      case "pick-runner": {
        const r = await call("pick_runner", rt);
        await afterSetupChange(r, r.ok ? `${runnerLabel(rt)} set.` : "");
        break;
      }
      case "clear-runner": await afterSetupChange(await call("clear_runner", rt), `${runnerLabel(rt)} cleared.`); break;
      case "pick-core": await afterSetupChange(await call("pick_core", core), `${core} set.`); break;
      case "clear-core": await afterSetupChange(await call("clear_core", core), `${core} cleared.`); break;
      case "save-args": {
        const input = b.closest(".rn").querySelector(`input[data-args-for]`);
        input.blur();
        await afterSetupChange(await call("set_runner_args", rt, input.value), "Launch arguments saved.");
        break;
      }
      case "reset-args": await afterSetupChange(await call("set_runner_args", rt, null), "Launch arguments reset."); break;
      case "pick-native-su": {
        const r = await call("pick_native_file", b.dataset.game, "executable_path");
        if (!r.ok) { if (r.error !== "cancelled") toast(r.error, "error", 8000); break; }
        await loadSetup(); await refresh();
        toast("PC version set.", "success");
        break;
      }
    }
  }
  function onArgsKey(e) {
    if (e.key === "Enter" && e.target.dataset.argsFor) {
      e.preventDefault();
      const b = e.target.parentElement.querySelector('[data-act="save-args"]');
      if (b) b.click();
    }
  }

  async function autoDetect() {
    toast("Looking for emulators and ports…");
    const r = await call("auto_detect");
    if (!r.ok) { toast(r.error, "error"); return; }
    const n = (r.found || []).length;
    await afterSetupChange(r, n ? `Found ${n}: ${r.found.map((f) => f.label).join(", ")}` : "");
    if (!n) toast("Nothing new found. Use Browse… to pick programs yourself.");
  }

  async function haveTools() {
    const r = await call("pick_tools_folder");
    if (!r.ok) { if (r.error !== "cancelled") toast(r.error, "error", 8000); return; }
    const n = (r.found || []).length;
    await afterSetupChange(r, n ? `Found ${n} in that folder: ${r.found.map((f) => f.label).join(", ")}` : "");
    if (!n) toast("Nothing CoinBlock Launcher knows was in that folder. Use Browse… next to each one to pick it yourself.", "info", 8000);
  }

  async function openSetup(highlight) {
    if (highlight) S.suTab = "emus";
    await loadSetup();
    $("#setup").classList.remove("hidden");
    S.modalFocus = 0;
    let idx = 0;
    if (highlight) {
      const items = modalItems("#setup");
      const target = $(`#suList .rn[data-rt="${highlight}"] [data-act="pick-runner"]`);
      idx = Math.max(0, items.indexOf(target));
      if (target) target.scrollIntoView({ block: "center" });
    }
    S.modalFocus = focusIn("#setup", idx);
  }
  function closeSetup() { $("#setup").classList.add("hidden"); if (S.drawer) focusDrawerItem(S.drawerFocus); else focusCard(); }

  // ---- first-run quick start: find games -> set them up -> play ----
  async function openWizard() {
    await loadSetup();
    S.qs = null;
    $("#wizard").classList.remove("hidden");
    wizardGo(1);
  }
  function wizardGo(step) {
    S.wizardStep = Math.max(1, Math.min(4, step));
    $$("#wizard .wz-step").forEach((el) => el.classList.toggle("hidden", Number(el.dataset.step) !== S.wizardStep));
    $$("#wzDots span").forEach((d, i) => d.classList.toggle("on", i < S.wizardStep));
    $("#wzDots").classList.toggle("hidden", S.wizardStep === 4);
    $("#wzBack").classList.toggle("hidden", S.wizardStep !== 2 && S.wizardStep !== 4);
    $("#wzSkip").textContent = S.wizardStep === 3 ? "Close" : "Skip for now";
    const first = { 1: "#qsFind", 2: "#qsGo", 3: "#qsPlay", 4: "#diyGo" }[S.wizardStep];
    const items = modalItems("#wizard");
    S.modalFocus = focusIn("#wizard", Math.max(0, items.indexOf($(first))));
  }
  async function qsFind() {
    const r = await call("pick_scan_folder");
    if (!r.ok) { if (r.error !== "cancelled") toast(r.error, "error"); return; }
    S.scan = r;
    const found = r.matches.filter((m) => !m.already_linked);
    const all = r.matches;
    $("#qsFoundTitle").textContent = all.length ? `Found ${all.length} game${all.length === 1 ? "" : "s"}` : "No Mario games in that folder";
    $("#qsFoundSub").textContent = all.length
      ? "Untick any you don't want. CoinBlock Launcher links them and installs what each one needs."
      : "CoinBlock Launcher looks for names like \"Super Mario World (USA).sfc\". Try the folder that holds your game files.";
    $("#qsGames").innerHTML = all.map((m, i) => `
      <label class="qs-game"><input type="checkbox" data-mnav data-i="${i}" checked />
        <span><b>${esc(m.title)}</b><small>${esc(m.name)}</small></span>${matchRegionPill(m)}</label>`).join("");
    S.qsHow = !(S.lib && S.lib.settings && S.lib.settings.prefer_native === false) ? "native" : "emulator";
    $("#qsGo").classList.toggle("hidden", !all.length);
    const pre = all.length ? await call("get_needed", all.map((m) => m.game_id)) : null;
    const unv = pre && pre.ok ? pre.needed.unvetted : 0;
    $("#qsCommRow").classList.toggle("hidden", !unv);
    $("#qsComm").checked = false;  // unreviewed ports are opt-in
    $("#qsCommText").textContent = `${unv} of these game${unv === 1 ? " has" : "s have"} a new fan-made PC version CoinBlock Launcher hasn't reviewed. Tick to use ${unv === 1 ? "it" : "them"} instead of an emulator. CoinBlock Launcher installs only the pinned release and checks its checksum.`;
    S.qsUnvetted = unv;
    S.qsFoundCount = found.length;
    qsSetHow(S.qsHow, true);
    wizardGo(2);
  }
  function matchRegionPill(m) {
    if (m.region_ok === false) return `<span class="pill region-bad" title="${esc(`${m.native_port_name} needs the ${regionList(m.native_regions)} version`)}">${esc(regionList(m.regions))} · emulator</span>`;
    if (m.regions && m.regions.length) return `<span class="pill region">${esc(regionList(m.regions))}</span>`;
    return "";
  }
  function qsSetHow(how, quiet) {
    S.qsHow = how === "emulator" ? "emulator" : "native";
    $$("#wizard .qs-opt").forEach((b) => b.classList.toggle("active", b.dataset.how === S.qsHow));
    const native = S.qsHow === "native";
    $("#qsCommRow").classList.toggle("hidden", !native || !S.qsUnvetted);
    const sc = S.scan, bad = sc ? sc.matches.filter((m) => m.region_ok === false) : [];
    const box = $("#qsRegion");
    box.classList.toggle("hidden", !native || !bad.length);
    box.innerHTML = bad.length ? `<b>⚠️ Region check.</b> ` + bad.map((m) =>
      `${esc(m.title)}: your file is the ${esc(regionList(m.regions))} version, but ${esc(m.native_port_name)} needs ${esc(regionList(m.native_regions))}.`).join(" ")
      + " These use the emulator, so they still play." : "";
    if (!quiet) call("set_settings", { prefer_native: native });
  }
  async function qsGo() {
    const sc = S.scan;
    if (!sc) return;
    const picked = $$("#qsGames input[data-i]").filter((c) => c.checked).map((c) => sc.matches[c.dataset.i]);
    if (!picked.length) { toast("Tick at least one game.", "info"); return; }
    const items = picked.filter((m) => !m.already_linked).map((m) => ({ game_id: m.game_id, path: m.path }));
    const needKeys = sc.keys && sc.keys.length && (sc.needs_keys || []).length ? sc.keys[0] : null;
    if (items.length) {
      const l = await call("link_many", items, needKeys);
      if (!l.ok) { toast(l.error, "error"); return; }
    }
    await call("set_settings", { prefer_native: S.qsHow !== "emulator" });
    const r = await call("install_needed", picked.map((m) => m.game_id), S.qsHow !== "emulator" && $("#qsComm").checked);
    if (!r.ok) { toast(r.error, "error", 8000); return; }
    S.qs = { keys: r.keys.slice(), done: {}, failed: {}, labels: {}, errors: r.errors || [], games: picked.length };
    for (const k of r.keys) S.installs[k] = { percent: 0, message: "Waiting…" };
    for (const p of r.needed.ports) S.qs.labels[`native:${p.game_id}`] = `${p.title} (PC version)`;
    for (const rt of r.needed.runners) S.qs.labels[`runner:${rt}`] = `${runnerLabel(rt)} (emulator)`;
    $("#readyBar").classList.add("hidden");
    wizardGo(3);
    qsPaint();
  }
  function qsPaint() {
    const q = S.qs;
    if (!q || S.wizardStep !== 3) return;
    const n = q.keys.length;
    let sum = 0;
    const rows = q.keys.map((k) => {
      const j = S.installs[k];
      const ok = q.done[k], bad = q.failed[k];
      sum += ok || bad ? 100 : j && j.percent ? j.percent : 0;
      const label = q.labels[k] || k.replace(/^\w+:/, "");
      const icon = ok ? "✅" : bad ? "⚠️" : "⏳";
      const msg = ok ? "Ready" : bad ? "Couldn't install. It'll use the emulator; press Emulator on its page." : (j && j.message) || "Waiting…";
      return `<div class="qs-row"><span>${icon}</span><b>${esc(label)}</b><small>${esc(msg)}</small></div>`;
    });
    for (const e of q.errors) rows.push(`<div class="qs-row"><span>⚠️</span><b>${esc(e)}</b></div>`);
    const pct = n ? Math.round(sum / n) : 100;
    $("#qsBar").style.width = pct + "%";
    $("#qsSteps").innerHTML = rows.join("") || `<div class="qs-row"><span>✅</span><b>Everything was already installed.</b></div>`;
    const finished = q.keys.every((k) => q.done[k] || q.failed[k]);
    $("#qsWorkTitle").textContent = finished ? "You're ready" : `Getting everything ready… ${pct}%`;
    $("#qsWorkSub").textContent = finished ? `${q.games} game${q.games === 1 ? "" : "s"} set up. Pick one and press Play.` : "You can leave this open. Downloads take a few minutes.";
    $("#qsPlay").textContent = finished ? "Start playing" : "Keep going in the background";
    // things only the player's own console can give (keys, BIOS, firmware); checked now and then
    const now = Date.now();
    if (!finished && q.filesAt && now - q.filesAt < 4000) return;
    q.filesAt = now;
    call("get_needed", "linked").then((r) => {
      const files = r.ok ? r.needed.files : [];
      const box = $("#qsNeed");
      box.classList.toggle("hidden", !files.length);
      box.innerHTML = files.length ? `<b>One more thing from your own console</b><small>These come from your own console, never from CoinBlock Launcher.</small>` +
        files.map((f) => `<div class="qs-row"><span>🔑</span><b>${esc(f.label)}</b><button class="btn small primary" data-act="add-sysfile" data-rt="${esc(f.runner_type)}" data-item="${esc(f.id)}" data-mnav>Add file…</button></div>`).join("") : "";
    });
  }
  async function finishWizard(skipped) {
    await call("complete_setup", true);
    $("#wizard").classList.add("hidden");
    if (skipped) toast("Setup skipped. Open it any time with the wrench button or from Settings.");
    focusCard();
  }

  // ---- per-game native port / static recomp (drawer) ----
  function portButtons(gameId, p, have, nav, compact) {
    const key = `native:${gameId}`;
    const inst = p.installable && !have
      ? `<button class="btn small primary" data-act="install-port" data-game="${esc(gameId)}" data-idx="${p.index}" data-vetted="${p.vetted ? 1 : 0}" data-ikey-btn="${esc(key)}" ${nav} ${S.installs[key] ? "disabled" : ""}>Install</button>` : "";
    if (compact) return inst + (p.download_page ? `<button class="btn small link-like" data-act="open-url" data-url="${esc(p.download_page)}" ${nav}>Release page</button>` : "");
    return inst + linkBtn(p.download_page, p.installable ? "Release page" : "Get it", nav);
  }
  function portsHtml(n) {
    if (!(n.ports || []).length) return "";
    return `<div class="ports">${n.ports.map((p) => `
      <div class="port">
        <div class="rn-head"><div class="rn-name"><b>${esc(p.name)}</b><small>github.com/${esc(p.repo)}</small></div>
          ${reviewBadge(p)}
          ${p.regions && p.regions.length ? `<span class="pill region" title="The dump region this PC version reads">${p.regions.includes("World") ? "any region" : esc(regionList(p.regions)) + " dump"}</span>` : ""}
          <div class="rn-actions">${portButtons(n.game_id, p, n.executable_found, "data-nav")}</div></div>
        ${p.note ? `<div class="rn-hint">${esc(p.note)}</div>` : ""}
        ${p.first_run ? `<div class="rn-hint"><b>First start:</b> ${esc(p.first_run)}${p.rom_pick ? " CoinBlock Launcher puts your file in its folder and copies the path, so you can paste it." : ""}</div>` : ""}
        ${p.needs_extracted ? `<div class="rn-hint">Needs your game's ExeFS and RomFS folders, not the .nsp/.xci. Until you have them, the emulator plays it.</div>` : ""}
        ${p.requirements ? reqHtml(p.requirements) : `<div class="rn-hint adv">System requirements: not stated by the project.</div>`}
      </div>`).join("")}
      ${installLine("native:" + n.game_id)}
      <div class="nv-tokens adv">Found on GitHub ${esc(n.ports[0].verified_on)}. Uses a dump of your own game; nothing copyrighted is downloaded. First-start steps come from each port's README.</div>
    </div>`;
  }

  async function loadNative(id) {
    const r = await call("get_native_config", id);
    if (!r.ok || S.drawer !== id) return;
    S.native[id] = r.native;
    renderNative();
  }
  function nativeField(label, field, found, source, path, userPath, optional) {
    return `
      <div class="nv-field">
        <div class="rn-head">
          <div class="rn-name"><b>${label}</b>${optional ? `<small>Optional: runs once after you link a dump (asset extraction / recompile)</small>` : ""}</div>
          ${pill(source)}
          <div class="rn-actions">
            <button class="btn small ${optional ? "" : "primary"}" data-act="pick-native" data-field="${field}" data-nav>${optional ? "Browse…" : "Already have it? Browse…"}</button>
            <button class="btn small adv" data-act="clear-native" data-field="${field}" data-nav ${userPath ? "" : "disabled"}>Clear</button>
          </div>
        </div>
        ${pathLine(found, source, path)}
      </div>`;
  }
  function firstRunHtml(g, n) {
    const p = n.port_index != null && (n.ports || []).find((q) => q.index === n.port_index);
    if (!p || !(n.executable_found || n.build_tool_found)) return "";
    return `<div class="first-run"><b>✅ ${esc(p.name)} is installed.</b> <span>${esc(p.first_run || "Follow its own setup the first time.")}</span>
      ${g.linked ? `<button class="btn small" data-act="reveal-file" data-nav>Show my game file</button>` : `<span class="muted"> Link your dump first.</span>`}</div>`;
  }
  function renderNative() {
    const g = game(S.drawer);
    const n = g && S.native[g.id];
    const box = $("#dNative");
    if (!n) return;
    const ae = document.activeElement;
    if (ae && box.contains(ae) && ae.classList.contains("txt")) return; // user is typing
    const hasPorts = (n.ports || []).length > 0;
    const placeholder = n.status !== "community" && !hasPorts;
    box.innerHTML = `
      <h3>Native port / recomp <span class="pill ${placeholder ? "placeholder" : "community"}">${placeholder ? "none known" : (hasPorts ? `${n.ports.length} known` : "community port")}</span></h3>
      ${hasPorts
        ? `${firstRunHtml(g, n) || `<p>Press <b>Install</b> on one below. Already have it? <button class="btn small" data-act="pick-native" data-field="executable_path" data-nav>Browse…</button></p>`}${portsHtml(n)}`
        : `<p>${esc((n.project_hint || "").replace(/([^.!?])$/, "$1."))}${placeholder ? " No playable PC port was found for this game, so it uses the emulator. If you have one, pick it here." : " Build or obtain it yourself, then pick its exe here."}</p>`}
      ${hasPorts ? "" : firstRunHtml(g, n)}
      <div class="adv">
      ${nativeField("Executable", "executable_path", n.executable_found, n.executable_source, n.executable_path, n.user_executable_path, false)}
      ${nativeField("Build / setup tool", "build_tool_path", n.build_tool_found, n.build_tool_source, n.build_tool_path, n.user_build_tool_path, true)}
      <div class="nv-args">
        <label for="nLaunch">Launch arguments${n.launch_args_overridden ? " (customised)" : ""}</label>
        <div class="args-row"><input class="txt" id="nLaunch" type="text" spellcheck="false" value="${esc(n.launch_args)}" placeholder="(none)" data-nav /></div>
        <label for="nBuild">Build arguments${n.build_args_overridden ? " (customised)" : ""}</label>
        <div class="args-row"><input class="txt" id="nBuild" type="text" spellcheck="false" value="${esc(n.build_args)}" placeholder="(none)" data-nav /></div>
        <div class="nv-tokens">Tokens: {rom} {rom_dir} {keys} {exe_dir} {game_dir} {save_dir} {mod_folder}. Put quotes around arguments with spaces.</div>
      </div>
      <div class="nv-foot">
        <button class="btn small" data-act="reset-native-args" data-nav ${n.launch_args_overridden || n.build_args_overridden ? "" : "disabled"}>Reset</button>
        <button class="btn small primary" data-act="save-native-args" data-nav>Save</button>
      </div>
      </div>`;
  }
  async function nativeUpdate(r, msg) {
    if (!r.ok) { if (r.error !== "cancelled") toast(r.error, "error", 8000); return; }
    if (r.native) S.native[r.native.game_id] = r.native;
    if (document.activeElement && $("#dNative").contains(document.activeElement)) document.activeElement.blur();
    renderNative();
    if (msg) toast(msg, "success");
    await refresh();
    loadSetup();
  }
  async function saveNativeArgs() {
    const id = S.drawer;
    await nativeUpdate(await call("set_native_config", id, { launch_args: $("#nLaunch").value, build_args: $("#nBuild").value }), "Native arguments saved.");
  }
  async function onNativeClick(e) {
    const b = e.target.closest("button[data-act]");
    if (!b) return;
    if (await onInstallClick(b)) return;
    const id = S.drawer;
    switch (b.dataset.act) {
      case "pick-native": await nativeUpdate(await call("pick_native_file", id, b.dataset.field), b.dataset.field === "executable_path" ? "Native port set." : "Build tool set."); break;
      case "clear-native": await nativeUpdate(await call("set_native_config", id, { [b.dataset.field]: null }), "Cleared."); break;
      case "save-native-args": await saveNativeArgs(); break;
      case "reveal-file": { const r = await call("reveal_game_file", id); if (!r.ok) toast(r.error, "error"); else toast("Your file is selected in Explorer. Pick that same file when the port asks.", "info", 7000); break; }
      case "reset-native-args": await nativeUpdate(await call("set_native_config", id, { launch_args: null, build_args: null }), "Arguments reset to the defaults."); break;
    }
  }

  function modalItems(root) {
    return $$(`${root} [data-mnav]`).filter((el) => !el.disabled && el.offsetParent !== null);
  }
  function focusIn(root, i) {
    const items = modalItems(root);
    if (!items.length) return 0;
    const idx = (i + items.length) % items.length;
    $$(`${root} .focused`).forEach((e) => e.classList.remove("focused"));
    items[idx].classList.add("focused");
    items[idx].focus({ preventScroll: true });
    items[idx].scrollIntoView({ block: "nearest" });
    return idx;
  }

  // --------------------------------------------------------------- controllers
  // Off-brand pads: Python reads them with SDL (pygame) and runs the mapping wizard;
  // this window lists pads and shows the current prompt.
  async function openPads() {
    const r = await call("controllers_open");
    if (!r.ok) { toast(r.error || "Controller setup isn't available.", "error", 8000); return; }
    S.pads.sig = "";
    $("#pads").classList.remove("hidden");
    renderPads(r);
    S.padFocus = focusModalItem("#pads", "[data-pnav]", 0);
    clearInterval(S.pads.timer);
    S.pads.timer = setInterval(async () => { const p = await call("controllers_poll"); if (p.ok) renderPads(p); }, 120);
  }
  function closePads() {
    clearInterval(S.pads.timer);
    S.pads.timer = null;
    S.pads.wizard = null;
    call("controllers_cancel").then(() => call("controllers_close"));
    $("#pads").classList.add("hidden");
    focusCard();
  }
  function padPill(d) {
    if (d.mapped) return `<span class="pill found">Mapped</span>`;
    if (d.standard) return `<span class="pill found">Works already</span>`;
    return `<span class="pill unset">Not mapped</span>`;
  }
  function renderPads(r) {
    const wiz = r.wizard;
    S.pads.wizard = wiz;
    if (r.result && r.result.message && r.result.message !== S.pads.lastResult) {
      S.pads.lastResult = r.result.message;
      if (r.result.message !== "Cancelled.") toast(r.result.message, r.result.ok ? "success" : "error", 7000);
    }
    if (!r.result) S.pads.lastResult = "";
    const sig = JSON.stringify([r.devices, r.saved, wiz, r.error, r.windows_sees]);
    if (sig === S.pads.sig) return;
    S.pads.sig = sig;
    $("#padWiz").classList.toggle("hidden", !wiz);
    $("#padList").classList.toggle("hidden", !!wiz);
    $("#padActions").classList.toggle("hidden", !!wiz);
    if (wiz) {
      $("#pwDev").textContent = wiz.device;
      $("#pwPrompt").textContent = wiz.phase === "settle" ? "Hands off the controller…" : wiz.phase === "release" ? "Let go…" : wiz.prompt;
      $("#pwStep").textContent = `Step ${wiz.step} of ${wiz.total} · Enter skips a button your pad doesn't have`;
      return;
    }
    const rows = [];
    if (r.error) rows.push(`<p class="muted">${esc(r.error)}</p>`);
    for (const d of r.devices || []) {
      rows.push(`<div class="pad-row"><div class="pad-name"><b>${esc(d.name)}</b><small>${d.buttons} buttons · ${d.axes} axes · ${d.hats} hats</small></div>${padPill(d)}
        <button class="btn small${d.mapped || d.standard ? "" : " primary"}" data-pnav data-act="map" data-id="${d.id}">${d.mapped ? "Map again" : "Map"}</button>
        ${d.mapped ? `<button class="btn small" data-pnav data-act="forget" data-guid="${esc(d.guid)}">Forget</button>` : ""}</div>`);
    }
    if (!(r.devices || []).length && !r.error) {
      const w = r.windows_sees;
      rows.push(`<p class="muted">${w > 0
        ? `Windows sees ${w} controller${w > 1 ? "s" : ""}, but CoinBlock Launcher can't read ${w > 1 ? "them" : "it"} yet. Unplug it and plug it back in with this window open; if it still doesn't show, close CoinBlock Launcher and start it again.`
        : w === 0
          ? "Windows doesn't see a controller either. Try another USB port on the PC itself (not a hub or the front panel), then check it moves in Windows' Set up USB game controllers (Win+R, joy.cpl)."
          : "No controller found. Plug it in; it shows up here by itself."}</p>`);
    }
    for (const s2 of r.saved || []) {
      rows.push(`<div class="pad-row"><div class="pad-name"><b>${esc(s2.name)}</b><small>Not connected</small></div><span class="pill found">Mapped</span>
        <button class="btn small" data-pnav data-act="forget" data-guid="${esc(s2.guid)}">Forget</button></div>`);
    }
    $("#padList").innerHTML = rows.join("");
    S.padFocus = focusModalItem("#pads", "[data-pnav]", Math.min(S.padFocus || 0, 99));
  }
  async function onPadClick(e) {
    const b = e.target.closest("button[data-act]");
    if (!b) return;
    if (b.dataset.act === "map") await call("controllers_map", Number(b.dataset.id));
    else if (b.dataset.act === "forget") { const r = await call("controllers_forget", b.dataset.guid); if (r.ok) renderPads(r); }
  }

  // --------------------------------------------------------------- keyboard / gamepad
  function gridColumns() {
    const cards = $$("#grid .card");
    if (cards.length < 2) return 1;
    const top = cards[0].offsetTop;
    let n = 0;
    for (const c of cards) { if (c.offsetTop === top) n++; else break; }
    return Math.max(1, n);
  }
  function markFocus() {
    $$("#grid .card").forEach((c, i) => { c.classList.toggle("focused", i === S.focus); c.tabIndex = i === S.focus ? 0 : -1; });
  }
  function bumpCard(card) {
    if (!card || !card.classList.contains("locked")) return;
    card.classList.remove("bump"); void card.offsetWidth; card.classList.add("bump");
    setTimeout(() => card.classList.remove("bump"), 400);
  }
  function focusCard() {
    const cards = $$("#grid .card");
    cards.forEach((c, i) => { c.classList.toggle("focused", i === S.focus); c.tabIndex = i === S.focus ? 0 : -1; });
    const c = cards[S.focus];
    if (c) { c.focus({ preventScroll: true }); c.scrollIntoView({ block: "nearest", behavior: "smooth" }); }
  }
  function moveGrid(dx, dy) {
    const n = filtered().length;
    if (!n) return;
    const cols = gridColumns();
    let i = S.focus + dx + dy * cols;
    i = Math.max(0, Math.min(n - 1, i));
    const moved = i !== S.focus;
    S.focus = i;
    document.body.classList.add("nav-on");
    focusCard();
    if (moved) { const c = $$("#grid .card")[i]; S.lastBump = c && c.dataset.id; bumpCard(c); }
  }
  function tabStep(d) {
    const i = TABS.findIndex((t) => t.id === S.era);
    setEra(TABS[(i + d + TABS.length) % TABS.length].id);
    focusCard();
  }
  function currentId() { const g = filtered()[S.focus]; return g && g.id; }

  // action names are shared by keyboard and gamepad
  function act(action) {
    if (!$("#playing").classList.contains("hidden")) return;
    const settingsOpen = !$("#settings").classList.contains("hidden");
    const keysOpen = !$("#keysPrompt").classList.contains("hidden");
    if (!$("#portWarn").classList.contains("hidden")) {
      if (action === "back") $("#pwnCancel").click();
      else if (["left", "up"].includes(action)) S.pwFocus = focusModalItem("#portWarn", "[data-pwnav]", (S.pwFocus || 0) - 1);
      else if (["right", "down"].includes(action)) S.pwFocus = focusModalItem("#portWarn", "[data-pwnav]", (S.pwFocus || 0) + 1);
      else if (action === "confirm") activate(document.activeElement);
      return;
    }
    if (!$("#notes").classList.contains("hidden")) {
      if (action === "back") closeNotes();
      else if (["left", "up"].includes(action)) S.ntFocus = focusModalItem("#notes", "[data-ntnav]", (S.ntFocus || 0) - 1);
      else if (["right", "down"].includes(action)) S.ntFocus = focusModalItem("#notes", "[data-ntnav]", (S.ntFocus || 0) + 1);
      else if (action === "confirm") activate(document.activeElement);
      return;
    }
    if (!$("#pads").classList.contains("hidden")) {
      if (S.pads.wizard) {
        // the pad being mapped also drives the UI: only the keyboard steers here
        if (action === "back") call("controllers_cancel");
        else if (action === "confirm") call("controllers_skip");
        return;
      }
      if (action === "back") closePads();
      else if (action === "up" || action === "left") S.padFocus = focusModalItem("#pads", "[data-pnav]", (S.padFocus || 0) - 1);
      else if (action === "down" || action === "right") S.padFocus = focusModalItem("#pads", "[data-pnav]", (S.padFocus || 0) + 1);
      else if (action === "confirm") activate(document.activeElement);
      return;
    }
    if (!$("#finder").classList.contains("hidden")) {
      if (action === "back") closeFinder();
      else if (action === "up" || action === "left") S.finderFocus = focusModalItem("#finder", "[data-fnav]", (S.finderFocus || 0) - 1);
      else if (action === "down" || action === "right") S.finderFocus = focusModalItem("#finder", "[data-fnav]", (S.finderFocus || 0) + 1);
      else if (action === "confirm") activate(document.activeElement);
      return;
    }
    const wizardOpen = !$("#wizard").classList.contains("hidden");
    const setupOpen = !$("#setup").classList.contains("hidden");
    if (wizardOpen || setupOpen) {
      const root = wizardOpen ? "#wizard" : "#setup";
      if (action === "back" || (action === "settings" && setupOpen)) {
        if (setupOpen) closeSetup();
        else if (S.wizardStep > 1) wizardGo(S.wizardStep === 4 ? 1 : S.wizardStep - 1);
        else finishWizard(true);
      }
      else if (action === "up" || action === "left") S.modalFocus = focusIn(root, S.modalFocus - 1);
      else if (action === "down" || action === "right") S.modalFocus = focusIn(root, S.modalFocus + 1);
      else if (action === "confirm") activate(document.activeElement);
      return;
    }
    if (!$("#communityPrompt").classList.contains("hidden")) {
      if (action === "back") $("#cpNo").click();
      else if (["left", "right", "up", "down"].includes(action)) S.cpFocus = focusModalItem("#communityPrompt", "[data-knav]", (S.cpFocus || 0) + 1);
      else if (action === "confirm") document.activeElement && document.activeElement.click();
      return;
    }
    if (keysOpen) {
      if (action === "back") $("#kpLater").click();
      else if (action === "left" || action === "right" || action === "up" || action === "down") S.kpFocus = focusModalItem("#keysPrompt", "[data-knav]", (S.kpFocus || 0) + 1);
      else if (action === "confirm") document.activeElement && document.activeElement.click();
      return;
    }
    if (settingsOpen) {
      if (action === "back" || action === "settings") closeSettings();
      else if (action === "up" || action === "left") S.settingsFocus = focusModalItem("#settings", "[data-snav]", (S.settingsFocus || 0) - 1);
      else if (action === "down" || action === "right") S.settingsFocus = focusModalItem("#settings", "[data-snav]", (S.settingsFocus || 0) + 1);
      else if (action === "confirm") activate(document.activeElement);
      return;
    }
    if (S.drawer) {
      if (action === "back") closeDrawer();
      else if (action === "up" || action === "left") focusDrawerItem(S.drawerFocus - 1);
      else if (action === "down" || action === "right") focusDrawerItem(S.drawerFocus + 1);
      else if (action === "confirm") activate(document.activeElement);
      else if (action === "play") play(S.drawer);
      else if (action === "link") linkFile(S.drawer);
      else if (action === "mode") cycleMode(S.drawer);
      return;
    }
    const id = currentId();
    switch (action) {
      case "left": moveGrid(-1, 0); break;
      case "right": moveGrid(1, 0); break;
      case "up": moveGrid(0, -1); break;
      case "down": moveGrid(0, 1); break;
      case "confirm": if (id) openDrawer(id); break;
      case "play": if (id) play(id); break;
      case "link": if (id) linkFile(id); break;
      case "mode": if (id) cycleMode(id); break;
      case "tabPrev": tabStep(-1); break;
      case "tabNext": tabStep(1); break;
      case "filterInstalled": cycleFilter("installed"); break;
      case "filterConsole": cycleFilter("console"); break;
      case "settings": openSettings(); break;
      case "back":
        if (S.query) { S.query = ""; $("#search").value = ""; renderGrid(); focusCard(); }
        else if (filtersOn()) { S.filters = Object.assign({}, FILTER_DEFAULTS); saveFilters(); renderFilters(); renderGrid(); focusCard(); }
        break;
    }
  }
  function activate(el) {
    if (!el) return;
    if (el.classList && el.classList.contains("txt")) { el.focus(); return; }
    if (el.type === "checkbox") { el.checked = !el.checked; el.dispatchEvent(new Event("change", { bubbles: true })); }
    else if (el.tagName === "SELECT") { el.selectedIndex = (el.selectedIndex + 1) % el.options.length; el.dispatchEvent(new Event("change", { bubbles: true })); }
    else el.click();
  }

  function onKey(e) {
    const ae = document.activeElement;
    if (ae && ae.classList && ae.classList.contains("txt")) {
      // typing in an argument box: only Esc leaves it (Enter is handled by the box itself)
      if (e.key === "Escape") { e.preventDefault(); ae.blur(); ae.classList.add("focused"); }
      return;
    }
    const inSearch = document.activeElement === $("#search");
    if (inSearch) {
      if (e.key === "Escape" || e.key === "ArrowDown" || e.key === "Enter") { e.preventDefault(); $("#search").blur(); S.focus = 0; focusCard(); }
      return;
    }
    const map = {
      ArrowLeft: "left", ArrowRight: "right", ArrowUp: "up", ArrowDown: "down",
      a: "left", d: "right", w: "up", s: null,
      Enter: "confirm", " ": "confirm", Escape: "back", Backspace: "back",
      p: "play", l: "link", m: "mode", q: "tabPrev", e: "tabNext", o: "settings",
    };
    if (e.key === "/" ) { e.preventDefault(); $("#search").focus(); return; }
    const noModal = !S.drawer && $$(".modal").every((m) => m.classList.contains("hidden"));
    if (noModal && (e.key === "t" || e.key === "T")) { e.preventDefault(); toggleTheme(); return; }
    if (noModal && (e.key === "i" || e.key === "I")) { e.preventDefault(); cycleFilter("installed"); return; }
    if (noModal && (e.key === "c" || e.key === "C")) { e.preventDefault(); cycleFilter("console"); return; }
    if ((e.key === "f" || e.key === "F") && $("#finder").classList.contains("hidden") && !S.drawer) { e.preventDefault(); openFinder(); return; }
    if (e.key === "s" || e.key === "S") { e.preventDefault(); act(S.drawer ? "down" : "settings"); return; }
    const action = map[e.key] !== undefined ? map[e.key] : map[e.key.toLowerCase()];
    if (!action) return;
    const tag = document.activeElement && document.activeElement.tagName;
    if (action === "confirm" && (tag === "BUTTON" || tag === "INPUT" || tag === "SELECT") && (S.drawer || !$("#settings").classList.contains("hidden"))) {
      // native activation handles it for buttons; we handle checkboxes/selects
      if (tag === "BUTTON") return;
    }
    e.preventDefault();
    act(action);
  }

  // Standard gamepad mapping (XInput via WebView2): 0=A 1=B 2=X 3=Y 4=LB 5=RB 9=Start 12-15=D-pad
  const PAD = { 0: "confirm", 1: "back", 2: "link", 3: "mode", 4: "tabPrev", 5: "tabNext", 6: "filterInstalled", 7: "filterConsole", 9: "settings", 8: "play", 12: "up", 13: "down", 14: "left", 15: "right" };
  const padPrev = {};
  let lastAxis = 0;
  function pollGamepads() {
    const pads = navigator.getGamepads ? Array.from(navigator.getGamepads()).filter(Boolean) : [];
    $("#padStatus").textContent = pads.length ? `🎮 ${pads.length} controller${pads.length > 1 ? "s" : ""}` : "";
    const now = performance.now();
    for (const p of pads) {
      const prev = padPrev[p.index] || [];
      p.buttons.forEach((b, i) => {
        const pressed = b.pressed || b.value > 0.5;
        if (pressed && !prev[i] && PAD[i] && !S.pads.wizard) act(PAD[i]);
        prev[i] = pressed;
      });
      padPrev[p.index] = prev;
      let ax = p.axes[0] || 0, ay = p.axes[1] || 0;
      // Off-brand pads (no "standard" mapping) report their D-pad as one hat axis, usually
      // axis 9 on Windows: up -1, right about -0.43, down about 0.14, left about 0.71, idle > 1.
      if (p.mapping !== "standard" && p.axes.length > 9 && Math.abs(ax) < 0.6 && Math.abs(ay) < 0.6) {
        const h = p.axes[9];
        if (h >= -1.05 && h <= 1.05) {
          const dir = Math.round((h + 1) / (2 / 7));  // 0 up, 1 up-right, 2 right, ... 7 up-left
          if (dir === 0) ay = -1; else if (dir === 2) ax = 1; else if (dir === 4) ay = 1; else if (dir === 6) ax = -1;
        }
      }
      if (now - lastAxis > 180 && !S.pads.wizard) {
        if (ax < -0.6) { act("left"); lastAxis = now; }
        else if (ax > 0.6) { act("right"); lastAxis = now; }
        else if (ay < -0.6) { act("up"); lastAxis = now; }
        else if (ay > 0.6) { act("down"); lastAxis = now; }
      }
    }
    requestAnimationFrame(pollGamepads);
  }

  // --------------------------------------------------------------- utils
  function toast(msg, kind, ms) {
    const t = document.createElement("div");
    t.className = "toast" + (kind ? " " + kind : "");
    t.textContent = msg;
    $("#toasts").appendChild(t);
    setTimeout(() => t.remove(), ms || 3500);
    while ($("#toasts").children.length > 4) $("#toasts").firstChild.remove();
  }
  function esc(s) { return String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]); }
  function fmtBytes(n) {
    if (!n) return "0 B";
    const u = ["B", "KB", "MB", "GB", "TB"]; let i = 0;
    while (n >= 1024 && i < u.length - 1) { n /= 1024; i++; }
    return n.toFixed(i ? 1 : 0) + " " + u[i];
  }

  window.CoinBlock = { onEvent, refresh, _state: S, _act: act };
  boot();
})();

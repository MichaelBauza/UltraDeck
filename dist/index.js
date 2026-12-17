const manifest = {"name":"UltraMax"};
const API_VERSION = 3;
const internalAPIConnection = window.__DECKY_SECRET_INTERNALS_DO_NOT_USE_OR_YOU_WILL_BE_FIRED_deckyLoaderAPIInit;
if (!internalAPIConnection) {
    throw new Error('[@decky/api]: Failed to connect to the loader as as the loader API was not initialized. This is likely a bug in Decky Loader.');
}
let api;
try {
    api = internalAPIConnection.connect(API_VERSION, manifest.name);
}
catch {
    api = internalAPIConnection.connect(1, manifest.name);
    console.warn(`[@decky/api] Requested API version ${API_VERSION} but the running loader only supports version 1. Some features may not work.`);
}
if (api._version != API_VERSION) {
    console.warn(`[@decky/api] Requested API version ${API_VERSION} but the running loader only supports version ${api._version}. Some features may not work.`);
}
const callable = api.callable;
const addEventListener = api.addEventListener;
const removeEventListener = api.removeEventListener;
const routerHook = api.routerHook;
const toaster = api.toaster;
const definePlugin = (fn) => {
    return (...args) => {
        return fn(...args);
    };
};

var DefaultContext = {
  color: undefined,
  size: undefined,
  className: undefined,
  style: undefined,
  attr: undefined
};
var IconContext = SP_REACT.createContext && /*#__PURE__*/SP_REACT.createContext(DefaultContext);

var _excluded = ["attr", "size", "title"];
function _objectWithoutProperties(e, t) { if (null == e) return {}; var o, r, i = _objectWithoutPropertiesLoose(e, t); if (Object.getOwnPropertySymbols) { var n = Object.getOwnPropertySymbols(e); for (r = 0; r < n.length; r++) o = n[r], -1 === t.indexOf(o) && {}.propertyIsEnumerable.call(e, o) && (i[o] = e[o]); } return i; }
function _objectWithoutPropertiesLoose(r, e) { if (null == r) return {}; var t = {}; for (var n in r) if ({}.hasOwnProperty.call(r, n)) { if (-1 !== e.indexOf(n)) continue; t[n] = r[n]; } return t; }
function _extends() { return _extends = Object.assign ? Object.assign.bind() : function (n) { for (var e = 1; e < arguments.length; e++) { var t = arguments[e]; for (var r in t) ({}).hasOwnProperty.call(t, r) && (n[r] = t[r]); } return n; }, _extends.apply(null, arguments); }
function ownKeys(e, r) { var t = Object.keys(e); if (Object.getOwnPropertySymbols) { var o = Object.getOwnPropertySymbols(e); r && (o = o.filter(function (r) { return Object.getOwnPropertyDescriptor(e, r).enumerable; })), t.push.apply(t, o); } return t; }
function _objectSpread(e) { for (var r = 1; r < arguments.length; r++) { var t = null != arguments[r] ? arguments[r] : {}; r % 2 ? ownKeys(Object(t), true).forEach(function (r) { _defineProperty(e, r, t[r]); }) : Object.getOwnPropertyDescriptors ? Object.defineProperties(e, Object.getOwnPropertyDescriptors(t)) : ownKeys(Object(t)).forEach(function (r) { Object.defineProperty(e, r, Object.getOwnPropertyDescriptor(t, r)); }); } return e; }
function _defineProperty(e, r, t) { return (r = _toPropertyKey(r)) in e ? Object.defineProperty(e, r, { value: t, enumerable: true, configurable: true, writable: true }) : e[r] = t, e; }
function _toPropertyKey(t) { var i = _toPrimitive(t, "string"); return "symbol" == typeof i ? i : i + ""; }
function _toPrimitive(t, r) { if ("object" != typeof t || !t) return t; var e = t[Symbol.toPrimitive]; if (void 0 !== e) { var i = e.call(t, r); if ("object" != typeof i) return i; throw new TypeError("@@toPrimitive must return a primitive value."); } return ("string" === r ? String : Number)(t); }
function Tree2Element(tree) {
  return tree && tree.map((node, i) => /*#__PURE__*/SP_REACT.createElement(node.tag, _objectSpread({
    key: i
  }, node.attr), Tree2Element(node.child)));
}
function GenIcon(data) {
  return props => /*#__PURE__*/SP_REACT.createElement(IconBase, _extends({
    attr: _objectSpread({}, data.attr)
  }, props), Tree2Element(data.child));
}
function IconBase(props) {
  var elem = conf => {
    var attr = props.attr,
      size = props.size,
      title = props.title,
      svgProps = _objectWithoutProperties(props, _excluded);
    var computedSize = size || conf.size || "1em";
    var className;
    if (conf.className) className = conf.className;
    if (props.className) className = (className ? className + " " : "") + props.className;
    return /*#__PURE__*/SP_REACT.createElement("svg", _extends({
      stroke: "currentColor",
      fill: "currentColor",
      strokeWidth: "0"
    }, conf.attr, attr, svgProps, {
      className: className,
      style: _objectSpread(_objectSpread({
        color: props.color || conf.color
      }, conf.style), props.style),
      height: computedSize,
      width: computedSize,
      xmlns: "http://www.w3.org/2000/svg"
    }), title && /*#__PURE__*/SP_REACT.createElement("title", null, title), props.children);
  };
  return IconContext !== undefined ? /*#__PURE__*/SP_REACT.createElement(IconContext.Consumer, null, conf => elem(conf)) : elem(DefaultContext);
}

// THIS FILE IS AUTO GENERATED
function FaBolt (props) {
  return GenIcon({"attr":{"viewBox":"0 0 320 512"},"child":[{"tag":"path","attr":{"d":"M296 160H180.6l42.6-129.8C227.2 15 215.7 0 200 0H56C44 0 33.8 8.9 32.2 20.8l-32 240C-1.7 275.2 9.5 288 24 288h118.7L96.6 482.5c-3.6 15.2 8 29.5 23.3 29.5 8.4 0 16.4-4.4 20.8-12l176-304c9.3-15.9-2.2-36-20.7-36z"},"child":[]}]})(props);
}

const getState = callable("get_state");
const setEnabled = callable("set_enabled");
const setDefaultMode = callable("set_default_mode");
const setGameMode = callable("set_game_mode");
const setRunningApp = callable("set_running_app");
const revertNow = callable("revert_now");
const getMetrics = callable("get_metrics");
const getLogs = callable("get_logs");
const readLog = callable("read_log");
const clearLogs = callable("clear_logs");
const openLogFolder = callable("open_log_folder");
const logFrontendError = callable("log_frontend_error");
const LOGS_ROUTE = "/ultramax-logs";
class ErrorBoundary extends SP_REACT.Component {
    constructor() {
        super(...arguments);
        this.state = { err: null };
    }
    static getDerivedStateFromError(e) {
        return { err: String(e?.message ?? e) };
    }
    componentDidCatch(e, info) {
        logFrontendError(this.props.where, `${e?.stack ?? e}\n${info?.componentStack ?? ""}`).catch(() => { });
    }
    render() {
        if (this.state.err)
            return (SP_JSX.jsxs("div", { style: { padding: 12, color: "#ff6b6b", fontSize: 12 }, children: ["UltraMax hit an error in the ", this.props.where, " and saved it to the error log. Tuning is unaffected.", SP_JSX.jsx("br", {}), this.state.err] }));
        return this.props.children;
    }
}
function fmtSize(n) {
    return n < 1024 ? `${n} B` : n < 1048576 ? `${(n / 1024).toFixed(1)} KB` : `${(n / 1048576).toFixed(1)} MB`;
}
function LogsPage() {
    const [list, setList] = SP_REACT.useState(null);
    const [sel, setSel] = SP_REACT.useState("errors.log");
    const [text, setText] = SP_REACT.useState("");
    const [truncated, setTruncated] = SP_REACT.useState(false);
    const refresh = async () => {
        const l = await getLogs();
        setList(l);
        const name = l.files.find((x) => x.name === sel) ? sel : l.files[0]?.name;
        if (name) {
            const r = await readLog(name);
            setSel(name);
            setText(r.text || "(empty: no errors logged)");
            setTruncated(r.truncated);
        }
        else {
            setText("(no log files yet)");
        }
    };
    SP_REACT.useEffect(() => {
        refresh();
    }, []);
    const open = async (name) => {
        setSel(name);
        const r = await readLog(name);
        setText(r.text || "(empty: no errors logged)");
        setTruncated(r.truncated);
    };
    return (SP_JSX.jsxs("div", { style: { marginTop: 40, padding: "12px 16px", height: "calc(100% - 60px)", display: "flex", flexDirection: "column", color: "white" }, children: [SP_JSX.jsx("div", { style: { fontSize: 22, fontWeight: 600 }, children: "UltraMax error & crash logs" }), SP_JSX.jsxs("div", { style: { fontSize: 12, color: "#8b929a", margin: "4px 0 8px" }, children: ["Folder: ", list?.folder ?? "…", list && !list.desktop ? "  (to browse it as files, open this folder in Dolphin in Desktop Mode, or use the UltraMax Logs icon on the desktop)" : ""] }), SP_JSX.jsxs(DFL.Focusable, { style: { display: "flex", gap: 8, marginBottom: 8 }, "flow-children": "horizontal", children: [SP_JSX.jsx(DFL.DialogButton, { style: { width: 140, minWidth: 0 }, onClick: refresh, children: "Refresh" }), SP_JSX.jsx(DFL.DialogButton, { style: { width: 140, minWidth: 0 }, onClick: async () => {
                            await clearLogs();
                            refresh();
                        }, children: "Clear logs" }), list?.desktop ? (SP_JSX.jsx(DFL.DialogButton, { style: { width: 180, minWidth: 0 }, onClick: () => openLogFolder(), children: "Open folder" })) : null] }), SP_JSX.jsxs("div", { style: { display: "flex", gap: 12, flex: 1, minHeight: 0 }, children: [SP_JSX.jsx(DFL.Focusable, { style: { width: 300, overflowY: "auto" }, "flow-children": "vertical", children: (list?.files ?? []).map((f) => (SP_JSX.jsxs(DFL.Focusable, { onActivate: () => open(f.name), onClick: () => open(f.name), style: {
                                padding: "6px 8px",
                                marginBottom: 4,
                                borderRadius: 4,
                                background: f.name === sel ? "#3d4450" : "#23262e",
                                fontSize: 13,
                            }, children: [SP_JSX.jsx("div", { style: { color: f.name.startsWith("crash-") ? "#ffb84d" : "white" }, children: f.name }), SP_JSX.jsxs("div", { style: { fontSize: 11, color: "#8b929a" }, children: [new Date(f.mtime * 1000).toLocaleString(), " \u00B7 ", fmtSize(f.size)] })] }, f.name))) }), SP_JSX.jsxs(DFL.Focusable, { style: { flex: 1, overflowY: "auto", background: "#0e141b", borderRadius: 4, padding: 8 }, onActivate: () => { }, children: [truncated ? SP_JSX.jsx("div", { style: { color: "#ffb84d", fontSize: 11 }, children: "Showing the last 200 KB of this file." }) : null, SP_JSX.jsx("pre", { style: { margin: 0, fontSize: 11, whiteSpace: "pre-wrap", wordBreak: "break-word" }, children: text })] })] })] }));
}
function currentApp() {
    const app = DFL.Router.MainRunningApp;
    if (!app)
        return { id: 0, name: "" };
    return { id: Number(app.appid) || 0, name: app.display_name || "" };
}
async function reportRunningApp() {
    const a = currentApp();
    await setRunningApp(a.id, a.name);
}
// ---------------------------------------------------------------- formatting
const f = (v, digits = 0, unit = "") => v === null || v === undefined || Number.isNaN(v) ? "–" : `${Number(v).toFixed(digits)}${unit}`;
const gb = (mb) => (mb == null ? "–" : (mb / 1024).toFixed(1));
function tempColor(t) {
    if (t == null)
        return undefined;
    if (t >= 90)
        return "#ff6b6b";
    if (t >= 80)
        return "#ffb84d";
    return undefined;
}
function StatGrid({ rows }) {
    return (SP_JSX.jsx("div", { style: { display: "grid", gridTemplateColumns: "auto 1fr", columnGap: 10, rowGap: 3, fontSize: 13, width: "100%" }, children: rows.map(([k, v, color]) => (SP_JSX.jsxs(SP_REACT.Fragment, { children: [SP_JSX.jsx("div", { style: { color: "#8b929a" }, children: k }), SP_JSX.jsx("div", { style: { textAlign: "right", color: color ?? "white", fontVariantNumeric: "tabular-nums" }, children: v })] }, k))) }));
}
function Sub({ title }) {
    return SP_JSX.jsx("div", { style: { fontSize: 11, letterSpacing: 1, color: "#59bf40", marginTop: 6, textTransform: "uppercase" }, children: title });
}
// ---------------------------------------------------------------- panel
function Content() {
    const [st, setSt] = SP_REACT.useState(null);
    const [m, setM] = SP_REACT.useState(null);
    const [showTweaks, setShowTweaks] = SP_REACT.useState(false);
    SP_REACT.useEffect(() => {
        reportRunningApp().then(() => getState().then(setSt));
        let alive = true;
        const tick = async () => {
            try {
                const data = await getMetrics();
                if (alive)
                    setM(data);
            }
            catch (e) {
                /* backend restarting */
            }
        };
        tick();
        const t = setInterval(tick, 1000);
        const s = setInterval(() => getState().then((x) => alive && setSt(x)), 5000);
        return () => {
            alive = false;
            clearInterval(t);
            clearInterval(s);
        };
    }, []);
    if (!st)
        return SP_JSX.jsx(DFL.PanelSection, { title: "UltraMax", children: "Loading\u2026" });
    const presetOpts = st.presets.map((p) => ({ data: p.id, label: p.label }));
    const gameOpts = [{ data: "default", label: "Use default" }, ...presetOpts];
    const modeLabel = st.presets.find((p) => p.id === st.active_mode)?.label ?? st.active_mode;
    const update = (p) => p.then((x) => {
        setSt(x);
        if (x.errors?.length)
            toaster.toast({ title: "UltraMax", body: x.errors.join("; ") });
    });
    return (SP_JSX.jsxs(SP_JSX.Fragment, { children: [SP_JSX.jsxs(DFL.PanelSection, { title: "Boost", children: [SP_JSX.jsx(DFL.PanelSectionRow, { children: SP_JSX.jsx(DFL.ToggleField, { label: "UltraMax", description: st.enabled ? (st.app_id ? `Active: ${modeLabel}` : "Armed. Applies when a game starts.") : "Off. Deck is at stock settings.", checked: st.enabled, onChange: (v) => update(setEnabled(v)) }) }), SP_JSX.jsx(DFL.PanelSectionRow, { children: SP_JSX.jsx(DFL.DropdownItem, { label: "Default mode", rgOptions: presetOpts.filter((o) => o.data !== "off"), selectedOption: st.default_mode, onChange: (o) => update(setDefaultMode(o.data)) }) }), st.app_id ? (SP_JSX.jsx(DFL.PanelSectionRow, { children: SP_JSX.jsx(DFL.DropdownItem, { label: `This game${st.app_name ? `: ${st.app_name}` : ""}`, rgOptions: gameOpts, selectedOption: st.game_mode, onChange: (o) => update(setGameMode(o.data)) }) })) : null, m?.safety ? (SP_JSX.jsx(DFL.PanelSectionRow, { children: SP_JSX.jsxs(DFL.Focusable, { style: { width: "100%" }, children: [SP_JSX.jsx(Sub, { title: "Safety" }), SP_JSX.jsx(StatGrid, { rows: [
                                        [
                                            "Thermal guard",
                                            m.safety.level === "ok"
                                                ? "OK"
                                                : m.safety.level === "soft"
                                                    ? "Warm: limited to Smooth"
                                                    : `Stock lockout${m.safety.lockout_s ? ` (${Math.ceil(m.safety.lockout_s / 60)} min)` : ""}`,
                                            m.safety.level === "ok" ? "#59bf40" : m.safety.level === "soft" ? "#ffb84d" : "#ff6b6b",
                                        ],
                                        ["APU / battery temp", `${f(m.safety.apu_c, 0, " °C")} / ${f(m.safety.bat_c, 0, " °C")}`],
                                        ["Guardian process", m.safety.guardian ? "running" : "not running", m.safety.guardian ? undefined : "#ffb84d"],
                                    ] }), m.safety.reason ? SP_JSX.jsx("div", { style: { fontSize: 11, color: "#8b929a", marginTop: 3 }, children: m.safety.reason }) : null] }) })) : null, m?.auto ? (SP_JSX.jsx(DFL.PanelSectionRow, { children: SP_JSX.jsxs(DFL.Focusable, { style: { width: "100%" }, children: [SP_JSX.jsx(Sub, { title: "Auto controller" }), SP_JSX.jsx(StatGrid, { rows: [
                                        ["Game is", m.auto.bound],
                                        ["CPU cap", `${m.auto.cpu_cap_mhz} / ${m.auto.cpu_max_mhz} MHz`],
                                        ["GPU pinned", m.auto.gpu_pinned ? "yes (stock max)" : "no (auto)"],
                                    ] }), SP_JSX.jsx("div", { style: { fontSize: 11, color: "#8b929a", marginTop: 3 }, children: m.auto.last_action })] }) })) : null, SP_JSX.jsx(DFL.PanelSectionRow, { children: SP_JSX.jsx(DFL.ButtonItem, { layout: "below", onClick: () => setShowTweaks(!showTweaks), children: showTweaks ? "Hide tweak details" : "Show tweak details" }) }), showTweaks && (SP_JSX.jsx(DFL.PanelSectionRow, { children: SP_JSX.jsx(DFL.Focusable, { style: { fontSize: 12 }, children: st.tweaks.map((t) => (SP_JSX.jsxs("div", { style: { marginBottom: 6 }, children: [SP_JSX.jsxs("div", { style: { color: t.applied ? "#59bf40" : t.available ? "white" : "#8b929a" }, children: [t.applied ? "● " : "○ ", t.label, " ", t.detail && `(${t.detail})`, " ", !t.available && "(not supported here)"] }), SP_JSX.jsx("div", { style: { color: "#8b929a" }, children: t.desc })] }, t.id))) }) })), SP_JSX.jsx(DFL.PanelSectionRow, { children: SP_JSX.jsx(DFL.ButtonItem, { layout: "below", onClick: () => update(revertNow()), children: "Revert everything to stock" }) }), SP_JSX.jsx(DFL.PanelSectionRow, { children: SP_JSX.jsx(DFL.ButtonItem, { layout: "below", onClick: () => {
                                DFL.Navigation.CloseSideMenus();
                                DFL.Navigation.Navigate(LOGS_ROUTE);
                            }, children: "Open error & crash logs" }) })] }), SP_JSX.jsx(DFL.PanelSection, { title: "Live stats", children: SP_JSX.jsx(DFL.PanelSectionRow, { children: SP_JSX.jsx(DFL.Focusable, { style: { width: "100%" }, children: m ? (SP_JSX.jsxs(SP_JSX.Fragment, { children: [SP_JSX.jsx(Sub, { title: "Frame rate" }), SP_JSX.jsx(StatGrid, { rows: st.app_id
                                        ? m.fps_available === false
                                            ? [["FPS", "unavailable"]]
                                            : [
                                                ["FPS (1 s avg)", f(m.fps, 0)],
                                                ["1% low (10 s)", f(m.fps_low1, 0)],
                                                ["Frametime", f(m.frametime_ms, 1, " ms")],
                                            ]
                                        : [["FPS", "no game running"]] }), SP_JSX.jsx(Sub, { title: "CPU" }), SP_JSX.jsx(StatGrid, { rows: [
                                        ["Load", f(m.cpu_load, 0, "%")],
                                        ["Clock avg / max", `${f(m.cpu_mhz_avg)} / ${f(m.cpu_mhz_max)} MHz`],
                                        ["Temp", f(m.cpu_temp, 0, " °C"), tempColor(m.cpu_temp)],
                                        ["Governor", m.cpu_governor ?? "–"],
                                    ] }), SP_JSX.jsx(Sub, { title: "GPU" }), SP_JSX.jsx(StatGrid, { rows: [
                                        ["Load", f(m.gpu_load, 0, "%")],
                                        ["Clock", f(m.gpu_mhz, 0, " MHz")],
                                        ["Temp", f(m.gpu_temp, 0, " °C"), tempColor(m.gpu_temp)],
                                        ["VRAM", `${gb(m.vram_used_mb)} / ${gb(m.vram_total_mb)} GB`],
                                        ["Clock mode", m.gpu_level ?? "–"],
                                    ] }), SP_JSX.jsx(Sub, { title: "Power" }), SP_JSX.jsx(StatGrid, { rows: [
                                        ["APU power", f(m.apu_watts, 1, " W")],
                                        ["TDP limit (slow / fast)", `${f(m.tdp_slow_w, 0)} / ${f(m.tdp_fast_w, 0)} W`],
                                        ["Fan", f(m.fan_rpm, 0, " RPM")],
                                    ] }), SP_JSX.jsx(Sub, { title: "Memory" }), SP_JSX.jsx(StatGrid, { rows: [
                                        ["RAM", `${gb(m.ram_used_mb)} / ${gb(m.ram_total_mb)} GB`],
                                        ["Swap", `${gb(m.swap_used_mb)} / ${gb(m.swap_total_mb)} GB`],
                                        ["Swappiness / THP", `${m.swappiness ?? "–"} / ${m.thp ?? "–"}`],
                                    ] }), SP_JSX.jsx(Sub, { title: "Battery" }), SP_JSX.jsx(StatGrid, { rows: [
                                        ["Charge", `${f(m.bat_pct, 0, "%")} ${m.bat_status ? `(${m.bat_status})` : ""}`],
                                        ["Draw", f(m.bat_watts, 1, " W")],
                                        ["Time left", m.bat_minutes ? `${Math.floor(m.bat_minutes / 60)}h ${m.bat_minutes % 60}m` : "–"],
                                    ] })] })) : ("Reading sensors…") }) }) })] }));
}
var index = definePlugin(() => {
    // Track game start/stop even while the menu is closed, so per-game
    // profiles apply on launch and the Deck goes back to stock on exit.
    let reg = null;
    try {
        reg = SteamClient.GameSessions.RegisterForAppLifetimeNotifications(() => {
            setTimeout(reportRunningApp, 1500);
        });
    }
    catch (e) {
        console.error("UltraMax: could not register app lifetime notifications", e);
    }
    reportRunningApp();
    routerHook.addRoute(LOGS_ROUTE, () => (SP_JSX.jsx(ErrorBoundary, { where: "log viewer", children: SP_JSX.jsx(LogsPage, {}) })));
    const safetyListener = addEventListener("ultramax_safety", (level, reason) => {
        const title = level === "lockout" ? "UltraMax: back to stock" : level === "soft" ? "UltraMax: easing off" : "UltraMax: cooled down";
        toaster.toast({ title, body: reason || "Normal tuning resumed." });
    });
    return {
        name: "UltraMax",
        titleView: SP_JSX.jsx("div", { className: DFL.staticClasses.Title, children: "UltraMax" }),
        content: (SP_JSX.jsx(ErrorBoundary, { where: "Quick Access panel", children: SP_JSX.jsx(Content, {}) })),
        icon: SP_JSX.jsx(FaBolt, {}),
        onDismount() {
            reg?.unregister?.();
            removeEventListener("ultramax_safety", safetyListener);
            routerHook.removeRoute(LOGS_ROUTE);
        },
    };
});

export { index as default };
//# sourceMappingURL=index.js.map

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

// Steam's per-game performance settings (Quick Access > Performance) and the
// per-game "Game Resolution" override, driven through SteamClient.
//
// Steam takes perf changes as a base64 CMsgSystemPerfUpdateSettings protobuf
// and reports state as CMsgSystemPerfState. Field numbers are from Steam's
// webui/common.proto (SteamDatabase/Protobufs):
//   CMsgSystemPerfUpdateSettings { 1 gameid uint64, 2 reset_to_default, 3 settings_delta CMsgSystemPerfSettings }
//   CMsgSystemPerfState          { 1 limits, 2 settings CMsgSystemPerfSettings, 3 current_game_id, 4 active_profile_game_id }
//   CMsgSystemPerfSettings       { 1 global, 2 per_app CMsgSystemPerfSettingsPerApp }
//   CMsgSystemPerfSettingsPerApp { 3 is_variable_resolution_enabled (half-rate shading), 9 fsr_sharpness,
//                                  14 is_game_perf_profile_enabled, 24 split_scaling_filter, 25 split_scaling_scaler }
// Enums: split_scaling_filter 1 Linear, 2 Nearest, 3 FSR, 4 NIS; scaler 1 Auto, 2 Integer, 3 Fit, 4 Fill, 5 Stretch.
const FILTER = { Linear: 1, FSR: 3};
const FIELDS = [
    ["halfRate", 3],
    ["fsrSharpness", 9],
    ["profileEnabled", 14],
    ["filter", 24],
    ["scaler", 25],
];
// ------------------------------------------------------------ protobuf bits
function varint(v, out) {
    if (v < 0n)
        v = (1n << 64n) + v; // two's complement for negative int32/64
    while (v > 0x7fn) {
        out.push(Number(v & 0x7fn) | 0x80);
        v >>= 7n;
    }
    out.push(Number(v));
}
const key = (field, wire, out) => varint(BigInt(field * 8 + wire), out);
function scalar(field, value, out) {
    key(field, 0, out);
    varint(typeof value === "bigint" ? value : BigInt(typeof value === "boolean" ? (value ? 1 : 0) : value), out);
}
function message(field, body, out) {
    key(field, 2, out);
    varint(BigInt(body.length), out);
    out.push(...body);
}
function decode(buf) {
    const out = new Map();
    let i = 0;
    const rv = () => {
        let r = 0n;
        let s = 0n;
        for (;;) {
            const b = buf[i++];
            r |= BigInt(b & 0x7f) << s;
            if (!(b & 0x80))
                return r;
            s += 7n;
        }
    };
    while (i < buf.length) {
        const k = Number(rv());
        const field = k >> 3;
        const wire = k & 7;
        let val;
        if (wire === 0)
            val = rv();
        else if (wire === 2) {
            const n = Number(rv());
            val = buf.subarray(i, i + n);
            i += n;
        }
        else if (wire === 1) {
            i += 8;
            continue;
        }
        else if (wire === 5) {
            i += 4;
            continue;
        }
        else
            break;
        if (!out.has(field))
            out.set(field, []);
        out.get(field).push(val);
    }
    return out;
}
const sub = (f, n) => {
    const v = f.get(n)?.[0];
    return v instanceof Uint8Array ? decode(v) : undefined;
};
const num = (f, n) => {
    const v = f?.get(n)?.slice(-1)[0];
    return typeof v === "bigint" ? v : undefined;
};
// ------------------------------------------------------------ game ids
/** Steam's 64-bit game id: plain appid for Steam games, shortcut form for non-Steam games. */
function gameIdFor(appId) {
    const a = BigInt(appId >>> 0);
    return appId > 0x7fffffff || appId < 0 ? (a << 32n) | 0x02000000n : a;
}
// ------------------------------------------------------------ state
let lastState = null;
let reg = null;
function watchPerfState() {
    try {
        reg = SteamClient.System.Perf.RegisterForStateChanges((data) => {
            try {
                const st = decode(new Uint8Array(data));
                const perApp = sub(sub(st, 2) ?? new Map(), 2);
                const gid = num(st, 4) ?? num(st, 3) ?? 0n;
                const p = {};
                for (const [name, field] of FIELDS) {
                    const v = num(perApp, field);
                    if (v === undefined)
                        continue;
                    p[name] = name === "halfRate" || name === "profileEnabled" ? v !== 0n : Number(BigInt.asIntN(32, v));
                }
                lastState = { gameId: gid, perApp: p };
            }
            catch (e) {
                console.error("UltraMax: perf state decode failed", e);
            }
        });
    }
    catch (e) {
        console.error("UltraMax: cannot watch perf state", e);
    }
    return () => reg?.unregister?.();
}
/** Current per-game perf settings if Steam's last state is for this game. */
function perAppFor(appId) {
    const s = lastState;
    return s && s.gameId === gameIdFor(appId) ? { ...s.perApp } : null;
}
// ------------------------------------------------------------ writes
function toBase64(bytes) {
    let s = "";
    for (const b of bytes)
        s += String.fromCharCode(b);
    return btoa(s);
}
function updatePerApp(appId, delta) {
    const per = [];
    for (const [name, field] of FIELDS) {
        const v = delta[name];
        if (v !== undefined)
            scalar(field, v, per);
    }
    const settings = [];
    message(2, per, settings);
    const out = [];
    scalar(1, gameIdFor(appId), out);
    message(3, settings, out);
    return SteamClient.System.Perf.UpdateSettings(toBase64(out));
}
const sleep$1 = (ms) => new Promise((r) => setTimeout(r, ms));
async function getResolution(appId) {
    try {
        return (await SteamClient.Apps.GetResolutionOverrideForApp(appId)) || "Default";
    }
    catch {
        return "Default";
    }
}
/** Try each resolution until Steam keeps one. Returns the one that stuck, or null. */
async function setResolution(appId, candidates) {
    for (const r of candidates) {
        try {
            SteamClient.Apps.SetAppResolutionOverride(appId, r);
        }
        catch (e) {
            console.error("UltraMax: SetAppResolutionOverride failed", e);
            return null;
        }
        for (let i = 0; i < 10; i++) {
            await sleep$1(150);
            if ((await getResolution(appId)) === r)
                return r;
        }
    }
    return null;
}
// ------------------------------------------------------------ internal display
//
// Steam's Game Resolution only applies to the Deck's own screen when the
// game's "Set resolution for internal and external display" switch is on
// (AppDetails.bOverrideInternalResolution). It's off by default, so without
// this the override only takes effect when docked.
function appDetails(appId) {
    return new Promise((resolve) => {
        let done = false;
        let reg;
        const finish = (v) => {
            if (done)
                return;
            done = true;
            clearTimeout(t);
            try {
                reg?.unregister?.();
            }
            catch {
                /* ignore */
            }
            resolve(v);
        };
        const t = setTimeout(() => finish(null), 1500);
        try {
            reg = SteamClient.Apps.RegisterForAppDetails(appId, (d) => {
                if (d && Object.keys(d).length)
                    finish(d);
            });
        }
        catch {
            finish(null);
        }
    });
}
async function getInternalOverride(appId) {
    const d = await appDetails(appId);
    return d && typeof d.bOverrideInternalResolution === "boolean" ? d.bOverrideInternalResolution : null;
}
/** Make the switch match `value`. Returns true if it ends up there. */
async function setInternalOverride(appId, value) {
    const cur = await getInternalOverride(appId);
    if (cur === value)
        return true;
    try {
        SteamClient.Apps.ToggleOverrideResolutionForInternalDisplay(appId);
    }
    catch (e) {
        console.error("UltraMax: ToggleOverrideResolutionForInternalDisplay failed", e);
        return false;
    }
    for (let i = 0; i < 10; i++) {
        await sleep$1(150);
        if ((await getInternalOverride(appId)) === value)
            return true;
    }
    return false;
}

const getUpscaler = callable("get_upscaler");
const setUpEnabled = callable("set_upscaler_enabled");
const setUpDefault = callable("set_upscaler_default");
const setUpGame = callable("set_upscaler_game");
const getPlan = callable("upscaler_plan");
const reportApplied = callable("upscaler_applied");
const restoreList = callable("upscaler_restore_list");
const resetStats = callable("reset_upscaler_stats");
/** Put back Steam's settings for every game UltraMax changed (after turning the upscaler off). */
async function restoreAllUpscaler() {
    for (const id of await restoreList())
        await syncUpscaler(id);
}
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
let syncing = Promise.resolve();
/** Make Steam's settings for `appId` match the backend's plan. Serialized. */
function syncUpscaler(appId) {
    syncing = syncing.then(() => doSync(appId)).catch((e) => console.error("UltraMax upscaler sync", e));
    return syncing;
}
async function doSync(appId) {
    if (!appId)
        return;
    const plan = await getPlan(appId);
    if (plan.action === "none")
        return;
    if (plan.action === "restore") {
        const o = plan.originals;
        let error = "";
        try {
            if ((await setResolution(appId, [o.res || "Default"])) === null)
                error = "could not restore game resolution";
            if (o.internalOverride !== undefined)
                await setInternalOverride(appId, o.internalOverride);
            const delta = {};
            for (const k of ["filter", "scaler", "fsrSharpness", "halfRate"])
                if (o[k] !== undefined)
                    delta[k] = o[k];
            if (Object.keys(delta).length)
                updatePerApp(appId, delta);
            await sleep(200);
            if (o.profileEnabled !== undefined)
                updatePerApp(appId, { profileEnabled: o.profileEnabled });
        }
        catch (e) {
            error = String(e);
        }
        await reportApplied(appId, { restored: !error, error });
        return;
    }
    // apply
    let originals;
    if (!plan.have_originals) {
        const cur = perAppFor(appId);
        originals = cur
            ? { res: await getResolution(appId), ...cur }
            : { res: await getResolution(appId), filter: FILTER.Linear, halfRate: false, profileEnabled: false, guessed: true };
    }
    // Steam's own switch state before we touch it, saved once for exact revert.
    const internalBefore = await getInternalOverride(appId);
    let error = "";
    let res = null;
    try {
        // A per-game profile keeps these changes on this game only.
        updatePerApp(appId, { profileEnabled: true });
        await sleep(200);
        updatePerApp(appId, { filter: FILTER.FSR, fsrSharpness: plan.steam_sharp, halfRate: plan.half_rate });
        res = await setResolution(appId, plan.res);
        if (!res)
            error = `Steam refused ${plan.res.join(" / ")}`;
        // Without this switch Steam applies Game Resolution only to an external display.
        else if (!(await setInternalOverride(appId, true)))
            error = "Couldn't turn on Steam's \"Set resolution for internal and external display\" for this game. Turn it on in the game's Properties > General.";
    }
    catch (e) {
        error = String(e);
    }
    await reportApplied(appId, { originals, res, error, internal_original: internalBefore });
}
// ---------------------------------------------------------------- UI
const pct = (x) => `${x >= 1 ? "+" : ""}${Math.round((x - 1) * 100)}%`;
function Grid({ rows }) {
    return (SP_JSX.jsx("div", { style: { display: "grid", gridTemplateColumns: "auto 1fr", columnGap: 10, rowGap: 3, fontSize: 12, width: "100%" }, children: rows.map(([k, v, c]) => (SP_JSX.jsxs(SP_REACT.Fragment, { children: [SP_JSX.jsx("div", { style: { color: "#8b929a" }, children: k }), SP_JSX.jsx("div", { style: { textAlign: "right", color: c ?? "white", fontVariantNumeric: "tabular-nums" }, children: v })] }, k))) }));
}
const Note$1 = ({ children, color }) => (SP_JSX.jsx("div", { style: { fontSize: 11, color: color ?? "#8b929a", marginTop: 3 }, children: children }));
function UpscalerPanel({ appId }) {
    const [st, setSt] = SP_REACT.useState(null);
    SP_REACT.useEffect(() => {
        let alive = true;
        const load = () => getUpscaler().then((x) => alive && setSt(x));
        load();
        const t = setInterval(load, 5000);
        return () => {
            alive = false;
            clearInterval(t);
        };
    }, [appId]);
    if (!st)
        return null;
    const change = async (p) => {
        const x = await p;
        setSt(x);
        if (!x.enabled)
            await restoreAllUpscaler();
        if (x.app_id) {
            await syncUpscaler(x.app_id);
            const y = await getUpscaler();
            setSt(y);
            if (y.game?.apply_error)
                toaster.toast({ title: "UltraMax upscaler", body: y.game.apply_error });
            else if (y.game?.preset)
                toaster.toast({ title: "UltraMax upscaler", body: "Sharpness applies now. Restart the game for the new render resolution." });
        }
    };
    const modeOpts = st.modes.filter((m) => m.id !== "off").map((m) => ({ data: m.id, label: m.label }));
    const gameOpts = [{ data: "default", label: "Use default" }, { data: "off", label: "Off (native)" }, ...modeOpts];
    const targetOpts = st.targets.map((t) => ({ data: t, label: `${t} FPS` }));
    const g = st.game;
    const preset = g?.preset ? st.presets[g.preset] : null;
    const liveOk = st.live && st.live.filter === "fsr";
    return (SP_JSX.jsxs(DFL.PanelSection, { title: "Upscaler (UltraScale)", children: [SP_JSX.jsx(DFL.PanelSectionRow, { children: SP_JSX.jsx(DFL.ToggleField, { label: "Upscaler", description: st.enabled ? "Renders games below 1280x800, FSR rebuilds the image." : "Off. Games render at native 1280x800.", checked: st.enabled, onChange: (v) => change(setUpEnabled(v)) }) }), st.enabled && (SP_JSX.jsxs(SP_JSX.Fragment, { children: [SP_JSX.jsx(DFL.PanelSectionRow, { children: SP_JSX.jsx(DFL.DropdownItem, { label: "Default quality", rgOptions: modeOpts, selectedOption: st.default_mode, onChange: (o) => change(setUpDefault(o.data, st.default_target)) }) }), st.default_mode === "target" && (SP_JSX.jsx(DFL.PanelSectionRow, { children: SP_JSX.jsx(DFL.DropdownItem, { label: "Default FPS target", rgOptions: targetOpts, selectedOption: st.default_target, onChange: (o) => change(setUpDefault(st.default_mode, o.data)) }) }))] })), st.enabled && g && (SP_JSX.jsxs(SP_JSX.Fragment, { children: [SP_JSX.jsx(DFL.PanelSectionRow, { children: SP_JSX.jsx(DFL.DropdownItem, { label: "This game", rgOptions: gameOpts, selectedOption: g.mode, onChange: (o) => change(setUpGame(o.data, g.target ?? 0, g.half_rate)) }) }), g.active_mode === "target" && (SP_JSX.jsx(DFL.PanelSectionRow, { children: SP_JSX.jsx(DFL.DropdownItem, { label: "FPS target for this game", rgOptions: [{ data: 0, label: `Default (${st.default_target})` }, ...targetOpts], selectedOption: g.target ?? 0, onChange: (o) => change(setUpGame(g.mode, o.data, g.half_rate)) }) })), SP_JSX.jsx(DFL.PanelSectionRow, { children: SP_JSX.jsx(DFL.ToggleField, { label: "Half-rate shading", description: "Extra ~10-20% in shader-heavy games. Blurs fine textures, so it's off in every preset.", checked: g.half_rate, disabled: !g.preset, onChange: (v) => change(setUpGame(g.mode, g.target ?? 0, v)) }) }), SP_JSX.jsx(DFL.PanelSectionRow, { children: SP_JSX.jsxs(DFL.Focusable, { style: { width: "100%" }, children: [preset ? (SP_JSX.jsxs(SP_JSX.Fragment, { children: [SP_JSX.jsx(Grid, { rows: [
                                                ["Target render res", g.applied_res ?? preset.res[0]],
                                                [
                                                    "Game really renders at",
                                                    st.render?.window ?? "unknown",
                                                    st.render?.status === "ok" ? "#59bf40" : st.render?.window ? "#ffb84d" : undefined,
                                                ],
                                                ["Pixels rendered", `${Math.round(preset.pixels * 100)}% of native`],
                                                ["Expected FPS (GPU-bound)", `${pct(preset.est[0])} to ${pct(preset.est[1])}`],
                                                [
                                                    "Live scaler",
                                                    st.live ? `${st.live.filter ?? "?"}${liveOk ? `, sharpness ${st.live.sharpness}/20` : ""}` : "not readable",
                                                    liveOk ? "#59bf40" : undefined,
                                                ],
                                            ] }), st.render?.message && (SP_JSX.jsx(Note$1, { color: st.render.status === "ok" ? "#59bf40" : "#ffb84d", children: st.render.message })), SP_JSX.jsx(Note$1, { children: preset.desc }), st.sharp_user_override && SP_JSX.jsx(Note$1, { children: "You moved Steam's FSR sharpness slider, so UltraMax left your value." }), g.active_mode === "target" && g.last_auto && SP_JSX.jsxs(Note$1, { children: ["Target FPS: ", g.last_auto] })] })) : (SP_JSX.jsx(Note$1, { children: "Native resolution for this game. UltraMax still records its FPS as the baseline for the measured gain below." })), g.apply_error && SP_JSX.jsx(Note$1, { color: "#ff6b6b", children: g.apply_error })] }) }), g.measured.length > 0 && (SP_JSX.jsx(DFL.PanelSectionRow, { children: SP_JSX.jsxs(DFL.Focusable, { style: { width: "100%" }, children: [SP_JSX.jsx("div", { style: { fontSize: 11, letterSpacing: 1, color: "#59bf40", textTransform: "uppercase" }, children: "Measured on this Deck" }), SP_JSX.jsx(Grid, { rows: g.measured.map((m) => [
                                        `${m.label} (${m.minutes} min)`,
                                        `${m.fps} fps · 1% ${m.low1}${m.gain ? ` · ${pct(m.gain)}` : ""}`,
                                        m.gain && m.gain >= 1.45 ? "#59bf40" : undefined,
                                    ]) }), g.effect?.message ? (SP_JSX.jsx(Note$1, { color: g.effect.status === "helps" ? "#59bf40" : "#ffb84d", children: g.effect.message })) : (SP_JSX.jsx(Note$1, { children: "Gain is vs this game's native sessions (upscaler Off). Play a few minutes of each to compare." })), SP_JSX.jsx(Note$1, { children: "Changed the game's own graphics settings? Reset so old numbers don't mix in." })] }) })), g.measured.length > 0 && (SP_JSX.jsx(DFL.PanelSectionRow, { children: SP_JSX.jsx(DFL.ButtonItem, { layout: "below", onClick: () => resetStats().then(setSt), children: "Reset measurements for this game" }) }))] }))] }));
}

const getFG = callable("get_framegen");
const setFG = callable("set_framegen_game");
const Note = ({ children, color }) => (SP_JSX.jsx("div", { style: { fontSize: 11, color: color ?? "#8b929a", marginTop: 3 }, children: children }));
function FrameGenPanel({ appId }) {
    const [st, setSt] = SP_REACT.useState(null);
    SP_REACT.useEffect(() => {
        let alive = true;
        const load = () => getFG().then((x) => alive && setSt(x));
        load();
        const t = setInterval(load, 8000);
        return () => {
            alive = false;
            clearInterval(t);
        };
    }, [appId]);
    if (!st)
        return null;
    const g = st.game;
    const save = (p) => {
        if (!g)
            return;
        const n = { ...g, ...p };
        setFG(n.enabled, n.multiplier, n.flow_scale, n.performance_mode).then(setSt);
    };
    return (SP_JSX.jsxs(DFL.PanelSection, { title: "Frame generation (lsfg-vk)", children: [SP_JSX.jsx(DFL.PanelSectionRow, { children: SP_JSX.jsxs(DFL.Focusable, { style: { width: "100%" }, children: [SP_JSX.jsx(Note, { children: "Makes extra frames by estimating motion between the last two real frames, like Lossless Scaling. Works in any game, no game data needed. Shown FPS goes up about 1.7-1.9x at 2x, but controls still respond at the real frame rate plus a little delay, and fast edges or the HUD can shimmer." }), !st.ready && (SP_JSX.jsxs(SP_JSX.Fragment, { children: [SP_JSX.jsx(Note, { color: "#ffb84d", children: "Not set up yet:" }), st.steps.map((s, i) => (SP_JSX.jsxs(Note, { color: "#ffb84d", children: [i + 1, ". ", s] }, i)))] })), st.ready && st.decky_plugin && (SP_JSX.jsxs(SP_JSX.Fragment, { children: [SP_JSX.jsxs(Note, { color: "#59bf40", children: ["Ready: lsfg-vk and Lossless Scaling are installed, managed by the ", st.decky_plugin, " plugin."] }), SP_JSX.jsxs(Note, { children: ["To use it in a game: open the ", st.decky_plugin, " plugin, set the multiplier (2x is best), press Copy Launch Option, then paste it into the game's Properties > General > Launch Options and restart the game. Cap the game at 45 FPS in Steam's Performance menu for an even 90."] })] })), !st.ready && st.decky_plugin && !st.layer && (SP_JSX.jsxs(Note, { children: ["The ", st.decky_plugin, " plugin is installed: use its Install lsfg-vk button."] }))] }) }), st.managed_here && !g && (SP_JSX.jsx(DFL.PanelSectionRow, { children: SP_JSX.jsx(Note, { children: "Start a game to turn frame generation on for it." }) })), st.managed_here && g && (SP_JSX.jsxs(SP_JSX.Fragment, { children: [SP_JSX.jsx(DFL.PanelSectionRow, { children: SP_JSX.jsx(DFL.ToggleField, { label: "Frame generation for this game", description: g.exe ? `Matches ${g.exe}. Turning it on or off applies at the next launch.` : "Game executable not found yet.", checked: g.enabled, onChange: (v) => save({ enabled: v }) }) }), g.enabled && (SP_JSX.jsxs(SP_JSX.Fragment, { children: [SP_JSX.jsx(DFL.PanelSectionRow, { children: SP_JSX.jsx(DFL.DropdownItem, { label: "Multiplier", description: "2x is the best balance. 3x/4x need a steady base frame rate.", rgOptions: st.multipliers.map((m) => ({ data: m, label: `${m}x` })), selectedOption: g.multiplier, onChange: (o) => save({ multiplier: o.data }) }) }), SP_JSX.jsx(DFL.PanelSectionRow, { children: SP_JSX.jsx(DFL.DropdownItem, { label: "Motion quality (flow scale)", description: "Lower is faster with more artifacts. 0.8 suits the Deck's 800p screen.", rgOptions: st.flow_scales.map((f) => ({ data: f, label: `${Math.round(f * 100)}%` })), selectedOption: g.flow_scale, onChange: (o) => save({ flow_scale: o.data }) }) }), SP_JSX.jsx(DFL.PanelSectionRow, { children: SP_JSX.jsx(DFL.ToggleField, { label: "Performance mode", description: "Lighter model, small quality cost. Recommended on the Deck.", checked: g.performance_mode, onChange: (v) => save({ performance_mode: v }) }) }), SP_JSX.jsx(DFL.PanelSectionRow, { children: SP_JSX.jsx(Note, { children: "Multiplier, quality and performance mode change live. For the smoothest result, cap the game at half your refresh rate in Steam's Performance menu (e.g. 45 FPS at 90 Hz)." }) })] }))] })), st.error && (SP_JSX.jsx(DFL.PanelSectionRow, { children: SP_JSX.jsx(Note, { color: "#ff6b6b", children: st.error }) }))] }));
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
const frontendBootBegin = callable("frontend_boot_begin");
const frontendBootOk = callable("frontend_boot_ok");
const exitSafeMode = callable("exit_safe_mode");
const checkUpdate = callable("check_update");
const installUpdate = callable("install_update");
const rollbackUpdate = callable("rollback_update");
const getDiagnostics = callable("get_diagnostics");
function DiagnosticsSection() {
    const [rows, setRows] = SP_REACT.useState(null);
    const [busy, setBusy] = SP_REACT.useState(false);
    const run = () => {
        setBusy(true);
        getDiagnostics(SAFE_MODE)
            .then(setRows)
            .catch((e) => setRows([{ label: "Diagnostics failed", ok: false, detail: String(e) }]))
            .finally(() => setBusy(false));
    };
    return (SP_JSX.jsxs(DFL.PanelSection, { title: "Is it working?", children: [SP_JSX.jsx(DFL.PanelSectionRow, { children: SP_JSX.jsx(DFL.ButtonItem, { layout: "below", onClick: run, disabled: busy, children: busy ? "Checking…" : rows ? "Run diagnostics again" : "Run diagnostics" }) }), rows ? (SP_JSX.jsx(DFL.PanelSectionRow, { children: SP_JSX.jsxs(DFL.Focusable, { style: { fontSize: 12, width: "100%" }, children: [rows.map((r) => (SP_JSX.jsxs("div", { style: { marginBottom: 5 }, children: [SP_JSX.jsx("span", { style: { color: r.ok === true ? "#59bf40" : r.ok === false ? "#ff6b6b" : "#8b929a" }, children: r.ok === true ? "✓ " : r.ok === false ? "✗ " : "• " }), SP_JSX.jsx("span", { children: r.label }), SP_JSX.jsx("div", { style: { color: "#8b929a", fontSize: 11, marginLeft: 14 }, children: r.detail })] }, r.label))), SP_JSX.jsx("div", { style: { color: "#8b929a", fontSize: 11 }, children: "Also saved to the error log." })] }) })) : null] }));
}
function UpdatesSection() {
    const [info, setInfo] = SP_REACT.useState(null);
    const [busy, setBusy] = SP_REACT.useState("");
    const [confirm, setConfirm] = SP_REACT.useState(false);
    const check = (force) => {
        setBusy("Checking GitHub…");
        checkUpdate(force)
            .then(setInfo)
            .catch((e) => setInfo({ current: "?", latest: null, available: false, commit: null, error: String(e), backup: null }))
            .finally(() => setBusy(""));
    };
    SP_REACT.useEffect(() => check(false), []);
    const run = async (kind) => {
        setConfirm(false);
        setBusy(kind === "update" ? "Downloading and checking the update…" : "Restoring the previous version…");
        const r = await (kind === "update" ? installUpdate() : rollbackUpdate());
        if (r.ok) {
            setBusy(`Installed v${r.version}. Decky is restarting; UltraMax reopens in a few seconds.`);
            toaster.toast({ title: "UltraMax", body: `v${r.version} installed. Decky is restarting…` });
        }
        else {
            setBusy("");
            setInfo((i) => (i ? { ...i, error: r.error || "failed" } : i));
        }
    };
    return (SP_JSX.jsxs(DFL.PanelSection, { title: "Updates", children: [SP_JSX.jsx(DFL.PanelSectionRow, { children: SP_JSX.jsx(StatGrid, { rows: [
                        ["Installed", info ? `v${info.current}` : "…"],
                        [
                            "Latest on GitHub",
                            info?.latest ? `v${info.latest}${info.commit ? ` (${info.commit})` : ""}` : info?.error ? "unavailable" : "…",
                            info?.available ? "#59bf40" : undefined,
                        ],
                    ] }) }), busy ? (SP_JSX.jsx(DFL.PanelSectionRow, { children: SP_JSX.jsx("div", { style: { fontSize: 12, color: "#8b929a" }, children: busy }) })) : null, info?.error && !busy ? (SP_JSX.jsx(DFL.PanelSectionRow, { children: SP_JSX.jsx("div", { style: { fontSize: 11, color: "#ffb84d" }, children: info.error }) })) : null, info?.available && !busy ? (SP_JSX.jsx(DFL.PanelSectionRow, { children: confirm ? (SP_JSX.jsx(DFL.ButtonItem, { layout: "below", onClick: () => run("update"), children: `Confirm: install v${info.latest} and restart Decky` })) : (SP_JSX.jsx(DFL.ButtonItem, { layout: "below", onClick: () => setConfirm(true), children: `Update to v${info.latest}` })) })) : null, info && !info.available && !info.error && !busy ? (SP_JSX.jsx(DFL.PanelSectionRow, { children: SP_JSX.jsx("div", { style: { fontSize: 12, color: "#59bf40" }, children: "You're on the latest version." }) })) : null, !busy ? (SP_JSX.jsx(DFL.PanelSectionRow, { children: SP_JSX.jsx(DFL.ButtonItem, { layout: "below", onClick: () => check(true), children: "Check for updates" }) })) : null, info?.backup && !busy ? (SP_JSX.jsx(DFL.PanelSectionRow, { children: SP_JSX.jsx(DFL.ButtonItem, { layout: "below", onClick: () => run("rollback"), children: `Roll back to v${info.backup}` }) })) : null] }));
}
// Crash-loop guard. In safe mode UltraMax makes no direct SteamClient calls
// (no upscaler writes, no perf/lifetime hooks): it tracks the running game by
// polling and only talks to its own backend.
let SAFE_MODE = false;
const sleepMs = (ms) => new Promise((r) => setTimeout(r, ms));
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
    let app = null;
    try {
        app = DFL.Router?.MainRunningApp ?? window.SteamUIStore?.MainRunningApp ?? null;
    }
    catch (e) {
        app = null;
    }
    if (!app)
        return { id: 0, name: "" };
    return { id: Number(app.appid) || 0, name: app.display_name || "" };
}
let lastAppId = 0;
async function reportRunningApp() {
    const a = currentApp();
    await setRunningApp(a.id, a.name);
    if (SAFE_MODE)
        return;
    // Bring Steam's upscaler settings in line for the game that started, and
    // for the one that just exited (its Target-FPS step lands at exit, so the
    // next launch picks up the new render resolution).
    const exited = lastAppId && lastAppId !== a.id ? lastAppId : 0;
    lastAppId = a.id;
    if (a.id)
        await syncUpscaler(a.id);
    if (exited)
        setTimeout(() => syncUpscaler(exited), 2500);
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
                                    ] }), SP_JSX.jsx("div", { style: { fontSize: 11, color: "#8b929a", marginTop: 3 }, children: m.auto.last_action })] }) })) : null, SP_JSX.jsx(DFL.PanelSectionRow, { children: SP_JSX.jsx(DFL.ButtonItem, { layout: "below", onClick: () => setShowTweaks(!showTweaks), children: showTweaks ? "Hide tweak details" : "Show tweak details" }) }), showTweaks && (SP_JSX.jsx(DFL.PanelSectionRow, { children: SP_JSX.jsx(DFL.Focusable, { style: { fontSize: 12 }, children: st.tweaks.map((t) => (SP_JSX.jsxs("div", { style: { marginBottom: 6 }, children: [SP_JSX.jsxs("div", { style: { color: t.applied ? "#59bf40" : t.available ? "white" : "#8b929a" }, children: [t.applied ? "● " : "○ ", t.label, " ", t.detail && `(${t.detail})`, " ", !t.available && "(not supported here)"] }), SP_JSX.jsx("div", { style: { color: "#8b929a" }, children: t.desc })] }, t.id))) }) })), SP_JSX.jsx(DFL.PanelSectionRow, { children: SP_JSX.jsx(DFL.ButtonItem, { layout: "below", onClick: () => update(revertNow().then(async (x) => (await restoreAllUpscaler(), x))), children: "Revert everything to stock" }) }), SP_JSX.jsx(DFL.PanelSectionRow, { children: SP_JSX.jsx(DFL.ButtonItem, { layout: "below", onClick: () => {
                                DFL.Navigation.CloseSideMenus();
                                DFL.Navigation.Navigate(LOGS_ROUTE);
                            }, children: "Open error & crash logs" }) })] }), SAFE_MODE ? (SP_JSX.jsxs(DFL.PanelSection, { title: "Safe mode", children: [SP_JSX.jsx(DFL.PanelSectionRow, { children: SP_JSX.jsx("div", { style: { fontSize: 12, color: "#ffb84d" }, children: "Steam restarted while UltraMax was loading, so the upscaler and Steam hooks are paused. Tuning, safety and stats still work. Details are in the error log." }) }), SP_JSX.jsx(DFL.PanelSectionRow, { children: SP_JSX.jsx(DFL.ButtonItem, { layout: "below", onClick: () => exitSafeMode().then(() => toaster.toast({ title: "UltraMax", body: "Safe mode off. It takes effect the next time Steam starts." })), children: "Turn off safe mode" }) })] })) : (SP_JSX.jsxs(ErrorBoundary, { where: "upscaler panel", children: [SP_JSX.jsx(UpscalerPanel, { appId: st.app_id }), SP_JSX.jsx(FrameGenPanel, { appId: st.app_id })] })), SP_JSX.jsx(DFL.PanelSection, { title: "Live stats", children: SP_JSX.jsx(DFL.PanelSectionRow, { children: SP_JSX.jsx(DFL.Focusable, { style: { width: "100%" }, children: m ? (SP_JSX.jsxs(SP_JSX.Fragment, { children: [SP_JSX.jsx(Sub, { title: "Frame rate" }), SP_JSX.jsx(StatGrid, { rows: st.app_id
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
                                    ] })] })) : ("Reading sensors…") }) }) }), SP_JSX.jsx(ErrorBoundary, { where: "diagnostics", children: SP_JSX.jsx(DiagnosticsSection, {}) }), SP_JSX.jsx(ErrorBoundary, { where: "updates", children: SP_JSX.jsx(UpdatesSection, {}) }), SP_JSX.jsxs("div", { style: { textAlign: "center", fontSize: 11, color: "#8b929a", padding: "8px 0 14px" }, children: ["UltraMax v", st.version ?? "?", SAFE_MODE ? " · safe mode" : ""] })] }));
}
var index = definePlugin(() => {
    // Track game start/stop even while the menu is closed, so per-game
    // profiles apply on launch and the Deck goes back to stock on exit.
    let reg = null;
    let unwatchPerf = () => { };
    let poll = null;
    let alive = true;
    // Nothing touches SteamClient synchronously here. Startup runs after a
    // short delay (past Decky's own 5 s startup crash check), every step is
    // isolated, and a start that never completes puts the next one in safe mode.
    (async () => {
        try {
            const b = await frontendBootBegin();
            SAFE_MODE = b.safe_mode;
        }
        catch (e) {
            console.error("UltraMax: boot guard unavailable", e);
        }
        await sleepMs(6000);
        if (!alive)
            return;
        if (SAFE_MODE) {
            toaster.toast({ title: "UltraMax safe mode", body: "Steam restarted during startup, so Steam hooks are paused. Tuning still works." });
            let last = -1;
            poll = setInterval(() => {
                const a = currentApp();
                if (a.id !== last) {
                    last = a.id;
                    setRunningApp(a.id, a.name).catch(() => { });
                }
            }, 3000);
        }
        else {
            try {
                unwatchPerf = watchPerfState();
            }
            catch (e) {
                logFrontendError("startup: perf watch", String(e)).catch(() => { });
            }
            try {
                reg = SteamClient.GameSessions.RegisterForAppLifetimeNotifications(() => {
                    setTimeout(() => reportRunningApp().catch((e) => logFrontendError("app change", String(e))), 1500);
                });
            }
            catch (e) {
                logFrontendError("startup: lifetime hook", String(e)).catch(() => { });
            }
            reportRunningApp().catch((e) => logFrontendError("startup: report app", String(e)));
        }
        await sleepMs(20000);
        if (alive)
            frontendBootOk(SAFE_MODE).catch(() => { });
    })();
    try {
        routerHook.addRoute(LOGS_ROUTE, () => (SP_JSX.jsx(ErrorBoundary, { where: "log viewer", children: SP_JSX.jsx(LogsPage, {}) })));
    }
    catch (e) {
        console.error("UltraMax: could not add log route", e);
    }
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
            alive = false;
            try {
                reg?.unregister?.();
                if (poll)
                    clearInterval(poll);
                unwatchPerf();
                removeEventListener("ultramax_safety", safetyListener);
                routerHook.removeRoute(LOGS_ROUTE);
            }
            catch (e) {
                console.error("UltraMax: unload error", e);
            }
        },
    };
});

export { index as default };
//# sourceMappingURL=index.js.map

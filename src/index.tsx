import {
  ButtonItem,
  DialogButton,
  DropdownItem,
  Focusable,
  Navigation,
  PanelSection,
  PanelSectionRow,
  Router,
  ToggleField,
  staticClasses,
} from "@decky/ui";
import { addEventListener, callable, definePlugin, removeEventListener, routerHook, toaster } from "@decky/api";
import { Component, Fragment, ReactNode, useEffect, useState } from "react";
import { FaBolt } from "react-icons/fa";
import { UpscalerPanel, restoreAllUpscaler, syncUpscaler } from "./upscaler";
import { FrameGenPanel } from "./framegen";
import { watchPerfState } from "./steamperf";

declare const SteamClient: any;

type Preset = { id: string; label: string };
type Tweak = { id: string; label: string; desc: string; available: boolean; applied: boolean; detail: string };
type State = {
  enabled: boolean;
  default_mode: string;
  app_id: number;
  app_name: string;
  game_mode: string;
  active_mode: string;
  presets: Preset[];
  tweaks: Tweak[];
  errors: string[];
  version?: string;
};
type Metrics = Record<string, any>;

const getState = callable<[], State>("get_state");
const setEnabled = callable<[boolean], State>("set_enabled");
const setDefaultMode = callable<[string], State>("set_default_mode");
const setGameMode = callable<[string], State>("set_game_mode");
const setRunningApp = callable<[number, string], boolean>("set_running_app");
const revertNow = callable<[], State>("revert_now");
const getMetrics = callable<[], Metrics>("get_metrics");
type LogFile = { name: string; size: number; mtime: number };
type LogList = { folder: string; files: LogFile[]; desktop: boolean };
const getLogs = callable<[], LogList>("get_logs");
const readLog = callable<[string], { name: string; text: string; truncated: boolean }>("read_log");
const clearLogs = callable<[], LogFile[]>("clear_logs");
const openLogFolder = callable<[], boolean>("open_log_folder");
const logFrontendError = callable<[string, string], boolean>("log_frontend_error");

const LOGS_ROUTE = "/ultramax-logs";
const frontendBootBegin = callable<[], { safe_mode: boolean; strikes: number }>("frontend_boot_begin");
const frontendBootOk = callable<[boolean], boolean>("frontend_boot_ok");
const exitSafeMode = callable<[], boolean>("exit_safe_mode");
type UpdateInfo = {
  current: string;
  latest: string | null;
  available: boolean;
  commit: string | null;
  commit_msg?: string;
  error: string;
  backup: string | null;
};
const checkUpdate = callable<[boolean], UpdateInfo>("check_update");
const installUpdate = callable<[], { ok: boolean; version?: string; error?: string }>("install_update");
const rollbackUpdate = callable<[], { ok: boolean; version?: string; error?: string }>("rollback_update");

type DiagRow = { label: string; ok: boolean | null; detail: string };
const getDiagnostics = callable<[boolean], DiagRow[]>("get_diagnostics");

function DiagnosticsSection() {
  const [rows, setRows] = useState<DiagRow[] | null>(null);
  const [busy, setBusy] = useState(false);
  const run = () => {
    setBusy(true);
    getDiagnostics(SAFE_MODE)
      .then(setRows)
      .catch((e) => setRows([{ label: "Diagnostics failed", ok: false, detail: String(e) }]))
      .finally(() => setBusy(false));
  };
  return (
    <PanelSection title="Is it working?">
      <PanelSectionRow>
        <ButtonItem layout="below" onClick={run} disabled={busy}>
          {busy ? "Checking…" : rows ? "Run diagnostics again" : "Run diagnostics"}
        </ButtonItem>
      </PanelSectionRow>
      {rows ? (
        <PanelSectionRow>
          <Focusable style={{ fontSize: 12, width: "100%" }}>
            {rows.map((r) => (
              <div key={r.label} style={{ marginBottom: 5 }}>
                <span style={{ color: r.ok === true ? "#59bf40" : r.ok === false ? "#ff6b6b" : "#8b929a" }}>
                  {r.ok === true ? "✓ " : r.ok === false ? "✗ " : "• "}
                </span>
                <span>{r.label}</span>
                <div style={{ color: "#8b929a", fontSize: 11, marginLeft: 14 }}>{r.detail}</div>
              </div>
            ))}
            <div style={{ color: "#8b929a", fontSize: 11 }}>Also saved to the error log.</div>
          </Focusable>
        </PanelSectionRow>
      ) : null}
    </PanelSection>
  );
}

function UpdatesSection() {
  const [info, setInfo] = useState<UpdateInfo | null>(null);
  const [busy, setBusy] = useState<string>("");
  const [confirm, setConfirm] = useState(false);

  const check = (force: boolean) => {
    setBusy("Checking GitHub…");
    checkUpdate(force)
      .then(setInfo)
      .catch((e) => setInfo({ current: "?", latest: null, available: false, commit: null, error: String(e), backup: null }))
      .finally(() => setBusy(""));
  };
  useEffect(() => check(false), []);

  const run = async (kind: "update" | "rollback") => {
    setConfirm(false);
    setBusy(kind === "update" ? "Downloading and checking the update…" : "Restoring the previous version…");
    const r = await (kind === "update" ? installUpdate() : rollbackUpdate());
    if (r.ok) {
      setBusy(`Installed v${r.version}. Decky is restarting; UltraMax reopens in a few seconds.`);
      toaster.toast({ title: "UltraMax", body: `v${r.version} installed. Decky is restarting…` });
    } else {
      setBusy("");
      setInfo((i) => (i ? { ...i, error: r.error || "failed" } : i));
    }
  };

  return (
    <PanelSection title="Updates">
      <PanelSectionRow>
        <StatGrid
          rows={[
            ["Installed", info ? `v${info.current}` : "…"],
            [
              "Latest on GitHub",
              info?.latest ? `v${info.latest}${info.commit ? ` (${info.commit})` : ""}` : info?.error ? "unavailable" : "…",
              info?.available ? "#59bf40" : undefined,
            ],
          ]}
        />
      </PanelSectionRow>
      {busy ? (
        <PanelSectionRow>
          <div style={{ fontSize: 12, color: "#8b929a" }}>{busy}</div>
        </PanelSectionRow>
      ) : null}
      {info?.error && !busy ? (
        <PanelSectionRow>
          <div style={{ fontSize: 11, color: "#ffb84d" }}>{info.error}</div>
        </PanelSectionRow>
      ) : null}
      {info?.available && !busy ? (
        <PanelSectionRow>
          {confirm ? (
            <ButtonItem layout="below" onClick={() => run("update")}>
              {`Confirm: install v${info.latest} and restart Decky`}
            </ButtonItem>
          ) : (
            <ButtonItem layout="below" onClick={() => setConfirm(true)}>
              {`Update to v${info.latest}`}
            </ButtonItem>
          )}
        </PanelSectionRow>
      ) : null}
      {info && !info.available && !info.error && !busy ? (
        <PanelSectionRow>
          <div style={{ fontSize: 12, color: "#59bf40" }}>You're on the latest version.</div>
        </PanelSectionRow>
      ) : null}
      {!busy ? (
        <PanelSectionRow>
          <ButtonItem layout="below" onClick={() => check(true)}>
            Check for updates
          </ButtonItem>
        </PanelSectionRow>
      ) : null}
      {info?.backup && !busy ? (
        <PanelSectionRow>
          <ButtonItem layout="below" onClick={() => run("rollback")}>
            {`Roll back to v${info.backup}`}
          </ButtonItem>
        </PanelSectionRow>
      ) : null}
    </PanelSection>
  );
}

// Crash-loop guard. In safe mode UltraMax makes no direct SteamClient calls
// (no upscaler writes, no perf/lifetime hooks): it tracks the running game by
// polling and only talks to its own backend.
let SAFE_MODE = false;
const sleepMs = (ms: number) => new Promise((r) => setTimeout(r, ms));

class ErrorBoundary extends Component<{ where: string; children: ReactNode }, { err: string | null }> {
  state = { err: null as string | null };
  static getDerivedStateFromError(e: any) {
    return { err: String(e?.message ?? e) };
  }
  componentDidCatch(e: any, info: any) {
    logFrontendError(this.props.where, `${e?.stack ?? e}\n${info?.componentStack ?? ""}`).catch(() => {});
  }
  render() {
    if (this.state.err)
      return (
        <div style={{ padding: 12, color: "#ff6b6b", fontSize: 12 }}>
          UltraMax hit an error in the {this.props.where} and saved it to the error log. Tuning is unaffected.
          <br />
          {this.state.err}
        </div>
      );
    return this.props.children;
  }
}

function fmtSize(n: number) {
  return n < 1024 ? `${n} B` : n < 1048576 ? `${(n / 1024).toFixed(1)} KB` : `${(n / 1048576).toFixed(1)} MB`;
}

function LogsPage() {
  const [list, setList] = useState<LogList | null>(null);
  const [sel, setSel] = useState<string>("errors.log");
  const [text, setText] = useState<string>("");
  const [truncated, setTruncated] = useState(false);

  const refresh = async () => {
    const l = await getLogs();
    setList(l);
    const name = l.files.find((x) => x.name === sel) ? sel : l.files[0]?.name;
    if (name) {
      const r = await readLog(name);
      setSel(name);
      setText(r.text || "(empty: no errors logged)");
      setTruncated(r.truncated);
    } else {
      setText("(no log files yet)");
    }
  };
  useEffect(() => {
    refresh();
  }, []);

  const open = async (name: string) => {
    setSel(name);
    const r = await readLog(name);
    setText(r.text || "(empty: no errors logged)");
    setTruncated(r.truncated);
  };

  return (
    <div style={{ marginTop: 40, padding: "12px 16px", height: "calc(100% - 60px)", display: "flex", flexDirection: "column", color: "white" }}>
      <div style={{ fontSize: 22, fontWeight: 600 }}>UltraMax error &amp; crash logs</div>
      <div style={{ fontSize: 12, color: "#8b929a", margin: "4px 0 8px" }}>
        Folder: {list?.folder ?? "…"}
        {list && !list.desktop ? "  (to browse it as files, open this folder in Dolphin in Desktop Mode, or use the UltraMax Logs icon on the desktop)" : ""}
      </div>
      <Focusable style={{ display: "flex", gap: 8, marginBottom: 8 }} flow-children="horizontal">
        <DialogButton style={{ width: 140, minWidth: 0 }} onClick={refresh}>Refresh</DialogButton>
        <DialogButton
          style={{ width: 140, minWidth: 0 }}
          onClick={async () => {
            await clearLogs();
            refresh();
          }}
        >
          Clear logs
        </DialogButton>
        {list?.desktop ? (
          <DialogButton style={{ width: 180, minWidth: 0 }} onClick={() => openLogFolder()}>
            Open folder
          </DialogButton>
        ) : null}
      </Focusable>
      <div style={{ display: "flex", gap: 12, flex: 1, minHeight: 0 }}>
        <Focusable style={{ width: 300, overflowY: "auto" }} flow-children="vertical">
          {(list?.files ?? []).map((f) => (
            <Focusable
              key={f.name}
              onActivate={() => open(f.name)}
              onClick={() => open(f.name)}
              style={{
                padding: "6px 8px",
                marginBottom: 4,
                borderRadius: 4,
                background: f.name === sel ? "#3d4450" : "#23262e",
                fontSize: 13,
              }}
            >
              <div style={{ color: f.name.startsWith("crash-") ? "#ffb84d" : "white" }}>{f.name}</div>
              <div style={{ fontSize: 11, color: "#8b929a" }}>
                {new Date(f.mtime * 1000).toLocaleString()} · {fmtSize(f.size)}
              </div>
            </Focusable>
          ))}
        </Focusable>
        <Focusable style={{ flex: 1, overflowY: "auto", background: "#0e141b", borderRadius: 4, padding: 8 }} onActivate={() => {}}>
          {truncated ? <div style={{ color: "#ffb84d", fontSize: 11 }}>Showing the last 200 KB of this file.</div> : null}
          <pre style={{ margin: 0, fontSize: 11, whiteSpace: "pre-wrap", wordBreak: "break-word" }}>{text}</pre>
        </Focusable>
      </div>
    </div>
  );
}

function currentApp(): { id: number; name: string } {
  let app: any = null;
  try {
    app = (Router as any)?.MainRunningApp ?? (window as any).SteamUIStore?.MainRunningApp ?? null;
  } catch (e) {
    app = null;
  }
  if (!app) return { id: 0, name: "" };
  return { id: Number(app.appid) || 0, name: app.display_name || "" };
}

let lastAppId = 0;

async function reportRunningApp() {
  const a = currentApp();
  await setRunningApp(a.id, a.name);
  if (SAFE_MODE) return;
  // Bring Steam's upscaler settings in line for the game that started, and
  // for the one that just exited (its Target-FPS step lands at exit, so the
  // next launch picks up the new render resolution).
  const exited = lastAppId && lastAppId !== a.id ? lastAppId : 0;
  lastAppId = a.id;
  if (a.id) await syncUpscaler(a.id);
  if (exited) setTimeout(() => syncUpscaler(exited), 2500);
}

// ---------------------------------------------------------------- formatting

const f = (v: any, digits = 0, unit = "") =>
  v === null || v === undefined || Number.isNaN(v) ? "–" : `${Number(v).toFixed(digits)}${unit}`;

const gb = (mb: any) => (mb == null ? "–" : (mb / 1024).toFixed(1));

function tempColor(t: any) {
  if (t == null) return undefined;
  if (t >= 90) return "#ff6b6b";
  if (t >= 80) return "#ffb84d";
  return undefined;
}

function StatGrid({ rows }: { rows: [string, string, string?][] }) {
  return (
    <div style={{ display: "grid", gridTemplateColumns: "auto 1fr", columnGap: 10, rowGap: 3, fontSize: 13, width: "100%" }}>
      {rows.map(([k, v, color]) => (
        <Fragment key={k}>
          <div style={{ color: "#8b929a" }}>{k}</div>
          <div style={{ textAlign: "right", color: color ?? "white", fontVariantNumeric: "tabular-nums" }}>{v}</div>
        </Fragment>
      ))}
    </div>
  );
}

function Sub({ title }: { title: string }) {
  return <div style={{ fontSize: 11, letterSpacing: 1, color: "#59bf40", marginTop: 6, textTransform: "uppercase" }}>{title}</div>;
}

// ---------------------------------------------------------------- panel

function Content() {
  const [st, setSt] = useState<State | null>(null);
  const [m, setM] = useState<Metrics | null>(null);
  const [showTweaks, setShowTweaks] = useState(false);

  useEffect(() => {
    reportRunningApp().then(() => getState().then(setSt));
    let alive = true;
    const tick = async () => {
      try {
        const data = await getMetrics();
        if (alive) setM(data);
      } catch (e) {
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

  if (!st) return <PanelSection title="UltraMax">Loading…</PanelSection>;

  const presetOpts = st.presets.map((p) => ({ data: p.id, label: p.label }));
  const gameOpts = [{ data: "default", label: "Use default" }, ...presetOpts];
  const modeLabel = st.presets.find((p) => p.id === st.active_mode)?.label ?? st.active_mode;

  const update = (p: Promise<State>) =>
    p.then((x) => {
      setSt(x);
      if (x.errors?.length) toaster.toast({ title: "UltraMax", body: x.errors.join("; ") });
    });

  return (
    <>
      <PanelSection title="Boost">
        <PanelSectionRow>
          <ToggleField
            label="UltraMax"
            description={
              st.enabled ? (st.app_id ? `Active: ${modeLabel}` : "Armed. Applies when a game starts.") : "Off. Deck is at stock settings."
            }
            checked={st.enabled}
            onChange={(v) => update(setEnabled(v))}
          />
        </PanelSectionRow>
        <PanelSectionRow>
          <DropdownItem
            label="Default mode"
            rgOptions={presetOpts.filter((o) => o.data !== "off")}
            selectedOption={st.default_mode}
            onChange={(o) => update(setDefaultMode(o.data))}
          />
        </PanelSectionRow>
        {st.app_id ? (
          <PanelSectionRow>
            <DropdownItem
              label={`This game${st.app_name ? `: ${st.app_name}` : ""}`}
              rgOptions={gameOpts}
              selectedOption={st.game_mode}
              onChange={(o) => update(setGameMode(o.data))}
            />
          </PanelSectionRow>
        ) : null}
        {m?.safety ? (
          <PanelSectionRow>
            <Focusable style={{ width: "100%" }}>
              <Sub title="Safety" />
              <StatGrid
                rows={[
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
                ]}
              />
              {m.safety.reason ? <div style={{ fontSize: 11, color: "#8b929a", marginTop: 3 }}>{m.safety.reason}</div> : null}
            </Focusable>
          </PanelSectionRow>
        ) : null}
        {m?.auto ? (
          <PanelSectionRow>
            <Focusable style={{ width: "100%" }}>
              <Sub title="Auto controller" />
              <StatGrid
                rows={[
                  ["Game is", m.auto.bound],
                  ["CPU cap", `${m.auto.cpu_cap_mhz} / ${m.auto.cpu_max_mhz} MHz`],
                  ["GPU pinned", m.auto.gpu_pinned ? "yes (stock max)" : "no (auto)"],
                ]}
              />
              <div style={{ fontSize: 11, color: "#8b929a", marginTop: 3 }}>{m.auto.last_action}</div>
            </Focusable>
          </PanelSectionRow>
        ) : null}
        <PanelSectionRow>
          <ButtonItem layout="below" onClick={() => setShowTweaks(!showTweaks)}>
            {showTweaks ? "Hide tweak details" : "Show tweak details"}
          </ButtonItem>
        </PanelSectionRow>
        {showTweaks && (
          <PanelSectionRow>
            <Focusable style={{ fontSize: 12 }}>
              {st.tweaks.map((t) => (
                <div key={t.id} style={{ marginBottom: 6 }}>
                  <div style={{ color: t.applied ? "#59bf40" : t.available ? "white" : "#8b929a" }}>
                    {t.applied ? "● " : "○ "}
                    {t.label} {t.detail && `(${t.detail})`} {!t.available && "(not supported here)"}
                  </div>
                  <div style={{ color: "#8b929a" }}>{t.desc}</div>
                </div>
              ))}
            </Focusable>
          </PanelSectionRow>
        )}
        <PanelSectionRow>
          <ButtonItem layout="below" onClick={() => update(revertNow().then(async (x) => (await restoreAllUpscaler(), x)))}>
            Revert everything to stock
          </ButtonItem>
        </PanelSectionRow>
        <PanelSectionRow>
          <ButtonItem
            layout="below"
            onClick={() => {
              Navigation.CloseSideMenus();
              Navigation.Navigate(LOGS_ROUTE);
            }}
          >
            Open error &amp; crash logs
          </ButtonItem>
        </PanelSectionRow>
      </PanelSection>

      {SAFE_MODE ? (
        <PanelSection title="Safe mode">
          <PanelSectionRow>
            <div style={{ fontSize: 12, color: "#ffb84d" }}>
              Steam restarted while UltraMax was loading, so the upscaler and Steam hooks are paused. Tuning, safety and stats
              still work. Details are in the error log.
            </div>
          </PanelSectionRow>
          <PanelSectionRow>
            <ButtonItem
              layout="below"
              onClick={() =>
                exitSafeMode().then(() =>
                  toaster.toast({ title: "UltraMax", body: "Safe mode off. It takes effect the next time Steam starts." }),
                )
              }
            >
              Turn off safe mode
            </ButtonItem>
          </PanelSectionRow>
        </PanelSection>
      ) : (
        <ErrorBoundary where="upscaler panel">
          <UpscalerPanel appId={st.app_id} />
      <FrameGenPanel appId={st.app_id} />
        </ErrorBoundary>
      )}

      <PanelSection title="Live stats">
        <PanelSectionRow>
          <Focusable style={{ width: "100%" }}>
            {m ? (
              <>
                <Sub title="Frame rate" />
                <StatGrid
                  rows={
                    st.app_id
                      ? m.fps_available === false
                        ? [["FPS", "unavailable"]]
                        : [
                            ["FPS (1 s avg)", f(m.fps, 0)],
                            ["1% low (10 s)", f(m.fps_low1, 0)],
                            ["Frametime", f(m.frametime_ms, 1, " ms")],
                          ]
                      : [["FPS", "no game running"]]
                  }
                />
                <Sub title="CPU" />
                <StatGrid
                  rows={[
                    ["Load", f(m.cpu_load, 0, "%")],
                    ["Clock avg / max", `${f(m.cpu_mhz_avg)} / ${f(m.cpu_mhz_max)} MHz`],
                    ["Temp", f(m.cpu_temp, 0, " °C"), tempColor(m.cpu_temp)],
                    ["Governor", m.cpu_governor ?? "–"],
                  ]}
                />
                <Sub title="GPU" />
                <StatGrid
                  rows={[
                    ["Load", f(m.gpu_load, 0, "%")],
                    ["Clock", f(m.gpu_mhz, 0, " MHz")],
                    ["Temp", f(m.gpu_temp, 0, " °C"), tempColor(m.gpu_temp)],
                    ["VRAM", `${gb(m.vram_used_mb)} / ${gb(m.vram_total_mb)} GB`],
                    ["Clock mode", m.gpu_level ?? "–"],
                  ]}
                />
                <Sub title="Power" />
                <StatGrid
                  rows={[
                    ["APU power", f(m.apu_watts, 1, " W")],
                    ["TDP limit (slow / fast)", `${f(m.tdp_slow_w, 0)} / ${f(m.tdp_fast_w, 0)} W`],
                    ["Fan", f(m.fan_rpm, 0, " RPM")],
                  ]}
                />
                <Sub title="Memory" />
                <StatGrid
                  rows={[
                    ["RAM", `${gb(m.ram_used_mb)} / ${gb(m.ram_total_mb)} GB`],
                    ["Swap", `${gb(m.swap_used_mb)} / ${gb(m.swap_total_mb)} GB`],
                    ["Swappiness / THP", `${m.swappiness ?? "–"} / ${m.thp ?? "–"}`],
                  ]}
                />
                <Sub title="Battery" />
                <StatGrid
                  rows={[
                    ["Charge", `${f(m.bat_pct, 0, "%")} ${m.bat_status ? `(${m.bat_status})` : ""}`],
                    ["Draw", f(m.bat_watts, 1, " W")],
                    ["Time left", m.bat_minutes ? `${Math.floor(m.bat_minutes / 60)}h ${m.bat_minutes % 60}m` : "–"],
                  ]}
                />
              </>
            ) : (
              "Reading sensors…"
            )}
          </Focusable>
        </PanelSectionRow>
      </PanelSection>

      <ErrorBoundary where="diagnostics">
        <DiagnosticsSection />
      </ErrorBoundary>

      <ErrorBoundary where="updates">
        <UpdatesSection />
      </ErrorBoundary>

      <div style={{ textAlign: "center", fontSize: 11, color: "#8b929a", padding: "8px 0 14px" }}>
        UltraMax v{st.version ?? "?"}
        {SAFE_MODE ? " · safe mode" : ""}
      </div>
    </>
  );
}

export default definePlugin(() => {
  // Track game start/stop even while the menu is closed, so per-game
  // profiles apply on launch and the Deck goes back to stock on exit.
  let reg: any = null;
  let unwatchPerf: () => void = () => {};
  let poll: any = null;
  let alive = true;

  // Nothing touches SteamClient synchronously here. Startup runs after a
  // short delay (past Decky's own 5 s startup crash check), every step is
  // isolated, and a start that never completes puts the next one in safe mode.
  (async () => {
    try {
      const b = await frontendBootBegin();
      SAFE_MODE = b.safe_mode;
    } catch (e) {
      console.error("UltraMax: boot guard unavailable", e);
    }
    await sleepMs(6000);
    if (!alive) return;
    if (SAFE_MODE) {
      toaster.toast({ title: "UltraMax safe mode", body: "Steam restarted during startup, so Steam hooks are paused. Tuning still works." });
      let last = -1;
      poll = setInterval(() => {
        const a = currentApp();
        if (a.id !== last) {
          last = a.id;
          setRunningApp(a.id, a.name).catch(() => {});
        }
      }, 3000);
    } else {
      try {
        unwatchPerf = watchPerfState();
      } catch (e) {
        logFrontendError("startup: perf watch", String(e)).catch(() => {});
      }
      try {
        reg = SteamClient.GameSessions.RegisterForAppLifetimeNotifications(() => {
          setTimeout(() => reportRunningApp().catch((e) => logFrontendError("app change", String(e))), 1500);
        });
      } catch (e) {
        logFrontendError("startup: lifetime hook", String(e)).catch(() => {});
      }
      reportRunningApp().catch((e) => logFrontendError("startup: report app", String(e)));
    }
    await sleepMs(20000);
    if (alive) frontendBootOk(SAFE_MODE).catch(() => {});
  })();

  try {
    routerHook.addRoute(LOGS_ROUTE, () => (
      <ErrorBoundary where="log viewer">
        <LogsPage />
      </ErrorBoundary>
    ));
  } catch (e) {
    console.error("UltraMax: could not add log route", e);
  }

  const safetyListener = addEventListener<[string, string]>("ultramax_safety", (level, reason) => {
    const title =
      level === "lockout" ? "UltraMax: back to stock" : level === "soft" ? "UltraMax: easing off" : "UltraMax: cooled down";
    toaster.toast({ title, body: reason || "Normal tuning resumed." });
  });

  return {
    name: "UltraMax",
    titleView: <div className={staticClasses.Title}>UltraMax</div>,
    content: (
      <ErrorBoundary where="Quick Access panel">
        <Content />
      </ErrorBoundary>
    ),
    icon: <FaBolt />,
    onDismount() {
      alive = false;
      try {
        reg?.unregister?.();
        if (poll) clearInterval(poll);
        unwatchPerf();
        removeEventListener("ultramax_safety", safetyListener);
        routerHook.removeRoute(LOGS_ROUTE);
      } catch (e) {
        console.error("UltraMax: unload error", e);
      }
    },
  };
});

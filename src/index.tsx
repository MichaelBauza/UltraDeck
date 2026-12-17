import {
  ButtonItem,
  DropdownItem,
  Focusable,
  PanelSection,
  PanelSectionRow,
  Router,
  ToggleField,
  staticClasses,
} from "@decky/ui";
import { addEventListener, callable, definePlugin, removeEventListener, toaster } from "@decky/api";
import { Fragment, useEffect, useState } from "react";
import { FaBolt } from "react-icons/fa";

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
};
type Metrics = Record<string, any>;

const getState = callable<[], State>("get_state");
const setEnabled = callable<[boolean], State>("set_enabled");
const setDefaultMode = callable<[string], State>("set_default_mode");
const setGameMode = callable<[string], State>("set_game_mode");
const setRunningApp = callable<[number, string], boolean>("set_running_app");
const revertNow = callable<[], State>("revert_now");
const getMetrics = callable<[], Metrics>("get_metrics");

function currentApp(): { id: number; name: string } {
  const app = (Router as any).MainRunningApp;
  if (!app) return { id: 0, name: "" };
  return { id: Number(app.appid) || 0, name: app.display_name || "" };
}

async function reportRunningApp() {
  const a = currentApp();
  await setRunningApp(a.id, a.name);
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
          <ButtonItem layout="below" onClick={() => update(revertNow())}>
            Revert everything to stock
          </ButtonItem>
        </PanelSectionRow>
      </PanelSection>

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
    </>
  );
}

export default definePlugin(() => {
  // Track game start/stop even while the menu is closed, so per-game
  // profiles apply on launch and the Deck goes back to stock on exit.
  let reg: any = null;
  try {
    reg = SteamClient.GameSessions.RegisterForAppLifetimeNotifications(() => {
      setTimeout(reportRunningApp, 1500);
    });
  } catch (e) {
    console.error("UltraMax: could not register app lifetime notifications", e);
  }
  reportRunningApp();

  const safetyListener = addEventListener<[string, string]>("ultramax_safety", (level, reason) => {
    const title =
      level === "lockout" ? "UltraMax: back to stock" : level === "soft" ? "UltraMax: easing off" : "UltraMax: cooled down";
    toaster.toast({ title, body: reason || "Normal tuning resumed." });
  });

  return {
    name: "UltraMax",
    titleView: <div className={staticClasses.Title}>UltraMax</div>,
    content: <Content />,
    icon: <FaBolt />,
    onDismount() {
      reg?.unregister?.();
      removeEventListener("ultramax_safety", safetyListener);
    },
  };
});

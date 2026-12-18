import { ButtonItem, DropdownItem, Focusable, PanelSection, PanelSectionRow, ToggleField } from "@decky/ui";
import { callable, toaster } from "@decky/api";
import { Fragment, useEffect, useState } from "react";
import { FILTER, getInternalOverride, getResolution, perAppFor, setInternalOverride, setResolution, updatePerApp } from "./steamperf";

type Opt = { id: string; label: string };
type Preset = { label: string; res: string[]; desc: string; pixels: number; est: [number, number] };
type Measured = { key: string; label: string; fps: number; low1: number; gpu: number; vram_mb: number; minutes: number; gain: number | null };
type UpState = {
  enabled: boolean;
  default_mode: string;
  default_target: number;
  modes: Opt[];
  targets: number[];
  presets: Record<string, Preset>;
  app_id: number;
  game: null | {
    mode: string;
    target: number | null;
    half_rate: boolean;
    active_mode: string;
    preset: string | null;
    applied_res: string | null;
    apply_error: string;
    last_auto: string;
    measured: Measured[];
    effect: { status: string; message: string };
  };
  live: null | { filter: string | null; sharpness: number | null; focused_app: number | null };
  render: null | { status: string; message: string; window: string | null; output: string | null };
  sharp_user_override: boolean;
  framegen: { installed: boolean; plugin: boolean; lossless_dll: boolean; note: string };
};
type Plan =
  | { action: "none" }
  | { action: "restore"; originals: Originals }
  | { action: "apply"; preset: string; res: string[]; steam_sharp: number; gs_sharp: number; half_rate: boolean; have_originals: boolean };
type Originals = { res: string; filter?: number; scaler?: number; fsrSharpness?: number; halfRate?: boolean; profileEnabled?: boolean; internalOverride?: boolean; guessed?: boolean };

const getUpscaler = callable<[], UpState>("get_upscaler");
const setUpEnabled = callable<[boolean], UpState>("set_upscaler_enabled");
const setUpDefault = callable<[string, number], UpState>("set_upscaler_default");
const setUpGame = callable<[string, number, boolean], UpState>("set_upscaler_game");
const getPlan = callable<[number], Plan>("upscaler_plan");
const reportApplied = callable<[number, Record<string, any>], boolean>("upscaler_applied");
const restoreList = callable<[], number[]>("upscaler_restore_list");
const resetStats = callable<[], UpState>("reset_upscaler_stats");

/** Put back Steam's settings for every game UltraMax changed (after turning the upscaler off). */
export async function restoreAllUpscaler() {
  for (const id of await restoreList()) await syncUpscaler(id);
}

const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));
let syncing: Promise<void> = Promise.resolve();

/** Make Steam's settings for `appId` match the backend's plan. Serialized. */
export function syncUpscaler(appId: number): Promise<void> {
  syncing = syncing.then(() => doSync(appId)).catch((e) => console.error("UltraMax upscaler sync", e));
  return syncing;
}

async function doSync(appId: number) {
  if (!appId) return;
  const plan = await getPlan(appId);
  if (plan.action === "none") return;

  if (plan.action === "restore") {
    const o = plan.originals;
    let error = "";
    try {
      if ((await setResolution(appId, [o.res || "Default"])) === null) error = "could not restore game resolution";
      if (o.internalOverride !== undefined) await setInternalOverride(appId, o.internalOverride);
      const delta: any = {};
      for (const k of ["filter", "scaler", "fsrSharpness", "halfRate"] as const) if (o[k] !== undefined) delta[k] = o[k];
      if (Object.keys(delta).length) updatePerApp(appId, delta);
      await sleep(200);
      if (o.profileEnabled !== undefined) updatePerApp(appId, { profileEnabled: o.profileEnabled });
    } catch (e) {
      error = String(e);
    }
    await reportApplied(appId, { restored: !error, error });
    return;
  }

  // apply
  let originals: Originals | undefined;
  if (!plan.have_originals) {
    const cur = perAppFor(appId);
    originals = cur
      ? { res: await getResolution(appId), ...cur }
      : { res: await getResolution(appId), filter: FILTER.Linear, halfRate: false, profileEnabled: false, guessed: true };
  }
  // Steam's own switch state before we touch it, saved once for exact revert.
  const internalBefore = await getInternalOverride(appId);
  let error = "";
  let res: string | null = null;
  try {
    // A per-game profile keeps these changes on this game only.
    updatePerApp(appId, { profileEnabled: true });
    await sleep(200);
    updatePerApp(appId, { filter: FILTER.FSR, fsrSharpness: plan.steam_sharp, halfRate: plan.half_rate });
    res = await setResolution(appId, plan.res);
    if (!res) error = `Steam refused ${plan.res.join(" / ")}`;
    // Without this switch Steam applies Game Resolution only to an external display.
    else if (!(await setInternalOverride(appId, true)))
      error = "Couldn't turn on Steam's \"Set resolution for internal and external display\" for this game. Turn it on in the game's Properties > General.";
  } catch (e) {
    error = String(e);
  }
  await reportApplied(appId, { originals, res, error, internal_original: internalBefore });
}

// ---------------------------------------------------------------- UI

const pct = (x: number) => `${x >= 1 ? "+" : ""}${Math.round((x - 1) * 100)}%`;

function Grid({ rows }: { rows: [string, string, string?][] }) {
  return (
    <div style={{ display: "grid", gridTemplateColumns: "auto 1fr", columnGap: 10, rowGap: 3, fontSize: 12, width: "100%" }}>
      {rows.map(([k, v, c]) => (
        <Fragment key={k}>
          <div style={{ color: "#8b929a" }}>{k}</div>
          <div style={{ textAlign: "right", color: c ?? "white", fontVariantNumeric: "tabular-nums" }}>{v}</div>
        </Fragment>
      ))}
    </div>
  );
}

const Note = ({ children, color }: { children: any; color?: string }) => (
  <div style={{ fontSize: 11, color: color ?? "#8b929a", marginTop: 3 }}>{children}</div>
);

export function UpscalerPanel({ appId }: { appId: number }) {
  const [st, setSt] = useState<UpState | null>(null);

  useEffect(() => {
    let alive = true;
    const load = () => getUpscaler().then((x) => alive && setSt(x));
    load();
    const t = setInterval(load, 5000);
    return () => {
      alive = false;
      clearInterval(t);
    };
  }, [appId]);

  if (!st) return null;

  const change = async (p: Promise<UpState>) => {
    const x = await p;
    setSt(x);
    if (!x.enabled) await restoreAllUpscaler();
    if (x.app_id) {
      await syncUpscaler(x.app_id);
      const y = await getUpscaler();
      setSt(y);
      if (y.game?.apply_error) toaster.toast({ title: "UltraMax upscaler", body: y.game.apply_error });
      else if (y.game?.preset) toaster.toast({ title: "UltraMax upscaler", body: "Sharpness applies now. Restart the game for the new render resolution." });
    }
  };

  const modeOpts = st.modes.filter((m) => m.id !== "off").map((m) => ({ data: m.id, label: m.label }));
  const gameOpts = [{ data: "default", label: "Use default" }, { data: "off", label: "Off (native)" }, ...modeOpts];
  const targetOpts = st.targets.map((t) => ({ data: t, label: `${t} FPS` }));
  const g = st.game;
  const preset = g?.preset ? st.presets[g.preset] : null;
  const liveOk = st.live && st.live.filter === "fsr";

  return (
    <PanelSection title="Upscaler (UltraScale)">
      <PanelSectionRow>
        <ToggleField
          label="Upscaler"
          description={st.enabled ? "Renders games below 1280x800, FSR rebuilds the image." : "Off. Games render at native 1280x800."}
          checked={st.enabled}
          onChange={(v) => change(setUpEnabled(v))}
        />
      </PanelSectionRow>
      {st.enabled && (
        <>
          <PanelSectionRow>
            <DropdownItem
              label="Default quality"
              rgOptions={modeOpts}
              selectedOption={st.default_mode}
              onChange={(o) => change(setUpDefault(o.data, st.default_target))}
            />
          </PanelSectionRow>
          {st.default_mode === "target" && (
            <PanelSectionRow>
              <DropdownItem
                label="Default FPS target"
                rgOptions={targetOpts}
                selectedOption={st.default_target}
                onChange={(o) => change(setUpDefault(st.default_mode, o.data))}
              />
            </PanelSectionRow>
          )}
        </>
      )}
      {st.enabled && g && (
        <>
          <PanelSectionRow>
            <DropdownItem
              label="This game"
              rgOptions={gameOpts}
              selectedOption={g.mode}
              onChange={(o) => change(setUpGame(o.data, g.target ?? 0, g.half_rate))}
            />
          </PanelSectionRow>
          {g.active_mode === "target" && (
            <PanelSectionRow>
              <DropdownItem
                label="FPS target for this game"
                rgOptions={[{ data: 0, label: `Default (${st.default_target})` }, ...targetOpts]}
                selectedOption={g.target ?? 0}
                onChange={(o) => change(setUpGame(g.mode, o.data, g.half_rate))}
              />
            </PanelSectionRow>
          )}
          <PanelSectionRow>
            <ToggleField
              label="Half-rate shading"
              description="Extra ~10-20% in shader-heavy games. Blurs fine textures, so it's off in every preset."
              checked={g.half_rate}
              disabled={!g.preset}
              onChange={(v) => change(setUpGame(g.mode, g.target ?? 0, v))}
            />
          </PanelSectionRow>
          <PanelSectionRow>
            <Focusable style={{ width: "100%" }}>
              {preset ? (
                <>
                  <Grid
                    rows={[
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
                    ]}
                  />
                  {st.render?.message && (
                    <Note color={st.render.status === "ok" ? "#59bf40" : "#ffb84d"}>{st.render.message}</Note>
                  )}
                  <Note>{preset.desc}</Note>
                  {st.sharp_user_override && <Note>You moved Steam's FSR sharpness slider, so UltraMax left your value.</Note>}
                  {g.active_mode === "target" && g.last_auto && <Note>Target FPS: {g.last_auto}</Note>}
                </>
              ) : (
                <Note>Native resolution for this game. UltraMax still records its FPS as the baseline for the measured gain below.</Note>
              )}
              {g.apply_error && <Note color="#ff6b6b">{g.apply_error}</Note>}
            </Focusable>
          </PanelSectionRow>
          {g.measured.length > 0 && (
            <PanelSectionRow>
              <Focusable style={{ width: "100%" }}>
                <div style={{ fontSize: 11, letterSpacing: 1, color: "#59bf40", textTransform: "uppercase" }}>Measured on this Deck</div>
                <Grid
                  rows={g.measured.map((m) => [
                    `${m.label} (${m.minutes} min)`,
                    `${m.fps} fps · 1% ${m.low1}${m.gain ? ` · ${pct(m.gain)}` : ""}`,
                    m.gain && m.gain >= 1.45 ? "#59bf40" : undefined,
                  ])}
                />
                {g.effect?.message ? (
                  <Note color={g.effect.status === "helps" ? "#59bf40" : "#ffb84d"}>{g.effect.message}</Note>
                ) : (
                  <Note>Gain is vs this game's native sessions (upscaler Off). Play a few minutes of each to compare.</Note>
                )}
                <Note>Changed the game's own graphics settings? Reset so old numbers don't mix in.</Note>
              </Focusable>
            </PanelSectionRow>
          )}
          {g.measured.length > 0 && (
            <PanelSectionRow>
              <ButtonItem layout="below" onClick={() => resetStats().then(setSt)}>
                Reset measurements for this game
              </ButtonItem>
            </PanelSectionRow>
          )}
        </>
      )}
      {st.enabled && (
        <PanelSectionRow>
          <Focusable style={{ width: "100%" }}>
            <Grid rows={[["Frame generation (lsfg-vk)", st.framegen.installed ? "installed" : "not installed", st.framegen.installed ? "#59bf40" : undefined]]} />
            <Note>{st.framegen.note} Doubles shown frames but adds latency and some ghosting, so it isn't part of the presets.</Note>
          </Focusable>
        </PanelSectionRow>
      )}
    </PanelSection>
  );
}

import { DropdownItem, Focusable, PanelSection, PanelSectionRow, ToggleField } from "@decky/ui";
import { callable } from "@decky/api";
import { useEffect, useState } from "react";

type FG = {
  layer: string | null;
  dll: string | null;
  decky_plugin: string | null;
  ready: boolean;
  managed_here: boolean;
  steps: string[];
  app_id: number;
  game: null | { enabled: boolean; exe: string | null; multiplier: number; flow_scale: number; performance_mode: boolean };
  multipliers: number[];
  flow_scales: number[];
  error: string;
};

const getFG = callable<[], FG>("get_framegen");
const setFG = callable<[boolean, number, number, boolean], FG>("set_framegen_game");

const Note = ({ children, color }: { children: any; color?: string }) => (
  <div style={{ fontSize: 11, color: color ?? "#8b929a", marginTop: 3 }}>{children}</div>
);

export function FrameGenPanel({ appId }: { appId: number }) {
  const [st, setSt] = useState<FG | null>(null);
  useEffect(() => {
    let alive = true;
    const load = () => getFG().then((x) => alive && setSt(x));
    load();
    const t = setInterval(load, 8000);
    return () => {
      alive = false;
      clearInterval(t);
    };
  }, [appId]);
  if (!st) return null;

  const g = st.game;
  const save = (p: Partial<NonNullable<FG["game"]>>) => {
    if (!g) return;
    const n = { ...g, ...p };
    setFG(n.enabled, n.multiplier, n.flow_scale, n.performance_mode).then(setSt);
  };

  return (
    <PanelSection title="Frame generation (lsfg-vk)">
      <PanelSectionRow>
        <Focusable style={{ width: "100%" }}>
          <Note>
            Makes extra frames by estimating motion between the last two real frames, like Lossless Scaling. Works in any
            game, no game data needed. Shown FPS goes up about 1.7-1.9x at 2x, but controls still respond at the real frame
            rate plus a little delay, and fast edges or the HUD can shimmer.
          </Note>
          {!st.ready && (
            <>
              <Note color="#ffb84d">Not set up yet:</Note>
              {st.steps.map((s, i) => (
                <Note key={i} color="#ffb84d">
                  {i + 1}. {s}
                </Note>
              ))}
            </>
          )}
          {st.ready && st.decky_plugin && (
            <>
              <Note color="#59bf40">
                Ready: lsfg-vk and Lossless Scaling are installed, managed by the {st.decky_plugin} plugin.
              </Note>
              <Note>
                To use it in a game: open the {st.decky_plugin} plugin, set the multiplier (2x is best), press Copy Launch
                Option, then paste it into the game's Properties &gt; General &gt; Launch Options and restart the game. Cap
                the game at 45 FPS in Steam's Performance menu for an even 90.
              </Note>
            </>
          )}
          {!st.ready && st.decky_plugin && !st.layer && (
            <Note>The {st.decky_plugin} plugin is installed: use its Install lsfg-vk button.</Note>
          )}
        </Focusable>
      </PanelSectionRow>
      {st.managed_here && !g && (
        <PanelSectionRow>
          <Note>Start a game to turn frame generation on for it.</Note>
        </PanelSectionRow>
      )}
      {st.managed_here && g && (
        <>
          <PanelSectionRow>
            <ToggleField
              label="Frame generation for this game"
              description={g.exe ? `Matches ${g.exe}. Turning it on or off applies at the next launch.` : "Game executable not found yet."}
              checked={g.enabled}
              onChange={(v) => save({ enabled: v })}
            />
          </PanelSectionRow>
          {g.enabled && (
            <>
              <PanelSectionRow>
                <DropdownItem
                  label="Multiplier"
                  description="2x is the best balance. 3x/4x need a steady base frame rate."
                  rgOptions={st.multipliers.map((m) => ({ data: m, label: `${m}x` }))}
                  selectedOption={g.multiplier}
                  onChange={(o) => save({ multiplier: o.data })}
                />
              </PanelSectionRow>
              <PanelSectionRow>
                <DropdownItem
                  label="Motion quality (flow scale)"
                  description="Lower is faster with more artifacts. 0.8 suits the Deck's 800p screen."
                  rgOptions={st.flow_scales.map((f) => ({ data: f, label: `${Math.round(f * 100)}%` }))}
                  selectedOption={g.flow_scale}
                  onChange={(o) => save({ flow_scale: o.data })}
                />
              </PanelSectionRow>
              <PanelSectionRow>
                <ToggleField
                  label="Performance mode"
                  description="Lighter model, small quality cost. Recommended on the Deck."
                  checked={g.performance_mode}
                  onChange={(v) => save({ performance_mode: v })}
                />
              </PanelSectionRow>
              <PanelSectionRow>
                <Note>
                  Multiplier, quality and performance mode change live. For the smoothest result, cap the game at half
                  your refresh rate in Steam's Performance menu (e.g. 45 FPS at 90 Hz).
                </Note>
              </PanelSectionRow>
            </>
          )}
        </>
      )}
      {st.error && (
        <PanelSectionRow>
          <Note color="#ff6b6b">{st.error}</Note>
        </PanelSectionRow>
      )}
    </PanelSection>
  );
}

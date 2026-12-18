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

declare const SteamClient: any;

export const FILTER = { Linear: 1, Nearest: 2, FSR: 3, NIS: 4 } as const;

export type PerApp = {
  halfRate?: boolean;
  fsrSharpness?: number;
  profileEnabled?: boolean;
  filter?: number;
  scaler?: number;
};

const FIELDS: [keyof PerApp, number][] = [
  ["halfRate", 3],
  ["fsrSharpness", 9],
  ["profileEnabled", 14],
  ["filter", 24],
  ["scaler", 25],
];

// ------------------------------------------------------------ protobuf bits

function varint(v: bigint, out: number[]) {
  if (v < 0n) v = (1n << 64n) + v; // two's complement for negative int32/64
  while (v > 0x7fn) {
    out.push(Number(v & 0x7fn) | 0x80);
    v >>= 7n;
  }
  out.push(Number(v));
}

const key = (field: number, wire: number, out: number[]) => varint(BigInt(field * 8 + wire), out);

function scalar(field: number, value: number | boolean | bigint, out: number[]) {
  key(field, 0, out);
  varint(typeof value === "bigint" ? value : BigInt(typeof value === "boolean" ? (value ? 1 : 0) : value), out);
}

function message(field: number, body: number[], out: number[]) {
  key(field, 2, out);
  varint(BigInt(body.length), out);
  out.push(...body);
}

type Fields = Map<number, (bigint | Uint8Array)[]>;

function decode(buf: Uint8Array): Fields {
  const out: Fields = new Map();
  let i = 0;
  const rv = (): bigint => {
    let r = 0n;
    let s = 0n;
    for (;;) {
      const b = buf[i++];
      r |= BigInt(b & 0x7f) << s;
      if (!(b & 0x80)) return r;
      s += 7n;
    }
  };
  while (i < buf.length) {
    const k = Number(rv());
    const field = k >> 3;
    const wire = k & 7;
    let val: bigint | Uint8Array;
    if (wire === 0) val = rv();
    else if (wire === 2) {
      const n = Number(rv());
      val = buf.subarray(i, i + n);
      i += n;
    } else if (wire === 1) {
      i += 8;
      continue;
    } else if (wire === 5) {
      i += 4;
      continue;
    } else break;
    if (!out.has(field)) out.set(field, []);
    out.get(field)!.push(val);
  }
  return out;
}

const sub = (f: Fields, n: number) => {
  const v = f.get(n)?.[0];
  return v instanceof Uint8Array ? decode(v) : undefined;
};
const num = (f: Fields | undefined, n: number) => {
  const v = f?.get(n)?.slice(-1)[0];
  return typeof v === "bigint" ? v : undefined;
};

// ------------------------------------------------------------ game ids

/** Steam's 64-bit game id: plain appid for Steam games, shortcut form for non-Steam games. */
export function gameIdFor(appId: number): bigint {
  const a = BigInt(appId >>> 0);
  return appId > 0x7fffffff || appId < 0 ? (a << 32n) | 0x02000000n : a;
}

// ------------------------------------------------------------ state

let lastState: { gameId: bigint; perApp: PerApp } | null = null;
let reg: any = null;

export function watchPerfState() {
  try {
    reg = SteamClient.System.Perf.RegisterForStateChanges((data: ArrayBuffer) => {
      try {
        const st = decode(new Uint8Array(data));
        const perApp = sub(sub(st, 2) ?? new Map(), 2);
        const gid = num(st, 4) ?? num(st, 3) ?? 0n;
        const p: PerApp = {};
        for (const [name, field] of FIELDS) {
          const v = num(perApp, field);
          if (v === undefined) continue;
          (p as any)[name] = name === "halfRate" || name === "profileEnabled" ? v !== 0n : Number(BigInt.asIntN(32, v));
        }
        lastState = { gameId: gid, perApp: p };
      } catch (e) {
        console.error("UltraMax: perf state decode failed", e);
      }
    });
  } catch (e) {
    console.error("UltraMax: cannot watch perf state", e);
  }
  return () => reg?.unregister?.();
}

/** Current per-game perf settings if Steam's last state is for this game. */
export function perAppFor(appId: number): PerApp | null {
  const s = lastState;
  return s && s.gameId === gameIdFor(appId) ? { ...s.perApp } : null;
}

// ------------------------------------------------------------ writes

function toBase64(bytes: number[]) {
  let s = "";
  for (const b of bytes) s += String.fromCharCode(b);
  return btoa(s);
}

export function updatePerApp(appId: number, delta: PerApp) {
  const per: number[] = [];
  for (const [name, field] of FIELDS) {
    const v = delta[name];
    if (v !== undefined) scalar(field, v as any, per);
  }
  const settings: number[] = [];
  message(2, per, settings);
  const out: number[] = [];
  scalar(1, gameIdFor(appId), out);
  message(3, settings, out);
  return SteamClient.System.Perf.UpdateSettings(toBase64(out));
}

const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));

export async function getResolution(appId: number): Promise<string> {
  try {
    return (await SteamClient.Apps.GetResolutionOverrideForApp(appId)) || "Default";
  } catch {
    return "Default";
  }
}

/** Try each resolution until Steam keeps one. Returns the one that stuck, or null. */
export async function setResolution(appId: number, candidates: string[]): Promise<string | null> {
  for (const r of candidates) {
    try {
      SteamClient.Apps.SetAppResolutionOverride(appId, r);
    } catch (e) {
      console.error("UltraMax: SetAppResolutionOverride failed", e);
      return null;
    }
    for (let i = 0; i < 10; i++) {
      await sleep(150);
      if ((await getResolution(appId)) === r) return r;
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

function appDetails(appId: number): Promise<any | null> {
  return new Promise((resolve) => {
    let done = false;
    let reg: any;
    const finish = (v: any) => {
      if (done) return;
      done = true;
      clearTimeout(t);
      try {
        reg?.unregister?.();
      } catch {
        /* ignore */
      }
      resolve(v);
    };
    const t = setTimeout(() => finish(null), 1500);
    try {
      reg = SteamClient.Apps.RegisterForAppDetails(appId, (d: any) => {
        if (d && Object.keys(d).length) finish(d);
      });
    } catch {
      finish(null);
    }
  });
}

export async function getInternalOverride(appId: number): Promise<boolean | null> {
  const d = await appDetails(appId);
  return d && typeof d.bOverrideInternalResolution === "boolean" ? d.bOverrideInternalResolution : null;
}

/** Make the switch match `value`. Returns true if it ends up there. */
export async function setInternalOverride(appId: number, value: boolean): Promise<boolean> {
  const cur = await getInternalOverride(appId);
  if (cur === value) return true;
  try {
    SteamClient.Apps.ToggleOverrideResolutionForInternalDisplay(appId);
  } catch (e) {
    console.error("UltraMax: ToggleOverrideResolutionForInternalDisplay failed", e);
    return false;
  }
  for (let i = 0; i < 10; i++) {
    await sleep(150);
    if ((await getInternalOverride(appId)) === value) return true;
  }
  return false;
}

import type { Theme } from "../theme";

export interface Palette {
  blend: GlobalCompositeOperation;
  network: string;
  comets: { main: string; second: string; rare: string };
  core: string;
  silk: { thread: string; shine: string; strength: number; glow: number };
}

/** The colours of the background as "red, green, blue". On a dark page light adds up, as real light does. On a light
 *  page that would be invisible, so there the comets are drawn like ink. */
export const PALETTES: Record<Theme, Palette> = {
  lunar: {
    blend: "lighter",
    network: "206, 184, 132",
    comets: { main: "255, 214, 122", second: "255, 240, 204", rare: "255, 178, 72" },
    core: "255, 253, 244",
    silk: { thread: "214, 166, 74", shine: "255, 230, 166", strength: 0.42, glow: 1 },
  },
  dark: {
    blend: "lighter",
    network: "172, 176, 190",
    comets: { main: "206, 216, 236", second: "255, 255, 255", rare: "240, 214, 150" },
    core: "255, 255, 255",
    silk: { thread: "136, 144, 164", shine: "226, 234, 250", strength: 0.26, glow: 0.5 },
  },
  light: {
    blend: "source-over",
    network: "104, 92, 62",
    comets: { main: "176, 132, 42", second: "138, 104, 34", rare: "198, 112, 40" },
    core: "96, 70, 16",
    silk: { thread: "206, 180, 120", shine: "255, 250, 232", strength: 0.5, glow: 1.8 },
  },
};

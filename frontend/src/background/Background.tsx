import { useEffect, useRef } from "react";

import { currentTheme, useTheme } from "../theme";
import { useReducedMotion } from "../useMedia";
import { PALETTES } from "./palettes";
import { createScene } from "./scene";
import { paintSilk } from "./silk";

const LONGEST_STEP = 0.05; // seconds. After a pause the comets go on instead of jumping.
const sharpness = () => Math.min(2, window.devicePixelRatio || 1);

/** The silk doesn't move, so it's painted only when the theme or the size of the window changes. */
function Silk() {
  const theme = useTheme();
  const canvas = useRef<HTMLCanvasElement>(null);

  useEffect(() => {
    const element = canvas.current!;
    const context = element.getContext("2d");
    if (!context) return;
    let waiting = 0;
    function paint() {
      const { innerWidth: width, innerHeight: height } = window;
      const scale = sharpness();
      element.width = Math.round(width * scale);
      element.height = Math.round(height * scale);
      context!.setTransform(scale, 0, 0, scale, 0, 0);
      paintSilk(context!, width, height, PALETTES[theme]);
    }
    function paintSoon() {
      window.clearTimeout(waiting);
      waiting = window.setTimeout(paint, 120); // once after resizing, not for every step of it
    }
    paint();
    window.addEventListener("resize", paintSoon);
    return () => {
      window.clearTimeout(waiting);
      window.removeEventListener("resize", paintSoon);
    };
  }, [theme]);

  return <canvas ref={canvas} className="silk" />;
}

/** A citation network with comets travelling along it. */
function Comets({ quiet }: { quiet: boolean }) {
  const canvas = useRef<HTMLCanvasElement>(null);
  const scene = useRef<ReturnType<typeof createScene>>(null);
  const still = useReducedMotion();
  const theme = useTheme();

  useEffect(() => {
    const context = canvas.current!.getContext("2d");
    if (!context) return; // a browser without canvas shows the plain colour
    const current = createScene(canvas.current!, context, PALETTES[currentTheme()]);
    scene.current = current;
    const fit = () => current.resize(window.innerWidth, window.innerHeight, sharpness());
    let frame = 0;
    let last = 0;

    function tick(now: number) {
      current.advance(Math.min(LONGEST_STEP, last ? (now - last) / 1000 : 0));
      last = now;
      current.draw();
      frame = requestAnimationFrame(tick);
    }
    function start() {
      cancelAnimationFrame(frame);
      last = 0;
      if (still) current.draw();
      else if (!document.hidden) frame = requestAnimationFrame(tick);
    }
    function refit() {
      fit();
      if (still) current.draw();
    }
    fit();
    start();
    window.addEventListener("resize", refit);
    document.addEventListener("visibilitychange", start);
    return () => {
      cancelAnimationFrame(frame);
      window.removeEventListener("resize", refit);
      document.removeEventListener("visibilitychange", start);
    };
  }, [still]);

  useEffect(() => {
    scene.current?.setQuiet(quiet, still);
    scene.current?.setPalette(PALETTES[theme]);
    if (still) scene.current?.draw();
  }, [quiet, still, theme]);

  return <canvas ref={canvas} />;
}

/** Golden silk and comets behind every page. It's mounted once, so it goes on when the page changes. */
export function Background({ quiet }: { quiet: boolean }) {
  return (
    <div className={quiet ? "background background-quiet" : "background"} aria-hidden>
      <Silk />
      <Comets quiet={quiet} />
    </div>
  );
}

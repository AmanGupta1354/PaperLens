// Draws the comet network on a canvas. The glows are drawn once into small pictures and then only copied, which is much
// faster than blurring them again in every frame.
import { alongTail, drifted, layOut, move, neighboursOf, NETWORK, newComet, seededRandom, type Comet, type Point } from "./network";
import type { Palette } from "./palettes";

const EDGE = 60; // the network is a little larger than the screen, so it has no visible end
const TAIL_SPACING = 2.5;

type Draw = (context: CanvasRenderingContext2D) => void;
type Stops = [number, string][];

function paint(width: number, height: number, sharpness: number, draw: Draw) {
  const picture = document.createElement("canvas");
  picture.width = Math.ceil(width * sharpness);
  picture.height = Math.ceil(height * sharpness);
  const context = picture.getContext("2d")!;
  context.scale(sharpness, sharpness);
  draw(context);
  return picture;
}

const glow = (sharpness: number, stops: Stops) =>
  paint(64, 64, sharpness, (context) => {
    const gradient = context.createRadialGradient(32, 32, 0, 32, 32, 32);
    for (const [offset, colour] of stops) gradient.addColorStop(offset, colour);
    context.fillStyle = gradient;
    context.fillRect(0, 0, 64, 64);
  });

const softGlow = (rgb: string): Stops => [
  [0, `rgba(${rgb}, 0.9)`],
  [0.25, `rgba(${rgb}, 0.35)`],
  [0.6, `rgba(${rgb}, 0.07)`],
  [1, `rgba(${rgb}, 0)`],
];
const hotCore = (rgb: string): Stops => [
  [0, `rgba(${rgb}, 1)`],
  [0.3, `rgba(${rgb}, 0.85)`],
  [1, `rgba(${rgb}, 0)`],
];

const cometsFor = (width: number) => (width < 700 ? 6 : width < 1100 ? 10 : width < 1500 ? 12 : 14);

export function createScene(canvas: HTMLCanvasElement, context: CanvasRenderingContext2D, firstPalette: Palette) {
  const { size, links, names } = NETWORK;
  const neighbours = neighboursOf(size, links);
  const random = seededRandom(7);
  const paperGlow = new Array<number>(size).fill(0);
  const comets: Comet[] = [];
  let homes: Point[] = [];
  let points: Point[] = [];
  let [width, height, sharpness] = [0, 0, 0];
  let palette = firstPalette;
  let glows: Record<Comet["colour"], HTMLCanvasElement>;
  let hot: HTMLCanvasElement;
  let time = 0;
  let quiet = false;
  let brightness = 1;

  const target = (index: number) => (index < (quiet ? cometsFor(width) / 2 : cometsFor(width)) ? 1 : 0);

  function advance(seconds: number) {
    time += seconds;
    points = homes.map((home, index) => drifted(home, index, time));
    const ease = 1 - Math.exp(-seconds * 1.6);
    brightness += ((quiet ? 0.5 : 1) - brightness) * ease;
    paperGlow.forEach((value, index) => (paperGlow[index] = value * Math.exp(-seconds * 2.2)));
    comets.forEach((comet, index) => {
      comet.strength += (target(index) - comet.strength) * ease; // comets fade in and out, they never pop up
      for (const paper of move(comet, seconds, points, neighbours, random))
        paperGlow[paper] = Math.max(paperGlow[paper], comet.strength);
    });
  }

  /** A new size gets a new layout, so the network always fills the screen. The comets go on from the same papers. */
  function resize(newWidth: number, newHeight: number, newSharpness: number) {
    if (newWidth === width && newHeight === height && newSharpness === sharpness) return;
    const newLayout = newWidth !== width || Math.abs(newHeight - height) > 120; // not when a phone hides its address bar
    [width, height] = [newWidth, newHeight];
    canvas.width = Math.round(width * newSharpness);
    canvas.height = Math.round(height * newSharpness);
    if (newSharpness !== sharpness) {
      sharpness = newSharpness;
      preparePictures();
    }
    if (!newLayout) return;
    homes = layOut(size, links, width + 2 * EDGE, height + 2 * EDGE, seededRandom(11)).map(({ x, y }) => ({
      x: x - EDGE,
      y: y - EDGE,
    }));
    while (comets.length < cometsFor(width)) comets.push(newComet(comets.length, neighbours, random));
    comets.forEach((comet) => (comet.trail = []));
    for (let i = 0; i < 150; i++) advance(1 / 50); // three seconds nobody sees, so every comet starts with its full tail
  }

  function preparePictures() {
    const { main, second, rare } = palette.comets;
    glows = {
      main: glow(sharpness, softGlow(main)),
      second: glow(sharpness, softGlow(second)),
      rare: glow(sharpness, softGlow(rare)),
    };
    hot = glow(sharpness, hotCore(palette.core));
  }

  function stamp(picture: HTMLCanvasElement, { x, y }: Point, radius: number, alpha: number) {
    context.globalAlpha = Math.min(1, alpha);
    context.drawImage(picture, x - radius, y - radius, radius * 2, radius * 2);
  }

  function draw() {
    context.setTransform(sharpness, 0, 0, sharpness, 0, 0);
    context.globalCompositeOperation = "source-over";
    context.globalAlpha = brightness;
    context.clearRect(0, 0, width, height);

    context.strokeStyle = `rgba(${palette.network}, 0.13)`;
    context.lineWidth = 1;
    context.beginPath();
    for (const [a, b] of links) {
      context.moveTo(points[a].x, points[a].y);
      context.lineTo(points[b].x, points[b].y);
    }
    context.stroke();
    context.fillStyle = `rgba(${palette.network}, 0.45)`;
    context.beginPath();
    for (const { x, y } of points) {
      context.moveTo(x + 2, y);
      context.arc(x, y, 2, 0, Math.PI * 2);
    }
    context.fill();
    // Words only fit in the free space around the picture on the start page.
    if (!quiet && width >= 1024) {
      context.font = "13px 'Source Serif 4 Variable', Georgia, serif";
      for (const { text, paper } of names) {
        const { x, y } = points[paper];
        if (x > width / 2 && y < height * 0.78) context.fillText(text, x + 8, y + 4);
      }
    }

    context.globalCompositeOperation = palette.blend;
    paperGlow.forEach((value, index) => value > 0.02 && stamp(glows.main, points[index], 20, value * 0.75 * brightness));
    for (const comet of comets) {
      const light = comet.strength * brightness;
      if (light < 0.01 || !comet.trail.length) continue;
      for (const mark of alongTail(comet, TAIL_SPACING)) {
        const left = 1 - mark.part;
        stamp(glows[comet.colour], mark, 1.5 + 8 * left ** 1.4, 0.34 * left ** 1.7 * light);
        if (mark.part < 0.45)
          stamp(hot, mark, 0.6 + 2.2 * (1 - mark.part / 0.45), 0.3 * (1 - mark.part / 0.45) ** 1.5 * light);
      }
      stamp(glows[comet.colour], comet.trail[0], 24, 0.75 * light);
      stamp(hot, comet.trail[0], 5, light);
    }
    context.globalAlpha = 1;
  }

  return {
    advance,
    draw,
    resize,
    setPalette(value: Palette) {
      palette = value;
      preparePictures();
    },
    setQuiet(value: boolean, atOnce: boolean) {
      quiet = value;
      if (!atOnce) return;
      brightness = quiet ? 0.5 : 1;
      comets.forEach((comet, index) => (comet.strength = target(index)));
    },
  };
}

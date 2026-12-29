import type { CSSProperties } from "react";

import { chooseTheme, THEMES, useTheme, type Theme } from "../theme";

const NAMES: Record<Theme, string> = { light: "Light", lunar: "Lunar", dark: "Dark" };
const RAYS = [0, 45, 90, 135, 180, 225, 270, 315];

/** A glass switch: sun, golden moon or silver moon. For keyboards and screen readers it's three radio buttons. */
export function ThemeSwitch() {
  const theme = useTheme();
  const gone = (hidden: boolean) => (hidden ? " switch-gone" : "");
  return (
    <fieldset className="theme-switch" style={{ "--at": THEMES.indexOf(theme) } as CSSProperties}>
      <legend className="sr-only">Colour theme</legend>
      <span className="switch-track" aria-hidden>
        <span className={`switch-name${gone(theme !== "dark")}`}>Dark</span>
        <span className={`switch-name${gone(theme !== "light")}`}>Light</span>
      </span>
      <span className="switch-glass" aria-hidden>
        <i className={`switch-bend${gone(theme === "light")}`} />
        <i className={`switch-bend switch-bend-right${gone(theme === "dark")}`} />
        <svg viewBox="0 0 24 24" className={`switch-sun${gone(theme !== "light")}`}>
          <circle cx="12" cy="12" r="5" />
          {RAYS.map((angle) => (
            <path key={angle} d="M12 2.2v2" transform={`rotate(${angle} 12 12)`} />
          ))}
        </svg>
        <span className={`switch-full${gone(theme !== "lunar")}`} />
        <svg viewBox="0 0 24 24" className={`switch-moon${gone(theme !== "dark")}`}>
          <path d="M9.6 3.2a9 9 0 1 0 11.2 11.2A8.2 8.2 0 0 1 9.6 3.2Z" />
        </svg>
      </span>
      {THEMES.map((name) => (
        <label key={name} title={NAMES[name]}>
          <input
            type="radio"
            name="theme"
            value={name}
            checked={theme === name}
            onChange={() => chooseTheme(name)}
            className="sr-only"
          />
          <span className="sr-only">{NAMES[name]}</span>
        </label>
      ))}
    </fieldset>
  );
}

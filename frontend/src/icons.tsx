// Hand-drawn inline SVG icons (no icon font, no emoji). 16 px grid, 1.5 px stroke, currentColor.
import type { SVGProps } from "react";

type P = SVGProps<SVGSVGElement> & { size?: number };
const base = (size = 16): SVGProps<SVGSVGElement> => ({
  width: size, height: size, viewBox: "0 0 16 16", fill: "none", stroke: "currentColor",
  strokeWidth: 1.5, strokeLinecap: "round", strokeLinejoin: "round", "aria-hidden": true,
});

/** Brand mark: an anchor point held by a ring, the map pinned to tissue. */
export const Mark = ({ size = 18, ...p }: P) => (
  <svg {...base(size)} viewBox="0 0 18 18" {...p}>
    <circle cx="9" cy="9" r="7.25" opacity=".38" />
    <path d="M9 4.5v9M5.5 10.2c.6 1.9 2 3.3 3.5 3.3s2.9-1.4 3.5-3.3" />
    <circle cx="9" cy="4.4" r="1.25" fill="currentColor" stroke="none" />
  </svg>
);

export const Check = ({ size, ...p }: P) => (
  <svg {...base(size)} {...p}><path d="M3.5 8.4 6.6 11.3 12.5 4.9" /></svg>
);

export const Chevron = ({ size, ...p }: P) => (
  <svg {...base(size)} {...p}><path d="m6 4 4 4-4 4" /></svg>
);

export const Alert = ({ size, ...p }: P) => (
  <svg {...base(size)} {...p}>
    <path d="M8 2.2 14.2 13H1.8L8 2.2Z" /><path d="M8 6.4v3" /><circle cx="8" cy="11.2" r=".6" fill="currentColor" stroke="none" />
  </svg>
);

export const Shield = ({ size, ...p }: P) => (
  <svg {...base(size)} {...p}>
    <path d="M8 1.8 13 3.6v4c0 3.1-2.1 5.6-5 6.6-2.9-1-5-3.5-5-6.6v-4L8 1.8Z" /><path d="m5.6 8 1.7 1.7 3.2-3.4" />
  </svg>
);

export const Info = ({ size, ...p }: P) => (
  <svg {...base(size)} {...p}>
    <circle cx="8" cy="8" r="6.2" /><path d="M8 7.2v3.6" /><circle cx="8" cy="5.1" r=".6" fill="currentColor" stroke="none" />
  </svg>
);

/** Solver families, drawn as what they are. */
export const FamilyIcon = ({ family, size = 14 }: { family: string; size?: number }) => {
  const b = base(size);
  if (family === "gate") // a circuit: two wires and a controlled gate
    return <svg {...b}><path d="M1.5 5h13M1.5 11h13M8 5v6" /><circle cx="8" cy="5" r="1.4" fill="currentColor" stroke="none" /><circle cx="8" cy="11" r="2.2" /></svg>;
  if (family === "anneal") // an energy landscape settling into its lowest valley
    return <svg {...b}><path d="M1.5 5.5c1.6 0 2 4 3.6 4s1.8-3 3.2-3 2 6 3.6 6 1.6-6 2.6-6" /></svg>;
  if (family === "gate-anneal") // annealing curve drawn over a wire
    return <svg {...b}><path d="M1.5 12.5h13" /><path d="M1.5 4c3.5 0 5 7 13 7" /></svg>;
  if (family === "baseline")
    return <svg {...b}><path d="M2.5 8h11" /></svg>;
  // classical: a small graph (clique)
  return <svg {...b}><path d="M4 4.5 12 4.5 8 12Z" /><circle cx="4" cy="4.5" r="1.3" fill="currentColor" stroke="none" /><circle cx="12" cy="4.5" r="1.3" fill="currentColor" stroke="none" /><circle cx="8" cy="12" r="1.3" fill="currentColor" stroke="none" /></svg>;
};

/** Live-state spinner: only rendered while a solver is actually running. */
export const Spinner = ({ size = 12 }: { size?: number }) => (
  <svg width={size} height={size} viewBox="0 0 16 16" className="spin" aria-hidden>
    <circle cx="8" cy="8" r="6" fill="none" stroke="currentColor" strokeOpacity=".25" strokeWidth="2" />
    <path d="M14 8a6 6 0 0 0-6-6" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" />
  </svg>
);

/** Keycap chip for a keyboard shortcut. */
export const Kbd = ({ children, label }: { children: React.ReactNode; label?: string }) => (
  <kbd className="kbd" aria-label={label}>{children}</kbd>
);

export const EnterKey = () => (
  <svg width="11" height="11" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden>
    <path d="M13 3v5.5a1.5 1.5 0 0 1-1.5 1.5H3" /><path d="m6 7-3 3 3 3" />
  </svg>
);

import * as THREE from "three";

// Scene + UI palette. The UI is neutral; colour is reserved for data (landmarks, matches, heatmap),
// status (good / warn / bad) and one accent for the next action and live solver state.
// Mirror of the CSS custom properties in styles.css; see DESIGN.md.
export const COLORS = {
  bg: "#08090b",
  accent: "#45d6c4",      // spent once per screen: next action + live state
  mri: "#a597ff",         // pre-op MRI landmark
  us: "#5ec4ea",          // ultrasound candidate
  kept: "#52d39b",        // trusted match
  rejected: "#ef6b73",    // rejected match
  held: "#f3f5f7",        // hidden expert check point
  warn: "#f0b45c",
  ring: "#e9edf2",        // craniotomy outline: neutral, so the accent is not spent in the scene
  pending: "#8c96a3",
};

// Error colormap (mm), same anchors as Continuum: blue < 1 mm, cyan, yellow 3 mm, red > 5 mm.
// This is a data encoding and is shared with the legend; do not restyle it.
export const ERROR_STOPS = [
  { mm: 0, hex: "#2b6cff" },
  { mm: 1, hex: "#19d3c5" },
  { mm: 3, hex: "#ffe14d" },
  { mm: 5, hex: "#ff3b3b" },
];
const STOP_COLORS = ERROR_STOPS.map(s => new THREE.Color(s.hex));
const tmp = new THREE.Color();

export function errorColor(mm: number): THREE.Color {
  if (mm <= ERROR_STOPS[0].mm) return tmp.copy(STOP_COLORS[0]);
  for (let i = 1; i < ERROR_STOPS.length; i++) {
    if (mm <= ERROR_STOPS[i].mm) {
      const t = (mm - ERROR_STOPS[i - 1].mm) / (ERROR_STOPS[i].mm - ERROR_STOPS[i - 1].mm);
      return tmp.copy(STOP_COLORS[i - 1]).lerp(STOP_COLORS[i], t);
    }
  }
  return tmp.copy(STOP_COLORS[STOP_COLORS.length - 1]);
}

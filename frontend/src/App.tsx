import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import BrainView, { DISPLAY_CAP_MM, type ColorMode, type LineState, type ViewState } from "./BrainView";
import { api, type Brain, type CaseInfo, type ProblemData, type SolveData, type SolverInfo } from "./api";
import { COLORS, ERROR_STOPS } from "./theme";
import { Alert, Check, Chevron, EnterKey, FamilyIcon, Kbd, Mark, Shield, Spinner } from "./icons";
import Lab from "./Lab";

type Tab = "surgery" | "lab" | "results";
type Tone = "good" | "warn" | "bad";

const STEPS = ["Load patient", "Open the skull", "Take ultrasound", "Pick trusted matches", "Correct the map"];
const FAMILY: Record<string, string> = { baseline: "Baseline", classical: "Classical", gate: "Gate-based", "gate-anneal": "Gate anneal", anneal: "Annealer" };
const QUANTUM = new Set(["gate", "gate-anneal", "anneal"]);
const TABS: [Tab, string, string][] = [["surgery", "Surgery", "1"], ["lab", "Solver lab", "2"], ["results", "Results", "3"]];

const fmt = (v: number | null | undefined, d = 1) => (v === null || v === undefined || Number.isNaN(v) ? "–" : v.toFixed(d));
const cap = (s: string) => s[0].toUpperCase() + s.slice(1);

export default function App() {
  const [brain, setBrain] = useState<Brain | null>(null);
  const [cases, setCases] = useState<CaseInfo[]>([]);
  const [solvers, setSolvers] = useState<SolverInfo[]>([]);
  const [cfg, setCfg] = useState({ case_id: "Case12", n_used: 6, k: 2, outlier_rate: 0.3, seed: 9 });
  const [problem, setProblem] = useState<ProblemData | null>(null);
  const [step, setStep] = useState(0);              // number of steps completed
  const [target, setTarget] = useState<Float32Array | null>(null);
  const [solves, setSolves] = useState<Record<string, SolveData>>({});
  const [active, setActive] = useState<string | null>(null);
  const [applied, setApplied] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [lineStates, setLineStates] = useState<LineState[]>([]);
  const [flashNote, setFlashNote] = useState<string | null>(null);
  const [colorMode, setColorMode] = useState<ColorMode>("tissue");
  const [scale, setScale] = useState(2);
  const [tab, setTab] = useState<Tab>("surgery");
  const [err, setErr] = useState<string | null>(null);
  const [expanded, setExpanded] = useState<Record<number, boolean>>({});   // UI only: re-open a finished step
  const flashTimer = useRef<number | null>(null);

  useEffect(() => {
    api.brain().then(setBrain).catch(e => setErr(`Backend not reachable: ${e.message}`));
    api.cases().then(setCases).catch(() => {});
    api.solvers().then(setSolvers).catch(() => {});
  }, []);

  const load = useCallback(async () => {
    setBusy("load"); setErr(null);
    try {
      const p = await api.problem(cfg);
      setProblem(p); setStep(1); setTarget(null); setSolves({}); setActive(null); setApplied(null);
      setLineStates(p.candidates.map(() => "pending")); setColorMode("tissue"); setExpanded({});
    } catch (e: any) { setErr(e.message); } finally { setBusy(null); }
  }, [cfg]);

  const openSkull = () => { if (!problem) return; setTarget(problem.trueShift); setStep(2); };
  const ultrasound = () => setStep(3);

  const runSolver = async (id: string) => {
    if (!problem) return;
    setBusy(id); setErr(null); setActive(id);
    try {
      const r = solves[id] ?? await api.solve(problem.problem_id, id);
      setSolves(s => ({ ...s, [id]: r }));
      const final: LineState[] = r.result.selection.map(b => (b ? "kept" : "rejected"));
      const seq = [...r.result.samples].reverse();              // worst -> best of the top samples
      if (flashTimer.current) window.clearInterval(flashTimer.current);
      if (seq.length > 1) {
        let i = 0;
        setFlashNote(`Replaying ${seq.length} sampled answers from ${r.meta.label ?? id}`);
        flashTimer.current = window.setInterval(() => {
          if (i < seq.length) {
            setLineStates(seq[i].bits.map(b => (b ? "kept" : "rejected")));
            i++;
          } else {
            window.clearInterval(flashTimer.current!); flashTimer.current = null;
            setLineStates(final); setFlashNote(null);
          }
        }, 150);
      } else {
        setLineStates(final);
      }
      setStep(s => Math.max(s, 4));
    } catch (e: any) { setErr(`${id}: ${e.message}`); } finally { setBusy(null); }
  };

  const correct = () => {
    if (!active || !solves[active]) return;
    setTarget(solves[active].displacement); setApplied(active); setStep(5); setColorMode("confidence");
  };

  const cur = applied ? solves[applied] : null;
  const act = active ? solves[active] : null;
  const conf = cur?.confidence ?? null;
  const suspect = problem && conf?.alarm && conf.worst_candidate !== null
    ? problem.candidates[conf.worst_candidate].pos : null;

  const view: ViewState = useMemo(() => ({
    brain, problem, target, scale, colorMode,
    error: cur ? cur.error : null, spread: cur ? cur.spread : null, suspect,
    showMri: step >= 1, showCandidates: step >= 3,
    lineStates, showHeld: step >= 5, animMs: 1800,
  }), [brain, problem, target, scale, colorMode, cur, suspect, step, lineStates]);

  const mapError = !problem ? null : step < 2 ? 0 : cur ? cur.evaluation.tre : problem.metrics.tre_uncorrected;
  // green only for a real correction: within 2x of the best possible (or under 3 mm)
  const fixed = !!cur && cur.evaluation.tre <= Math.max(3, 2 * cur.evaluation.tre_oracle);

  // The one next action on the Surgery view. Only its button gets the accent; Enter triggers it.
  const pendingApply = !!act && active !== applied;
  const next: "load" | "open" | "us" | "correct" | null =
    step === 0 ? "load" : step === 1 ? "open" : step === 2 ? "us" : step >= 4 && pendingApply ? "correct" : null;
  const nextEnabled = next === "load" ? !!brain && busy !== "load" : next === "correct" ? !!act : next !== null;
  const runNext = () => {
    if (tab !== "surgery" || !nextEnabled) return;
    if (next === "load") load(); else if (next === "open") openSkull(); else if (next === "us") ultrasound(); else if (next === "correct") correct();
  };
  const runNextRef = useRef(runNext);
  runNextRef.current = runNext;

  // Keyboard-first: 1/2/3 switch views, Enter runs the highlighted next step.
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.metaKey || e.ctrlKey || e.altKey || e.repeat) return;
      const tag = (e.target as HTMLElement | null)?.tagName;
      if (tag === "INPUT" || tag === "SELECT" || tag === "TEXTAREA") return;
      const hit = TABS.find(([, , k]) => k === e.key);
      if (hit) { setTab(hit[0]); return; }
      if (e.key === "Enter" && tag !== "BUTTON" && tag !== "SUMMARY") { runNextRef.current(); e.preventDefault(); }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  const toggle = (n: number) => setExpanded(x => ({ ...x, [n]: !x[n] }));
  const heroTone: Tone | undefined = cur ? (fixed ? "good" : "warn") : step >= 2 ? "warn" : undefined;

  return (
    <div className="app">
      <header className="top">
        <div className="brand">
          <Mark className="mark" />
          <span className="name">Anchor</span>
          <span className="sub">Quantum-checked brain-shift correction</span>
        </div>
        <nav className="tabs" role="tablist" aria-label="Views">
          {TABS.map(([t, label, k]) => (
            <button key={t} role="tab" aria-selected={tab === t} className={tab === t ? "tab on" : "tab"} onClick={() => setTab(t)}>
              {label}<Kbd label={`Shortcut ${k}`}>{k}</Kbd>
            </button>
          ))}
        </nav>
      </header>

      <main className={`body ${tab === "results" ? "results-wide" : tab === "lab" ? "lab-wide" : ""}`}>
        <section className="viewport stage">
          <BrainView s={view} />

          <div className="hud readout glass">
            <div className="eyebrow">{problem ? <><b>{problem.params.case_id}</b> · Navigation map error</> : "Navigation map error"}</div>
            {mapError !== null && (
              <div className={`hero-value ${heroTone ?? ""}`}>{fmt(mapError)}<span className="unit">mm</span></div>
            )}
            <div className="hero-sub">
              {!problem ? <>Load a patient to begin <Kbd label="Enter"><EnterKey /></Kbd></>
                : cur ? `after ${cur.meta.label}` : step >= 2 ? "uncorrected" : "before the skull is opened"}
            </div>
            {problem && (
              <dl className="readout-grid">
                <Stat label="Real brain shift" value={`${fmt(problem.case.mean_shift_mm)} mm`} sub={`max ${fmt(problem.case.max_shift_mm)} mm`} />
                <Stat label="Best possible" value={`${fmt(problem.metrics.tre_oracle)} mm`} sub="true matches only" />
                <Stat label="Qubits" value={`${problem.qubo.qubits}`} sub={`${problem.qubo.quadratic} couplings`} />
                <Stat label="Map confidence" value={conf ? (conf.alarm ? "Alarm" : "Trusted") : "–"}
                      sub={conf ? `est. error ${fmt(conf.est_error_mm)} mm` : "after correction"} tone={conf ? (conf.alarm ? "bad" : "good") : undefined} />
                <Stat label="Solver" value={act ? act.meta.label ?? act.solver : "–"} sub={act ? (act.result.replay ? "recorded QPU run" : "computed live") : "none yet"} />
              </dl>
            )}
          </div>

          <div className="hud legend glass">
            <div className="legend-dots">
              <LegendDot color={COLORS.mri} label="MRI landmark (pre-op map)" />
              {step >= 3 && <LegendDot color={COLORS.us} label="Ultrasound candidate" />}
              {step >= 4 && <LegendDot color={COLORS.kept} label="Trusted" />}
              {step >= 4 && <LegendDot color={COLORS.rejected} label="Rejected" />}
              {step >= 5 && <LegendDot color={COLORS.held} label="Hidden check point" />}
            </div>
            <div className="legend-note">
              <span>Template brain for display. Errors are measured in patient space.</span>{" "}
              <span>Movement shown ×{scale}, capped at {DISPLAY_CAP_MM} mm on screen</span>
            </div>
          </div>

          {step >= 5 && (
            <div className="hud viewctl glass">
              <div className="ctl-row">
                <span className="ctl-label">Colour</span>
                <div className="seg" role="radiogroup" aria-label="Surface colour">
                  {([["confidence", "Confidence"], ["error", "Real error"], ["tissue", "Off"]] as [ColorMode, string][]).map(([m, l]) => (
                    <button key={m} role="radio" aria-checked={colorMode === m} className={colorMode === m ? "on" : ""} onClick={() => setColorMode(m)}>{l}</button>
                  ))}
                </div>
              </div>
              <div className="ctl-row">
                <span className="ctl-label">Movement</span>
                <div className="seg" role="radiogroup" aria-label="Movement exaggeration">
                  {[1, 2, 3].map(v => <button key={v} role="radio" aria-checked={scale === v} className={scale === v ? "on" : ""} onClick={() => setScale(v)}>×{v}</button>)}
                </div>
              </div>
              {colorMode !== "tissue" && cur && (
                <div className="heat">
                  <div className="heat-bar" style={{ background: `linear-gradient(90deg, ${ERROR_STOPS.map(s => `${s.hex} ${(s.mm / 5) * 100}%`).join(", ")})` }} />
                  <div className="heat-ticks"><span>0</span><span>1</span><span>3</span><span>5+ mm</span></div>
                  <div className="heat-label">{colorMode === "confidence"
                    ? "Confidence: how far the map could move here. Blue = trust it"
                    : "Real error vs expert landmarks (known only in this study)"}</div>
                </div>
              )}
            </div>
          )}

          <div className="banners" role="status" aria-live="polite">
            {conf?.alarm && step >= 5 && (
              <div className="banner glass bad"><Alert size={15} /><span><b>Do not trust this update.</b> {cap(conf.reasons[0])}.</span></div>
            )}
            {flashNote && <div className="banner glass live"><span className="pulse" />{flashNote}</div>}
            {err && <div className="banner glass bad"><Alert size={15} /><span>{err}</span></div>}
          </div>
        </section>

        <aside className="rail" data-rail>
          {tab === "surgery" && (
            <>
              <div className="rail-head">
                <div className="eyebrow">Procedure</div>
                <div className="progress" aria-label={`${step} of 5 steps done`}>
                  {STEPS.map((_, i) => <i key={i} className={i < step ? "done" : i === step ? "now" : ""} />)}
                </div>
              </div>

              <Step n={1} title={STEPS[0]} done={step >= 1} current={step === 0} open={step === 0 || !!expanded[1]} onToggle={() => toggle(1)}
                    chip={problem && <Chip>{problem.params.case_id} · {problem.params.n_used} landmarks</Chip>}>
                <p>Real landmark pairs from the RESECT study: points marked by experts on the pre-op MRI and again on ultrasound after the skull was opened.</p>
                <div className="fields">
                  <label>Patient
                    <select value={cfg.case_id} onChange={e => setCfg({ ...cfg, case_id: e.target.value })}>
                      {cases.map(c => <option key={c.id} value={c.id}>{c.id} · shift {c.mean_shift_mm} mm</option>)}
                    </select>
                  </label>
                  <label>Bad matches
                    <select value={cfg.outlier_rate} onChange={e => setCfg({ ...cfg, outlier_rate: +e.target.value })}>
                      {[0, 0.2, 0.3, 0.4].map(v => <option key={v} value={v}>{Math.round(v * 100)}%</option>)}
                    </select>
                  </label>
                  <label>Landmarks
                    <select value={cfg.n_used} onChange={e => setCfg({ ...cfg, n_used: +e.target.value })}>
                      {[4, 6, 8, 10].map(v => <option key={v} value={v}>{v} ({v * cfg.k} qubits)</option>)}
                    </select>
                  </label>
                  <label>Seed
                    <input type="number" value={cfg.seed} min={0} onChange={e => setCfg({ ...cfg, seed: +e.target.value })} />
                  </label>
                </div>
                <Action primary={next === "load"} disabled={!brain || busy === "load"} onClick={load}>
                  {busy === "load" ? "Loading…" : problem ? "Reload patient" : "Load patient"}
                </Action>
              </Step>

              <Step n={2} title={STEPS[1]} done={step >= 2} current={step === 1} locked={step < 1} open={step === 1 || !!expanded[2]} onToggle={() => toggle(2)}
                    chip={step >= 2 && problem && <Chip tone="warn">off by {fmt(problem.metrics.tre_uncorrected)} mm</Chip>}>
                <p>The brain sinks under the opening. The navigation map was made before surgery, so it stays where it was.</p>
                <Action primary={next === "open"} disabled={step < 1} onClick={openSkull}>Open the skull</Action>
                {step >= 2 && problem && (
                  <div className="result warn">
                    <div className="result-line">Map is now off by <b>{fmt(problem.metrics.tre_uncorrected)}<small> mm</small></b></div>
                    <div className="result-sub">average over {problem.metrics.n_held} hidden expert check points</div>
                  </div>
                )}
              </Step>

              <Step n={3} title={STEPS[2]} done={step >= 3} current={step === 2} locked={step < 2} open={step === 2 || !!expanded[3]} onToggle={() => toggle(3)}
                    chip={step >= 3 && problem && <Chip>{problem.candidates.length} candidates</Chip>}>
                <p>Ultrasound suggests matches for each MRI landmark. Some are wrong: speckle, or a structure that looks similar.</p>
                <Action primary={next === "us"} disabled={step < 2} onClick={ultrasound}>Take ultrasound</Action>
                {step >= 3 && problem && (
                  <div className="stat-line">{problem.candidates.length} candidate matches for {problem.params.n_used} landmarks</div>
                )}
              </Step>

              <Step n={4} title={STEPS[3]} done={step >= 4} current={step === 3} locked={step < 3} open={step >= 3}>
                {step < 4 && <p>Each candidate match is one qubit: 1 = trust it, 0 = reject it. The best answer is the largest set of matches that all agree with each other.</p>}
                <div className="solvers">
                  {solvers.map(sv => {
                    const running = busy === sv.id;
                    return (
                      <button key={sv.id} disabled={step < 3 || !sv.available || !!busy}
                              className={`solver ${active === sv.id ? "on" : ""} ${running ? "running" : ""}`}
                              title={sv.available ? sv.desc : "No recorded run for this exact problem yet"}
                              onClick={() => runSolver(sv.id)}>
                        <span className="sv-label">{sv.label}</span>
                        {QUANTUM.has(sv.family) && <span className="fam" title="Quantum"><FamilyIcon family={sv.family} /></span>}
                        <small className="sv-state">{running ? <><Spinner size={11} /> running…</>
                          : <>{FAMILY[sv.family] ?? sv.family}<i /> {sv.live ? "live" : sv.available ? "recorded" : "not run yet"}</>}</small>
                      </button>
                    );
                  })}
                </div>
                {act && <SolveSummary r={act} />}
              </Step>

              <Step n={5} title={STEPS[4]} done={step >= 5} current={next === "correct"} locked={step < 4} open={step >= 4}>
                {step < 5 && <p>Warp the map onto the trusted matches. Then Anchor checks its own work: it hides each trusted match, predicts it from the others, and colours the brain by how sure it is.</p>}
                <Action primary={next === "correct"} disabled={step < 4 || !act} onClick={correct}>
                  Correct the map{act ? ` with ${act.meta.label}` : ""}
                </Action>
                {cur && problem && (
                  <div className={`result ${fixed ? "good" : "warn"}`}>
                    <div className="result-line">
                      <span className="from">{fmt(problem.metrics.tre_uncorrected)} mm</span>
                      <Chevron size={14} className="arrow" />
                      <b>{fmt(cur.evaluation.tre)}<small> mm</small></b>
                    </div>
                    <div className="result-sub">{cur.meta.label}{fixed ? "" : " · still off: some trusted matches are wrong"} · best possible: {fmt(cur.evaluation.tre_oracle)} mm</div>
                  </div>
                )}
                {conf && step >= 5 && <TrustBox c={conf} realTre={cur!.evaluation.tre} />}
              </Step>

              {Object.keys(solves).length > 0 && problem && (
                <section className="card compare">
                  <div className="card-title">Compared on this patient</div>
                  <table className="tbl">
                    <thead><tr><th>Solver</th><th className="num">Real error</th><th className="num">Anchor's estimate</th><th className="num">vs optimum</th><th className="num">Time</th></tr></thead>
                    <tbody>
                      {Object.values(solves).map(r => (
                        <tr key={r.solver} className={r.solver === applied ? "on" : ""}>
                          <td>{r.meta.label}{r.result.replay ? " *" : ""}</td>
                          <td className="num">{fmt(r.evaluation.tre)} mm</td>
                          <td className="num">{r.confidence.alarm ? <span className="tag bad">alarm</span> : `${fmt(r.confidence.est_error_mm)} mm`}</td>
                          <td className="num">{r.result.approx_ratio === null ? "n/a" : `${Math.round(r.result.approx_ratio * 100)}%`}</td>
                          <td className="num">{r.result.wall_time < 1 ? `${Math.round(r.result.wall_time * 1000)} ms` : `${r.result.wall_time.toFixed(1)} s`}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                  <div className="foot">Unchanged map: {fmt(problem.metrics.tre_uncorrected)} mm. The estimate uses the matches only; the real error uses hidden expert landmarks. * recorded hardware run.</div>
                </section>
              )}
            </>
          )}
          {tab === "lab" && <Lab problem={problem} solve={act} />}
          {tab === "results" && <Lab problem={problem} solve={act} results />}
        </aside>
      </main>
    </div>
  );
}

function Step({ n, title, done, current, locked, open, onToggle, chip, children }: {
  n: number; title: string; done: boolean; current: boolean; locked?: boolean; open: boolean;
  onToggle?: () => void; chip?: React.ReactNode; children: React.ReactNode;
}) {
  const canToggle = !!onToggle && done && !current;
  const show = open && !locked;
  const head = (
    <>
      <span className="step-num" aria-hidden>{done ? <Check size={12} /> : n}</span>
      <span className="step-title">{title}</span>
      {!show && chip ? <span className="step-chip">{chip}</span> : null}
      {canToggle && <Chevron size={14} className={`caret ${show ? "open" : ""}`} />}
    </>
  );
  return (
    <section className={`step ${done ? "done" : ""} ${current ? "current" : ""} ${locked ? "locked" : ""} ${show ? "open" : ""}`}>
      {canToggle
        ? <button className="step-head" aria-expanded={show} onClick={onToggle}>{head}</button>
        : <div className="step-head">{head}</div>}
      {show && <div className="step-body">{children}</div>}
    </section>
  );
}

function Action({ primary, children, ...props }: React.ButtonHTMLAttributes<HTMLButtonElement> & { primary?: boolean }) {
  return (
    <button className={primary ? "btn primary" : "btn ghost"} {...props}>
      <span>{children}</span>
      {primary && !props.disabled && <Kbd label="Enter"><EnterKey /></Kbd>}
    </button>
  );
}

export function Chip({ children, tone, icon }: { children: React.ReactNode; tone?: Tone; icon?: React.ReactNode }) {
  return <span className={`chip ${tone ?? ""}`}>{icon}{children}</span>;
}

function LegendDot({ color, label }: { color: string; label: string }) {
  return <span className="ldot"><i style={{ background: color, boxShadow: `0 0 0 3px ${color}26` }} />{label}</span>;
}

function TrustBox({ c, realTre }: { c: SolveData["confidence"]; realTre: number }) {
  if (c.alarm) {
    return (
      <div className="trust bad">
        <div className="trust-title"><Alert size={15} />Do not trust this update</div>
        {c.reasons.map(r => <div key={r} className="trust-line">{cap(r)}.</div>)}
        {c.worst_candidate !== null && (
          <div className="trust-line">Most suspicious match (ringed in amber): misses its prediction by {c.worst_miss_mm.toFixed(1)} mm.</div>
        )}
        <div className="trust-foot">Real error, known only in this study: {realTre.toFixed(1)} mm.</div>
      </div>
    );
  }
  return (
    <div className="trust good">
      <div className="trust-title"><Shield size={15} />Map can be trusted · estimated error {c.est_error_mm.toFixed(1)} mm</div>
      <div className="trust-line">Each of the {c.n_trusted} trusted matches was hidden and predicted from the others. Average miss: {c.est_error_mm.toFixed(1)} mm.</div>
      {c.n_alternatives > 0 && <div className="trust-line">The colours also include {c.n_alternatives} other near-best answers from this solver's samples.</div>}
      <div className="trust-foot">Real error, known only in this study: {realTre.toFixed(1)} mm.</div>
    </div>
  );
}

function Stat({ label, value, sub, tone }: { label: string; value: string; sub?: string; tone?: Tone }) {
  return (
    <div className={`stat ${tone ?? ""}`}>
      <dt>{label}</dt>
      <dd><span className="v">{value}</span>{sub && <span className="s">{sub}</span>}</dd>
    </div>
  );
}

function SolveSummary({ r }: { r: SolveData }) {
  const res = r.result, ev = r.evaluation;
  const c = res.circuit as any;
  return (
    <div className="summary">
      <div className="chips">
        <Chip icon={<Check size={12} />}>{ev.n_selected} matches trusted</Chip>
        <Chip tone={ev.precision === 1 ? "good" : "warn"}>{Math.round(ev.precision * 100)}% actually correct</Chip>
        {res.approx_ratio !== null && <Chip>{Math.round(res.approx_ratio * 100)}% vs best answer</Chip>}
      </div>
      {(res.p_optimal !== null || res.p_feasible !== null || c?.two_qubit_gates !== undefined) && (
        <div className="kvs">
          {res.p_optimal !== null && <div className="kv"><span>Shots at the exact optimum</span><b>{(res.p_optimal * 100).toFixed(1)}%</b></div>}
          {res.p_feasible !== null && <div className="kv"><span>Shots that are consistent</span><b>{(res.p_feasible * 100).toFixed(0)}%</b></div>}
          {c?.two_qubit_gates !== undefined && <div className="kv"><span>On IBM Heron</span><b>{c.two_qubit_gates} two-qubit gates</b></div>}
        </div>
      )}
      {res.repaired && <div className="note">Best sample had a conflict; one clean-up pass removed it.</div>}
      {res.replay && <div className="note">Recorded on {String(res.provenance.backend ?? "QPU")} · job {String(res.provenance.job_id ?? "")}</div>}
    </div>
  );
}

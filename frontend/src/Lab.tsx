import { useEffect, useState } from "react";
import { api, type ProblemData, type SolveData } from "./api";
import { Info } from "./icons";

export default function Lab({ problem, solve, results }: { problem: ProblemData | null; solve: SolveData | null; results?: boolean }) {
  return results ? <Results /> : <SolverLab problem={problem} solve={solve} />;
}

function SolverLab({ problem, solve }: { problem: ProblemData | null; solve: SolveData | null }) {
  const [circ, setCirc] = useState<{ svg: string; stats: any } | null>(null);
  const [loading, setLoading] = useState(false);
  useEffect(() => { setCirc(null); }, [problem?.problem_id]);

  if (!problem) return (
    <div className="pane">
      <div className="empty"><Info size={16} /><span>Load a patient on the Surgery tab first.</span></div>
    </div>
  );
  const q = problem.qubo;
  return (
    <div className="pane lab">
      <h3>The problem the quantum computer sees</h3>
      <div className="card kvs">
        <div className="kv"><span>Qubits (one per candidate match)</span><b>{q.qubits}</b></div>
        <div className="kv"><span>Consistent pairs (graph edges)</span><b>{problem.graph.n_edges}</b></div>
        <div className="kv"><span>Penalty couplings in the QUBO</span><b>{q.quadratic}</b></div>
        <div className="kv"><span>Best answer (classical exact)</span><b>{q.opt_size} matches</b></div>
      </div>
      <p className="muted formula">Score = −(matches kept) + penalty × (pairs kept that disagree). The lowest score is the largest set of matches that all agree.</p>

      <h3>Circuit (one QAOA layer)</h3>
      {!circ && (
        <button className={`btn ${loading ? "ghost" : "primary"}`} disabled={loading}
                onClick={async () => { setLoading(true); try { setCirc(await api.circuit(problem.problem_id)); } finally { setLoading(false); } }}>
          <span>{loading ? "Drawing…" : "Show circuit"}</span>
        </button>
      )}
      {circ && (
        <>
          <div className="chips"><span className="chip">After compiling for IBM Heron: {circ.stats.two_qubit_gates} two-qubit gates, depth {circ.stats.depth}</span></div>
          <div className="circuit" dangerouslySetInnerHTML={{ __html: circ.svg }} />
        </>
      )}

      <h3>Sampled answers{solve ? <span className="h-sub"> · {solve.meta.label}</span> : ""}</h3>
      {!solve || solve.result.samples.length === 0
        ? <p className="muted">Run QAOA, digitized anneal, simulated annealing or a recorded QPU run to see its sampled bitstrings.</p>
        : <Samples s={solve} />}
      {solve?.result.provenance && (
        <details className="card"><summary>Provenance</summary><pre>{JSON.stringify(solve.result.provenance, null, 1)}</pre></details>
      )}
    </div>
  );
}

function Samples({ s }: { s: SolveData }) {
  const smp = s.result.samples;
  const max = Math.max(...smp.map(x => x.count));
  const best = Math.min(...smp.map(x => x.energy));
  return (
    <div className="samples">
      {smp.map((x, i) => (
        <div key={i} className="sample">
          <code>{x.bits.join("")}</code>
          <div className="bar"><div style={{ width: `${(x.count / max) * 100}%` }} className={x.energy === best ? "best" : ""} /></div>
          <span>{x.count}</span><span className="muted">E={x.energy.toFixed(2)}</span>
        </div>
      ))}
      <p className="muted">Top answers by score. Bits are candidate matches in order; green bar = lowest score found.</p>
    </div>
  );
}

const CAPTION: Record<string, string> = {
  "tre_by_solver.png": "Map error on hidden expert landmarks, same 264 instances for every solver.",
  "tre_vs_outlier.png": "1,650 classical instances: trusting the top match fails as soon as some matches are wrong.",
  "quality_vs_qubits.png": "After keeping the best shot, quantum solvers reach the optimum; per shot they are far behind simulated annealing.",
  "device_cost.png": "Why hardware struggles: circuit size grows fast, and every two-qubit gate can fail.",
  "classical_time.png": "Exact classical max clique stays far under a second at realistic sizes.",
  "noise.png": "Same circuits, ideal simulator vs IBM Heron noise model vs random guessing.",
};

const pct = (v: number | null | undefined, d = 0) => (v == null ? "n/a" : `${(v * 100).toFixed(d)}%`);

function avgHw(a: any): number {
  const v = Object.values(a.by_mode).flatMap((m: any) => [m.map_error_raw, m.map_error_mitigated]) as number[];
  return v.reduce((x, y) => x + y, 0) / v.length;
}

function Results() {
  const [bench, setBench] = useState<any | null>(null);
  const [noise, setNoise] = useState<any | null>(null);
  const [hw, setHw] = useState<any[] | null>(null);
  const [hwa, setHwa] = useState<any | null>(null);
  const [conf, setConf] = useState<any | null>(null);
  const [msg, setMsg] = useState<string | null>(null);
  useEffect(() => {
    api.benchmark().then(setBench).catch(e => setMsg(e.message));
    api.noise().then(setNoise).catch(() => setNoise(null));
    api.confidence().then(setConf).catch(() => setConf(null));
    api.hardware().then(setHw).catch(() => setHw([]));
    api.hardwareAnalysis().then(setHwa).catch(() => setHwa(null));
  }, []);
  const pd = bench?.paired_tre_difference;
  return (
    <div className="pane lab results">
      <header className="pane-head">
        <div className="eyebrow">Results</div>
        <h2>Benchmark across all 22 patients</h2>
        <Headline bench={bench} hwa={hwa} conf={conf} />
      </header>
      {!bench && <p className="muted">{msg ?? "Loading…"}</p>}
      {bench?.headline && (
        <>
          <table className="tbl">
            <thead><tr><th>Solver</th><th className="num">Map error</th><th className="num">Correct kept</th><th className="num">vs optimum</th><th className="num">Shots optimal</th><th className="num">Time</th></tr></thead>
            <tbody>{bench.headline.map((r: any) => (
              <tr key={r.solver}><td>{r.label}</td><td className="num">{r.tre.toFixed(2)} ± {r.tre_ci.toFixed(2)} mm</td>
                <td className="num">{pct(r.precision)}</td><td className="num">{pct(r.approx_ratio)}</td><td className="num">{pct(r.p_optimal, 1)}</td>
                <td className="num">{r.wall_time_s < 1 ? `${Math.round(r.wall_time_s * 1000)} ms` : `${r.wall_time_s.toFixed(1)} s`}</td></tr>
            ))}</tbody>
          </table>
          <p className="muted">{bench.headline[0].n} instances (8–16 qubits, 20–40% bad matches), simulated live on Aer. ± is a 95% bootstrap interval.</p>
        </>
      )}
      {pd && (
        <div className="card findings">
          <div className="kv"><span>Consistency check vs naive</span><b>{Math.abs(pd["exact-naive"].mean_mm).toFixed(2)} mm better</b></div>
          <div className="kv"><span>QAOA vs exact (paired)</span><b>{pd["qaoa-exact"].mean_mm.toFixed(2)} ± {pd["qaoa-exact"].ci95_mm.toFixed(2)} mm</b></div>
          <div className="kv"><span>Digitized anneal vs exact</span><b>{pd["danneal-exact"].mean_mm.toFixed(2)} ± {pd["danneal-exact"].ci95_mm.toFixed(2)} mm</b></div>
          <div className="kv"><span>Exact max clique vs RANSAC</span><b>+{pd["exact-ransac"].mean_mm.toFixed(2)} ± {pd["exact-ransac"].ci95_mm.toFixed(2)} mm</b></div>
          <p className="muted">RANSAC's global rigid check is stricter than pairwise distance agreement, so it beats the clique formulation slightly. We report it as found.</p>
        </div>
      )}
      {bench?.figures?.map((f: string) => (
        <figure key={f} className="card fig-card"><img className="fig" src={`/api/figure/${f}`} alt={CAPTION[f] ?? f} /><figcaption className="muted">{CAPTION[f]}</figcaption></figure>
      ))}
      {bench?.revisit_trigger && (
        <>
          <h3>When would quantum hardware be worth revisiting?</h3>
          <table className="tbl">
            <thead><tr><th>Qubits</th><th className="num">2q gates (p = 1)</th><th className="num">Error-free runs today</th><th className="num">2q error needed for 50%</th></tr></thead>
            <tbody>{bench.revisit_trigger.filter((r: any) => r.p === 1).map((r: any) => (
              <tr key={r.qubits}><td>{r.qubits}</td><td className="num">{r.two_qubit_gates}</td><td className="num">{pct(r.error_free_now, 1)}</td><td className="num">{r.eps_needed_for_50pct.toExponential(1)}</td></tr>
            ))}</tbody>
          </table>
          <p className="muted">Heron median two-qubit error today: {bench.heron_median_2q_error.toExponential(1)}. A clinical case needs 50–200 qubits.</p>
        </>
      )}
      <h3>Does the confidence map tell the truth?</h3>
      {!conf && <p className="muted">Confidence study not run yet.</p>}
      {conf && (
        <>
          <div className="card findings">
            <div className="kv"><span>Bad maps the alarm caught (patients it was not tuned on)</span><b>{pct(conf.alarm.test.sensitivity)}</b></div>
            <div className="kv"><span>Good maps it left alone</span><b>{pct(conf.alarm.test.specificity)}</b></div>
            <div className="kv"><span>Naive maps caught</span><b>{pct(conf.by_solver.naive.test.sensitivity)}</b></div>
            <div className="kv"><span>Real error where the map is blue vs red</span>
              <b>{conf.points_red_vs_blue.real_error_median_where_spread_lt_1mm.toFixed(1)} vs {conf.points_red_vs_blue.real_error_median_where_spread_gt_5mm.toFixed(1)} mm</b></div>
            <p className="muted">
              The alarm threshold ({conf.alarm.threshold_mm} mm) was chosen on even-numbered patients and tested on odd-numbered ones.
              It catches wrong matches well. It misses maps that are bad because too few landmarks cover the region, a failure no
              check on the matches can see. Adding the solver's other near-best answers did not sharpen the map
              (ρ {conf.spread_vs_real_spearman.toFixed(2)} vs {conf.spread_vs_real_spearman_hide_one_only.toFixed(2)} with the hide-one check alone).
            </p>
          </div>
          <figure className="card fig-card"><img className="fig" src="/api/figure/confidence.png" alt="Confidence validation" />
            <figcaption className="muted">{conf.n_maps.toLocaleString()} corrected maps, 22 patients. Nothing in the confidence engine sees the truth.</figcaption></figure>
        </>
      )}
      <h3>Noise analysis</h3>
      {!noise && <p className="muted">Noise-model study not run yet.</p>}
      {noise && (
        <>
          <figure className="card fig-card"><img className="fig" src="/api/figure/noise.png" alt={CAPTION["noise.png"]} />
            <figcaption className="muted">{CAPTION["noise.png"]}</figcaption></figure>
        </>
      )}
      <h3>What happened on a real quantum computer?</h3>
      {hw && hw.length === 0 && <p className="muted">No hardware runs recorded yet.</p>}
      {hwa && (
        <>
          <div className="card findings">
            <div className="kv"><span>Best of 2,000 shots was the optimal answer</span><b>{hwa.same_as_exact.replace("/", " of ")} runs</b></div>
            <div className="kv"><span>Map error, hardware answers vs exact solver</span>
              <b>{avgHw(hwa).toFixed(2)} vs {hwa.map_error_exact.toFixed(2)} mm</b></div>
            <div className="kv"><span>Consistent shots, hardware vs noise model</span><b>{pct(hwa.hardware_over_model)} of predicted</b></div>
            <div className="kv"><span>Consistent shots vs random guessing</span><b>{hwa.hardware_over_random.toFixed(1)}× more</b></div>
            <div className="kv"><span>Error suppression (DD + twirling) vs raw</span><b>{pct(hwa.mitigated_over_raw)} as many</b></div>
            <p className="muted">
              {hwa.n_runs} runs on IBM {hwa.backend} (Heron r2): the same 24 circuits the noise study used, 6–12 qubits, sent once raw and
              once with error suppression. The hardware lands just below the noise model, so the model is a fair, slightly optimistic
              guide. Deep circuits lose the most, as predicted. Error suppression did not help here; the two jobs ran hours apart,
              so calibration drift is part of that gap. In 6 runs no shot found the optimum, and 5 of those maps came out worse.
              Classical exact solving is instant at this size, so no speed-up is claimed.
            </p>
          </div>
          <figure className="card fig-card"><img className="fig" src="/api/figure/hardware.png" alt="Hardware vs simulators" />
            <figcaption className="muted">Every number is re-scored from the raw bitstrings saved in results/hardware/.</figcaption></figure>
          <table className="tbl">
            <thead><tr><th>Job</th><th>Device</th><th>Setting</th><th className="num">Circuits</th></tr></thead>
            <tbody>{hwa.job_ids.map(([id, kind]: [string, string]) => (
              <tr key={id}><td><code>{id}</code></td><td>{hwa.backend}</td><td>{kind}</td><td className="num">{hwa.n_runs / hwa.job_ids.length}</td></tr>
            ))}</tbody>
          </table>
        </>
      )}
    </div>
  );
}

/** Headline chips: three numbers lifted verbatim from the backend's result files. */
function Headline({ bench, hwa, conf }: { bench: any; hwa: any; conf: any }) {
  const qaoa = bench?.headline?.find((r: any) => r.solver === "qaoa");
  if (!qaoa && !hwa && !conf) return null;
  return (
    <div className="chips headline">
      {qaoa && <span className="chip">QAOA map error <b>{qaoa.tre.toFixed(2)} ± {qaoa.tre_ci.toFixed(2)} mm</b></span>}
      {hwa && <span className="chip">IBM {hwa.backend}: optimum in <b>{hwa.same_as_exact.replace("/", " of ")}</b> runs</span>}
      {conf && <span className="chip">Alarm caught <b>{pct(conf.alarm.test.sensitivity)}</b> of bad maps</span>}
    </div>
  );
}

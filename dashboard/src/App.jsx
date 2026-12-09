import { useCallback, useEffect, useMemo, useState } from "react";

const initialReport = {
  error_rate: { generated: 0, correct: 0, error_rate_percent: null },
  runs: [],
  stability: { ai_current: { tests: 0, repetitions: 0, flaky_tests: [] } },
  mutation: { mutants: [], suites: {} },
  limits: [],
  time: { status: "incomplete" },
};

function Icon({ name, size = 18 }) {
  const paths = {
    grid: <><rect x="3" y="3" width="7" height="7" rx="1.5" /><rect x="14" y="3" width="7" height="7" rx="1.5" /><rect x="3" y="14" width="7" height="7" rx="1.5" /><rect x="14" y="14" width="7" height="7" rx="1.5" /></>,
    play: <path d="m8 5 11 7-11 7z" />,
    chart: <><path d="M4 19V5" /><path d="M4 19h17" /><path d="m7 15 4-4 3 2 6-7" /></>,
    flask: <><path d="M9 3h6" /><path d="M10 3v6l-5.3 8.7A2.2 2.2 0 0 0 6.6 21h10.8a2.2 2.2 0 0 0 1.9-3.3L14 9V3" /><path d="M8 15h8" /></>,
    arrow: <><path d="M7 17 17 7" /><path d="M7 7h10v10" /></>,
    check: <path d="m5 12 4 4L19 6" />,
    clock: <><circle cx="12" cy="12" r="9" /><path d="M12 7v5l3 2" /></>,
    shield: <><path d="M12 22s8-4 8-11V5l-8-3-8 3v6c0 7 8 11 8 11" /><path d="m9 12 2 2 4-4" /></>,
    spark: <><path d="m12 3 1.9 5.8L20 11l-6.1 2.2L12 19l-2-5.8L4 11l6-2.2z" /><path d="m19 14 1 2.5 2 1-2 1-1 2.5-1-2.5-2-1 2-1z" /></>,
    terminal: <><path d="m4 17 6-5-6-5" /><path d="M12 19h8" /></>,
  };
  return <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">{paths[name]}</svg>;
}

function formatTime(value) {
  if (!value) return "—";
  return new Date(value).toLocaleTimeString("fr-FR", { hour: "2-digit", minute: "2-digit" });
}

function percent(value) {
  return typeof value === "number" ? `${Math.round(value * 100)} %` : "—";
}

function StatCard({ icon, label, value, note, tone }) {
  return (
    <article className="stat-card">
      <div className={`stat-icon ${tone}`}><Icon name={icon} /></div>
      <div className="stat-copy"><span>{label}</span><strong>{value}</strong><small>{note}</small></div>
      <Icon name="arrow" size={16} />
    </article>
  );
}

function App() {
  const [status, setStatus] = useState(null);
  const [report, setReport] = useState(initialReport);
  const [generateAI, setGenerateAI] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const refresh = useCallback(async () => {
    try {
      const [statusResponse, reportResponse] = await Promise.all([
        fetch("/api/status", { cache: "no-store" }),
        fetch("/api/report", { cache: "no-store" }),
      ]);
      if (!statusResponse.ok) throw new Error("Impossible de joindre le serveur local.");
      const nextStatus = await statusResponse.json();
      setStatus(nextStatus);
      setBusy(nextStatus.running);
      if (reportResponse.ok) setReport(await reportResponse.json());
    } catch (reason) {
      setError(reason.message);
    }
  }, []);

  useEffect(() => {
    refresh();
    const timer = window.setInterval(refresh, 1200);
    return () => window.clearInterval(timer);
  }, [refresh]);

  const run = async () => {
    setError("");
    try {
      const response = await fetch("/api/run", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ generate_ai: generateAI }),
      });
      const result = await response.json();
      if (!response.ok) throw new Error(result.error || "Le lancement a échoué.");
      setBusy(true);
      await refresh();
    } catch (reason) {
      setError(reason.message);
    }
  };

  const suites = report.mutation?.suites || {};
  const aiSuite = suites.ai_current;
  const manualSuite = suites.manual;
  const aiScore = aiSuite?.mutation_score;
  const generated = report.error_rate?.generated || 0;
  const correct = report.error_rate?.correct || 0;
  const hasCurrentModelRuns = report.runs?.some((item) => item.model === status?.ollama_model);
  const reportLabel = report.runs?.length
    ? hasCurrentModelRuns
      ? `Rapport local · ${status?.ollama_model}`
      : "Rapport historique · pré-Qwen"
    : "Rapport local";
  const currentSteps = status?.steps || [];
  const completedSteps = currentSteps.filter((step) => ["completed", "skipped"].includes(step.status)).length;
  const progress = currentSteps.length
    ? Math.round((completedSteps / currentSteps.length) * 100)
    : 0;
  const logs = status?.logs || [];
  const runLabel = useMemo(() => {
    if (busy) return "Parcours en cours";
    if (status?.error) return "Parcours interrompu";
    if (status?.completed_at) return "Dernier parcours terminé";
    return "Prêt à démarrer";
  }, [busy, status?.completed_at, status?.error]);

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <a className="brand" href="#overview" aria-label="TestLab accueil">
          <span className="brand-mark"><Icon name="flask" size={21} /></span>
          <span>test<span className="brand-light">lab</span><small>AI QUALITY STUDIO</small></span>
        </a>
        <div className="side-label">ESPACE DE TRAVAIL</div>
        <nav className="nav-links">
          <a className="nav-link active" href="#overview"><Icon name="grid" />Vue d’ensemble</a>
          <a className="nav-link" href="#journey"><Icon name="play" />Parcours d’exécution</a>
          <a className="nav-link" href="#insights"><Icon name="chart" />Résultats & insights</a>
        </nav>
        <div className="sidebar-bottom">
          <div className="side-help-icon"><Icon name="spark" /></div>
          <strong>Pourquoi ce labo ?</strong>
          <p>Comprendre ce que l’IA sait tester — et ce qui lui échappe encore.</p>
          <a href="#about">À propos du projet <span>↗</span></a>
        </div>
        <div className="profile">
          <div className="avatar">TL</div><div><strong>Environnement local</strong><small>Projet Python · pytest</small></div>
          <span className="online-dot" />
        </div>
      </aside>

      <main className="main-content" id="overview">
        <header className="topbar">
          <div className="breadcrumb">Espace de travail <span>/</span> <strong>Vue d’ensemble</strong></div>
          <div className="topbar-right">
            <span className={`connection ${status ? "connected" : "disconnected"}`}><i />{status ? "Serveur local connecté" : "Connexion au serveur…"}</span>
            <span className="topbar-divider" />
            <span className="date-label">{new Date().toLocaleDateString("fr-FR", { day: "2-digit", month: "short", year: "numeric" })}</span>
          </div>
        </header>

        <section className="welcome-row">
          <div>
            <div className="eyebrow"><span className="eyebrow-line" />LE LABORATOIRE, EN CLAIR</div>
            <h1>Bonjour, explorateur <span>👋</span></h1>
            <p className="welcome-copy">Suivez comment des tests d’intégration assistés par IA sont générés,<br className="desktop-break" /> vérifiés et évalués — étape après étape.</p>
          </div>
          <div className="run-status-pill"><span className={busy ? "pulse-dot" : "idle-dot"} />{runLabel}</div>
        </section>

        {(error || status?.error) && <div className="error-banner" role="alert">{error || status.error}</div>}

        <section className="stats-grid" aria-label="Indicateurs clés">
          <StatCard icon="flask" label="Cas de test évalués" value={generated || "—"} note="Scénarios valides produits par l’IA" tone="blue" />
          <StatCard icon="check" label="Cas corrects" value={generated ? `${correct} / ${generated}` : "—"} note={generated ? `${report.error_rate?.error_rate_percent ?? "—"} % d’erreur mesurée` : "En attente d’une évaluation"} tone="green" />
          <StatCard icon="shield" label="Défauts détectés" value={aiScore != null ? percent(aiScore) : "—"} note={aiSuite ? `${aiSuite.killed.length} sur ${report.mutation?.mutants?.length || 0} défauts injectés` : "Mesure par mutation testing"} tone="violet" />
          <StatCard icon="clock" label="Stabilité" value={report.stability?.ai_current?.identical_results_rate != null ? percent(report.stability.ai_current.identical_results_rate) : "—"} note={report.stability?.ai_current?.repetitions ? `Sur ${report.stability.ai_current.repetitions} répétitions` : "Mesure à venir"} tone="amber" />
        </section>

        <section className="journey-section" id="journey">
          <div className="section-heading">
            <div><div className="eyebrow"><span className="eyebrow-line" />LE PARCOURS</div><h2>De l’idée au résultat</h2><p>Chaque étape explique ce qu’elle fait et pourquoi c’est utile.</p></div>
            <div className="progress-summary"><strong>{progress}%</strong><span>du parcours réalisé</span><div className="progress-track"><i style={{ width: `${progress}%` }} /></div></div>
          </div>

          <div className="journey-grid">
            {currentSteps.length ? currentSteps.map((step, index) => (
              <article className={`journey-card ${step.status === "running" ? "step-running" : ""} ${step.status}`} key={step.id}>
                <div className="journey-card-top"><span className="step-number">{String(index + 1).padStart(2, "0")}</span><span className={`step-state ${step.status}`}>{step.status === "completed" ? "Terminé" : step.status === "running" ? "En cours" : step.status === "failed" ? "Échec" : step.status === "skipped" ? "Ignoré" : "À venir"}</span></div>
                <h3>{step.title}</h3><p className="step-description">{step.description}</p>
                <div className="step-explanation"><span className="explain-mark"><Icon name="spark" size={14} /></span><p>{step.explanation}</p></div>
              </article>
            )) : [
              ["01", "Générer les scénarios", "L’IA étudie le code métier pour proposer des cas de test.", "On traduit le comportement attendu en scénarios JSON vérifiables."],
              ["02", "Préparer les tests", "Les scénarios sont exportés sous forme de tests pytest.", "Une étape déterministe sépare les propositions de l’IA du code exécuté."],
              ["03", "Exécuter les tests", "La suite teste commandes et paiements simulés.", "Les mocks évitent tout vrai paiement et rendent les tests reproductibles."],
              ["04", "Mesurer la qualité", "Stabilité et détection de défauts sont évaluées.", "Des défauts contrôlés permettent de mesurer ce que les tests détectent réellement."],
            ].map(([number, title, description, explanation]) => (
              <article className="journey-card" key={number}><div className="journey-card-top"><span className="step-number">{number}</span><span className="step-state pending">À venir</span></div><h3>{title}</h3><p className="step-description">{description}</p><div className="step-explanation"><span className="explain-mark"><Icon name="spark" size={14} /></span><p>{explanation}</p></div></article>
            ))}
          </div>

          <div className="execution-bar">
            <div className="execution-intro"><span className="execution-icon"><Icon name="terminal" /></span><div><strong>Prêt à lancer l’expérience ?</strong><small>Les tests tournent en local ; aucune donnée de paiement réelle n’est utilisée.</small></div></div>
            <div className="execution-actions">
              <label className={`ai-toggle ${!status?.ai_available ? "disabled" : ""}`} title={!status?.ai_available ? status?.ai_message || "Vérification d’Ollama…" : ""}>
                <input type="checkbox" checked={generateAI} disabled={busy || !status?.ai_available} onChange={(event) => setGenerateAI(event.target.checked)} />
                <span className="toggle-track"><i /></span><span>Régénérer avec Qwen</span>
              </label>
              <button className="run-button" onClick={run} disabled={busy || !status}>
                {busy ? <><span className="button-spinner" />Exécution…</> : <><Icon name="play" size={17} />Lancer le parcours</>}
              </button>
            </div>
            {!status?.ai_available && <div className="api-hint">{status?.ai_message || "Vérification d’Ollama…"} Sinon, les scénarios enregistrés seront utilisés.</div>}
          </div>
        </section>

        <section className="insights-section" id="insights">
          <div className="section-heading compact"><div><div className="eyebrow"><span className="eyebrow-line" />CE QUE L’ON APPREND</div><h2>Résultats & insights</h2><p>Des chiffres pour comprendre la qualité, pas seulement la quantité.</p></div><span className="report-source"><i />{reportLabel}</span></div>
          <div className="insights-grid">
            <article className="insight-card mutation-card">
              <div className="insight-title"><span className="insight-icon violet"><Icon name="shield" /></span><div><h3>Les tests attrapent-ils les bugs ?</h3><p>Comparaison des défauts détectés sur le code volontairement modifié.</p></div></div>
              <div className="comparison">
                <div><span>Tests générés par l’IA</span><strong>{aiScore != null ? percent(aiScore) : "—"}</strong><div className="mini-track"><i style={{ width: aiScore != null ? `${aiScore * 100}%` : "0%" }} /></div></div>
                <div><span>Tests écrits à la main</span><strong>{manualSuite?.mutation_score != null ? percent(manualSuite.mutation_score) : "—"}</strong><div className="mini-track manual"><i style={{ width: manualSuite?.mutation_score != null ? `${manualSuite.mutation_score * 100}%` : "0%" }} /></div></div>
              </div>
              {aiSuite && <div className="insight-foot">{aiSuite.survived.length} défaut{aiSuite.survived.length === 1 ? "" : "s"} non détecté{aiSuite.survived.length === 1 ? "" : "s"} — c’est une piste d’amélioration.</div>}
            </article>
            <article className="insight-card limit-card">
              <div className="insight-title"><span className="insight-icon amber"><Icon name="spark" /></span><div><h3>À garder en tête</h3><p>Les limites mesurées font partie du résultat.</p></div></div>
              {report.limits?.length ? <ul>{report.limits.slice(0, 3).map((limit) => <li key={limit}>{limit}</li>)}</ul> : <div className="empty-note">Les observations apparaîtront ici après l’évaluation.</div>}
              {report.time?.status && report.time.status !== "complete" && <div className="incomplete-note"><Icon name="clock" size={15} />Le gain de temps n’est pas calculé : les durées humaines n’ont pas encore été renseignées.</div>}
            </article>
          </div>

          <article className="runs-card">
            <div className="runs-heading"><div><h3>Exécutions analysées</h3><p>La même consigne peut produire des scénarios différents d’une génération à l’autre.</p></div><span className="run-count">{report.runs?.length || 0} runs</span></div>
            {report.runs?.length ? <div className="table-scroll"><table><thead><tr><th>Exécution</th><th>Modèle</th><th>Cas générés</th><th>Corrects</th><th>1er essai valide</th><th></th></tr></thead><tbody>{report.runs.slice().reverse().map((item) => <tr key={item.run}><td className="run-name">{item.run.replace("2026", "26 · ")}</td><td><span className="model-pill">{item.model}</span></td><td>{item.generated}</td><td><span className="success-text">{item.correct}/{item.generated}</span></td><td><span className={item.first_attempt_valid ? "valid-badge" : "invalid-badge"}>{item.first_attempt_valid ? "Oui" : "Non"}</span></td><td><Icon name="arrow" size={15} /></td></tr>)}</tbody></table></div> : <div className="empty-table">Aucun historique de génération n’est disponible.</div>}
          </article>
        </section>

        <section className="logs-section">
          <div className="logs-heading"><div><div className="eyebrow"><span className="eyebrow-line" />EN COULISSES</div><h2>Journal d’exécution</h2></div><span className="live-tag"><i />ACTIVITÉ EN DIRECT</span></div>
          <div className="terminal-panel">
            <div className="terminal-top"><div className="window-dots"><i /><i /><i /></div><span>testlab — pipeline</span><span className="terminal-live">{busy ? "RUNNING" : "LOCAL"}</span></div>
            <div className="terminal-lines" aria-live="polite">
              {logs.length ? logs.slice(-8).map((line, index) => <div className={`log-line ${line.level}`} key={`${line.time}-${index}`}><time>{formatTime(line.time)}</time><span>{line.message}</span></div>) : <div className="terminal-empty"><Icon name="terminal" size={17} />{status?.completed_at ? "Le dernier parcours est terminé. Relancez-le pour observer les étapes en direct." : "Aucune exécution pour le moment. Lancez le parcours pour voir les explications et les sorties des scripts."}</div>}
              {busy && <div className="terminal-cursor"><i /></div>}
            </div>
          </div>
        </section>

        <footer className="footer" id="about"><span>TESTLAB <i>•</i> Démonstrateur de tests d’intégration assistés par IA</span><span>Python · pytest · React <i>•</i> Exécution locale</span></footer>
      </main>
    </div>
  );
}

export default App;

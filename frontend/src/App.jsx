import { useCallback, useEffect, useMemo, useState } from "react";
import { api, jsonRequest } from "./api.js";

const navigation = [
  { id: "overview", label: "Overview", icon: "⌂" },
  { id: "materials", label: "My materials", icon: "▤" },
  { id: "diagnosis", label: "Gap report", icon: "◎" },
  { id: "revision", label: "Revision plan", icon: "◷" },
  { id: "tutor", label: "Study tutor", icon: "✳" },
];

function Logo({ small = false }) {
  return (
    <div className={`brand ${small ? "brand-small" : ""}`}>
      <span className="brand-mark">g.</span>
      {!small && <span className="brand-name">gapfinder<span>ai</span></span>}
    </div>
  );
}

function StatusPill({ status }) {
  return <span className={`status-pill status-${status.toLowerCase()}`}>{status}</span>;
}

function MetricCard({ label, value, note, icon, tone }) {
  return (
    <article className="metric-card">
      <div className={`metric-icon ${tone}`}>{icon}</div>
      <div className="metric-label">{label}</div>
      <div className="metric-value">{value}</div>
      <div className="metric-note">{note}</div>
    </article>
  );
}

function Login({ onLogin, busy, error }) {
  const [email, setEmail] = useState("student@demo.com");
  const [password, setPassword] = useState("demo123");
  const submit = (event) => {
    event.preventDefault();
    onLogin(email, password);
  };
  return (
    <main className="login-screen">
      <section className="login-art">
        <Logo />
        <div className="login-message">
          <div className="eyebrow eyebrow-light"><span className="sparkle">✳</span> YOUR PERSONAL STUDY DOCTOR</div>
          <h1>Study smarter.<br /><em>Know your gaps.</em></h1>
          <p>Find what you don’t know yet, then focus your revision where it matters most.</p>
        </div>
        <div className="login-visual">
          <div className="visual-orbit orbit-one" />
          <div className="visual-orbit orbit-two" />
          <div className="visual-core">◎</div>
          <div className="visual-tag tag-top">Your knowledge map <b>↗</b></div>
          <div className="visual-tag tag-bottom"><i /> 3 topics ready to explore</div>
        </div>
        <div className="login-foot">A little more focus. A lot more confidence.</div>
      </section>
      <section className="login-panel">
        <form className="login-card" onSubmit={submit}>
          <div className="login-mobile-logo"><Logo /></div>
          <div className="eyebrow">WELCOME BACK</div>
          <h2>Let’s find your focus.</h2>
          <p className="muted">Sign in to pick up where your learning left off.</p>
          <label className="field-label" htmlFor="email">Email address</label>
          <input id="email" type="email" autoComplete="username" value={email} onChange={(event) => setEmail(event.target.value)} required />
          <label className="field-label" htmlFor="password">Password</label>
          <input id="password" type="password" autoComplete="current-password" value={password} onChange={(event) => setPassword(event.target.value)} required />
          {error && <div className="error-message" role="alert">{error}</div>}
          <button className="button button-primary login-button" disabled={busy}>{busy ? "Signing you in…" : "Sign in"} <span>→</span></button>
          <div className="demo-hint"><span className="demo-icon">✦</span><div><b>Judge demo account</b><span>student@demo.com &nbsp;·&nbsp; demo123</span></div></div>
          <p className="privacy-note">Your uploaded learning materials stay private to your account.</p>
        </form>
      </section>
    </main>
  );
}

function App() {
  const [user, setUser] = useState(() => {
    try { return JSON.parse(localStorage.getItem("gapfinder-user") || "null"); } catch { return null; }
  });
  const [page, setPage] = useState("overview");
  const [overview, setOverview] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [quiz, setQuiz] = useState(null);
  const [answers, setAnswers] = useState({});
  const [feedback, setFeedback] = useState(null);
  const [plan, setPlan] = useState(null);
  const [tutorAnswer, setTutorAnswer] = useState(null);
  const [tutorQuestion, setTutorQuestion] = useState("");
  const [tutorTopic, setTutorTopic] = useState("");
  const [uploadType, setUploadType] = useState("notes");
  const [selectedFile, setSelectedFile] = useState(null);
  const [planDays, setPlanDays] = useState(5);
  const [planHours, setPlanHours] = useState(2);

  const loadOverview = useCallback(async () => {
    const data = await api("/overview");
    setOverview(data);
    setPlanDays(data.plan_settings.days_available);
    setPlanHours(data.plan_settings.hours_per_day);
  }, []);

  const loadPlan = useCallback(async () => {
    const data = await api("/plan");
    setPlan(data);
  }, []);

  useEffect(() => {
    if (!user) return;
    Promise.all([loadOverview(), loadPlan()]).catch((failure) => {
      if (failure.message.includes("sign in") || failure.message.includes("session")) {
        localStorage.removeItem("gapfinder-token");
        localStorage.removeItem("gapfinder-user");
        setUser(null);
      } else {
        setError(failure.message);
      }
    });
  }, [user, loadOverview, loadPlan]);

  const showNotice = (message) => {
    setNotice(message);
    window.setTimeout(() => setNotice(""), 3800);
  };

  async function handleLogin(email, password) {
    setBusy(true);
    setError("");
    try {
      const result = await api("/login", jsonRequest({ email, password }));
      localStorage.setItem("gapfinder-token", result.token);
      localStorage.setItem("gapfinder-user", JSON.stringify(result.user));
      setUser(result.user);
    } catch (failure) {
      setError(failure.message);
    } finally {
      setBusy(false);
    }
  }

  async function handleLogout() {
    try { await api("/logout", { method: "POST" }); } catch { /* Local sign-out still clears this browser session. */ }
    localStorage.removeItem("gapfinder-token");
    localStorage.removeItem("gapfinder-user");
    setUser(null);
    setOverview(null);
    setQuiz(null);
    setFeedback(null);
  }

  async function handleUpload(event) {
    event.preventDefault();
    const formElement = event.currentTarget;
    if (!selectedFile) return setError("Choose a PDF or TXT file to upload.");
    setBusy(true);
    setError("");
    const form = new FormData();
    form.append("file", selectedFile);
    form.append("doc_type", uploadType);
    try {
      const result = await api("/materials", { method: "POST", body: form });
      setSelectedFile(null);
      formElement.reset();
      await loadOverview();
      showNotice(`${result.filename} added · ${result.chunks} source sections indexed`);
    } catch (failure) {
      setError(failure.message);
    } finally {
      setBusy(false);
    }
  }

  async function startQuiz() {
    setBusy(true);
    setError("");
    setFeedback(null);
    try {
      const result = await api("/quiz", { method: "POST" });
      setQuiz(result);
      setAnswers({});
      setPage("diagnosis");
    } catch (failure) {
      setError(failure.message);
    } finally {
      setBusy(false);
    }
  }

  async function submitQuiz(event) {
    event.preventDefault();
    const unanswered = quiz.questions.filter((question) => !(answers[question.id] || "").trim());
    if (unanswered.length) {
      setError(`Add an answer to all ${unanswered.length} remaining question${unanswered.length === 1 ? "" : "s"}.`);
      return;
    }
    setBusy(true);
    setError("");
    try {
      const result = await api("/quiz/submit", jsonRequest({ quiz_id: quiz.quiz_id, answers }));
      setFeedback(result);
      setQuiz(null);
      await Promise.all([loadOverview(), loadPlan()]);
      showNotice("Your diagnosis and revision priorities have been updated.");
    } catch (failure) {
      setError(failure.message);
    } finally {
      setBusy(false);
    }
  }

  async function savePlan(event) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      const result = await api("/plan", jsonRequest({
        days_available: Number(planDays),
        hours_per_day: Number(planHours),
      }));
      setPlan({ days_available: Number(planDays), hours_per_day: Number(planHours), sessions: result.sessions });
      await loadOverview();
      showNotice("Your revision plan has been adapted to your time.");
    } catch (failure) {
      setError(failure.message);
    } finally {
      setBusy(false);
    }
  }

  async function askTutor(event) {
    event.preventDefault();
    if (!tutorQuestion.trim()) return;
    setBusy(true);
    setError("");
    setTutorAnswer(null);
    try {
      const result = await api("/tutor", jsonRequest({ question: tutorQuestion, topic: tutorTopic || null }));
      setTutorAnswer(result);
    } catch (failure) {
      setError(failure.message);
    } finally {
      setBusy(false);
    }
  }

  const latestScore = useMemo(() => {
    const attempts = overview?.attempts || [];
    return attempts.length ? Math.round((attempts[attempts.length - 1].score / attempts[attempts.length - 1].total) * 100) : null;
  }, [overview]);

  if (!user) return <Login onLogin={handleLogin} busy={busy} error={error} />;

  const gaps = overview?.gaps || [];
  const weakCount = gaps.filter((item) => item.status === "Weak").length;
  const firstName = user.name.split(" ")[0];

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <Logo />
        <div className="workspace-label">YOUR STUDY SPACE</div>
        <nav className="nav-list" aria-label="Main navigation">
          {navigation.map((item) => (
            <button key={item.id} className={`nav-item ${page === item.id ? "active" : ""}`} onClick={() => { setPage(item.id); setError(""); }}>
              <span className="nav-icon">{item.icon}</span>{item.label}
              {item.id === "diagnosis" && weakCount > 0 && <span className="nav-count">{weakCount}</span>}
            </button>
          ))}
        </nav>
        <div className="sidebar-bottom">
          <div className="sidebar-tip">
            <span className="tip-sparkle">✦</span>
            <b>Small steps add up.</b>
            <p>Your plan changes as you improve. Keep checking in.</p>
            <button onClick={() => setPage("revision")}>View my plan <span>→</span></button>
          </div>
          <div className="profile-row">
            <div className="avatar">{user.name.split(" ").map((part) => part[0]).join("").slice(0, 2)}</div>
            <div className="profile-name"><b>{user.name}</b><span>Student account</span></div>
            <button className="logout-button" onClick={handleLogout} aria-label="Sign out" title="Sign out">↗</button>
          </div>
        </div>
      </aside>
      <main className="main-content">
        <header className="topbar">
          <div className="breadcrumb">My workspace <span>/</span> <b>{navigation.find((item) => item.id === page)?.label || "Overview"}</b></div>
          <div className="topbar-right"><span className="today-label">{new Intl.DateTimeFormat("en", { weekday: "short", month: "short", day: "numeric" }).format(new Date())}</span><div className="top-avatar">{user.name[0]}</div></div>
        </header>
        <div className="page-wrap">
          {error && <div className="alert-error" role="alert"><span>!</span>{error}<button onClick={() => setError("")} aria-label="Dismiss error">×</button></div>}
          {notice && <div className="toast" role="status"><span>✓</span>{notice}</div>}
          {page === "overview" && (
            <OverviewPage
              name={firstName} overview={overview} gaps={gaps} latestScore={latestScore}
              weakCount={weakCount} onStartQuiz={startQuiz} onNavigate={setPage} busy={busy}
            />
          )}
          {page === "materials" && (
            <MaterialsPage overview={overview} uploadType={uploadType} setUploadType={setUploadType}
              selectedFile={selectedFile} setSelectedFile={setSelectedFile} onUpload={handleUpload} busy={busy} />
          )}
          {page === "diagnosis" && (
            <DiagnosisPage gaps={gaps} quiz={quiz} answers={answers} setAnswers={setAnswers}
              feedback={feedback} onStartQuiz={startQuiz} onSubmit={submitQuiz} busy={busy} onNavigate={setPage} />
          )}
          {page === "revision" && (
            <RevisionPage plan={plan} days={planDays} setDays={setPlanDays} hours={planHours} setHours={setPlanHours}
              onSave={savePlan} busy={busy} />
          )}
          {page === "tutor" && (
            <TutorPage topics={gaps} topic={tutorTopic} setTopic={setTutorTopic} question={tutorQuestion}
              setQuestion={setTutorQuestion} onAsk={askTutor} answer={tutorAnswer} busy={busy}
              generationMode={overview?.generation_mode || "local-grounded"} />
          )}
          <footer className="page-footer"><span>✳</span> Your study data is private and saved to your account.</footer>
        </div>
      </main>
    </div>
  );
}

function OverviewPage({ name, overview, gaps, latestScore, weakCount, onStartQuiz, onNavigate, busy }) {
  const documents = overview?.documents || [];
  const attempts = overview?.attempts || [];
  const recentTopics = gaps.slice(0, 3);
  return (
    <section>
      <div className="welcome-row">
        <div><div className="eyebrow">YOUR LEARNING, IN FOCUS</div><h1>Good to see you, {name}<span className="wave">✦</span></h1><p className="muted">Let’s make your next study session count.</p></div>
        <button className="button button-primary" onClick={onStartQuiz} disabled={busy}><span className="button-spark">✳</span> {busy ? "Building your quiz…" : "Start a diagnostic"} <span>→</span></button>
      </div>
      <div className="welcome-banner">
        <div className="banner-copy"><span className="banner-label">A CLEARER WAY TO REVISE</span><h2>Find the gaps.<br /><em>Build the confidence.</em></h2><p>Your study materials, one thoughtful diagnosis, and a plan that keeps up with you.</p><button className="banner-link" onClick={() => onNavigate("materials")}>Explore your materials <span>→</span></button></div>
        <div className="banner-art" aria-hidden="true">
          <div className="art-ring ring-a" /><div className="art-ring ring-b" />
          <div className="art-card art-card-one"><span className="art-check">✓</span><div><b>Cell Biology</b><small>Looking strong</small></div><i className="mini-bar"><i /></i></div>
          <div className="art-card art-card-two"><span className="art-alert">↗</span><div><b>Photosynthesis</b><small>A little more focus</small></div><i className="mini-bar"><i /></i></div>
          <div className="art-orb">✳</div>
        </div>
      </div>
      <div className="section-heading"><div><h2>Your study snapshot</h2><p>A quick look at where you are today.</p></div><span className="snapshot-tag"><i /> LIVE OVERVIEW</span></div>
      <div className="metric-grid">
        <MetricCard label="Topics mapped" value={overview?.topic_count ?? "—"} note="From your syllabus" icon="⌘" tone="tone-lilac" />
        <MetricCard label="Study sources" value={documents.length || "—"} note={overview ? `${overview.chunk_count} sections indexed` : "Upload material to begin"} icon="▤" tone="tone-peach" />
        <MetricCard label="Latest quiz score" value={latestScore === null ? "—" : `${latestScore}%`} note={attempts.length ? `${attempts.length} ${attempts.length === 1 ? "attempt" : "attempts"} so far` : "Take your first diagnostic"} icon="↗" tone="tone-mint" />
        <MetricCard label="Topics to revisit" value={weakCount} note="Based on your latest results" icon="◎" tone="tone-yellow" />
      </div>
      <div className="content-grid">
        <article className="panel priority-panel">
          <div className="panel-head"><div><h3>Your focus areas</h3><p>Start with the topics that need you most.</p></div><button className="text-button" onClick={() => onNavigate("diagnosis")}>Full report <span>→</span></button></div>
          {recentTopics.length ? <div className="focus-list">{recentTopics.map((topic) => <div className="focus-row" key={topic.topic}><span className={`focus-dot dot-${topic.status.toLowerCase()}`} /><div className="focus-info"><b>{topic.topic}</b><small>{topic.reason}</small></div><StatusPill status={topic.status} /></div>)}</div> : <EmptyState title="Your focus areas will show here" text="Add study notes and try a diagnostic quiz to discover what to revise." action="Add materials" onClick={() => onNavigate("materials")} />}
        </article>
        <article className="panel progress-panel">
          <div className="panel-head"><div><h3>Progress over time</h3><p>Every attempt is a step forward.</p></div><span className="progress-spark">↗</span></div>
          {attempts.length ? <ProgressChart attempts={attempts} /> : <div className="chart-empty"><div className="chart-lines"><span /><span /><span /><span /></div><div className="chart-empty-note"><b>Your progress starts here</b><span>Take your first diagnostic to see your journey.</span></div></div>}
          {attempts.length > 0 && <div className="chart-legend"><span><i /> Quiz score</span><small>{attempts.length} {attempts.length === 1 ? "attempt" : "attempts"}</small></div>}
        </article>
      </div>
      <div className="quick-start"><div className="quick-icon">✧</div><div><b>Ready for a quick check-in?</b><p>Your diagnostic quiz uses only your uploaded study notes, with a source citation on every question.</p></div><button className="button button-dark" onClick={onStartQuiz} disabled={busy}>Take a quiz <span>→</span></button></div>
    </section>
  );
}

function ProgressChart({ attempts }) {
  const width = 430;
  const height = 150;
  const points = attempts.map((attempt, index) => {
    const score = attempt.total ? attempt.score / attempt.total : 0;
    const x = attempts.length === 1 ? width / 2 : 18 + index * (width - 36) / (attempts.length - 1);
    return { x, y: height - 12 - score * (height - 28), score: Math.round(score * 100), index };
  });
  const path = points.map((point, index) => `${index ? "L" : "M"} ${point.x} ${point.y}`).join(" ");
  return <div className="chart-wrap"><svg viewBox={`0 0 ${width} ${height}`} role="img" aria-label="Quiz score progress chart">
    {[0, 1, 2, 3].map((line) => <g key={line}><line x1="0" x2={width} y1={16 + line * 38} y2={16 + line * 38} className="chart-gridline" /><text x="0" y={12 + line * 38} className="chart-axis">{100 - line * 30}%</text></g>)}
    <path d={path} className="chart-path" />{points.map((point) => <g key={point.index}><circle cx={point.x} cy={point.y} r="5" className="chart-point" /><text x={point.x} y={Math.min(point.y + 21, height - 1)} textAnchor="middle" className="chart-label">#{point.index + 1} · {point.score}%</text></g>)}
  </svg></div>;
}

function MaterialsPage({ overview, uploadType, setUploadType, selectedFile, setSelectedFile, onUpload, busy }) {
  const documents = overview?.documents || [];
  const [dragging, setDragging] = useState(false);
  return (
    <section>
      <div className="page-intro"><div className="eyebrow">YOUR PERSONAL LIBRARY</div><h1>Study materials</h1><p>Bring your syllabus, notes, and past papers together. GapFinder uses them as the source for your diagnosis.</p></div>
      <div className="materials-layout">
        <article className="panel upload-panel">
          <div className="panel-title-row"><div><h3>Add a source</h3><p>PDF or plain text, up to 15 MB per file.</p></div><span className="upload-spark">✧</span></div>
          <form onSubmit={onUpload}>
            <label className="field-label" htmlFor="doc-type">What are you uploading?</label>
            <select id="doc-type" value={uploadType} onChange={(event) => setUploadType(event.target.value)}>
              <option value="syllabus">Syllabus</option><option value="notes">Study material / notes</option><option value="past_paper">Past paper</option>
            </select>
            <label className={`drop-zone ${dragging ? "dragging" : ""} ${selectedFile ? "has-file" : ""}`} htmlFor="material-file"
              onDragOver={(event) => { event.preventDefault(); setDragging(true); }} onDragLeave={() => setDragging(false)}
              onDrop={(event) => { event.preventDefault(); setDragging(false); if (event.dataTransfer.files[0]) setSelectedFile(event.dataTransfer.files[0]); }}>
              <input id="material-file" type="file" accept=".pdf,.txt,application/pdf,text/plain" onChange={(event) => setSelectedFile(event.target.files?.[0] || null)} />
              <span className="drop-icon">{selectedFile ? "✓" : "↑"}</span>
              <b>{selectedFile ? selectedFile.name : "Drop a file here, or browse"}</b>
              <small>{selectedFile ? `${(selectedFile.size / 1024 / 1024).toFixed(2)} MB · Ready to add` : "PDF or TXT · 15 MB maximum"}</small>
            </label>
            <button className="button button-primary full-button" disabled={busy || !selectedFile}>{busy ? "Reading and indexing…" : "Add to my library"} <span>→</span></button>
          </form>
          <div className="privacy-callout"><span>✳</span><p>Your content is indexed privately for your account. Questions and tutor responses cite your own uploaded material.</p></div>
        </article>
        <article className="panel library-panel">
          <div className="panel-head"><div><h3>Your library</h3><p>{documents.length} {documents.length === 1 ? "source" : "sources"} · {overview?.chunk_count || 0} indexed sections</p></div><span className="library-count">{documents.length}</span></div>
          {documents.length ? <div className="document-list">{documents.map((document) => <div className="document-row" key={document.id}><span className={`file-icon file-${document.doc_type}`}>{document.filename.toLowerCase().endsWith(".pdf") ? "PDF" : "TXT"}</span><div className="document-info"><b>{document.filename}</b><small>{formatType(document.doc_type)} · Added {formatDate(document.uploaded_at)}</small></div><span className="indexed-check" title="Indexed">✓</span></div>)}</div> : <EmptyState title="Your library is ready" text="Add your notes, syllabus, and past papers to start building your personal study map." />}
          <div className="library-note"><b>Good to know</b><p>Upload syllabus topics to build your topic map. Add study notes to generate source-grounded quiz questions and tutor explanations.</p></div>
        </article>
      </div>
      <article className="process-strip">
        <div><span>01</span><b>Upload your sources</b><small>PDF or plain text</small></div><i>→</i><div><span>02</span><b>We index the content</b><small>With page citations</small></div><i>→</i><div><span>03</span><b>Find your knowledge gaps</b><small>Then build a plan</small></div>
      </article>
    </section>
  );
}

function DiagnosisPage({ gaps, quiz, answers, setAnswers, feedback, onStartQuiz, onSubmit, busy, onNavigate }) {
  const weak = gaps.filter((item) => item.status === "Weak").length;
  return (
    <section>
      <div className="page-intro diagnosis-intro"><div><div className="eyebrow">THE HEART OF YOUR STUDY SPACE</div><h1>Your gap report</h1><p>Know what’s solid, what needs a little work, and where to focus next.</p></div>
        <button className="button button-primary" onClick={onStartQuiz} disabled={busy}><span>✳</span>{busy ? "Preparing…" : "Take a diagnostic"}<span>→</span></button></div>
      {feedback && <div className="result-banner"><div className="result-score"><b>{feedback.score}/{feedback.total}</b><span>correct this round</span></div><div><b>Diagnosis updated</b><p>Your topic strengths and revision plan now reflect this attempt.</p></div><button className="text-button" onClick={() => onNavigate("revision")}>See my plan →</button></div>}
      {quiz && <form className="quiz-panel panel" onSubmit={onSubmit}>
        <div className="panel-head"><div><h3>Your diagnostic check-in</h3><p>Answer in your own words or choose an option. Every question is grounded in your notes.</p></div><span className="question-count">{quiz.questions.length} questions</span></div>
        {quiz.questions.map((question, index) => <div className="question-card" key={question.id}>
          <div className="question-top"><span className="question-number">0{index + 1}</span><span className="question-kind">{question.question_type === "multiple_choice" ? "MULTIPLE CHOICE" : "SHORT ANSWER"}</span><span className="question-topic">{question.topic}</span></div>
          <h4>{question.prompt}</h4>
          <div className="source-citation"><span>▤</span> SOURCE · {question.citation}</div>
          {question.question_type === "multiple_choice" ? <fieldset className="quiz-options">
            <legend className="sr-only">Choose an answer for question {index + 1}</legend>
            {question.options.map((option, optionIndex) => <label className="quiz-option" key={`${question.id}-${optionIndex}`}>
              <input type="radio" name={`answer-${question.id}`} value={option} checked={answers[question.id] === option} onChange={() => setAnswers((previous) => ({ ...previous, [question.id]: option }))} />
              <span className="option-letter">{String.fromCharCode(65 + optionIndex)}</span><span>{option}</span>
            </label>)}
          </fieldset> : <textarea value={answers[question.id] || ""} onChange={(event) => setAnswers((previous) => ({ ...previous, [question.id]: event.target.value }))} placeholder="Write what you remember…" rows="3" />}
        </div>)}
        <div className="quiz-actions"><span>Your answer is checked against the cited source passage.</span><button className="button button-primary" disabled={busy}>{busy ? "Checking your answers…" : "Submit for diagnosis"} <span>→</span></button></div>
      </form>}
      {feedback && <article className="panel feedback-panel"><div className="panel-head"><div><h3>Answer feedback</h3><p>What matched the source, and what to revisit.</p></div></div>
        {feedback.feedback.map((item, index) => <div className="feedback-row" key={`${item.topic}-${index}`}><div className={`feedback-mark ${item.correct ? "correct" : "incorrect"}`}>{item.correct ? "✓" : "↗"}</div><div className="feedback-content"><div className="feedback-title"><b>{item.topic}</b><StatusPill status={item.correct ? "Strong" : "Weak"} /></div><p>{item.explanation}</p><details><summary>Review the cited evidence</summary><blockquote>{item.evidence}</blockquote><small>Source: {item.citation}</small></details></div></div>)}
      </article>}
      <div className="section-heading gap-heading"><div><h2>Topic-by-topic diagnosis</h2><p>{weak ? `${weak} topic${weak === 1 ? "" : "s"} need extra attention.` : "A clear picture of your current understanding."} Weak topics without answers are prioritized until you test them.</p></div><span className="gap-total">{gaps.length} topics</span></div>
      {gaps.length ? <div className="gap-grid">{gaps.map((topic) => <article className={`gap-card gap-${topic.status.toLowerCase()}`} key={topic.topic}>
        <div className="gap-card-top"><span className={`gap-indicator indicator-${topic.status.toLowerCase()}`} /><StatusPill status={topic.status} /><span className="exam-weight">{topic.exam_frequency} exam {topic.exam_frequency === 1 ? "match" : "matches"}</span></div>
        <h3>{topic.topic}</h3><div className="gap-meter"><span style={{ width: `${topic.accuracy}%` }} /></div>
        <div className="gap-stats"><b>{topic.attempted ? `${topic.accuracy}%` : "Not tested"}</b><span>{topic.attempted ? `${topic.correct}/${topic.attempted} correct` : "Take a quiz to check in"}</span></div>
        <p>{topic.reason}</p>
      </article>)}</div> : <div className="panel empty-report"><div className="empty-icon">◎</div><h3>Your topic map is taking shape</h3><p>Upload a syllabus to map topics, then add notes to test your understanding.</p><button className="button button-primary" onClick={() => onNavigate("materials")}>Add your materials <span>→</span></button></div>}
      <div className="grounding-note"><span>✳</span><p><b>How your diagnosis works</b> Answers are evaluated against retrieved excerpts from your uploaded notes. Gaps are calculated from your saved quiz attempts, not general knowledge.</p></div>
    </section>
  );
}

function RevisionPage({ plan, days, setDays, hours, setHours, onSave, busy }) {
  return (
    <section>
      <div className="page-intro"><div className="eyebrow">A PLAN THAT MOVES WITH YOU</div><h1>Your revision plan</h1><p>Make room for what needs attention. When your understanding improves, your priorities adjust too.</p></div>
      <div className="plan-layout">
        <article className="panel plan-settings">
          <div className="panel-head"><div><h3>Your time budget</h3><p>Shape a realistic plan for the time you have.</p></div><span className="settings-icon">◷</span></div>
          <form onSubmit={onSave}>
            <label className="field-label" htmlFor="plan-days">Days until your exam</label>
            <div className="number-control"><button type="button" onClick={() => setDays(Math.max(1, Number(days) - 1))} aria-label="Decrease days">−</button><input id="plan-days" type="number" min="1" max="60" value={days} onChange={(event) => setDays(event.target.value)} /><span>days</span><button type="button" onClick={() => setDays(Math.min(60, Number(days) + 1))} aria-label="Increase days">+</button></div>
            <label className="field-label" htmlFor="plan-hours">Study time each day</label>
            <div className="number-control"><button type="button" onClick={() => setHours(Math.max(0.5, Number(hours) - 0.5))} aria-label="Decrease hours">−</button><input id="plan-hours" type="number" min="0.5" max="16" step="0.5" value={hours} onChange={(event) => setHours(event.target.value)} /><span>hours</span><button type="button" onClick={() => setHours(Math.min(16, Number(hours) + 0.5))} aria-label="Increase hours">+</button></div>
            <div className="plan-summary"><span>✧</span><p><b>{Number(days) * Number(hours)} hours</b> of focused revision across {days} days</p></div>
            <button className="button button-primary full-button" disabled={busy}>{busy ? "Updating your plan…" : "Update my plan"} <span>→</span></button>
          </form>
        </article>
        <article className="panel schedule-panel">
          <div className="panel-head"><div><h3>Your study schedule</h3><p>Prioritized by knowledge gaps and exam relevance.</p></div><span className="schedule-label">ADAPTIVE</span></div>
          {plan?.sessions?.length ? <div className="schedule-list">{plan.sessions.map((session) => <div className="schedule-row" key={session.day}><div className="day-badge"><small>DAY</small><b>{String(session.day).padStart(2, "0")}</b></div><div className="schedule-details"><div className="schedule-topic"><b>{session.topic}</b><StatusPill status={session.status} /></div><p>{session.focus}</p><span>◷ &nbsp;{session.minutes} min</span></div><span className="schedule-arrow">↗</span></div>)}</div> : <div className="empty-schedule"><span>◷</span><h3>Your schedule will appear here</h3><p>Upload a syllabus and take a diagnostic to build a personalized plan.</p></div>}
          <div className="plan-logic"><span>ⓘ</span><p>Weak and untested topics are prioritized first. Exam-paper matches help highlight high-value areas.</p></div>
        </article>
      </div>
    </section>
  );
}

function TutorPage({ topics, topic, setTopic, question, setQuestion, onAsk, answer, busy, generationMode }) {
  return (
    <section>
      <div className="page-intro"><div className="eyebrow">A HELPER THAT STAYS ON YOUR BOOKSHELF</div><h1>Study tutor</h1><p>Ask about a topic. Your response comes from your uploaded study notes, with a clear source citation.</p></div>
      <div className="tutor-layout">
        <article className="panel tutor-main">
          <div className="tutor-header"><span className="tutor-avatar">✳</span><div><b>Your grounded study helper</b><span><i /> Looks only in your uploaded notes</span></div><span className="grounded-badge">{generationMode === "gemini-grounded" ? "GEMINI GROUNDED" : "LOCAL GROUNDED"}</span></div>
          <div className="tutor-conversation">
            {!answer ? <div className="tutor-welcome"><div className="tutor-big-icon">✧</div><h2>What would you like to understand?</h2><p>Choose a topic or ask a question. If your notes don’t cover it, I’ll tell you rather than guess.</p><div className="suggestion-row">{(topics.length ? topics.slice(0, 3).map((item) => item.topic) : ["Cell Biology", "Photosynthesis", "Ecosystems"]).map((suggestion) => <button key={suggestion} onClick={() => { setTopic(suggestion); setQuestion(`Explain the key ideas in ${suggestion}.`); }}>{suggestion} <span>↗</span></button>)}</div></div> : <div className="tutor-response"><div className="user-bubble">{question}</div><div className="assistant-response"><span className="assistant-mark">✳</span><div><b>From your study material</b><p>{answer.answer}</p>{answer.citations?.length ? <div className="citation-list"><span>Sources</span>{answer.citations.map((item) => <small key={item}>▤ &nbsp;{item}</small>)}</div> : <div className="no-source">No matching source found in your uploaded notes.</div>}</div></div></div>}
          </div>
          <form className="tutor-form" onSubmit={onAsk}>
            <label className="sr-only" htmlFor="tutor-topic">Choose a topic</label>
            <select id="tutor-topic" value={topic} onChange={(event) => setTopic(event.target.value)}><option value="">All my notes</option>{topics.map((item) => <option key={item.topic} value={item.topic}>{item.topic}</option>)}</select>
            <input value={question} onChange={(event) => setQuestion(event.target.value)} placeholder="Ask something about your study material…" aria-label="Ask your study tutor" />
            <button className="button button-primary" disabled={busy || !question.trim()} aria-label="Send question">{busy ? "…" : "↑"}</button>
          </form>
          <div className="tutor-disclaimer">✳ &nbsp;Answers are retrieved from your notes only. Always check the source citation.</div>
        </article>
        <aside className="tutor-side">
          <article className="panel tutor-info"><span className="info-icon">⌕</span><h3>Retrieval first</h3><p>Your question is matched to relevant passages from your uploaded notes before an answer is assembled.</p></article>
          <article className="panel tutor-info"><span className="info-icon info-lilac">▤</span><h3>Sources included</h3><p>Every response shows the filename and page number of the material used.</p></article>
          <div className="tutor-privacy"><span>✦</span><div><b>No outside answers</b><p>If your library doesn’t cover the question, the tutor will say so.</p></div></div>
        </aside>
      </div>
    </section>
  );
}

function EmptyState({ title, text, action, onClick }) {
  return <div className="empty-state"><span className="empty-icon">✧</span><b>{title}</b><p>{text}</p>{action && <button className="text-button" onClick={onClick}>{action} →</button>}</div>;
}

function formatType(type) {
  return ({ syllabus: "Syllabus", notes: "Study notes", past_paper: "Past paper" })[type] || type;
}

function formatDate(value) {
  const date = new Date(`${value.replace(" ", "T")}Z`);
  return Number.isNaN(date.getTime()) ? "recently" : new Intl.DateTimeFormat("en", { month: "short", day: "numeric" }).format(date);
}

export default App;

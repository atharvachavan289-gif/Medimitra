import { useCallback, useEffect, useRef, useState } from "react";
import { ApiError, api, setUnauthorizedHandler } from "./api";
import { LANGUAGES } from "./i18n";
import Account from "./components/Account";
import AuthPanel from "./components/AuthPanel";
import History from "./components/History";
import Logo from "./components/Logo";
import ProfilePanel from "./components/ProfilePanel";
import ReportView from "./components/ReportView";
import Trends from "./components/Trends";
import UploadPanel from "./components/UploadPanel";
import VerifyEditor from "./components/VerifyEditor";

// Only a harmless display preference is kept in the browser. Never any health data or tokens.
function loadLang() {
  try {
    const v = localStorage.getItem("mm_lang");
    return LANGUAGES.includes(v) ? v : "English";
  } catch {
    return "English";
  }
}
function saveLang(v) {
  try { localStorage.setItem("mm_lang", v); } catch { /* storage can be unavailable */ }
}

function NavBtn({ id, view, go, icon, children }) {
  return (
    <button type="button" aria-current={view === id ? "page" : undefined} onClick={() => go(id)}>
      <span className="ico" aria-hidden="true">{icon}</span><span>{children}</span>
    </button>
  );
}

export default function App() {
  const [meta, setMeta] = useState(null);
  const [user, setUser] = useState(undefined); // undefined = still checking, null = signed out
  const [profiles, setProfiles] = useState([]);
  const [profileId, setProfileId] = useState(null);
  const [records, setRecords] = useState([]);
  const [view, setView] = useState("home");
  const [record, setRecord] = useState(null);
  const [imageUrl, setImageUrl] = useState(null);
  const [lang, setLang] = useState(loadLang);
  const [sampleSex, setSampleSex] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [bootError, setBootError] = useState("");
  const imageRef = useRef(null);

  const setImage = useCallback((file) => {
    if (imageRef.current) URL.revokeObjectURL(imageRef.current);
    imageRef.current = file && file.type.startsWith("image/") ? URL.createObjectURL(file) : null;
    setImageUrl(imageRef.current);
  }, []);

  const signedOut = useCallback(() => {
    setUser(null); setProfiles([]); setProfileId(null); setRecords([]); setRecord(null); setImage(null); setView("home");
  }, [setImage]);

  useEffect(() => { setUnauthorizedHandler(signedOut); }, [signedOut]);

  // First load: server facts plus "who am I?" in parallel.
  useEffect(() => {
    let live = true;
    (async () => {
      try {
        const m = await api.meta();
        if (!live) return;
        setMeta(m);
        try {
          const me = await api.me();
          if (live) setUser(me);
        } catch (e) {
          if (live && e instanceof ApiError && e.status === 401) setUser(null);
          else throw e;
        }
      } catch (e) {
        if (live) setBootError(e.message);
      }
    })();
    return () => { live = false; };
  }, []);

  const loadProfiles = useCallback(async (preferId) => {
    const list = await api.profiles();
    setProfiles(list);
    setProfileId((cur) => (preferId && list.some((p) => p.id === preferId) ? preferId
      : list.some((p) => p.id === cur) ? cur : list[0]?.id ?? null));
    return list;
  }, []);

  useEffect(() => {
    if (!user) return undefined;
    let live = true;
    api.profiles().then((list) => {
      if (!live) return;
      setProfiles(list);
      setProfileId((cur) => (list.some((p) => p.id === cur) ? cur : list[0]?.id ?? null));
    }).catch((e) => live && setError(e.message));
    return () => { live = false; };
  }, [user]);

  const loadRecords = useCallback(async () => {
    if (!profileId) return;
    try { setRecords(await api.records(profileId)); } catch (e) { setError(e.message); }
  }, [profileId]);

  useEffect(() => {
    if (!user || !profileId) return undefined;
    let live = true;
    api.records(profileId).then((r) => live && setRecords(r)).catch((e) => live && setError(e.message));
    return () => { live = false; };
  }, [user, profileId]);

  const go = (v) => { setError(""); setView(v); };
  const changeLang = (l) => { setLang(l); saveLang(l); };

  // ----- actions -----
  async function trySample() {
    setBusy(true); setError("");
    try {
      setImage(null);
      setRecord(await api.demo(lang, sampleSex || undefined));
      setView("report");
    } catch (e) { setError(e.message); } finally { setBusy(false); }
  }

  async function upload(file, title) {
    setBusy(true); setError("");
    try {
      const rec = await api.upload(file, profileId, lang, title);
      setImage(file);
      setRecord(rec);
      setView("report");
      loadRecords();
    } catch (e) { setError(e.message); } finally { setBusy(false); }
  }

  async function openRecord(id) {
    setBusy(true); setError("");
    try {
      setImage(null);
      setRecord(await api.record(id, lang));
      setView("report");
    } catch (e) { setError(e.message); } finally { setBusy(false); }
  }

  function analyzeBody(rows, language) {
    return {
      medicines: rows.medicines, tests: rows.tests, report_date: rows.report_date || null,
      language, ...(sampleSex ? { sex: sampleSex } : {}),
    };
  }

  async function changeReportLanguage(l) {
    changeLang(l);
    if (!record) return;
    setBusy(true); setError("");
    try {
      setRecord(record.id ? await api.record(record.id, l) : await api.analyze(analyzeBody(record.rows, l)));
    } catch (e) { setError(e.message); } finally { setBusy(false); }
  }

  async function recheck(body) {
    setBusy(true); setError("");
    try {
      const next = record.id
        ? await api.saveRecord(record.id, body, lang)
        : await api.analyze({ ...analyzeBody(record.rows, lang), medicines: body.medicines, tests: body.tests });
      setRecord(next);
      setView("report");
      if (record.id) loadRecords();
    } catch (e) { setError(e.message); } finally { setBusy(false); }
  }

  async function logout() {
    try { await api.logout(); } catch { /* the cookie may already be invalid */ }
    signedOut();
  }

  // ----- render -----
  if (bootError) {
    return (
      <div className="shell"><div className="banner error" role="alert" style={{ marginTop: "2rem" }}>
        {bootError} Start the backend (<code>python main.py</code> in the backend folder) and reload this page.
      </div></div>
    );
  }
  if (!meta || user === undefined) return <div className="shell"><p className="muted" style={{ marginTop: "2rem" }}>Loading…</p></div>;

  const signedIn = !!user;

  const current = profiles.find((p) => p.id === profileId);

  return (
    <div className="app">
      <aside className="side no-print">
        <button className="brand" onClick={() => go("home")} aria-label="MediMitra home">
          <Logo size={34} onDark /> <span>MediMitra</span>
        </button>
        <nav className="nav" aria-label="Main">
          <NavBtn id="home" view={view} go={go} icon="＋">{signedIn ? "Upload" : "Home"}</NavBtn>
          {signedIn && <NavBtn id="history" view={view} go={go} icon="◷">History</NavBtn>}
          {signedIn && <NavBtn id="trends" view={view} go={go} icon="↗">Trends</NavBtn>}
          {signedIn && <NavBtn id="profiles" view={view} go={go} icon="☺">Family</NavBtn>}
          {signedIn && <NavBtn id="account" view={view} go={go} icon="⚙">Account</NavBtn>}
        </nav>
        {signedIn && (
          <div className="side-foot">
            {current && <div className="who"><b>{current.name}</b><span>Reading for this profile</span></div>}
            <button type="button" className="signout" onClick={logout}>Sign out</button>
          </div>
        )}
      </aside>

      <div className="content">
      <main>
        {error && <div className="banner error" role="alert">{error}</div>}

        {view === "home" && (
          <>
            <div className="hero">
              <h1>Understand your prescriptions and lab reports, in your language.</h1>
              <p>Fixed medical rules check drug clashes, allergies, daily limits and lab ranges. AI only reads the photo.</p>
              <p className="chips-line"><span>Rules, not guesses</span><span>You verify what was read</span><span>Encrypted, photos never stored</span></p>
            </div>
            {signedIn ? (
              <>
                {profiles.length > 1 && (
                  <div className="card row">
                    <label htmlFor="who" style={{ margin: 0 }}>Reading for</label>
                    <select id="who" style={{ width: "auto" }} value={profileId || ""} onChange={(e) => setProfileId(e.target.value)}>
                      {profiles.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
                    </select>
                  </div>
                )}
                <div className="grid-2 home-grid">
                  <UploadPanel maxMb={meta.max_upload_mb} aiConfigured={meta.ai_configured} busy={busy} signedIn onUpload={upload} />
                  <div className="card stack">
                    <h2>See it work first</h2>
                    <p className="muted">Run every check on a built-in sample prescription and lab report. Nothing is saved.</p>
                    <button className="btn secondary" onClick={trySample} disabled={busy}>Try the sample</button>
                  </div>
                </div>
              </>
            ) : (
              <AuthPanel registrationOpen={meta.registration_open} demo={meta.demo_mode} onSignedIn={setUser} onDemo={trySample} />
            )}
          </>
        )}

        {view === "report" && record && (
          <>
            <div className="row no-print" style={{ marginBottom: ".75rem" }}>
              <button className="btn secondary small" onClick={() => go(signedIn && record.id ? "history" : "home")}>← Back</button>
              {record.sample && (
                <>
                  <label htmlFor="ssex" style={{ margin: 0 }}>Sample patient's sex</label>
                  <select id="ssex" style={{ width: "auto" }} value={sampleSex}
                    onChange={async (e) => {
                      const v = e.target.value; setSampleSex(v); setBusy(true);
                      try { setRecord(await api.analyze({ ...analyzeBody(record.rows, lang), sex: v || undefined })); }
                      catch (err) { setError(err.message); } finally { setBusy(false); }
                    }}>
                    <option value="">Not set</option><option value="female">Female</option><option value="male">Male</option>
                  </select>
                  <span className="tag review">Sample · nothing is saved</span>
                </>
              )}
            </div>
            <ReportView record={record} lang={lang} busy={busy} onLanguage={changeReportLanguage}
              translationNote={record.translation?.missing > 0} onEdit={() => go("edit")} />
          </>
        )}

        {view === "edit" && record && (
          <VerifyEditor key={record.id + String(record.created_at)} rows={record.rows} imageUrl={imageUrl} lang={lang} busy={busy}
            error={error} onRecheck={recheck} onCancel={() => go("report")} />
        )}

        {view === "history" && signedIn && <History records={records} onOpen={openRecord} onChanged={loadRecords} />}
        {view === "trends" && signedIn && profileId && <Trends key={profileId + records.length} profileId={profileId} />}
        {view === "profiles" && signedIn && (
          <ProfilePanel profiles={profiles} selectedId={profileId} onSelect={setProfileId}
            onChanged={async (id) => { await loadProfiles(id); await loadRecords(); }} />
        )}
        {view === "account" && signedIn && <Account user={user} onSignedOut={signedOut} />}
      </main>

      <footer className="footer no-print">
        MediMitra v{meta.version} · Information only, not medical advice. {meta.tests_supported} lab tests supported with plain-language explanations in 10 languages.
      </footer>
      </div>
    </div>
  );
}

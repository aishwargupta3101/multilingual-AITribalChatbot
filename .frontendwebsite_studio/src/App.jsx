import { useEffect, useMemo, useState } from "react";
import {
  Sparkles, Plus, FolderOpen, LayoutDashboard, Code2, Rocket, Settings2,
  ArrowUp, Eye, Monitor, Smartphone, Globe2, FileCode2, LogOut, RefreshCw,
  ChevronRight, LoaderCircle, AlertCircle, CheckCircle2, Download
} from "lucide-react";
import "./App.css";

const API = "/api/v1";
const TOKEN_KEY = "tribal_website_studio_token";

const ideas = [
  ["Business website", "Create a modern website for my local business with services, testimonials and contact details."],
  ["Online store", "Build a responsive online store with product cards, categories, cart and checkout UI."],
  ["Portfolio", "Create a clean personal portfolio with projects, skills, about and contact sections."]
];

async function apiRequest(path, { token, ...options } = {}) {
  const headers = { "Content-Type": "application/json", ...(options.headers || {}) };
  if (token) headers.Authorization = `Bearer ${token}`;
  const response = await fetch(`${API}${path}`, { ...options, headers });
  const raw = await response.text();
  let data = {};
  try { data = raw ? JSON.parse(raw) : {}; } catch { data = { detail: raw }; }
  if (!response.ok) {
    const detail = typeof data.detail === "string"
      ? data.detail
      : data.detail?.message || JSON.stringify(data.detail || data);
    throw new Error(detail || `Request failed (${response.status})`);
  }
  return data;
}

function normalizeFiles(value) {
  if (!value) return [];
  if (Array.isArray(value)) {
    return value.map((item, index) => {
      if (typeof item === "string") return { path: item, content: "" };
      return {
        path: item.path || item.file_path || item.filename || item.name || `file-${index + 1}`,
        content: item.content ?? item.source ?? item.code ?? ""
      };
    });
  }
  if (typeof value === "object") {
    return Object.entries(value).map(([path, content]) => ({
      path,
      content: typeof content === "string" ? content : JSON.stringify(content, null, 2)
    }));
  }
  return [];
}

function fileLanguage(path = "") {
  const ext = path.split(".").pop().toLowerCase();
  return ({ html: "HTML", htm: "HTML", css: "CSS", js: "JavaScript", jsx: "React JSX",
    ts: "TypeScript", tsx: "TypeScript JSX", py: "Python", json: "JSON", md: "Markdown",
    sql: "SQL", yml: "YAML", yaml: "YAML" })[ext] || ext.toUpperCase();
}

function App() {
  const [token, setToken] = useState(() => sessionStorage.getItem(TOKEN_KEY) || "");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [user, setUser] = useState(null);
  const [prompt, setPrompt] = useState("");
  const [additional, setAdditional] = useState("");
  const [name, setName] = useState("Untitled website");
  const [project, setProject] = useState(null);
  const [projects, setProjects] = useState([]);
  const [files, setFiles] = useState([]);
  const [selectedFile, setSelectedFile] = useState("");
  const [tab, setTab] = useState("code");
  const [mobile, setMobile] = useState(false);
  const [loading, setLoading] = useState(false);
  const [loadingLabel, setLoadingLabel] = useState("");
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");
  const [mode, setMode] = useState("automatic");
  const [stacks, setStacks] = useState(null);

  const activeFile = useMemo(
    () => files.find((file) => file.path === selectedFile) || files[0] || null,
    [files, selectedFile]
  );

  useEffect(() => {
    if (!token) return;
    apiRequest("/auth/me", { token })
      .then((data) => setUser(data.user || data))
      .catch(() => {
        sessionStorage.removeItem(TOKEN_KEY);
        setToken("");
        setUser(null);
      });
  }, [token]);

  useEffect(() => {
    if (!token || !user) return;
    loadProjects();
    apiRequest("/website-builder/stacks", { token })
      .then((data) => setStacks(data.stacks || null))
      .catch(() => {});
  }, [token, user]);

  async function login(event) {
    event.preventDefault();
    setError("");
    setLoading(true);
    setLoadingLabel("Signing in...");
    try {
      const data = await apiRequest("/auth/login", {
        method: "POST",
        body: JSON.stringify({ email, password })
      });
      const accessToken = data.access_token;
      if (!accessToken) throw new Error("Login response did not include an access token.");
      sessionStorage.setItem(TOKEN_KEY, accessToken);
      setToken(accessToken);
      setUser(data.user || null);
      setNotice("Signed in successfully.");
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
      setLoadingLabel("");
    }
  }

  function logout() {
    sessionStorage.removeItem(TOKEN_KEY);
    setToken("");
    setUser(null);
    setProject(null);
    setFiles([]);
    setProjects([]);
  }

  async function loadProjects() {
    try {
      const data = await apiRequest("/website-builder/projects", { token });
      setProjects(data.projects || []);
    } catch (err) {
      setError(`Could not load projects: ${err.message}`);
    }
  }

  async function createWebsite(description = prompt) {
    if (!description.trim()) {
      setError("Describe your website first (at least 10 characters).");
      return;
    }
    setPrompt(description);
    setError("");
    setNotice("");
    setLoading(true);
    try {
      setLoadingLabel("Creating your website plan...");
      const blueprint = await apiRequest("/website-builder/ai-plan", {
        method: "POST",
        token,
        body: JSON.stringify({
          description,
          mode,
          frontend: "auto",
          backend: "auto",
          database: "auto"
        })
      });

      setLoadingLabel("Generating and saving project files...");
      const result = await apiRequest("/website-builder/projects/generate", {
        method: "POST",
        token,
        body: JSON.stringify({
          blueprint,
          additional_instructions: additional
        })
      });

      const created = result.project;
      if (!created?.project_id) throw new Error("Generation completed but no project ID was returned.");
      setProject(created);
      setName(created.project_name || blueprint.project_name || "New website");
      await openProject(created.project_id);
      setTab("code");
      setNotice(`Project generated and saved successfully. ${created.file_count ?? ""} files created.`);
      await loadProjects();
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
      setLoadingLabel("");
    }
  }

  async function openProject(projectId) {
    setError("");
    setLoading(true);
    setLoadingLabel("Loading project source files...");
    try {
      const data = await apiRequest(`/website-builder/projects/${encodeURIComponent(projectId)}`, { token });
      const p = data.project || {};
      const sourceFiles = normalizeFiles(p.source_files || p.files);
      setProject({
        project_id: p.project_id || projectId,
        project_name: p.project_name || "Saved website",
        status: p.status || "generated",
        file_count: p.file_count ?? sourceFiles.length
      });
      setName(p.project_name || "Saved website");
      setFiles(sourceFiles);
      setSelectedFile(sourceFiles[0]?.path || "");
      setTab("code");
    } catch (err) {
      setError(`Could not open project: ${err.message}`);
    } finally {
      setLoading(false);
      setLoadingLabel("");
    }
  }

  function startNew() {
    setProject(null);
    setFiles([]);
    setSelectedFile("");
    setPrompt("");
    setAdditional("");
    setName("Untitled website");
    setError("");
    setNotice("");
  }

  function downloadSource() {
    if (!files.length) return;
    const payload = files.map((file) => `===== ${file.path} =====\n${file.content}\n`).join("\n");
    const blob = new Blob([payload], { type: "text/plain;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const anchor = document.createElement("a");
    anchor.href = url;
    anchor.download = `${(name || "website").replace(/[^a-z0-9-_]/gi, "-")}-source.txt`;
    anchor.click();
    URL.revokeObjectURL(url);
  }

  if (!token || !user) {
    return (
      <div className="shell">
        <main className="auth-screen">
          <form className="auth-card" onSubmit={login}>
            <div className="brand"><span className="mark"><Sparkles /></span><span><b>Tribal AI</b><small>WEBSITE STUDIO</small></span></div>
            <h1>Sign in to Website Studio</h1>
            <p>Use your existing Tribal AI account. No new account is required.</p>
            <label>Email</label>
            <input type="email" value={email} onChange={(e) => setEmail(e.target.value)} required placeholder="you@example.com" />
            <label>Password</label>
            <input type="password" value={password} onChange={(e) => setPassword(e.target.value)} required placeholder="Your Tribal AI password" />
            {error && <div className="error"><AlertCircle size={16} />{error}</div>}
            <button className="publish full" disabled={loading}>{loading ? <LoaderCircle className="spin" /> : null}{loading ? loadingLabel : "Sign in"}</button>
          </form>
        </main>
      </div>
    );
  }

  return (
    <div className="shell">
      <aside className="side">
        <div className="brand"><span className="mark"><Sparkles /></span><span><b>Tribal AI</b><small>WEBSITE STUDIO</small></span></div>
        <button className="new" onClick={startNew}><Plus size={17} /> New website</button>
        <label>WORKSPACE</label>
        <button className="nav active" onClick={startNew}><LayoutDashboard /> Studio</button>
        <button className="nav" onClick={loadProjects}><FolderOpen /> My projects</button>
        <label>TOOLS</label>
        <button className="nav" onClick={() => setTab("code")}><Code2 /> Code editor</button>
        <button className="nav" onClick={() => setNotice("Publishing is not connected yet. First we will add an isolated preview and deployment workflow.")}><Rocket /> Deploy</button>
        <div className="bottom">
          <div className="nav"><Settings2 /> Settings</div>
          <div className="user"><b>{(user.name || user.email || "TA").slice(0, 2).toUpperCase()}</b><span>{user.name || user.email || "Tribal AI user"}<small>Website Studio</small></span></div>
          <button className="nav" onClick={logout}><LogOut /> Sign out</button>
        </div>
      </aside>

      <main>
        <header>
          <span>Workspace / <b>{project ? name : "New website"}</b></span>
          <div><small>● Connected to Tribal AI</small><button className="outline" onClick={loadProjects}><RefreshCw size={15} /> Refresh</button><button className="publish" onClick={downloadSource} disabled={!files.length}><Download size={15} /> Download source</button></div>
        </header>

        {!project ? (
          <section className="welcome">
            <div className="eyebrow"><Sparkles size={14} /> YOUR IDEA, BUILT WITH AI</div>
            <h1>What would you like<br /><em>to build today?</em></h1>
            <p>Describe your idea in plain language. Tribal AI will plan, generate and save the project files.</p>
            <div className="prompt">
              <textarea rows="4" value={prompt} onChange={(e) => setPrompt(e.target.value)} placeholder="Example: Build a premium grocery store website with categories, products, prices, offers and a shopping cart..." />
              <div>
                <small>AI planning + source-code generation</small>
                <button disabled={loading || prompt.trim().length < 10} onClick={() => createWebsite()}>{loading ? <><LoaderCircle className="spin" /> {loadingLabel}</> : <>Generate website <ArrowUp size={17} /></>}</button>
              </div>
            </div>
            <label className="ideas-label">GET STARTED WITH AN IDEA</label>
            <div className="ideas">{ideas.map(([title, text]) => <button key={title} onClick={() => { setPrompt(text); createWebsite(text); }}><FileCode2 /><b>{title}</b><small>{text}</small></button>)}</div>
            <div className="mode-row"><label>Generation mode</label><select value={mode} onChange={(e) => setMode(e.target.value)}><option value="automatic">Automatic stack selection</option><option value="custom">Custom stack (configure in next iteration)</option></select></div>
            <textarea className="extra-instructions" rows="2" value={additional} onChange={(e) => setAdditional(e.target.value)} placeholder="Optional extra instructions for code generation..." />
            {stacks && <small className="hint">Connected stack catalog: {Object.keys(stacks).join(", ")}</small>}
          </section>
        ) : (
          <section className="work">
            <div className="work-title">
              <div><div className="eyebrow"><Sparkles size={14} /> GENERATED PROJECT</div><h2>{name}</h2><p>{project.project_id} · {files.length} source files loaded</p></div>
              <button className="outline" onClick={startNew}>New website</button>
            </div>
            <div className="columns">
              <div className="preview">
                <div className="toolbar">
                  <div>
                    <button className={tab === "preview" ? "chosen" : ""} onClick={() => setTab("preview")}><Eye size={15} /> Preview</button>
                    <button className={tab === "code" ? "chosen" : ""} onClick={() => setTab("code")}><Code2 size={15} /> Code</button>
                  </div>
                  <div><button className={mobile ? "chosen" : ""} onClick={() => setMobile(true)}><Smartphone size={16} /></button><button className={!mobile ? "chosen" : ""} onClick={() => setMobile(false)}><Monitor size={16} /></button></div>
                </div>
                {tab === "code" ? (
                  <div className="code-layout">
                    <div className="file-list">
                      <b>PROJECT FILES</b>
                      {files.map((file) => <button key={file.path} className={selectedFile === file.path ? "selected-file" : ""} onClick={() => setSelectedFile(file.path)}><FileCode2 size={15} />{file.path}</button>)}
                    </div>
                    <div className="code-view">
                      {activeFile ? <><div className="code-head">{activeFile.path}<span>{fileLanguage(activeFile.path)}</span></div><pre><code>{activeFile.content || "The API returned this file path without source content. Check the project detail response."}</code></pre></> : <div className="empty">No source files were returned for this project.</div>}
                    </div>
                  </div>
                ) : (
                  <div className="stage">
                    <div className="preview-note"><AlertCircle size={16} /> Safe preview is not available yet. Generated files are shown in the Code tab; they are not executed on the backend.</div>
                    {activeFile?.path?.toLowerCase().endsWith(".html") && activeFile.content
                      ? <iframe title="Source HTML preview" sandbox="" className={mobile ? "phone" : ""} srcDoc={activeFile.content} />
                      : <div className="empty">Select an HTML file in the Code tab. Full isolated preview will be added next.</div>}
                  </div>
                )}
                <footer>Saved project source <span>{project.status || "generated"}</span></footer>
              </div>
              <aside className="chat">
                <b><span className="mark"><Sparkles /></span> Tribal AI</b>
                <small>Project details</small>
                <p>Your source files were retrieved from the authenticated project endpoint.</p>
                <label>PROJECT ID</label><div className="request">{project.project_id}</div>
                <label>FILES</label><div className="request">{files.length} files loaded</div>
                <button className="suggest" onClick={downloadSource}><Download size={14} /> Download source files</button>
                <button className="suggest" onClick={loadProjects}><RefreshCw size={14} /> Refresh project library</button>
                <p className="muted">AI chat-based code editing will be connected after the file-viewing workflow is verified.</p>
              </aside>
            </div>
          </section>
        )}

        {projects.length > 0 && (
          <section className="project-library">
            <div className="library-title"><h3>My projects</h3><button onClick={loadProjects}><RefreshCw size={14} /> Refresh</button></div>
            {projects.map((item) => <button className="project-row" key={item.project_id} onClick={() => openProject(item.project_id)}><FolderOpen size={17} /><span><b>{item.project_name || "Untitled project"}</b><small>{item.project_id}</small></span><ChevronRight size={16} /></button>)}
          </section>
        )}

        <div className="foot">Tribal AI Website Studio <span>Build freely. Create confidently.</span></div>
      </main>
      {(notice || error) && <div className={error ? "notice error-notice" : "notice"}>{error || notice}<button onClick={() => { setNotice(""); setError(""); }}>×</button></div>}
      {loading && <div className="loading-bar"><LoaderCircle className="spin" /> {loadingLabel}</div>}
    </div>
  );
}

export default App;

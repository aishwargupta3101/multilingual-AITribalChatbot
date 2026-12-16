import { useCallback, useEffect, useMemo, useState } from "react";
import { Sparkles, Plus, FolderOpen, Code2, Eye, Monitor, Smartphone, FileCode2, RefreshCw, LoaderCircle, AlertCircle, CheckCircle2, Download, ArrowUp } from "lucide-react";
import "./App.css";

const API = "/api/v1";
async function request(path, { token, ...options } = {}) {
  const headers = { ...(options.headers || {}) };
  if (options.body) headers["Content-Type"] = "application/json";
  if (token) headers.Authorization = `Bearer ${token}`;
  const response = await fetch(`${API}${path}`, { ...options, headers });
  const raw = await response.text(); let data = {};
  try { data = raw ? JSON.parse(raw) : {}; } catch { data = { detail: raw }; }
  if (!response.ok) throw new Error(typeof data.detail === "string" ? data.detail : data.detail?.message || JSON.stringify(data.detail || data));
  return data;
}
function normalizeFiles(value) {
  if (!value) return [];
  if (Array.isArray(value)) return value.map((f,i) => typeof f === "string" ? {path:f,content:""} : {path:f.path||f.file_path||f.filename||f.name||`file-${i+1}`,content:String(f.content??f.source??f.code??"")});
  if (typeof value === "object") return Object.entries(value).map(([path,content]) => ({path,content:typeof content==="string"?content:JSON.stringify(content,null,2)}));
  return [];
}
function lang(path="") { const ext=path.split(".").pop().toLowerCase(); return ({html:"HTML",css:"CSS",js:"JavaScript",jsx:"React JSX",tsx:"TypeScript JSX",ts:"TypeScript",json:"JSON",py:"Python",md:"Markdown"})[ext]||ext.toUpperCase(); }
function buildPreview(files) {
  const htmlFile = files.find(f => {
    const name = f.path.split("/").pop().toLowerCase();
    return ["index.html", "index.htm", "main.html", "main.htm"].includes(name);
  }) || files.find(f => {
    const name = f.path.toLowerCase();
    return name.endsWith(".html") || name.endsWith(".htm");
  });
  if (!htmlFile?.content) return "";
  let html = htmlFile.content;
  const css = files.filter(f => f.path.toLowerCase().endsWith(".css")).map(f => f.content).join("\\n");
  const js = files.filter(f => f.path.toLowerCase().endsWith(".js")).map(f => f.content).join("\\n");

  if (css) {
    const safeCss = css.split("</style").join("<\\/style");
    const styleTag = `<style>${safeCss}</style>`;
    const headIndex = html.toLowerCase().indexOf("</head>");
    html = headIndex >= 0
      ? html.slice(0, headIndex) + styleTag + html.slice(headIndex)
      : styleTag + html;
  }
  if (js) {
    const safeJs = js.split("</script").join("<\\/script");
    const scriptTag = `<script>${safeJs}</script>`;
    const bodyIndex = html.toLowerCase().indexOf("</body>");
    html = bodyIndex >= 0
      ? html.slice(0, bodyIndex) + scriptTag + html.slice(bodyIndex)
      : html + scriptTag;
  }
  return html;
}

export default function App() {
  const [token,setToken]=useState("");
  const [user,setUser]=useState(null);
  const [prompt,setPrompt]=useState("");
  const [extra,setExtra]=useState("");
  const [project,setProject]=useState(null);
  const [projects,setProjects]=useState([]);
  const [files,setFiles]=useState([]);
  const [selected,setSelected]=useState("");
  const [draft,setDraft]=useState("");
  const [device,setDevice]=useState("desktop");
  const [busy,setBusy]=useState(false);
  const [busyText,setBusyText]=useState("");
  const [error,setError]=useState("");
  const [notice,setNotice]=useState("");
  const [library,setLibrary]=useState(false);
  const active=useMemo(()=>files.find(f=>f.path===selected)||files[0]||null,[files,selected]);
  const preview=useMemo(()=>buildPreview(files),[files]);

  useEffect(() => {
    let active = true;
    const params = new URLSearchParams(window.location.search);
    const handoffCode = params.get("handoff");

    // Remove the one-time code from browser history immediately after reading it.
    if (handoffCode) {
      window.history.replaceState({}, document.title, window.location.pathname);
      request("/auth/website-studio/exchange", {
        method: "POST",
        body: JSON.stringify({ code: handoffCode })
      }).then(data => {
        if (active && data.access_token) setToken(data.access_token);
        else if (active) setError("The authentication handoff did not return a session.");
      }).catch(err => {
        if (active) setError(`Could not connect your Tribal AI session: ${err.message}. Return to Tribal AI and open Website Studio again.`);
      });
    } else if (window.__TRIBAL_AUTH__?.accessToken || window.__TRIBAL_AUTH__?.access_token) {
      const injected = window.__TRIBAL_AUTH__.accessToken || window.__TRIBAL_AUTH__.access_token;
      setToken(injected);
    } else {
      setError("Open Website Studio using the button inside your signed-in Tribal AI app.");
    }

    return () => { active = false; };
  }, []);
  const loadProjects=useCallback(async()=>{if(!token)return;const d=await request("/website-builder/projects",{token});setProjects(d.projects||[]);},[token]);
  useEffect(()=>{if(!token)return;let live=true;request("/auth/me",{token}).then(d=>{if(live)setUser(d.user||d);}).catch(e=>{if(live)setError(`Could not verify the existing Tribal AI session: ${e.message}`);});return()=>{live=false;};},[token]);
  useEffect(()=>{if(token&&user)loadProjects().catch(e=>setError(e.message));},[token,user,loadProjects]);

  async function openProject(id){
    setBusy(true);setBusyText("Loading project source files…");setError("");
    try{const d=await request(`/website-builder/projects/${encodeURIComponent(id)}`,{token});const p=d.project||{};const f=normalizeFiles(p.source_files||p.files);setProject({project_id:p.project_id||id,project_name:p.project_name||"Saved website",status:p.status||"generated"});setFiles(f);setSelected(f[0]?.path||"");setDraft(f[0]?.content||"");setNotice(`${f.length} source files loaded.`);}
    catch(e){setError(`Could not open project: ${e.message}`);}finally{setBusy(false);setBusyText("");}
  }
  async function generate(){
    if(prompt.trim().length<10){setError("Describe your website in at least 10 characters.");return;}
    setBusy(true);setError("");setNotice("");
    try{
      setBusyText("Planning your website…");
      const blueprint=await request("/website-builder/ai-plan",{token,method:"POST",body:JSON.stringify({description:prompt.trim(),mode:"automatic",frontend:"auto",backend:"auto",database:"auto"})});
      setBusyText("Generating and saving source files…");
      const result=await request("/website-builder/projects/generate",{token,method:"POST",body:JSON.stringify({blueprint,additional_instructions:extra})});
      if(!result.project?.project_id)throw new Error("Generation API did not return a project ID.");
      await openProject(result.project.project_id);await loadProjects();setNotice("Website generated and saved.");
    }catch(e){setError(e.message);}finally{setBusy(false);setBusyText("");}
  }
  function applyEdit(){if(!active)return;setFiles(fs=>fs.map(f=>f.path===active.path?{...f,content:draft}:f));setNotice("Changes applied to the local editor and preview. Backend saving is not yet connected.");}
  function download(){if(!files.length)return;const content=files.map(f=>`===== ${f.path} =====\\n${f.content}\\n`).join("\\n");const url=URL.createObjectURL(new Blob([content],{type:"text/plain"}));const a=document.createElement("a");a.href=url;a.download="tribal-ai-website-source.txt";a.click();URL.revokeObjectURL(url);}
  function fresh(){setProject(null);setFiles([]);setSelected("");setDraft("");setPrompt("");setExtra("");setError("");setNotice("");}

  if(!token||!user)return <div className="session-page"><div className="session-card"><div className="brand"><span className="brand-icon"><Sparkles/></span><span><b>Tribal AI</b><small>WEBSITE STUDIO</small></span></div><h1>Connect your Tribal AI session</h1><p>Website Studio reuses your existing Tribal AI account. There is no separate login.</p>{error&&<div className="error"><AlertCircle size={15}/>{error}</div>}<button className="secondary" onClick={()=>window.location.reload()}>Retry connection</button><small>Open this Studio from the authenticated Tribal AI app. The host app must pass its current access token to this workspace.</small></div></div>;

  return <div className="studio">
    <aside className="sidebar"><div className="brand"><span className="brand-icon"><Sparkles/></span><span><b>Tribal AI</b><small>WEBSITE STUDIO</small></span></div><button className="new-btn" onClick={fresh}><Plus size={16}/> New website</button><div className="side-label">WORKSPACE</div><button className={!library?"side-active":"side-link"} onClick={()=>setLibrary(false)}><Code2/> Studio</button><button className={library?"side-active":"side-link"} onClick={()=>setLibrary(v=>!v)}><FolderOpen/> My projects ({projects.length})</button>{library&&<div className="project-list">{projects.map(p=><button key={p.project_id} onClick={()=>openProject(p.project_id)}>{p.project_name||"Untitled project"}</button>)}</div>}<div className="account"><b>{user.name||user.email||"Tribal AI user"}</b><small>Existing Tribal AI session</small></div></aside>
    <main className="main"><header className="topbar"><span>Website Studio / <b>{project?.project_name||"New website"}</b></span>{project&&<div className="top-actions"><button className="secondary" onClick={()=>openProject(project.project_id)}><RefreshCw size={14}/> Reload</button><button className="primary" onClick={download}><Download size={14}/> Export source</button></div>}</header>
    {!project?<section className="welcome"><div className="eyebrow"><Sparkles size={14}/> YOUR IDEA, BUILT WITH AI</div><h1>What would you like<br/><em>to build today?</em></h1><p>Describe your website. Tribal AI will plan, generate and save the project files.</p><div className="prompt-card"><textarea rows="5" value={prompt} onChange={e=>setPrompt(e.target.value)} placeholder="Build a modern grocery store website with product categories, prices, offers and a shopping cart…"/><textarea rows="2" value={extra} onChange={e=>setExtra(e.target.value)} placeholder="Optional: brand colours, style, pages and other instructions…"/><div className="prompt-actions"><small>AI planning + source-code generation</small><button className="primary" disabled={busy||prompt.trim().length<10} onClick={generate}>{busy?<><LoaderCircle className="spin"/> {busyText}</>:<>Generate website <ArrowUp size={16}/></>}</button></div></div></section>
    :<section className="workspace"><div className="workspace-title"><div><div className="eyebrow">PROJECT WORKSPACE</div><h1>{project.project_name}</h1><small>{files.length} source files loaded · {project.project_id}</small></div><button className="secondary" onClick={fresh}><Plus size={14}/> New project</button></div><div className="split">
      <section className="panel"><div className="panel-head"><b><Code2 size={15}/> CODE EDITOR</b><span>{active?lang(active.path):"No file"}</span><button className="apply" onClick={applyEdit} disabled={!active}>Apply changes</button></div><div className="editor"><nav className="files"><small>PROJECT FILES</small>{files.map(f=><button className={active?.path===f.path?"selected":""} key={f.path} onClick={()=>{setSelected(f.path);setDraft(f.content);}}><FileCode2 size={14}/>{f.path}</button>)}</nav><div className="code-area">{active?<><div className="file-name">{active.path}</div><textarea spellCheck="false" value={draft} onChange={e=>setDraft(e.target.value)}/></>:<p>No source files returned.</p>}</div></div><footer>Local editor · changes are not yet saved to backend</footer></section>
      <section className="panel"><div className="panel-head"><b><Eye size={15}/> LIVE PREVIEW</b><div className="devices"><button className={device==="mobile"?"chosen":""} onClick={()=>setDevice("mobile")}><Smartphone size={15}/></button><button className={device==="desktop"?"chosen":""} onClick={()=>setDevice("desktop")}><Monitor size={15}/></button></div></div><div className="preview-stage">{preview?<iframe title="Website preview" sandbox="allow-scripts" className={device==="mobile"?"preview-frame mobile":"preview-frame"} srcDoc={preview}/>:<div className="empty"><Eye/><b>Preview unavailable for this stack</b><span>HTML projects preview here. React/Next.js needs an isolated build-preview service.</span></div>}</div><footer>Sandboxed HTML preview</footer></section></div><div className="edit-note"><Sparkles size={15}/><span><b>AI follow-up editing is not connected yet.</b> The current backend has generation and project retrieval routes, but no project-edit/chat endpoint.</span></div></section>}
    {(error||notice)&&<div className={error?"toast error":"toast"}>{error||notice}<button onClick={()=>{setError("");setNotice("");}}>×</button></div>}{busy&&<div className="busy"><LoaderCircle className="spin"/> {busyText}</div>}</main>
  </div>;
}

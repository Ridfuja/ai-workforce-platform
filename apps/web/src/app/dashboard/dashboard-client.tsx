"use client";

import { FormEvent, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import type { Brief, Build, BuildWithFiles, Dashboard, Project, Task, Workspace } from "../../lib/api";

type Props = {
  organisationId: string;
  dashboard: Dashboard;
  workspaces: Workspace[];
  projects: Project[];
  tasks: Task[];
};

const apiBaseUrl = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000";

function csrfToken() {
  return document.cookie.split("; ").find((cookie) => cookie.startsWith("csrf_token="))?.split("=")[1] ?? "";
}

async function mutation<T>(path: string, body?: unknown): Promise<T> {
  const response = await fetch(`${apiBaseUrl}${path}`, {
    method: "POST",
    credentials: "include",
    headers: { "Content-Type": "application/json", "X-CSRF-Token": decodeURIComponent(csrfToken()) },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  if (!response.ok) throw new Error((await response.json().catch(() => null))?.detail ?? "Request failed");
  return response.status === 204 ? (undefined as T) : response.json() as Promise<T>;
}

async function patchMutation<T>(path: string, body: unknown): Promise<T> {
  const response = await fetch(`${apiBaseUrl}${path}`, {
    method: "PATCH",
    credentials: "include",
    headers: { "Content-Type": "application/json", "X-CSRF-Token": decodeURIComponent(csrfToken()) },
    body: JSON.stringify(body),
  });
  if (!response.ok) throw new Error((await response.json().catch(() => null))?.detail ?? "Request failed");
  return response.json() as Promise<T>;
}

export default function DashboardClient({ organisationId, dashboard, workspaces, projects: initialProjects, tasks: initialTasks }: Props) {
  const router = useRouter();
  const [projects, setProjects] = useState(initialProjects);
  const [tasks, setTasks] = useState(initialTasks);
  const [builds, setBuilds] = useState<Record<string, BuildWithFiles[]>>({});
  const [projectName, setProjectName] = useState("");
  const [projectDescription, setProjectDescription] = useState("");
  const [workspaceId, setWorkspaceId] = useState(workspaces[0]?.id ?? "");
  const [taskTitle, setTaskTitle] = useState("");
  const [taskProjectId, setTaskProjectId] = useState(initialProjects[0]?.id ?? "");
  const [briefProjectId, setBriefProjectId] = useState(initialProjects[0]?.id ?? "");
  const [briefGoal, setBriefGoal] = useState("");
  const [briefType, setBriefType] = useState("web application");
  const [briefUsers, setBriefUsers] = useState("");
  const [briefFeatures, setBriefFeatures] = useState("");
  const [briefDesign, setBriefDesign] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [loadingBuilds, setLoadingBuilds] = useState(true);
  const [editing, setEditing] = useState<{ projectId: string; buildId: string; fileId: string; path: string; content: string } | null>(null);

  useEffect(() => {
    let active = true;
    const refreshBuilds = async () => {
      try {
        await Promise.all(projects.map((project) => loadBuilds(project.id)));
      } catch (cause) {
        if (active) setError(cause instanceof Error ? cause.message : "Unable to load project builds");
      } finally {
        if (active) setLoadingBuilds(false);
      }
    };
    void refreshBuilds();
    const timer = window.setInterval(() => { void refreshBuilds(); }, 5000);
    return () => { active = false; window.clearInterval(timer); };
  }, [projects, organisationId]);

  async function createProject(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); setError(""); setBusy(true);
    try {
      const project = await mutation<Project>(`/api/v1/projects?organisation_id=${organisationId}`, { name: projectName, description: projectDescription, workspace_id: workspaceId });
      setProjects((current) => [...current, project]); setTaskProjectId(project.id); setBriefProjectId(project.id); setProjectName(""); setProjectDescription("");
    } catch (cause) { setError(cause instanceof Error ? cause.message : "Unable to create project"); }
    finally { setBusy(false); }
  }

  async function submitBrief(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); setError(""); setBusy(true);
    try {
      await mutation<Brief>(`/api/v1/projects/${briefProjectId}/briefs?organisation_id=${organisationId}`, {
        goal: briefGoal, app_type: briefType, target_users: briefUsers,
        requested_features: briefFeatures.split("\n").map((item) => item.trim()).filter(Boolean),
        design_preferences: briefDesign,
      });
      setBriefGoal(""); setBriefUsers(""); setBriefFeatures(""); setBriefDesign("");
    } catch (cause) { setError(cause instanceof Error ? cause.message : "Unable to submit brief"); }
    finally { setBusy(false); }
  }

  async function queueBuild(projectId: string) {
    setError(""); setBusy(true);
    try {
      await mutation<Build>(`/api/v1/projects/${projectId}/builds?organisation_id=${organisationId}`);
      await loadBuilds(projectId);
    }
    catch (cause) { setError(cause instanceof Error ? cause.message : "Unable to queue build"); }
    finally { setBusy(false); }
  }

  async function regenerateBuild(projectId: string, buildId: string) {
    setError(""); setBusy(true);
    try {
      await mutation<Build>(`/api/v1/projects/${projectId}/builds/${buildId}/regenerate?organisation_id=${organisationId}`);
      await loadBuilds(projectId);
    } catch (cause) { setError(cause instanceof Error ? cause.message : "Unable to regenerate build"); }
    finally { setBusy(false); }
  }

  async function cancelBuild(projectId: string, buildId: string) {
    setError(""); setBusy(true);
    try {
      await mutation<Build>(`/api/v1/projects/${projectId}/builds/${buildId}/cancel?organisation_id=${organisationId}`);
      await loadBuilds(projectId);
    } catch (cause) { setError(cause instanceof Error ? cause.message : "Unable to cancel build"); }
    finally { setBusy(false); }
  }

  async function verifyBuild(projectId: string, buildId: string) {
    setError(""); setBusy(true);
    try {
      await mutation(`/api/v1/projects/${projectId}/builds/${buildId}/verify?organisation_id=${organisationId}`);
      await loadBuilds(projectId);
    } catch (cause) { setError(cause instanceof Error ? cause.message : "Unable to verify build"); }
    finally { setBusy(false); }
  }

  async function queueDeployment(projectId: string, environment: "preview" | "production") {
    setError(""); setBusy(true);
    try {
      await mutation(`/api/v1/projects/${projectId}/deployments?organisation_id=${organisationId}`, { environment });
      await loadBuilds(projectId);
    } catch (cause) { setError(cause instanceof Error ? cause.message : "Unable to queue deployment"); }
    finally { setBusy(false); }
  }

  async function approveDeployment(projectId: string, deploymentId: string) {
    setError(""); setBusy(true);
    try {
      await mutation(`/api/v1/projects/${projectId}/deployments/${deploymentId}/approve?organisation_id=${organisationId}`);
      await loadBuilds(projectId);
    } catch (cause) { setError(cause instanceof Error ? cause.message : "Unable to approve deployment"); }
    finally { setBusy(false); }
  }

  async function rollbackDeployment(projectId: string, deploymentId: string) {
    setError(""); setBusy(true);
    try {
      await mutation(`/api/v1/projects/${projectId}/deployments/${deploymentId}/rollback?organisation_id=${organisationId}`);
      await loadBuilds(projectId);
    } catch (cause) { setError(cause instanceof Error ? cause.message : "Unable to queue rollback"); }
    finally { setBusy(false); }
  }

  async function loadBuilds(projectId: string) {
    const response = await fetch(`${apiBaseUrl}/api/v1/projects/${projectId}/builds?organisation_id=${organisationId}`, { credentials: "include" });
    if (!response.ok) throw new Error("Unable to load project builds");
    const data = await response.json() as BuildWithFiles[];
    setBuilds((current) => ({ ...current, [projectId]: data }));
  }

  function openFile(projectId: string, buildId: string, fileId: string, preview: boolean) {
    window.open(`${apiBaseUrl}/api/v1/projects/${projectId}/builds/${buildId}/files/${fileId}/download?organisation_id=${organisationId}&preview=${preview}`, "_blank", "noopener,noreferrer");
  }

  async function editFile(projectId: string, buildId: string, fileId: string, path: string) {
    setError("");
    try {
      const response = await fetch(`${apiBaseUrl}/api/v1/projects/${projectId}/builds/${buildId}/files/${fileId}/download?organisation_id=${organisationId}&preview=true`, { credentials: "include" });
      if (!response.ok) throw new Error("Unable to load file");
      setEditing({ projectId, buildId, fileId, path, content: await response.text() });
    } catch (cause) { setError(cause instanceof Error ? cause.message : "Unable to load file"); }
  }

  async function saveFile() {
    if (!editing) return;
    setError(""); setBusy(true);
    try {
      await patchMutation(`/api/v1/projects/${editing.projectId}/builds/${editing.buildId}/files/${editing.fileId}?organisation_id=${organisationId}`, { content: editing.content });
      await loadBuilds(editing.projectId);
      setEditing(null);
    } catch (cause) { setError(cause instanceof Error ? cause.message : "Unable to save file"); }
    finally { setBusy(false); }
  }

  function packageBuild(projectId: string, buildId: string) {
    window.open(`${apiBaseUrl}/api/v1/projects/${projectId}/builds/${buildId}/package?organisation_id=${organisationId}`, "_blank", "noopener,noreferrer");
  }

  async function createTask(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); setError(""); setBusy(true);
    try {
      const task = await mutation<Task>(`/api/v1/tasks?organisation_id=${organisationId}`, { title: taskTitle, project_id: taskProjectId, priority: "normal" });
      setTasks((current) => [...current, task]); setTaskTitle("");
    } catch (cause) { setError(cause instanceof Error ? cause.message : "Unable to create task"); }
    finally { setBusy(false); }
  }

  async function logout() {
    setError("");
    try { await mutation<void>("/api/v1/auth/logout"); router.push("/login"); }
    catch (cause) { setError(cause instanceof Error ? cause.message : "Unable to sign out"); }
  }

  return (
    <main className="dashboard">
      <header className="page-header">
        <div><p className="eyebrow">Organisation dashboard</p><h1>Your digital workforce</h1></div>
        <button className="secondary" type="button" onClick={logout}>Sign out</button>
      </header>
      {error && <p role="alert" className="error">{error}</p>}
      <section className="metrics" aria-label="Organisation metrics">
        <article><span>Projects</span><strong>{projects.length || dashboard.projects}</strong></article>
        <article><span>Tasks</span><strong>{tasks.length || dashboard.tasks}</strong></article>
        <article><span>Workspaces</span><strong>{workspaces.length}</strong></article>
      </section>
      <section className="workspace-section"><div className="section-heading"><h2>Workspaces</h2><p>Choose where your next outcome belongs.</p></div>
        <div className="workspace-grid">{workspaces.map((workspace) => <article className="workspace-card" key={workspace.id}><span className="card-kicker">Workspace</span><h3>{workspace.name}</h3><p>{workspace.description}</p></article>)}</div>
      </section>
      <section className="workflow-grid" aria-label="Projects and tasks">
        <form className="panel-form" onSubmit={createProject}><h2>Create a project</h2><label>Name<input required value={projectName} onChange={(event) => setProjectName(event.target.value)} /></label><label>Description<textarea value={projectDescription} onChange={(event) => setProjectDescription(event.target.value)} /></label><label>Workspace<select required value={workspaceId} onChange={(event) => setWorkspaceId(event.target.value)}>{workspaces.map((workspace) => <option key={workspace.id} value={workspace.id}>{workspace.name}</option>)}</select></label><button disabled={busy || !workspaceId} type="submit">Create project</button></form>
        <form className="panel-form" onSubmit={createTask}><h2>Create a task</h2><label>Title<input required value={taskTitle} onChange={(event) => setTaskTitle(event.target.value)} /></label><label>Project<select required value={taskProjectId} onChange={(event) => setTaskProjectId(event.target.value)}>{projects.map((project) => <option key={project.id} value={project.id}>{project.name}</option>)}</select></label><button disabled={busy || !taskProjectId} type="submit">Create task</button></form>
        <form className="panel-form" onSubmit={submitBrief}><h2>Start a website or app brief</h2><label>Project<select required value={briefProjectId} onChange={(event) => setBriefProjectId(event.target.value)}>{projects.map((project) => <option key={project.id} value={project.id}>{project.name}</option>)}</select></label><label>Outcome goal<textarea required minLength={10} value={briefGoal} onChange={(event) => setBriefGoal(event.target.value)} placeholder="What should this product help people accomplish?" /></label><label>App type<input required value={briefType} onChange={(event) => setBriefType(event.target.value)} /></label><label>Target users<input value={briefUsers} onChange={(event) => setBriefUsers(event.target.value)} /></label><label>Requested features<textarea value={briefFeatures} onChange={(event) => setBriefFeatures(event.target.value)} placeholder="One feature per line" /></label><label>Design preferences<textarea value={briefDesign} onChange={(event) => setBriefDesign(event.target.value)} /></label><button disabled={busy || !briefProjectId} type="submit">Submit brief</button></form>
      </section>
      {editing && <section className="panel-form file-editor"><h2>Edit {editing.path}</h2><p className="muted">Saving creates a new immutable file version and updates the build manifest.</p><textarea aria-label={`Edit ${editing.path}`} rows={18} value={editing.content} onChange={(event) => setEditing({ ...editing, content: event.target.value })} /><div className="actions"><button disabled={busy} type="button" onClick={saveFile}>Save new version</button><button className="secondary" disabled={busy} type="button" onClick={() => setEditing(null)}>Cancel</button></div></section>}
      {loadingBuilds && <p role="status" className="muted">Loading build activity…</p>}
      <section className="record-grid"><div><h2>Projects</h2>{projects.length ? projects.map((project) => <article className="record" key={project.id}><strong>{project.name}</strong><span>{project.status}</span><p>{project.description || "No description"}</p><button disabled={busy} type="button" onClick={() => queueBuild(project.id)}>Start build</button>{builds[project.id]?.map((build) => <div key={build.id}><small>Build {build.revision}: {build.status} · {build.progress_percent}% · attempt {build.attempt_count}/{build.max_attempts}</small>{(build.status === "queued" || build.status === "generating") && <button className="secondary" disabled={busy} type="button" onClick={() => cancelBuild(project.id, build.id)}>Cancel</button>}{(build.status === "ready" || build.status === "failed" || build.status === "cancelled") && <button className="secondary" disabled={busy} type="button" onClick={() => regenerateBuild(project.id, build.id)}>Regenerate</button>}{build.status === "ready" && <><button className="secondary" disabled={busy} type="button" onClick={() => packageBuild(project.id, build.id)}>Download ZIP</button><button className="secondary" disabled={busy} type="button" onClick={() => verifyBuild(project.id, build.id)}>Verify build</button><button className="secondary" disabled={busy} type="button" onClick={() => queueDeployment(project.id, "preview")}>Queue preview</button><button className="secondary" disabled={busy} type="button" onClick={() => queueDeployment(project.id, "production")}>Request production</button></> }<div>{build.verifications.map((verification) => <small key={verification.id}>Verification: {verification.status}{verification.error_category ? ` (${verification.error_category})` : ""}{verification.completed_at ? ` · ${new Date(verification.completed_at).toLocaleString()}` : ""}</small>)}</div><div>{build.deployments.map((deployment) => <small key={deployment.id}>Deployment {deployment.environment}: {deployment.status}{deployment.error_category ? ` (${deployment.error_category})` : ""}{deployment.status === "queued" && deployment.environment === "production" && <button className="secondary" disabled={busy} type="button" onClick={() => approveDeployment(project.id, deployment.id)}>Approve</button>}{deployment.status === "active" && <button className="secondary" disabled={busy} type="button" onClick={() => rollbackDeployment(project.id, deployment.id)}>Rollback</button>}</small>)}</div><div>{build.events.map((event) => <small key={event.id}>{event.event_type} · {new Date(event.created_at).toLocaleString()}</small>)}</div><div className="file-list"><strong>Files</strong>{build.files.map((file) => <div key={file.id}><span>{file.path}</span><button className="secondary" type="button" onClick={() => openFile(project.id, build.id, file.id, true)}>Preview</button><button className="secondary" type="button" onClick={() => editFile(project.id, build.id, file.id, file.path)}>Edit</button><button className="secondary" type="button" onClick={() => openFile(project.id, build.id, file.id, false)}>Download</button></div>)}</div></div>)}</article>) : <p className="muted">No projects yet.</p>}</div><div><h2>Tasks</h2>{tasks.length ? tasks.map((task) => <article className="record" key={task.id}><strong>{task.title}</strong><span>{task.status}</span></article>) : <p className="muted">No tasks yet.</p>}</div></section>
    </main>
  );
}

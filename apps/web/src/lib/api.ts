import { cookies } from "next/headers";

const apiBaseUrl = process.env.API_BASE_URL ?? process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000";

type Dashboard = { projects: number; tasks: number };
type Workspace = { id: string; key: string; name: string; description: string };
type Project = { id: string; organisation_id: string; owner_user_id: string; workspace_id: string; name: string; description: string; status: string };
type Task = { id: string; organisation_id: string; project_id: string; creator_user_id: string; title: string; description: string; status: string; priority: string };
type Brief = { id: string; project_id: string; revision: number; status: string; goal: string; app_type: string; target_users: string; requested_features: string[]; design_preferences: string; constraints: string };
type Build = { id: string; project_id: string; brief_id: string; revision: number; status: string; error_message: string | null; attempt_count: number; max_attempts: number; progress_percent: number; cancel_requested_at: string | null; started_at: string | null; completed_at: string | null };
type ProjectFile = { id: string; path: string; content_type: string; size_bytes: number; sha256: string };
type BuildEvent = { id: string; event_type: string; resource_type: string; resource_id: string; created_at: string };
type BuildVerification = { id: string; build_id: string; command: string[]; status: string; exit_code: number | null; output: string; error_category: string | null; started_at: string | null; completed_at: string | null };
type BuildDeployment = { id: string; project_id: string; build_id: string; environment: string; status: string; provider_key: string | null; url: string | null; error_category: string | null; requested_by_user_id: string; approved_by_user_id: string | null; deployed_at: string | null; rolled_back_at: string | null };
type BuildWithFiles = Build & { files: ProjectFile[]; events: BuildEvent[]; verifications: BuildVerification[]; deployments: BuildDeployment[] };

async function api<T>(path: string): Promise<T> {
  const cookieHeader = (await cookies()).toString();
  const response = await fetch(`${apiBaseUrl}${path}`, {
    cache: "no-store",
    headers: cookieHeader ? { cookie: cookieHeader } : undefined,
  });
  if (!response.ok) throw new Error(`API request failed: ${response.status}`);
  return response.json() as Promise<T>;
}

export function getOrganisations() { return api<{ id: string; name: string; slug: string }[]>("/api/v1/organisations"); }
export function getDashboard(organisationId: string) { return api<Dashboard>(`/api/v1/dashboard?organisation_id=${organisationId}`); }
export function getWorkspaces(organisationId: string) { return api<Workspace[]>(`/api/v1/workspaces?organisation_id=${organisationId}`); }
export function getProjects(organisationId: string) { return api<Project[]>(`/api/v1/projects?organisation_id=${organisationId}`); }
export function getTasks(organisationId: string) { return api<Task[]>(`/api/v1/tasks?organisation_id=${organisationId}`); }

export type { Brief, Build, BuildDeployment, BuildEvent, BuildVerification, BuildWithFiles, Dashboard, Project, ProjectFile, Task, Workspace };

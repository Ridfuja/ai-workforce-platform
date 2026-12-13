import { getDashboard, getOrganisations, getProjects, getTasks, getWorkspaces } from "../../lib/api";
import DashboardClient from "./dashboard-client";

export default async function DashboardPage({ searchParams }: { searchParams: Promise<{ organisation_id?: string }> }) {
  const params = await searchParams;
  let organisations: { id: string; name: string; slug: string }[] = [];
  try { organisations = await getOrganisations(); } catch { /* Render sign-in guidance below. */ }
  const organisationId = params.organisation_id ?? organisations[0]?.id;
  if (!organisationId) {
    return <main className="landing"><p className="eyebrow">Organisation workspace</p><h1>Sign in to continue.</h1><p className="lede">Your dashboard will show real projects, tasks, and workspace data after authentication.</p><a className="button" href="/">Return home</a></main>;
  }
  const [dashboard, workspaces, projects, tasks] = await Promise.all([
    getDashboard(organisationId),
    getWorkspaces(organisationId),
    getProjects(organisationId),
    getTasks(organisationId),
  ]);
  return <DashboardClient organisationId={organisationId} dashboard={dashboard} workspaces={workspaces} projects={projects} tasks={tasks} />;
}

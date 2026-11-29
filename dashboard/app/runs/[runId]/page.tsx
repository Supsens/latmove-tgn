import { DashboardShell } from "@/components/DashboardShell";

export default async function RunPage({ params }: { params: Promise<{ runId: string }> }) {
  const { runId } = await params;
  return <DashboardShell initialRunId={runId} />;
}

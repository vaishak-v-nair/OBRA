import Link from "next/link";
import { ArrowUpRight, FolderKanban } from "lucide-react";
import { ProjectForm } from "@/components/project-form";
export default function Home() {
  return <div className="home home-start">
    <div className="home-intro"><h1>What would you like<br className="desktop-break" /> to build today?</h1><p className="home-subtitle">Start with a project brief. Review what to build before you approve how to build it.</p></div>
    <div className="home-workarea"><ProjectForm />
      <section className="workflow-guide" aria-labelledby="workflow-heading"><h2 id="workflow-heading">From brief to delivery</h2><ol>
        <li><strong>Review the Product Plan</strong><p>Generate requirements from your brief, resolve questions, and approve a saved version.</p></li>
        <li><strong>Approve the Architecture</strong><p>Review the technical design and task graph against your approved requirements.</p></li>
        <li><strong>Prepare a delivery attempt</strong><p>Open Execution Plan to select an eligible task and define its checks. The local alpha supports Python CLI artifacts.</p></li>
      </ol><p className="form-note">You choose when to generate and what to approve. Starting a project saves your brief without calling a model.</p></section>
      <Link href="/projects" className="continue-projects"><FolderKanban size={20} /><span><strong>Continue an existing project</strong><span>Open saved plans, approvals and delivery results.</span></span><ArrowUpRight size={18} aria-hidden="true" /></Link>
    </div>
  </div>;
}

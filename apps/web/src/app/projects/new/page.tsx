import Link from "next/link";
import { ArrowLeft } from "lucide-react";
import { ProjectForm } from "@/components/project-form";
export default function NewProject() { return <div className="page-content narrow"><Link href="/projects" className="back-link"><ArrowLeft size={16} /> All projects</Link><h1 className="page-title">Create a project</h1><p className="page-description">Describe the problem, who will use it, and what the first version needs to do. Save your brief, then review its Product Plan.</p><ProjectForm compact /></div>; }

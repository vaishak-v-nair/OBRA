"use client";

import { useState } from "react";
import type { Project } from "@/lib/api";
import { Architecture } from "@/components/architecture";
import { ProductPlan } from "@/components/product-plan";
import { ExecutionPlan } from "@/components/execution-plan";

export function ProjectPlanning({project}:{project:Project}) {
  const [view,setView]=useState<"product"|"architecture"|"graph"|"execution">("product");
  const [opened,setOpened]=useState(false);
  function openArchitecture() { setOpened(true);setView("architecture"); }
  const guidance = {
    product: "Start here: review requirements and resolve blocking questions. An Owner or Admin approves the saved Product Plan before Architecture can use it.",
    architecture: "Review the design against the approved Product Plan. Approve the saved architecture before creating an Execution Plan.",
    graph: "Inspect the proposed tasks and their dependencies. This is a planning graph; eligibility and actual execution results are shown in Execution Plan.",
    execution: "Create a run from an approved architecture, then review an eligible task and its delivery checks. The local operator starts the worker after approval; results and downloads appear here.",
  };
  return <div className="project-planning">
    <div className="workflow-heading"><h2>Project workflow</h2><p>Product Plan, then Architecture, then Execution Plan. Each approval records the exact saved version.</p></div>
    <nav className="planning-nav" aria-label="Project planning views">{([['product','Product Plan'],['architecture','Architecture'],['graph','Task Graph'],['execution','Execution Plan']] as const).map(([key,title])=><button key={key} type="button" aria-current={view===key?"page":undefined} onClick={()=>{setView(key);if(key==="architecture"||key==="graph")setOpened(true);}}>{title}</button>)}</nav>
    <p className="workflow-context">{guidance[view]}</p>
    <div hidden={view!=="product"}><ProductPlan project={project} onArchitecture={openArchitecture}/></div>
    {opened&&<div hidden={view==="product"||view==="execution"}><Architecture project={project} view={view==="graph"?"graph":"architecture"} active={view==="architecture"||view==="graph"} onProductPlan={()=>setView("product")} onExecution={()=>setView("execution")}/></div>}
    {view==="execution"&&<ExecutionPlan project={project} onArchitecture={openArchitecture}/>}
  </div>;
}

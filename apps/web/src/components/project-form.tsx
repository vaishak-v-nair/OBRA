"use client";
import { ArrowUp, GitFork, LoaderCircle, Paperclip } from "lucide-react";
import { useRouter } from "next/navigation";
import { useId, useRef, useState } from "react";
import { projects } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { useSession } from "@/components/session";

const BRIEF_LIMIT = 10000;
const FILE_LIMIT = 5;
const FILE_BYTE_LIMIT = 40000;
const TEXT_EXTENSIONS = ["txt", "md", "markdown", "json", "csv", "py", "js", "jsx", "ts", "tsx", "html", "css", "sql", "yaml", "yml", "xml"];
const TEXT_MIMES = new Set(["application/json", "application/ld+json", "application/xml", "application/javascript", "application/x-javascript", "application/typescript", "application/yaml", "application/x-yaml", "application/sql", "application/octet-stream"]);
type ProjectFile = { name: string; text: string };

async function readProjectFile(file: File): Promise<ProjectFile> {
  const extension = file.name.split(".").at(-1)?.toLowerCase();
  if (!extension || !TEXT_EXTENSIONS.includes(extension)) throw new Error(`${file.name}: unsupported file. Choose a text, Markdown, JSON, CSV or supported source file. PDF, Word documents and other binary formats cannot be extracted here.`);
  const mime = file.type.toLowerCase().split(";")[0];
  if (mime && !mime.startsWith("text/") && !TEXT_MIMES.has(mime)) throw new Error(`${file.name}: its file type is not supported as text. Choose a UTF-8 text or source file.`);
  if (file.size > FILE_BYTE_LIMIT) throw new Error(`${file.name}: exceeds the 40,000-byte file limit. Choose a smaller text file.`);
  let text: string;
  try { text = new TextDecoder("utf-8", { fatal: true }).decode(await file.arrayBuffer()); }
  catch { throw new Error(`${file.name}: could not read UTF-8 text. Choose a UTF-8 text or source file.`); }
  if (text.trimStart().startsWith("%PDF-")) throw new Error(`${file.name}: PDF extraction is not supported. Choose a UTF-8 text, Markdown or source file.`);
  if (!text.trim()) throw new Error(`${file.name}: the file contains no text to import.`);
  if (text.length > BRIEF_LIMIT) throw new Error(`${file.name}: its text exceeds the 10,000-character brief limit. Choose a smaller file.`);
  for (const character of text) {
    const code = character.codePointAt(0)!;
    if ((code < 32 && ![9, 10, 13].includes(code)) || code === 127) throw new Error(`${file.name}: binary content is not supported. Choose a UTF-8 text or source file.`);
  }
  return { name: file.name.replaceAll("\r", " ").replaceAll("\n", " "), text };
}

export function ProjectForm({ compact = false }: { compact?: boolean }) {
  const router = useRouter();
  const { workspace } = useSession();
  const [description, setDescription] = useState("");
  const [title, setTitle] = useState("");
  const [busy, setBusy] = useState(false);
  const submitting = useRef(false);
  const [error, setError] = useState("");
  const fileInput = useRef<HTMLInputElement>(null);
  const briefInput = useRef<HTMLTextAreaElement>(null);
  const filesHelpId = useId();
  const githubId = useId();
  const [files, setFiles] = useState<ProjectFile[]>([]);
  const [reading, setReading] = useState(false);
  const [fileError, setFileError] = useState("");
  const [importNotice, setImportNotice] = useState("");
  const [githubOpen, setGithubOpen] = useState(false);
  const [githubUrl, setGithubUrl] = useState("");
  const [githubError, setGithubError] = useState("");
  const viewer = workspace?.role === "viewer";
  const fileText = files.map(file => `Attached file: ${file.name}\n${file.text}`).join("\n\n");
  const withFiles = description + (description && fileText ? "\n\n" : "") + fileText;
  const filesFit = withFiles.length <= BRIEF_LIMIT;

  function appendToBrief(text: string) {
    const next = description + (description ? "\n\n" : "") + text;
    if (next.length > BRIEF_LIMIT) return false;
    setDescription(next);
    requestAnimationFrame(() => { briefInput.current?.focus(); briefInput.current?.setSelectionRange(next.length, next.length); });
    return true;
  }
  async function selectFiles(event: React.ChangeEvent<HTMLInputElement>) {
    const selected = Array.from(event.target.files ?? []);
    event.target.value = "";
    if (!selected.length || busy || reading || viewer) return;
    setFileError(""); setImportNotice(""); setReading(true);
    try {
      if (files.length + selected.length > FILE_LIMIT) throw new Error("Choose at most 5 files before importing. Remove a selected file to make room.");
      const loaded = await Promise.all(selected.map(readProjectFile));
      setFiles(previous => [...previous, ...loaded]);
    } catch (failure) { setFileError(failure instanceof Error ? failure.message : "Could not read the selected files. Your brief has not changed."); }
    finally { setReading(false); }
  }
  function importFiles() {
    if (busy || reading || viewer || !files.length) return;
    if (!appendToBrief(fileText)) { setFileError("The files and brief exceed 10,000 characters. Shorten the brief or remove a file before importing."); return; }
    setFiles([]);setFileError("");setImportNotice("File text imported into your brief. Review or edit it before creating the project.");
  }
  function importGithub() {
    if (busy || viewer) return;
    setGithubError("");setImportNotice("");
    let reference: string;
    try {
      const url = new URL(githubUrl.trim());
      const parts = url.pathname.split("/").filter(Boolean);
      if (url.protocol !== "https:" || url.hostname !== "github.com" || url.port || url.username || url.password || url.search || url.hash || parts.length !== 2 || parts.some(part => !/^[a-zA-Z0-9_.-]+$/.test(part))) throw new Error("invalid");
      reference = `https://github.com/${parts[0]}/${parts[1]}`;
    } catch { setGithubError("Enter a repository URL such as https://github.com/owner/repo, without credentials, query parameters or fragments."); return; }
    if (!appendToBrief(`GitHub repository reference: ${reference}`)) { setGithubError("The reference and brief exceed 10,000 characters. Shorten the brief before importing."); return; }
    setGithubUrl("");setGithubOpen(false);setImportNotice("GitHub reference added to your brief. Repository contents have not been fetched or cloned.");
  }
  async function submit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (submitting.current) return;
    if (!workspace || workspace.role === "viewer") { setError("Your workspace role does not permit project creation."); return; }
    if (reading || files.length || githubUrl.trim()) { setError("Import or remove the selected files and repository reference before creating your project."); return; }
    if (!description.trim() || (compact && !title.trim())) { setError(compact ? "Enter a project description and title." : "Enter a project description."); return; }
    submitting.current = true;
    setBusy(true); setError("");
    try {
      const derivedTitle = description.trim().split("\n")[0].slice(0, 120);
      const project = await projects.create(compact ? title.trim() : derivedTitle, description.trim(), workspace.id);
      router.push(`/projects/${project.id}`);
    } catch (err) { setError(err instanceof Error ? err.message : "Could not create project."); setBusy(false); submitting.current = false; }
  }
  return <form method="post" onSubmit={submit} className="project-form" aria-label="Create project" aria-busy={busy}>
    {compact && <div className="title-field"><label htmlFor="project-title">Project title</label><input id="project-title" value={title} onChange={(e) => setTitle(e.target.value)} required maxLength={120} disabled={busy || workspace?.role === "viewer"} placeholder="Give your idea a name" /></div>}
    <div className="composer"><label htmlFor="description" className="field-label">Project description</label><textarea ref={briefInput} id="description" value={description} onChange={(e) => setDescription(e.target.value)} placeholder="What should it do, who is it for, and what would a useful first version include?" required maxLength={BRIEF_LIMIT} disabled={busy || viewer} aria-describedby="create-help" rows={compact ? 6 : 4} />
      <input ref={fileInput} type="file" hidden aria-label="Project files" multiple accept={TEXT_EXTENSIONS.map(extension => `.${extension}`).join(",")} disabled={busy || reading || viewer} onChange={event => void selectFiles(event)} />
      <div className="composer-toolbar"><div className="composer-tools"><Button type="button" variant="ghost" size="icon" disabled={busy || reading || viewer} aria-label="Attach project files" aria-describedby={filesHelpId} title="Attach text documents or source files" onClick={() => fileInput.current?.click()}><Paperclip /></Button><Button type="button" variant="ghost" size="icon" disabled={busy || viewer} aria-label="Add GitHub reference" aria-expanded={githubOpen} title="Add a GitHub repository URL reference" onClick={() => { setGithubOpen(true);setImportNotice(""); }}><GitFork /></Button><span className="composer-tool-label">Save your brief</span></div><Button type="submit" disabled={busy || viewer || reading || files.length > 0 || !!githubUrl.trim()} aria-label="Create project">{busy ? <LoaderCircle className="animate-spin" /> : <ArrowUp />}{busy ? "Creating…" : "Create project"}</Button></div>
      <p id={filesHelpId} className="attachment-help">Attach UTF-8 text, Markdown, JSON, CSV or source files. Up to 5 files, 40,000 bytes each; the combined brief must fit 10,000 characters.</p>
      {reading && <p className="attachment-help" role="status">Reading selected files locally…</p>}
      {fileError && <p className="error-message" role="alert">{fileError}</p>}
      {files.length > 0 && <section className="attachment-preview" aria-label="Selected project files"><h2>Review selected files</h2><p>Import their text into the editable brief before creating your project. Original files are not uploaded or stored separately.</p>{files.map((file, index) => <details key={`${file.name}:${index}`} open><summary>{file.name} <span>{file.text.length.toLocaleString()} characters</span></summary><pre>{file.text}</pre><Button type="button" size="sm" variant="ghost" disabled={busy || reading || viewer} aria-label={`Remove ${file.name}`} onClick={() => { setFiles(previous => previous.filter((_, item) => item !== index));setFileError(""); }}>Remove file</Button></details>)}<p className={filesFit ? "attachment-help" : "error-message"}>{withFiles.length.toLocaleString()} / 10,000 characters after import, including filenames.{!filesFit && " Shorten the brief or remove a file; nothing will be truncated."}</p><Button type="button" variant="outline" disabled={busy || reading || viewer || !filesFit} onClick={importFiles}>Import into brief</Button></section>}
      {githubOpen && <section className="github-reference" aria-label="GitHub repository reference"><label htmlFor={githubId}>Repository URL</label><input id={githubId} type="url" value={githubUrl} onChange={event => { setGithubUrl(event.target.value);setGithubError(""); }} placeholder="https://github.com/owner/repo" maxLength={2048} disabled={busy || viewer} /><p>Adds only a URL reference to your brief. Repository files are not fetched, cloned or analyzed.</p>{githubError && <p className="error-message" role="alert">{githubError}</p>}<div className="pm-actions"><Button type="button" variant="outline" disabled={busy || viewer || !githubUrl.trim()} onClick={importGithub}>Import reference</Button><Button type="button" variant="ghost" disabled={busy || viewer} onClick={() => { setGithubOpen(false);setGithubUrl("");setGithubError(""); }}>Cancel reference</Button></div>{githubUrl.trim() && <p>Import or cancel this reference before creating the project.</p>}</section>}
      {importNotice && <p className="attachment-help" role="status">{importNotice}</p>}
    </div>
    {error && <div className="error-message" role="alert">{error}</div>}<p id="create-help" className="form-help">{workspace?.role === "viewer" ? "Viewer access: ask a workspace Member, Admin or Owner to create a project." : compact ? "Saves the title and brief in your workspace. You review the Product Plan next." : "The first line becomes your project title. You can edit it later. No AI request is sent here."}</p>
  </form>;
}



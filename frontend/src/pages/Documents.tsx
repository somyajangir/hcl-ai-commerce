import { useState } from "react";
import { api } from "../api";
import { Button, Card, Empty, ErrorBox, Field, Loading, Notice, PageHeader, Table, useAction, useLoad } from "../ui";

const TEMPLATE = `---
title: Travel Policy
doc_type: POLICY
version: 1.0
effective_date: 2026-11-01
expiry_date:
audience: BUYER,APPROVER,FINANCE
---
## Booking
Write the document text here. Each ## heading becomes a searchable section.
`;

export default function Documents() {
  const { data, error, loading, reload } = useLoad(() => api.get("/knowledge/documents"));
  const [md, setMd] = useState(TEMPLATE);
  const [ok, setOk] = useState("");
  const [meta, setMeta] = useState({ title: "", doc_type: "POLICY", version: "1", effective_date: "2026-11-01", audience: "BUYER,APPROVER,FINANCE" });
  const [file, setFile] = useState<File | null>(null);
  const action = useAction();

  const uploadText = () => action.run(async () => {
    const d = await api.post("/knowledge/documents", { markdown: md });
    setOk(`Indexed "${d.title}" into ${d.chunks} searchable chunks.`);
    reload();
  });
  const uploadFile = () => action.run(async () => {
    if (!file) throw new Error("Choose a .md or .pdf file first.");
    const form = new FormData();
    form.append("file", file);
    Object.entries(meta).forEach(([k, v]) => form.append(k, v));   // used for PDFs; a .md file carries its own header
    const d = await api.upload("/knowledge/documents/upload", form);
    setOk(`Indexed "${d.title}" (${d.source_file}) into ${d.chunks} searchable chunks.`);
    reload();
  });
  const reindex = (id: number) => action.run(async () => {
    const d = await api.post(`/knowledge/documents/${id}/reindex`);
    setOk(`Re-indexed "${d.title}": ${d.chunks} chunks.`);
    reload();
  });
  const m = (k: keyof typeof meta) => (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>) => setMeta({ ...meta, [k]: e.target.value });

  return (
    <>
      <PageHeader title="Knowledge documents" subtitle="Approved documents the Ask ProcureHub assistant may use. Expired versions, staff-only documents and other companies' documents are excluded automatically." />
      <ErrorBox error={error ?? action.error} />
      {ok && <Notice tone="success">{ok}</Notice>}
      {loading && <Loading />}
      {data && data.length === 0 && <Empty title="No documents" />}
      {data && data.length > 0 && (
        <Table head={["Title", "Type", "Version", "Effective", "Expires", "Audience", "Scope", "Chunks", "Search model", ""]}>
          {data.map((d: any) => (
            <tr key={d.id}><td className="px-4 py-2.5 font-medium">{d.title}</td><td className="px-4 py-2.5">{d.doc_type}</td><td className="px-4 py-2.5">{d.version}</td><td className="px-4 py-2.5">{d.effective_date}</td>
              <td className="px-4 py-2.5">{d.expiry_date ?? "—"}</td><td className="px-4 py-2.5">{d.audience.join(", ")}</td><td className="px-4 py-2.5">{d.scope}</td>
              <td className="px-4 py-2.5">{d.chunks}</td><td className="px-4 py-2.5 text-xs">{d.embedding_model}</td>
              <td className="px-4 py-2.5 text-right">{d.scope === "Your company" && <Button variant="ghost" onClick={() => reindex(d.id)} disabled={action.busy}>Re-index</Button>}</td></tr>
          ))}
        </Table>
      )}

      <div className="mt-8 grid gap-6 lg:grid-cols-2">
        <Card>
          <h2 className="mb-2 font-semibold">Upload a file (.md or .pdf)</h2>
          <p className="mb-3 text-xs text-slate-500">A PDF has no header, so fill in the details below. A Markdown file brings its own header. Uploaded documents are visible only to your company.</p>
          <div className="grid grid-cols-2 gap-3">
            <Field label="Title (PDF)"><input className="input" value={meta.title} onChange={m("title")} /></Field>
            <Field label="Type"><select className="input" value={meta.doc_type} onChange={m("doc_type")}><option>POLICY</option><option>CONTRACT</option><option>PROCEDURE</option><option>MANUAL</option></select></Field>
            <Field label="Version"><input className="input" value={meta.version} onChange={m("version")} /></Field>
            <Field label="Effective date"><input className="input" type="date" value={meta.effective_date} onChange={m("effective_date")} /></Field>
            <Field label="Audience" hint="BUYER, APPROVER, FINANCE"><input className="input" value={meta.audience} onChange={m("audience")} /></Field>
            <Field label="File"><input className="input" type="file" accept=".md,.pdf" onChange={(e) => setFile(e.target.files?.[0] ?? null)} /></Field>
          </div>
          <Button className="mt-3" onClick={uploadFile} loading={action.busy}>Upload and index</Button>
        </Card>
        <Card>
          <h2 className="mb-2 font-semibold">Or paste Markdown</h2>
          <Field label="Markdown with a front-matter header" hint="Each ## heading becomes a section; long sections are split by paragraph with a small overlap.">
            <textarea className="input font-mono text-xs" rows={10} value={md} onChange={(e) => setMd(e.target.value)} />
          </Field>
          <Button className="mt-3" onClick={uploadText} loading={action.busy}>Upload and index</Button>
        </Card>
      </div>
    </>
  );
}

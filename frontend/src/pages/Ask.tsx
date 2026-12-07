import { FormEvent, useState } from "react";
import { api } from "../api";
import { Badge, Button, Card, ErrorBox, Notice, PageHeader, useAction } from "../ui";

// The sample questions of the problem statement (the last one is NOT covered by the documents on purpose).
const EXAMPLES = [
  "Who needs to approve an order of INR 15 lakh?",
  "What are our payment terms?",
  "How many days do we have to raise a goods receipt?",
  "Can I return unopened laptops, and what does it cost?",
  "Why was an invoice put on hold?",
  "Can we pay by letter of credit?",
];

interface Turn { question: string; answer: any }

export default function Ask() {
  const [q, setQ] = useState("");
  const [docType, setDocType] = useState("");
  const [turns, setTurns] = useState<Turn[]>([]);
  const { busy, error, run } = useAction();

  const ask = (question: string) => run(async () => {
    const history = turns.slice(-1).map((t) => t.question);   // the previous question helps with follow-ups
    const answer = await api.post("/ai/knowledge/ask", { question, history, doc_type: docType || null });
    setTurns([...turns, { question, answer }]);
    setQ("");
  });
  const submit = (e: FormEvent) => { e.preventDefault(); if (q.trim()) ask(q); };

  return (
    <>
      <PageHeader title="Ask ProcureHub" subtitle="Answers come only from approved documents that apply to your company and role, and always show their sources." />
      <form onSubmit={submit} className="mb-3 flex flex-wrap gap-2">
        <input className="input min-w-64 flex-1" placeholder="Ask about policies, payment terms, approvals, delivery…" value={q} onChange={(e) => setQ(e.target.value)} aria-label="Your question" maxLength={600} />
        <select className="input w-auto" value={docType} onChange={(e) => setDocType(e.target.value)} aria-label="Document type filter">
          <option value="">All document types</option><option value="POLICY">Policy</option><option value="CONTRACT">Contract</option>
          <option value="PROCEDURE">Procedure</option><option value="MANUAL">Manual</option>
        </select>
        <Button type="submit" loading={busy}>Ask</Button>
      </form>
      <div className="mb-6 flex flex-wrap gap-2 text-xs">
        {EXAMPLES.map((e) => <button key={e} className="rounded-full border border-slate-300 bg-white px-3 py-1 text-slate-600 hover:bg-indigo-50" onClick={() => ask(e)}>{e}</button>)}
      </div>
      <ErrorBox error={error} />
      <div className="space-y-5">
        {[...turns].reverse().map((t, i) => (
          <Card key={i}>
            <p className="text-sm font-medium text-slate-500">You asked</p>
            <p className="mb-3 font-medium">{t.question}</p>
            {t.answer.blocked ? (
              <Notice tone="warn"><b>Blocked by guardrail {t.answer.guardrail}.</b> {t.answer.answer}</Notice>
            ) : (<>
              <div className="flex items-center gap-2"><Badge value={t.answer.confidence} text={`Confidence: ${t.answer.confidence}`} />{t.answer.followUpRequired && <Badge value="ON_HOLD" text="Follow-up recommended" />}</div>
              <p className="mt-2 text-slate-800">{t.answer.answer}</p>
              {t.answer.notes && <Notice tone="warn">{t.answer.notes}</Notice>}
              {t.answer.notFound && <p className="mt-2 text-sm text-slate-500">The approved documents do not contain this, so no answer is guessed. You can send the question to your account manager.</p>}
              {t.answer.sources.length > 0 && (
                <div className="mt-4 rounded-md bg-slate-50 p-3">
                  <p className="mb-1 text-xs font-semibold uppercase text-slate-500">Sources</p>
                  {t.answer.sources.map((s: any) => (
                    <details key={s.chunkId} className="mb-1 text-sm">
                      <summary className="cursor-pointer font-medium">{s.document} · version {s.version} · {s.section} <span className="font-normal text-slate-400">(match {s.score})</span></summary>
                      <p className="mt-1 whitespace-pre-line text-slate-600">{s.excerpt}</p>
                    </details>
                  ))}
                </div>
              )}
              <p className="mt-2 text-xs text-slate-400">
                {t.answer.llmUsed ? "Answer written by the AI model from these sources." : "Answer extracted directly from these sources (no AI model connected)."}
                {t.answer.embeddingModel && ` Search model: ${t.answer.embeddingModel}.`}
              </p>
            </>)}
          </Card>
        ))}
      </div>
    </>
  );
}

import { CalendarClock, FileSearch, FileText, GitCompareArrows, ListChecks, Lock } from "lucide-react";
import Link from "next/link";
import { Logo } from "@/components/brand";
import { DemoLaunchButton } from "@/components/demo-launch-button";

const features = [
  { icon: FileSearch, title: "Reads every document", body: "Invoices, warranty cards, payment receipts, seller emails and WhatsApp screenshots become structured, validated facts." },
  { icon: GitCompareArrows, title: "Catches contradictions", body: "Deterministic rules compare dates and amounts across documents. No LLM is allowed to make an unsupported factual claim." },
  { icon: CalendarClock, title: "Builds the timeline", body: "Purchase, payment, defect, complaint and seller response in order, each event linked to the document that proves it." },
  { icon: ListChecks, title: "Finds missing evidence", body: "A transparent completeness score shows exactly which proof you still need. It is never a prediction of winning." },
  { icon: FileText, title: "Source-linked report", body: "Download a PDF evidence package with quotes, page numbers and file hashes. Clear English executive summary." },
  { icon: Lock, title: "Private by design", body: "Your documents stay in your account. Optional PII redaction for anything you share." },
];

export default function Landing() {
  return (
    <div className="bg-white">
      <header className="bg-navy-950">
        <nav className="mx-auto flex max-w-6xl items-center justify-between px-5 py-4">
          <Logo light />
          <div className="flex items-center gap-3 text-sm">
            <Link href="/login" className="text-slate-300 hover:text-white">Sign in</Link>
            <Link href="/dashboard" className="rounded-lg bg-white px-4 py-2 font-medium text-navy-900 hover:bg-slate-100">Open app</Link>
          </div>
        </nav>
        <div className="mx-auto max-w-6xl px-5 pb-20 pt-14 md:pt-20">
          <p className="mb-4 inline-block rounded-full bg-white/10 px-3 py-1 text-xs font-medium text-emerald-300">Evidence intelligence for consumer disputes</p>
          <h1 className="max-w-3xl text-4xl font-bold leading-tight tracking-tight text-white md:text-6xl">Every claim needs <span className="text-emerald-400">evidence</span>.</h1>
          <p className="mt-5 max-w-2xl text-lg text-slate-300">
            Refund and warranty disputes are lost in scattered paperwork. ClaimKit AI connects your invoice, warranty, payment proof and the seller&apos;s replies, finds where they disagree, and shows the original text behind every finding.
          </p>
          <div className="mt-8 flex flex-wrap items-start gap-3">
            <DemoLaunchButton label="1-Click NovaBook X14 Demo" />
            <Link href="/register" className="rounded-lg border border-white/20 px-6 py-3 font-medium text-white hover:bg-white/10">Create account</Link>
          </div>
        </div>
      </header>

      <section className="mx-auto max-w-6xl px-5 py-16">
        <h2 className="text-2xl font-bold text-navy-900">From a pile of documents to a defensible case</h2>
        <div className="mt-8 grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
          {features.map(({ icon: Icon, title, body }) => (
            <div key={title} className="rounded-xl border border-slate-200 p-5 shadow-card">
              <span className="mb-3 flex h-10 w-10 items-center justify-center rounded-lg bg-navy-50 text-navy-900"><Icon className="h-5 w-5" aria-hidden /></span>
              <h3 className="font-semibold text-navy-900">{title}</h3>
              <p className="mt-1.5 text-sm text-slate-600">{body}</p>
            </div>
          ))}
        </div>
      </section>

      <section className="bg-navy-50">
        <div className="mx-auto grid max-w-6xl gap-8 px-5 py-16 md:grid-cols-2 md:items-center">
          <div>
            <h2 className="text-2xl font-bold text-navy-900">The finding judges remember</h2>
            <p className="mt-3 text-slate-600">
              A seller says your laptop warranty ended on <b>31 October 2026</b>. Your warranty certificate says <b>9 May 2027</b>. ClaimKit AI flags the 190-day contradiction, quotes both sentences, and opens the exact page of each document.
            </p>
          </div>
          <div className="rounded-xl border border-danger/30 bg-white p-5 shadow-card">
            <span className="rounded-full bg-danger-soft px-2.5 py-0.5 text-xs font-medium text-danger">HIGH · rule verified</span>
            <p className="mt-3 font-semibold text-navy-900">Seller&apos;s warranty expiry date contradicts the warranty records</p>
            <p className="mt-2 border-l-4 border-amber-300 bg-amber-50 px-3 py-2 text-sm text-slate-700">&ldquo;Our records show that the warranty expired on October 31, 2026.&rdquo; <span className="text-slate-500">- seller response, p.1</span></p>
            <p className="mt-2 border-l-4 border-emerald-400 bg-emerald-50 px-3 py-2 text-sm text-slate-700">&ldquo;Warranty valid until 9 May 2027.&rdquo; <span className="text-slate-500">- warranty certificate, p.1</span></p>
          </div>
        </div>
      </section>

      <footer className="mx-auto max-w-6xl px-5 py-8 text-xs text-slate-500">
        ClaimKit AI organises and cross-checks documents you provide. It does not give legal advice, and a completeness score is not a probability of winning. Demo documents are entirely fictional.
      </footer>
    </div>
  );
}

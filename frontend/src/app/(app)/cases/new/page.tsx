"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { Button, Card, CardBody, ErrorBanner, Input, Label, Textarea } from "@/components/ui/primitives";
import { api } from "@/lib/api";

export default function NewCase() {
  const router = useRouter();
  const [form, setForm] = useState({ title: "", product_name: "", seller_name: "", description: "" });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const set = (k: keyof typeof form) => (e: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement>) => setForm({ ...form, [k]: e.target.value });

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setError("");
    if (form.title.trim().length < 3) return setError("Give the case a title of at least 3 characters.");
    setBusy(true);
    try {
      const c = await api.createCase({ ...form, title: form.title.trim() });
      router.push(`/cases/${c.id}`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not create the case");
      setBusy(false);
    }
  }

  return (
    <div className="mx-auto max-w-2xl space-y-5">
      <div><h1 className="text-2xl font-bold text-navy-900">New case</h1><p className="text-sm text-slate-500">Describe the dispute. You can leave product and seller blank; ClaimKit AI fills them from your documents.</p></div>
      <Card>
        <CardBody>
          <form onSubmit={submit} className="space-y-4">
            <div><Label htmlFor="title">Case title *</Label><Input id="title" required maxLength={120} placeholder="e.g. Laptop screen defect - warranty refused" value={form.title} onChange={set("title")} /></div>
            <div className="grid gap-4 sm:grid-cols-2">
              <div><Label htmlFor="product">Product (optional)</Label><Input id="product" maxLength={120} value={form.product_name} onChange={set("product_name")} /></div>
              <div><Label htmlFor="seller">Seller (optional)</Label><Input id="seller" maxLength={120} value={form.seller_name} onChange={set("seller_name")} /></div>
            </div>
            <div><Label htmlFor="desc">What happened? (optional)</Label><Textarea id="desc" maxLength={2000} placeholder="Short factual summary in your own words." value={form.description} onChange={set("description")} /></div>
            {error && <ErrorBanner message={error} />}
            <div className="flex justify-end gap-2"><Button type="button" variant="ghost" onClick={() => router.back()}>Cancel</Button><Button type="submit" loading={busy}>Create case</Button></div>
          </form>
        </CardBody>
      </Card>
    </div>
  );
}

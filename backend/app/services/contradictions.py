"""Evidence Verification Engine - the core of ClaimKit AI.

Everything here is DETERMINISTIC Python over cited facts. No LLM output is ever turned into a conclusion:
each finding lists the exact facts (document, page, quoted text) it was derived from.
"""
from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal
from itertools import combinations

from app.models.schemas import Document, Fact, Finding
from app.services.dateparse import expected_warranty_end, fmt_amount, fmt_date
from app.services.ledger import assign_status, evidence_ref

NOT_LEGAL_ADVICE = "This is an observation based only on the dates in the uploaded documents, not legal advice."


def _doc_name(f: Fact, docs: dict[str, Document]) -> str:
    d = docs.get(f.document_id)
    return d.filename if d else "deleted document"


def _by_field(facts: list[Fact], field: str) -> list[Fact]:
    return [f for f in facts if f.field == field and f.normalized_value]


def _distinct(facts: list[Fact]) -> dict[str, list[Fact]]:
    groups: dict[str, list[Fact]] = {}
    for f in facts:
        groups.setdefault(f.normalized_value or "", []).append(f)
    return groups


def _mk(case_id: str, ftype: str, severity: str, title: str, explanation: str, facts: list[Fact], docs: dict[str, Document]) -> Finding:
    return Finding(
        case_id=case_id,
        type=ftype,
        severity=severity,  # type: ignore[arg-type]
        title=title,
        explanation=explanation,
        fact_ids=[f.id for f in facts],
        evidence=[evidence_ref(f, docs) for f in facts],
    )


def _describe(field: str, f: Fact, docs: dict[str, Document]) -> str:
    val = fmt_amount(f.normalized_value) if field == "purchase_amount" else fmt_date(f.normalized_value)
    return f"{val} (per {_doc_name(f, docs)}, page {f.page})"


def detect_contradictions(case_id: str, facts: list[Fact], docs: dict[str, Document]) -> list[Finding]:
    # Reset previous contradiction marks so re-analysis starts clean (manual corrections are preserved).
    for f in facts:
        if f.status == "contradicted":
            f.status = "unverified"
            if f.document_id in docs:
                assign_status(f, docs[f.document_id])

    findings: list[Finding] = []
    contradicted_ids: set[str] = set()

    # ---- R1: conflicting purchase dates ---------------------------------------------------------
    pd = _distinct(_by_field(facts, "purchase_date"))
    if len(pd) > 1:
        involved = [f for grp in pd.values() for f in grp]
        parts = "; ".join(f"{fmt_date(k)} in {', '.join(sorted({_doc_name(f, docs) for f in g}))}" for k, g in pd.items())
        findings.append(_mk(case_id, "conflicting_purchase_date", "high", "Documents disagree on the purchase date",
                            f"The purchase date is recorded differently across documents: {parts}.", involved, docs))
        contradicted_ids.update(f.id for f in involved)

    # ---- R2: warranty expiry conflicts ---------------------------------------------------------------
    we = _by_field(facts, "warranty_expiry_date")
    record_we = _distinct([f for f in we if f.asserted_by == "record"])
    seller_we = _distinct([f for f in we if f.asserted_by == "seller"])
    user_we = _distinct([f for f in we if f.asserted_by == "user"])
    if len(record_we) > 1:
        involved = [f for g in record_we.values() for f in g]
        findings.append(_mk(case_id, "conflicting_warranty_expiry_date", "high", "Warranty documents disagree on the expiry date",
                            "Records give different warranty expiry dates: " + "; ".join(_describe("d", g[0], docs) for g in record_we.values()) + ".",
                            involved, docs))
        contradicted_ids.update(f.id for f in involved)
    for sval, sfacts in seller_we.items():
        if record_we and sval not in record_we:
            rec_facts = [f for g in record_we.values() for f in g]
            rec_dates = [date.fromisoformat(k) for k in record_we]
            sd = date.fromisoformat(sval)
            gap = max(abs((sd - rd).days) for rd in rec_dates)
            rec_docs = ", ".join(sorted({f"{_doc_name(f, docs)} p.{f.page}" for f in rec_facts}))
            findings.append(_mk(
                case_id, "seller_statement_contradicts_record", "high",
                "Seller's warranty expiry date contradicts the warranty records",
                f"The seller states the warranty expired on {fmt_date(sval)} ({_doc_name(sfacts[0], docs)}, page {sfacts[0].page}), "
                f"but the warranty records ({rec_docs}) show it valid until {fmt_date(max(record_we))}. "
                f"The two dates differ by {gap} days. The seller's statement is an unverified claim; the warranty records are the stronger evidence.",
                sfacts + rec_facts, docs))
            contradicted_ids.update(f.id for f in sfacts)
    for uval, ufacts in user_we.items():
        if record_we and uval not in record_we:
            rec_facts = [g[0] for g in record_we.values()]
            findings.append(_mk(case_id, "conflicting_warranty_expiry_date", "medium", "Your stated warranty expiry differs from the warranty records",
                                f"A consumer-provided document says {fmt_date(uval)}, but the records say " + ", ".join(_describe("d", f, docs) for f in rec_facts) + ".",
                                ufacts + rec_facts, docs))
            contradicted_ids.update(f.id for f in ufacts)

    # ---- R3: amount mismatch ---------------------------------------------------------------------------
    amt = _distinct([f for f in _by_field(facts, "purchase_amount") if f.asserted_by != "seller"])
    if len(amt) > 1:
        involved = [f for g in amt.values() for f in g]
        vals = sorted(Decimal(k) for k in amt)
        findings.append(_mk(case_id, "amount_mismatch", "high", "Payment amounts differ between documents",
                            "Amounts recorded: " + "; ".join(f"{fmt_amount(k)} in {', '.join(sorted({_doc_name(f, docs) for f in g}))}" for k, g in amt.items())
                            + f". Difference: {fmt_amount(str(vals[-1] - vals[0]))}.", involved, docs))
        contradicted_ids.update(f.id for f in involved)

    # ---- R4: stated expiry vs purchase date + duration -----------------------------------------------
    pdates = _distinct([f for f in _by_field(facts, "purchase_date") if f.asserted_by == "record"])
    durs = _distinct(_by_field(facts, "warranty_duration_months"))
    if len(pdates) == 1 and len(durs) == 1:
        pf = next(iter(pdates.values()))[0]
        df = next(iter(durs.values()))[0]
        purchase = date.fromisoformat(pf.normalized_value)  # type: ignore[arg-type]
        months = int(df.normalized_value)  # type: ignore[arg-type]
        expected = expected_warranty_end(purchase, months)
        for k, grp in record_we.items():
            stated = date.fromisoformat(k)
            if abs((stated - expected).days) > 1 and abs((stated - (expected + timedelta(days=1))).days) > 1:
                findings.append(_mk(case_id, "warranty_period_inconsistent", "medium", "Warranty expiry does not match purchase date + duration",
                                    f"{months} months from {fmt_date(pf.normalized_value)} gives about {fmt_date(expected.isoformat())}, "
                                    f"but a record states {fmt_date(k)}.", [pf, df, grp[0]], docs))

    # ---- R5: impossible event ordering ---------------------------------------------------------------------
    order_rules = [
        ("purchase_date", "defect_reported_date", "The defect is dated before the purchase"),
        ("purchase_date", "complaint_date", "The complaint is dated before the purchase"),
        ("defect_reported_date", "complaint_date", "The complaint is dated before the defect was reported"),
        ("complaint_date", "seller_response_date", "The seller's response is dated before the complaint"),
    ]
    for earlier_f, later_f, msg in order_rules:
        for a in _by_field([f for f in facts if f.asserted_by in {"record", "user", "seller"}], earlier_f):
            for b in _by_field(facts, later_f):
                da, db = date.fromisoformat(a.normalized_value), date.fromisoformat(b.normalized_value)  # type: ignore[arg-type]
                if db < da:
                    findings.append(_mk(case_id, "inconsistent_event_dates", "medium", "Event dates are out of order",
                                        f"{msg}: {earlier_f.replace('_', ' ')} {fmt_date(a.normalized_value)} vs {later_f.replace('_', ' ')} {fmt_date(b.normalized_value)}.",
                                        [a, b], docs))
                    contradicted_ids.update({a.id, b.id})

    # ---- R6: coverage observation (info) -------------------------------------------------------------------
    rec_expiry = next(iter(record_we)) if len(record_we) == 1 else None
    event = (_by_field(facts, "defect_reported_date") or _by_field(facts, "complaint_date"))
    if rec_expiry and event:
        ev = min(event, key=lambda f: f.normalized_value)  # type: ignore[arg-type,return-value]
        evd, exp = date.fromisoformat(ev.normalized_value), date.fromisoformat(rec_expiry)  # type: ignore[arg-type]
        label = "defect report" if ev.field == "defect_reported_date" else "complaint"
        rec_f = record_we[rec_expiry][0]
        if evd <= exp:
            extra = ""
            for sval, sfacts in seller_we.items():
                sd = date.fromisoformat(sval)
                if sd < evd:
                    extra = f" This is after the seller's claimed expiry ({fmt_date(sval)}) but within the documented warranty period."
                    break
            findings.append(_mk(case_id, "coverage_assessment", "info", f"The {label} falls within the documented warranty period",
                                f"The {label} is dated {fmt_date(ev.normalized_value)}; the warranty records show validity until {fmt_date(rec_expiry)}.{extra} {NOT_LEGAL_ADVICE}",
                                [ev, rec_f], docs))
        else:
            findings.append(_mk(case_id, "coverage_assessment", "medium", f"The {label} is after the documented warranty expiry",
                                f"The {label} is dated {fmt_date(ev.normalized_value)}, after the documented expiry of {fmt_date(rec_expiry)}. "
                                f"Check for extended warranty or statutory rights. {NOT_LEGAL_ADVICE}", [ev, rec_f], docs))

    # ---- mark contradicted facts ------------------------------------------------------------------------------
    for f in facts:
        if f.id in contradicted_ids and f.status != "user_corrected":
            f.status = "contradicted"

    order = {"high": 0, "medium": 1, "low": 2, "info": 3}
    return sorted(findings, key=lambda f: order[f.severity])


__all__ = ["detect_contradictions", "combinations"]

"""Investigation report builder (company / tender / case) rendered to PDF, Excel or CSV in Mongolian or English."""
import csv
import io
import json
import os
from datetime import datetime

from data import jl, q, q1, srows
import services as S

L = {
    "exec": ("1. Executive summary", "1. Хураангуй"), "scope": ("2. Investigation scope", "2. Шалгалтын хамрах хүрээ"),
    "findings": ("3. Main findings", "3. Гол илрүүлэлт"), "companies": ("4. Companies involved", "4. Холбогдох компаниуд"),
    "tenders": ("5. Tenders", "5. Тендерүүд"), "agency": ("6. Agency details", "6. Захиалагчийн мэдээлэл"),
    "finance": ("7. Financial figures", "7. Санхүүгийн үзүүлэлт"), "relations": ("8. Ownership and relationship evidence", "8. Өмчлөл, холбоосын нотолгоо"),
    "stats": ("9. Statistical indicators", "9. Статистик үзүүлэлт"), "timeline": ("10. Timeline", "10. Он дараалал"),
    "sources": ("11. Supporting source records", "11. Эх сурвалжийн бичлэг"), "alt": ("12. Alternative explanations", "12. Өөр боломжит тайлбар"),
    "limits": ("13. Data limitations", "13. Өгөгдлийн хязгаарлалт"), "next": ("14. Recommended next steps", "14. Цаашдын алхам"),
}


def t(lang, key):
    return L[key][1 if lang == "mn" else 0]


def mnt(v):
    return "—" if v is None else f"{float(v):,.0f}"


LIMITS = {
    "en": ["Bidders, winners and bid amounts cover 2019-2024; 2026 has bidders and contract values only; 2025 is almost absent.",
           "For 2019-2024 the contract value is the winning bid amount.",
           "Ownership data is a registry snapshot (statement date shown); historical roles may differ at tender time.",
           "Contract values repeated across lots of one tender were allocated pro-rata by lot budget.",
           "Risk scores are explainable indicator sums, not calibrated probabilities of corruption."],
    "mn": ["Оролцогч, ялагч, үнийн санал 2019-2024; 2026 онд зөвхөн оролцогч, гэрээний дүн.",
           "2019-2024 онд гэрээний дүн = ялагчийн үнийн санал.",
           "Өмчлөлийн мэдээлэл нь бүртгэлийн агшин зуурын хуулбар; тендерийн үеийн байдал өөр байж болно.",
           "Нэг тендерийн хэд хэдэн багцад давтагдсан гэрээний дүнг багцын төсвөөр хувааж хуваарилсан.",
           "Эрсдэлийн оноо нь тайлбарлагдах шинж тэмдгийн нийлбэр бөгөөд авлигын магадлал биш."],
}
NEXT = {
    "en": ["Request bid opening records and evaluation committee reports for the listed tenders.",
           "Verify ownership at the date of each tender with the State Registration Authority.",
           "Check evaluation committee members' asset and interest declarations against linked persons.",
           "Compare delivered quantities and payments with the contracts (audit / treasury data).",
           "Interview losing bidders about participation and pricing decisions."],
    "mn": ["Жагсаасан тендерүүдийн санал нээсэн тэмдэглэл, үнэлгээний хорооны дүгнэлтийг гаргуулах.",
           "Тендер бүрийн өдрөөрх өмчлөлийг Улсын бүртгэлийн ерөнхий газраас баталгаажуулах.",
           "Үнэлгээний хорооны гишүүдийн хөрөнгө, ашиг сонирхлын мэдүүлгийг холбоотой хүмүүстэй тулгах.",
           "Нийлүүлсэн тоо хэмжээ, төлбөрийг гэрээтэй харьцуулах (аудит, төрийн сангийн өгөгдөл).",
           "Ялагдсан оролцогчдоос оролцоо, үнийн шийдвэрийн талаар тодруулах."],
}


def _flag_rows(fl, lang):
    return [[f["flag_id"], f["rule"], f["name_mn"] if lang == "mn" else f["name_en"], f.get("tender_code") or "", mnt(f.get("value")),
             json.dumps(f["evidence"], ensure_ascii=False)[:160]] for f in fl]


def build_company(reg, lang="en"):
    c = S.company(reg)
    if not c:
        return None
    p = c["profile"] or {}
    reg_ = c["registry"] or {}
    rm = S.rules_map()
    fl = c["flags"]
    rules_hit = sorted({f["rule"] for f in fl})
    secs = []
    secs.append((t(lang, "exec"), [
        (f"{p.get('name') or reg_.get('name')} ({reg}) — risk score {p.get('score', 0)}/100 ({S.band(p.get('score'))}). "
         f"Bid in {p.get('tenders_bid', 0)} tenders, won {p.get('tenders_won', 0)}, awarded value {mnt(p.get('award_value'))} MNT. "
         f"{len(fl)} red flags across rules {', '.join(rules_hit) or '—'}.") if lang == "en" else
        (f"{p.get('name') or reg_.get('name')} ({reg}) — эрсдэлийн оноо {p.get('score', 0)}/100 ({S.band(p.get('score'))}). "
         f"{p.get('tenders_bid', 0)} тендерт оролцож, {p.get('tenders_won', 0)}-д ялсан, гэрээний дүн {mnt(p.get('award_value'))} төг. "
         f"{len(fl)} тэмдэглэгээ ({', '.join(rules_hit) or '—'}).")], []))
    secs.append((t(lang, "scope"), ["Procurement records 2020-2026 (tender.gov.mn extracts), company and beneficial-ownership registry snapshot." if lang == "en"
                                    else "2020-2026 оны худалдан авалтын бүртгэл (tender.gov.mn), компани ба эцсийн өмчлөгчийн бүртгэлийн хуулбар."], []))
    secs.append((t(lang, "findings"), [], [(["Flag", "Rule", "Name", "Tender", "Value", "Evidence"], _flag_rows(fl[:60], lang))]))
    secs.append((t(lang, "companies"), [], [(["Reg", "Name", "Founded", "Status", "Address"],
                                             [[reg, reg_.get("name"), str(reg_.get("foundingDate") or "")[:10], reg_.get("status"), reg_.get("registeredAddress")]] +
                                             [[x["other"], x["other_name"], "", x["link_type"], x["detail"]] for x in c["links"][:40]])]))
    secs.append((t(lang, "tenders"), [], [(["Tender", "Name", "Agency", "Date", "Won", "Budget", "Value", "Bidders", "Score"],
                                           [[b["tender_code"], (b["tender_name"] or "")[:60], b["agency"], str(b["publish_date"] or "")[:10], b["is_winner"],
                                             mnt(b["budget"]), mnt(b["lot_value"]), b["bidder_count"], b["score"]] for b in c["bids"][:80]])]))
    secs.append((t(lang, "agency"), [], [(["Agency", "Bids", "Wins", "Value"], [[a["agency"], a["bids"], a["wins"], mnt(a["value"])] for a in c["agencies"][:30]])]))
    secs.append((t(lang, "finance"), [f"Awarded value: {mnt(p.get('award_value'))} MNT; value under flags: {mnt(p.get('flagged_value'))} MNT."], []))
    secs.append((t(lang, "relations"), [], [(["Person", "Roles", "Other companies"], [[x["person_name"], x["roles"], x["other_companies"]] for x in c["persons"][:40]])]))
    secs.append((t(lang, "stats"), [], [(["Rule", "Hits", "Points"], [[d["rule"] + " " + (d["name_mn"] if lang == "mn" else d["name_en"]), d["hits"], round(100 * d["points"], 1)]
                                                                      for d in (p.get("contributions") or [])]),
                                        (["Competitor", "Co-bids", "My wins", "Their wins", "p-value", "Links"],
                                         [[f"{x['other_name']} ({x['other']})", x["co_bids"], x["my_wins"], x["their_wins"], f"{x['p_value']:.2e}" if x["p_value"] is not None else "", x["link_types"] or ""]
                                          for x in c["pairs"][:30]])]))
    secs.append((t(lang, "timeline"), [f"First bid {str(p.get('first_bid') or '')[:10]}, last bid {str(p.get('last_bid') or '')[:10]}; founded {str(reg_.get('foundingDate') or '')[:10]}."], []))
    src = []
    for f in fl[:40]:
        for s in S.source_rows(f.get("lot_no"), f.get("tender_code"))[:3]:
            src.append([f["flag_id"], s["lot_no"], s["source_file"], s["source_row"]])
    secs.append((t(lang, "sources"), [], [(["Flag", "Lot", "Source file", "Row"], src)]))
    secs.append((t(lang, "alt"), [f"{r}: {rm[r]['alternative']}" for r in rules_hit], []))
    secs.append((t(lang, "limits"), LIMITS[lang], []))
    secs.append((t(lang, "next"), NEXT[lang], []))
    title = ("Company investigation report" if lang == "en" else "Компанийн шалгалтын тайлан") + f": {p.get('name') or reg_.get('name')} ({reg})"
    return dict(title=title, sections=secs)


def build_tender(code, lang="en"):
    d = S.tender(code)
    if not d:
        return None
    l0 = d["lots"][0]
    sc = d["score"] or {}
    rm = S.rules_map()
    rules_hit = sorted({f["rule"] for f in d["flags"]})
    secs = [(t(lang, "exec"), [f"{code} — {l0['tender_name']}. {l0['agency']} ({l0['aimag']}). Score {sc.get('score', 0)}/100 ({S.band(sc.get('score'))}); "
                               f"rules {', '.join(rules_hit) or '—'}. Budget {mnt(sum((x['budget'] or 0) for x in d['lots']))} MNT, "
                               f"contract value {mnt(sum((x['lot_value'] or 0) for x in d['lots']))} MNT, {len(d['bidders'])} bidders."], []),
            (t(lang, "scope"), [f"{len(d['lots'])} lots; method {l0['method']}; category {l0['category']}; funding {l0['funding']}."], []),
            (t(lang, "findings"), [], [(["Flag", "Rule", "Name", "Tender", "Value", "Evidence"], _flag_rows(d["flags"], lang))]),
            (t(lang, "companies"), [], [(["Reg", "Name", "Won", "Founded", "Status", "Total bids", "Total wins", "Score"],
                                         [[b["reg"], b["name"], b["won"], str(b["founding_date"] or "")[:10], b["reg_status"], b["total_bids"], b["total_wins"], b["score"]] for b in d["bidders"]])]),
            (t(lang, "tenders"), [], [(["Lot", "Name", "Status", "Budget", "Contract", "Ratio", "Bidders", "Winner(s)"],
                                       [[x["lot_no"], (x["lot_name"] or "")[:50], x["status"], mnt(x["budget"]), mnt(x["contract_amount"]),
                                         round(x["price_ratio"], 3) if x["price_ratio"] else "", x["bidder_count"], x["winner_regs"]] for x in d["lots"]])]),
            (t(lang, "agency"), [f"{l0['agency']} (reg {l0['agency_reg']}), budget governor: {l0['budget_governor']}."], []),
            (t(lang, "finance"), [f"Budget {mnt(sum((x['budget'] or 0) for x in d['lots']))} MNT; contract {mnt(sum((x['lot_value'] or 0) for x in d['lots']))} MNT."], []),
            (t(lang, "relations"), [], [(["Company A", "Company B", "Link", "Strength", "Detail"],
                                         [[x["reg_a"], x["reg_b"], x["link_type"], x["strength"], x["detail"]] for x in d["links"]])]),
            (t(lang, "stats"), [f"Bidding window: {l0['window_days']} days (method {l0['method']})."], []),
            (t(lang, "timeline"), [f"{e['date'][:16]}  {e['event']}" for e in d["timeline"]], []),
            (t(lang, "sources"), [], [(["Lot", "Source file", "Row"], [[s["lot_no"], s["source_file"], s["source_row"]] for s in d["source"]]),
                                      (["Portal record", "URL"], [[p["invitationNumber"], p["detail_url"]] for p in d["portal"]])]),
            (t(lang, "alt"), [f"{r}: {rm[r]['alternative']}" for r in rules_hit], []),
            (t(lang, "limits"), LIMITS[lang], []),
            (t(lang, "next"), NEXT[lang], [])]
    return dict(title=("Tender investigation report" if lang == "en" else "Тендерийн шалгалтын тайлан") + f": {code}", sections=secs)


def build_case(case_id, lang="en"):
    c = srows("SELECT * FROM cases WHERE id = ?", (case_id,))
    if not c:
        return None
    c = c[0]
    items = srows("SELECT * FROM case_items WHERE case_id = ? ORDER BY kind, added_at", (case_id,))
    notes = srows("SELECT * FROM case_notes WHERE case_id = ? ORDER BY created_at", (case_id,))
    comps = [i["ref"] for i in items if i["kind"] == "company"]
    tenders = [i["ref"] for i in items if i["kind"] == "tender"]
    flags_ = [i["ref"] for i in items if i["kind"] == "flag"]
    fl = [S.flag_detail(f) for f in flags_]
    fl = [f for f in fl if f]
    for code in tenders:
        fl += [dict(f, evidence=f["evidence"]) for f in (S.tender(code) or {}).get("flags", [])]
    for r in comps:
        fl += S.flags(reg=r, limit=50)["rows"]
    seen, fl2 = set(), []
    for f in fl:
        if f["flag_id"] not in seen:
            seen.add(f["flag_id"]); fl2.append(f)
    cinfo = [S.company(r) for r in comps]
    rm = S.rules_map()
    rules_hit = sorted({f["rule"] for f in fl2})
    tvals = [S.tender(x) for x in tenders]
    secs = [(t(lang, "exec"), [f"Case #{c['id']} — {c['title']} [{c['status']}, priority {c['priority']}, assigned to {c['assignee'] or '—'}].", c["summary"] or ""], []),
            (t(lang, "scope"), [f"{len(comps)} companies, {len(tenders)} tenders, {len(flags_)} flags linked to this case."], []),
            (t(lang, "findings"), [], [(["Flag", "Rule", "Name", "Tender", "Value", "Evidence"], _flag_rows(fl2[:120], lang))]),
            (t(lang, "companies"), [], [(["Reg", "Name", "Score", "Bids", "Wins", "Award value"],
                                         [[x["reg"], (x["profile"] or {}).get("name") or (x["registry"] or {}).get("name"), (x["profile"] or {}).get("score"),
                                           (x["profile"] or {}).get("tenders_bid"), (x["profile"] or {}).get("tenders_won"), mnt((x["profile"] or {}).get("award_value"))]
                                          for x in cinfo if x])]),
            (t(lang, "tenders"), [], [(["Tender", "Name", "Agency", "Score", "Value"],
                                       [[x["code"], x["lots"][0]["tender_name"], x["lots"][0]["agency"], (x["score"] or {}).get("score"),
                                         mnt(sum((l["lot_value"] or 0) for l in x["lots"]))] for x in tvals if x])]),
            (t(lang, "agency"), [", ".join(sorted({x["lots"][0]["agency"] for x in tvals if x})) or "—"], []),
            (t(lang, "finance"), [f"Value under linked flags: {mnt(sum((f.get('value') or 0) for f in fl2))} MNT (flags may overlap)."], []),
            (t(lang, "relations"), [], [(["Company", "Other", "Link", "Detail"],
                                         [[x["reg"], f"{l['other_name']} ({l['other']})", l["link_type"], l["detail"]] for x in cinfo if x for l in x["links"][:20]])]),
            (t(lang, "stats"), [], [(["Rule", "Flags"], [[r, sum(1 for f in fl2 if f["rule"] == r)] for r in rules_hit])]),
            (t(lang, "timeline"), [f"{n['created_at']}  {n['author']}: {n['body']}" for n in notes] or ["—"], []),
            (t(lang, "sources"), [], [(["Item", "Kind", "Label", "Note"], [[i["ref"], i["kind"], i["label"], i["note"]] for i in items])]),
            (t(lang, "alt"), [f"{r}: {rm[r]['alternative']}" for r in rules_hit], []),
            (t(lang, "limits"), LIMITS[lang], []),
            (t(lang, "next"), NEXT[lang], [])]
    return dict(title=("Case report" if lang == "en" else "Хэргийн тайлан") + f" #{c['id']}: {c['title']}", sections=secs)


# ------------------------------------------------------------------ renderers
def to_pdf(rep):
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.platypus import LongTable, Paragraph, SimpleDocTemplate, Spacer, TableStyle

    fdir = os.environ.get("MPIIP_FONT_DIR", "C:/Windows/Fonts")
    try:
        pdfmetrics.registerFont(TTFont("UI", os.path.join(fdir, "arial.ttf")))
        pdfmetrics.registerFont(TTFont("UIB", os.path.join(fdir, "arialbd.ttf")))
        F, FB = "UI", "UIB"
    except Exception:  # noqa: BLE001
        F, FB = "Helvetica", "Helvetica-Bold"
    h1 = ParagraphStyle("h1", fontName=FB, fontSize=15, leading=19, spaceAfter=6, textColor=colors.HexColor("#0b1f4d"))
    h2 = ParagraphStyle("h2", fontName=FB, fontSize=11, leading=14, spaceBefore=10, spaceAfter=4, textColor=colors.HexColor("#1d4ed8"))
    body = ParagraphStyle("b", fontName=F, fontSize=8.5, leading=11)
    cell = ParagraphStyle("c", fontName=F, fontSize=7, leading=8.5)
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=landscape(A4), leftMargin=12 * mm, rightMargin=12 * mm, topMargin=12 * mm, bottomMargin=12 * mm,
                            title=rep["title"])
    esc = lambda s: (str(s) if s is not None else "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")  # noqa: E731
    story = [Paragraph(esc(rep["title"]), h1),
             Paragraph(esc(f"MPIIP — generated {datetime.now():%Y-%m-%d %H:%M}. Risk indicators for investigation; not a finding of wrongdoing."), body)]
    for head, paras, tables in rep["sections"]:
        story.append(Paragraph(esc(head), h2))
        for p in paras:
            if p:
                story.append(Paragraph("• " + esc(p), body))
        for cols, rows in tables:
            if not rows:
                story.append(Paragraph("—", body)); continue
            data = [[Paragraph(esc(c), cell) for c in cols]] + [[Paragraph(esc(v), cell) for v in r] for r in rows]
            tb = LongTable(data, repeatRows=1)
            tb.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e0e7ff")), ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#94a3b8")),
                                    ("VALIGN", (0, 0), (-1, -1), "TOP")]))
            story += [tb, Spacer(1, 4)]
    doc.build(story)
    return buf.getvalue()


def to_xlsx(rep):
    from openpyxl import Workbook
    from openpyxl.styles import Font

    wb = Workbook()
    ws = wb.active
    ws.title = "Summary"
    ws.append([rep["title"]]); ws["A1"].font = Font(bold=True, size=14)
    for i, (head, paras, tables) in enumerate(rep["sections"]):
        ws.append([]); ws.append([head]); ws.cell(ws.max_row, 1).font = Font(bold=True)
        for p in paras:
            ws.append([p])
        for j, (cols, rows) in enumerate(tables):
            name = (head.split(". ", 1)[-1][:24] + (f" {j + 1}" if j else "")).replace("/", "-")
            sh = wb.create_sheet(name[:31])
            sh.append(cols)
            for c in sh[1]:
                c.font = Font(bold=True)
            for r in rows:
                sh.append([("" if v is None else v) for v in r])
    ws.column_dimensions["A"].width = 140
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def rows_to_csv(rows, cols=None):
    buf = io.StringIO()
    if not rows:
        return "\ufeff"
    cols = cols or list(rows[0].keys())
    w = csv.writer(buf)
    w.writerow(cols)
    for r in rows:
        w.writerow([json.dumps(r.get(c), ensure_ascii=False) if isinstance(r.get(c), (dict, list)) else r.get(c) for c in cols])
    return "\ufeff" + buf.getvalue()


def rows_to_xlsx(rows, cols=None, title="export"):
    from openpyxl import Workbook

    wb = Workbook()
    ws = wb.active
    ws.title = title[:31]
    cols = cols or (list(rows[0].keys()) if rows else [])
    ws.append(cols)
    for r in rows:
        ws.append([json.dumps(r.get(c), ensure_ascii=False) if isinstance(r.get(c), (dict, list)) else r.get(c) for c in cols])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()

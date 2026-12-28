"""Structured cited report generator supporting Markdown, HTML, and PDF export."""
from __future__ import annotations

import html as html_lib
import re
from datetime import datetime, timezone
from pathlib import Path

from config import config
from database import db, utcnow


def build_markdown_report(task: dict, sources: list[dict]) -> str:
    objective = task.get("objective", "")
    analysis = task.get("analysis") or {}
    comparison = task.get("comparison") or {}
    research_date = (task.get("updated_at") or utcnow())[:19].replace("T", " ") + " UTC"

    lines = [
        f"# FLYNN Research Report: {objective}",
        "",
        f"**Research Date:** {research_date}",
        f"**Search Provider:** {task.get('search_provider') or 'N/A'}",
        "",
        "## 1. Research Objective",
        objective,
        "",
        "## 2. Executive Summary",
        analysis.get("executive_summary") or task.get("summary") or "No summary generated.",
        "",
        "## 3. Methodology",
        analysis.get("methodology") or f"Collected and analyzed {len(sources)} source(s).",
        "",
        "## 4. Findings",
    ]

    claims = analysis.get("claims") or []
    if claims:
        for c in claims:
            cites = "".join(f"[{i}]" for i in c.get("source_indices", []))
            tag = f" *({c.get('category', 'fact')})*" if c.get("category") else ""
            lines.append(f"- {c.get('claim', '')}{tag} {cites}".rstrip())
    else:
        lines.append("- No specific claims extracted.")

    if comparison and comparison.get("rows") and comparison.get("subjects"):
        subjects = comparison["subjects"]
        lines.extend(["", "## 5. Comparison Table", ""])
        header = "| Criterion | " + " | ".join(subjects) + " |"
        sep = "| --- | " + " | ".join("---" for _ in subjects) + " |"
        lines.extend([header, sep])
        for row in comparison["rows"]:
            cells = []
            for subj in subjects:
                cell = row.get("cells", {}).get(subj, {})
                val = str(cell.get("value") or "Unavailable").replace("|", "/").replace("\n", " ")
                urls = cell.get("source_urls") or []
                cite_txt = " " + ", ".join(f"[link]({u})" for u in urls[:2]) if urls else ""
                cells.append(f"{val}{cite_txt}")
            lines.append(f"| {row.get('criterion', '')} | " + " | ".join(cells) + " |")

    disagreements = analysis.get("disagreements") or []
    outdated = analysis.get("outdated_notes") or []
    limitations = analysis.get("limitations") or []
    if task.get("limitations") and task["limitations"] not in limitations:
        limitations.append(task["limitations"])

    lines.extend(["", "## 6. Important Limitations"])
    if disagreements:
        lines.append("**Source Disagreements:**")
        lines.extend(f"- {d}" for d in disagreements)
    if outdated:
        lines.append("**Date / Version Notes:**")
        lines.extend(f"- {o}" for o in outdated)
    if limitations:
        lines.extend(f"- {lim}" for lim in limitations)
    if not (disagreements or outdated or limitations):
        lines.append("- No specific limitations recorded.")

    lines.extend(["", "## 7. Source References"])
    if sources:
        for idx, s in enumerate(sources, start=1):
            pub = s.get("published_at") or "Not provided"
            author = s.get("author") or "Not provided"
            lines.append(
                f"{idx}. [{s.get('title') or s.get('url')}]({s.get('url')}) "
                f"— `{s.get('source_type', 'unknown')}` | Author: {author} | "
                f"Published: {pub} | Accessed: {s.get('accessed_at', '')}"
            )
    else:
        lines.append("1. No sources collected.")

    return "\n".join(lines)


def build_html_report(task: dict, sources: list[dict]) -> str:
    objective = html_lib.escape(task.get("objective", ""))
    analysis = task.get("analysis") or {}
    comparison = task.get("comparison") or {}
    research_date = html_lib.escape((task.get("updated_at") or utcnow())[:19].replace("T", " ") + " UTC")
    summary = html_lib.escape(analysis.get("executive_summary") or task.get("summary") or "")
    methodology = html_lib.escape(analysis.get("methodology") or "")

    claims_html = "".join(
        f"<li>{html_lib.escape(str(c.get('claim', '')))} "
        f"<small>({html_lib.escape(str(c.get('category', 'fact')))})</small> "
        + "".join(
            f"<a href='#src-{i}'>[{i}]</a>" for i in c.get("source_indices", [])
        )
        + "</li>"
        for c in (analysis.get("claims") or [])
    )

    comp_html = ""
    if comparison and comparison.get("rows") and comparison.get("subjects"):
        subjects = comparison["subjects"]
        ths = "".join(f"<th>{html_lib.escape(str(s))}</th>" for s in subjects)
        trs = []
        for row in comparison["rows"]:
            tds = []
            for s in subjects:
                cell = row.get("cells", {}).get(s, {})
                val = html_lib.escape(str(cell.get("value") or "Unavailable"))
                links = " ".join(
                    f"<a href='{html_lib.escape(u)}' target='_blank' rel='noopener'>[src]</a>"
                    for u in (cell.get("source_urls") or [])[:2]
                )
                tds.append(f"<td>{val} {links}</td>")
            trs.append(f"<tr><td><strong>{html_lib.escape(str(row.get('criterion', '')))}</strong></td>{''.join(tds)}</tr>")
        comp_html = f"<h2>5. Comparison Table</h2><table><thead><tr><th>Criterion</th>{ths}</tr></thead><tbody>{''.join(trs)}</tbody></table>"

    lims = list(analysis.get("limitations") or [])
    if task.get("limitations") and task["limitations"] not in lims:
        lims.append(task["limitations"])
    lims_html = "".join(f"<li>{html_lib.escape(str(l))}</li>" for l in lims) or "<li>None reported.</li>"

    refs_html = "".join(
        f"<li id='src-{idx}'><a href='{html_lib.escape(s.get('url', ''))}' target='_blank' rel='noopener'>"
        f"{html_lib.escape(s.get('title') or s.get('url', ''))}</a> "
        f"<code>{html_lib.escape(s.get('source_type', ''))}</code> "
        f"(Published: {html_lib.escape(str(s.get('published_at') or 'Not provided'))}; "
        f"Accessed: {html_lib.escape(str(s.get('accessed_at', '')))})</li>"
        for idx, s in enumerate(sources, start=1)
    )

    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8"/>
<title>FLYNN Research Report — {objective}</title>
<style>
  body {{ font-family: system-ui, -apple-system, sans-serif; max-width: 920px; margin: 2rem auto; padding: 0 1.2rem; color: #0f172a; line-height: 1.55; }}
  h1, h2 {{ color: #0e7490; }}
  table {{ border-collapse: collapse; width: 100%; margin: 1rem 0; font-size: 0.92rem; }}
  th, td {{ border: 1px solid #cbd5e1; padding: 0.55rem 0.7rem; text-align: left; vertical-align: top; }}
  th {{ background: #f1f5f9; }}
  code {{ background: #e2e8f0; padding: 0.1rem 0.35rem; border-radius: 4px; font-size: 0.82rem; }}
  a {{ color: #0284c7; }}
</style>
</head>
<body>
<h1>FLYNN Research Report</h1>
<p><strong>Objective:</strong> {objective}<br/><strong>Research Date:</strong> {research_date}</p>
<h2>2. Executive Summary</h2><p>{summary}</p>
<h2>3. Methodology</h2><p>{methodology}</p>
<h2>4. Findings</h2><ul>{claims_html or '<li>No findings recorded.</li>'}</ul>
{comp_html}
<h2>6. Important Limitations</h2><ul>{lims_html}</ul>
<h2>7. Source References</h2><ol>{refs_html or '<li>No sources collected.</li>'}</ol>
</body>
</html>"""


def _latin1_safe(text: str) -> str:
    repl = {"—": "-", "–": "-", "“": '"', "”": '"', "’": "'", "•": "*", "…": "..."}
    for k, v in repl.items():
        text = text.replace(k, v)
    return text.encode("latin-1", errors="replace").decode("latin-1")


def _write_pdf(markdown_text: str, out_path: Path) -> None:
    from fpdf import FPDF

    pdf = FPDF()
    pdf.set_auto_page_break(auto=True, margin=15)
    pdf.set_left_margin(15)
    pdf.set_right_margin(15)
    pdf.add_page()
    width = pdf.epw
    for raw_line in markdown_text.splitlines():
        line = _latin1_safe(raw_line)
        # Ensure long URLs or tokens wrap safely within printable page width
        line = re.sub(r"(\S{75})", r"\1 ", line)
        pdf.set_x(pdf.l_margin)
        if line.startswith("# "):
            pdf.set_font("Helvetica", "B", 15)
            pdf.multi_cell(width, 8, line[2:])
            pdf.ln(2)
        elif line.startswith("## "):
            pdf.ln(2)
            pdf.set_font("Helvetica", "B", 12)
            pdf.multi_cell(width, 7, line[3:])
        else:
            pdf.set_font("Helvetica", "", 10)
            pdf.multi_cell(width, 5.5, line if line.strip() else " ")
    pdf.output(str(out_path))


def list_reports(limit: int = 30) -> list[dict]:
    return db.query("SELECT * FROM research_reports ORDER BY id DESC LIMIT ?", (limit,))


def export_report(task: dict, sources: list[dict], *, fmt: str = "markdown", report_dir: Path | None = None) -> dict:
    fmt = fmt.lower().strip()
    if fmt in ("md", "markdown"):
        fmt = "markdown"
        ext = "md"
        content = build_markdown_report(task, sources)
    elif fmt == "html":
        ext = "html"
        content = build_html_report(task, sources)
    elif fmt == "pdf":
        ext = "pdf"
        content = build_markdown_report(task, sources)
    else:
        raise ValueError("Unsupported report format. Use 'markdown', 'html', or 'pdf'.")

    dest_dir = (report_dir or config.report_dir).resolve()
    dest_dir.mkdir(parents=True, exist_ok=True)
    slug = re.sub(r"[^a-zA-Z0-9_-]+", "_", task.get("objective", "report"))[:40].strip("_") or "report"
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    file_path = dest_dir / f"flynn_{task['id']}_{slug}_{stamp}.{ext}"

    if fmt == "pdf":
        _write_pdf(content, file_path)
    else:
        file_path.write_text(content, encoding="utf-8")

    now = utcnow()
    cur = db.execute(
        "INSERT INTO research_reports(research_task_id, title, objective, format, file_path, content, created_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        (
            task["id"],
            f"Research Report #{task['id']}: {task['objective'][:80]}",
            task["objective"],
            fmt,
            str(file_path),
            content if fmt != "pdf" else f"PDF exported to {file_path}",
            now,
        ),
    )
    db.audit("research_report_exported", research_task_id=task["id"], format=fmt, file_path=str(file_path))
    return db.query_one("SELECT * FROM research_reports WHERE id=?", (cur.lastrowid,)) or {}

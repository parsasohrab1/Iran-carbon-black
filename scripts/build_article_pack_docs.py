"""Build DOCX/PDF pack artefacts for carbon-black Fuel submission materials."""

from __future__ import annotations

import shutil
from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Inches, Pt

PACK = Path("/cursor/stores/bc-e09a7ff0-2ccf-452f-8813-dc21cad06c08/docs/articles/2-NEW-DEC15/carbon-black")
MS_MD = PACK / "carbon-black-FUEL-manuscript.md"
REPO = "https://github.com/parsasohrab1/Iran-carbon-black"


def set_normal(doc: Document) -> None:
    style = doc.styles["Normal"]
    style.font.name = "Times New Roman"
    style.font.size = Pt(12)
    pf = style.paragraph_format
    pf.line_spacing = 2.0
    pf.space_after = Pt(0)


def add_heading(doc: Document, text: str, level: int = 1) -> None:
    p = doc.add_heading(text, level=level)
    for run in p.runs:
        run.font.name = "Times New Roman"


def write_paragraphs_from_md(doc: Document, md_path: Path) -> None:
    lines = md_path.read_text(encoding="utf-8").splitlines()
    i = 0
    while i < len(lines):
        line = lines[i].rstrip()
        if not line:
            i += 1
            continue
        if line.startswith("# "):
            p = doc.add_paragraph()
            run = p.add_run(line[2:].strip())
            run.bold = True
            run.font.size = Pt(14)
            run.font.name = "Times New Roman"
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        elif line.startswith("## "):
            add_heading(doc, line[3:].strip(), level=1)
        elif line.startswith("### "):
            add_heading(doc, line[4:].strip(), level=2)
        elif line.startswith("- "):
            doc.add_paragraph(line[2:].strip(), style="List Bullet")
        elif line.startswith("|") and "---" not in line:
            # collect table
            rows = []
            while i < len(lines) and lines[i].startswith("|"):
                if "---" not in lines[i]:
                    cells = [c.strip() for c in lines[i].strip("|").split("|")]
                    rows.append(cells)
                i += 1
            if rows:
                table = doc.add_table(rows=len(rows), cols=len(rows[0]))
                table.style = "Table Grid"
                for r_idx, row in enumerate(rows):
                    for c_idx, val in enumerate(row):
                        table.rows[r_idx].cells[c_idx].text = val
            continue
        elif line.startswith("```"):
            i += 1
            block = []
            while i < len(lines) and not lines[i].startswith("```"):
                block.append(lines[i])
                i += 1
            p = doc.add_paragraph("\n".join(block))
            for run in p.runs:
                run.font.name = "Courier New"
                run.font.size = Pt(9)
            p.paragraph_format.line_spacing = 1.15
        else:
            # strip markdown bold markers lightly
            text = line.replace("**", "")
            doc.add_paragraph(text)
        i += 1


def build_manuscript() -> Path:
    doc = Document()
    set_normal(doc)
    write_paragraphs_from_md(doc, MS_MD)
    # embed key figures at end
    add_heading(doc, "Figures", level=1)
    fig_dir = PACK / "figures"
    for name, caption in [
        ("parity_TEY.png", "Figure 1. Parity plot for TEY soft-sensor on 2014–2015 held-out years."),
        ("parity_NOX.png", "Figure 2. Parity plot for NOx soft-sensor with TEY co-feature."),
        ("parity_CO.png", "Figure 3. Parity plot for CO soft-sensor with TEY co-feature."),
        ("baselines_mae.png", "Figure 4. Held-out MAE versus mean baseline for NOx, CO, and TEY."),
        ("conformal_NOX.png", "Figure 5. Split-conformal 90% bands for NOx on held-out samples."),
        ("graphical_abstract.png", "Figure 6. Graphical abstract (TEY and NOx parity panels)."),
    ]:
        path = fig_dir / name
        if path.exists():
            doc.add_picture(str(path), width=Inches(5.8))
            cap = doc.add_paragraph(caption)
            cap.runs[0].italic = True
    out = PACK / "carbon-black-FUEL-manuscript.docx"
    doc.save(out)
    return out


def simple_doc(path: Path, title: str, paragraphs: list[str]) -> None:
    doc = Document()
    set_normal(doc)
    h = doc.add_paragraph()
    r = h.add_run(title)
    r.bold = True
    r.font.size = Pt(14)
    for para in paragraphs:
        doc.add_paragraph(para)
    doc.save(path)


def build_supporting() -> None:
    simple_doc(
        PACK / "cover-letter.docx",
        "Cover letter — Fuel",
        [
            "Dear Editor,",
            "Please find enclosed the original research article “Emissions–energy co-monitoring soft sensors on a public combustion dataset: a reproducible process-analytics study for carbon-black methods transfer” by Mohammad Parsa Sohrabi (محمد پارسا سهرابی) for consideration in Fuel on the subscription publication track (no Gold Open Access / no APC).",
            "The manuscript reports a maturity level 5 software study: soft-sensing of flue-gas CO/NOx and turbine energy yield on the public UCI Gas Turbine CO and NOx dataset (CC BY 4.0), with temporal held-out years, external year-2015 checks, baselines, and split-conformal intervals. The dataset is used as a combustion surrogate for carbon-black process-analytics methods; we do not claim Iran Carbon Company plant deployment or closed-loop control.",
            "We confirm the work is original, not under consideration elsewhere, and that all references were verified to exist. Code and results are available at " + REPO + ".",
            "Thank you for your consideration.",
            "Sincerely,",
            "Mohammad Parsa Sohrabi (محمد پارسا سهرابی)",
            "Independent researcher / Petro Pala Toos, Tehran; Parsa International Group, Istanbul",
            "oil.ms.sohrabi@gmail.com",
        ],
    )
    simple_doc(
        PACK / "TITLE-PAGE-author-details.docx",
        "Title page — author details",
        [
            "Title: Emissions–energy co-monitoring soft sensors on a public combustion dataset: a reproducible process-analytics study for carbon-black methods transfer",
            "Author: Mohammad Parsa Sohrabi (محمد پارسا سهرابی)",
            "Affiliations:",
            "1. Petro Pala Toos, Tehran, Iran",
            "2. Parsa International Group, Istanbul, Turkey",
            "Corresponding author: Mohammad Parsa Sohrabi — oil.ms.sohrabi@gmail.com",
            "ORCID: [ORCID placeholder — add before submit]",
            "Article type: Original research paper (Fuel)",
            "Declarations: Competing interests — none. Funding — none. Data and code availability — see manuscript sections.",
        ],
    )
    simple_doc(
        PACK / "declaration.docx",
        "Declarations",
        [
            "Declaration of competing interest: The author declares that they have no known competing financial interests or personal relationships that could have appeared to influence the work reported in this paper.",
            "Funding: This research did not receive any specific grant from funding agencies in the public, commercial, or not-for-profit sectors.",
            "Ethics: This study uses only a public industrial combustion dataset (UCI; CC BY 4.0). No human subjects, no patient data, no plant proprietary SCADA.",
            "Data availability: https://doi.org/10.24432/C5WC95 ; download https://archive.ics.uci.edu/static/public/551/data.csv ; SHA-256 33cbb8c68e24e3782547ccf0ed60d9ec0cc10732c3f84b08ed08fea08bfdaa6a.",
            "Code availability: " + REPO,
            "Author contributions (CRediT): Mohammad Parsa Sohrabi — Conceptualization, Methodology, Software, Validation, Writing — original draft, Writing — review & editing.",
            "Generative AI disclosure: Cursor AI coding agents assisted implementation and drafting; the author reviewed and takes full responsibility for the content.",
        ],
    )
    simple_doc(
        PACK / "highlights.docx",
        "Highlights",
        [
            "Public UCI combustion set used for carbon-black methods transfer (not plant SCADA).",
            "TEY soft-sensor MAE 1.459 vs mean baseline 11.746 on 2014–2015 holdout.",
            "NOx/CO co-monitoring with TEY features; conformal 90% intervals reported.",
            "External year-2015 check and honest under-coverage under temporal drift.",
            "One-command reproducible pipeline, tests, and results.json (maturity level 5).",
        ],
    )
    simple_doc(
        PACK / "abstract.docx",
        "Abstract",
        [
            "Furnace-centred carbon-black operations need trustworthy soft sensors for flue-gas emissions and energy intensity, yet plant SCADA is rarely shareable for open methods research. We evaluate a reproducible soft-sensing and emissions–energy co-monitoring prototype on the public UCI Gas Turbine CO and NOx Emission Data Set (36,733 hourly records, 2011–2015, CC BY 4.0), treated as a combustion surrogate rather than as Iran Carbon Company measurements. Following the dataset’s published temporal protocol, models train on 2011–2013 and are tested on 2014–2015, with an additional external check that refits on 2011–2014 and evaluates 2015 alone. Ridge, gradient boosting, and random-forest regressors are compared against a mean baseline; 90% split-conformal intervals quantify predictive uncertainty. On the held-out years, turbine energy yield (TEY) achieves MAE 1.459 versus baseline MAE 11.746 (R² 0.985); CO achieves MAE 0.891 versus 1.222 (R² 0.526); NOx with TEY co-features achieves MAE 6.500 versus 12.579 (R² 0.311) with 0.943 empirical 90% coverage. Coverage and external-year scores degrade under drift for some targets, which we report without claiming plant deployment or closed-loop control. All metrics and figures are produced by a one-command public pipeline in the open repository.",
        ],
    )
    simple_doc(
        PACK / "keywords.docx",
        "Keywords",
        [
            "soft sensing; predictive emission monitoring; conformal prediction; combustion; carbon black; energy yield",
        ],
    )
    (PACK / "highlights.txt").write_text(
        "\n".join(
            [
                "Public UCI combustion set used for carbon-black methods transfer (not plant SCADA).",
                "TEY soft-sensor MAE 1.459 vs mean baseline 11.746 on 2014–2015 holdout.",
                "NOx/CO co-monitoring with TEY features; conformal 90% intervals reported.",
                "External year-2015 check and honest under-coverage under temporal drift.",
                "One-command reproducible pipeline, tests, and results.json (maturity level 5).",
            ]
        )
        + "\n",
        encoding="utf-8",
    )


def main() -> None:
    build_supporting()
    ms = build_manuscript()
    print("wrote", ms)


if __name__ == "__main__":
    main()

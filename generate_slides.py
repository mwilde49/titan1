"""
Titan Architecture Deck — 15-minute team presentation
Generates titan_deck.pptx in the current directory.
"""

from pptx import Presentation
from pptx.util import Inches, Pt, Emu
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN
from pptx.util import Inches, Pt
import copy

# ── Palette ──────────────────────────────────────────────────────────────────
NAVY     = RGBColor(0x0D, 0x1B, 0x2A)   # background
SLATE    = RGBColor(0x1C, 0x2E, 0x42)   # card / box background
TEAL     = RGBColor(0x00, 0xB4, 0xD8)   # accent / heading
WHITE    = RGBColor(0xFF, 0xFF, 0xFF)
OFFWHITE = RGBColor(0xD0, 0xE4, 0xF0)
MUTED    = RGBColor(0x7A, 0x99, 0xB8)
RED      = RGBColor(0xFF, 0x5C, 0x5C)
GREEN    = RGBColor(0x4C, 0xCE, 0x8A)
AMBER    = RGBColor(0xFF, 0xC1, 0x5E)

W = Inches(13.33)   # widescreen 16:9
H = Inches(7.5)


# ── Helpers ───────────────────────────────────────────────────────────────────

def new_prs():
    prs = Presentation()
    prs.slide_width  = W
    prs.slide_height = H
    return prs


def blank_slide(prs):
    layout = prs.slide_layouts[6]   # completely blank
    return prs.slides.add_slide(layout)


def bg(slide, color=NAVY):
    fill = slide.background.fill
    fill.solid()
    fill.fore_color.rgb = color


def box(slide, left, top, width, height, fill_color=SLATE, alpha=None):
    shape = slide.shapes.add_shape(
        1,  # MSO_SHAPE_TYPE.RECTANGLE
        left, top, width, height
    )
    shape.fill.solid()
    shape.fill.fore_color.rgb = fill_color
    shape.line.fill.background()
    return shape


def txt(slide, text, left, top, width, height,
        size=20, bold=False, color=WHITE, align=PP_ALIGN.LEFT,
        wrap=True, italic=False):
    txb = slide.shapes.add_textbox(left, top, width, height)
    tf  = txb.text_frame
    tf.word_wrap = wrap
    p   = tf.paragraphs[0]
    p.alignment = align
    run = p.add_run()
    run.text = text
    run.font.size  = Pt(size)
    run.font.bold  = bold
    run.font.color.rgb = color
    run.font.italic = italic
    return txb


def heading(slide, text, top=Inches(0.35), size=36):
    txt(slide, text,
        left=Inches(0.6), top=top,
        width=Inches(12), height=Inches(0.65),
        size=size, bold=True, color=TEAL)


def divider(slide, top=Inches(1.1)):
    ln = slide.shapes.add_shape(1,
        Inches(0.6), top, Inches(12.13), Pt(2))
    ln.fill.solid()
    ln.fill.fore_color.rgb = TEAL
    ln.line.fill.background()


def bullet_block(slide, items, left, top, width, height,
                 size=19, marker="▸", color=WHITE, spacing=None):
    txb = slide.shapes.add_textbox(left, top, width, height)
    tf  = txb.text_frame
    tf.word_wrap = True
    for i, item in enumerate(items):
        if i == 0:
            p = tf.paragraphs[0]
        else:
            p = tf.add_paragraph()
        if spacing:
            p.space_before = Pt(spacing)
        run = p.add_run()
        run.text = f"{marker}  {item}"
        run.font.size  = Pt(size)
        run.font.color.rgb = color


def label_val(slide, label, value, left, top, lw=Inches(2), vw=Inches(4.5), size=17):
    txt(slide, label, left, top, lw, Inches(0.4),
        size=size, bold=True, color=TEAL)
    txt(slide, value, left + lw, top, vw, Inches(0.4),
        size=size, color=OFFWHITE)


def slide_num(slide, n, total=13):
    txt(slide, f"{n} / {total}",
        left=Inches(12.2), top=Inches(7.1),
        width=Inches(1), height=Inches(0.35),
        size=11, color=MUTED, align=PP_ALIGN.RIGHT)


def code_box(slide, code_text, left, top, width, height, size=13):
    b = box(slide, left, top, width, height,
            fill_color=RGBColor(0x05, 0x10, 0x1A))
    txb = slide.shapes.add_textbox(
        left + Inches(0.2), top + Inches(0.15),
        width - Inches(0.4), height - Inches(0.3))
    tf = txb.text_frame
    tf.word_wrap = False
    for i, line in enumerate(code_text.strip().split("\n")):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        run = p.add_run()
        run.text = line
        run.font.size = Pt(size)
        run.font.color.rgb = RGBColor(0xA8, 0xFF, 0xC2)
        # crude syntax colour: lines starting with # are comments
        if line.strip().startswith("#"):
            run.font.color.rgb = MUTED
        elif line.strip().startswith("/"):
            run.font.color.rgb = AMBER


# ═══════════════════════════════════════════════════════════════════════════════
#  SLIDES
# ═══════════════════════════════════════════════════════════════════════════════

prs = new_prs()

# ── 1. TITLE ──────────────────────────────────────────────────────────────────
s = blank_slide(prs)
bg(s)

# Large title
txt(s, "TITAN",
    left=Inches(0.6), top=Inches(1.8),
    width=Inches(9), height=Inches(1.6),
    size=96, bold=True, color=TEAL)

txt(s, "Lab Data Management Platform",
    left=Inches(0.7), top=Inches(3.45),
    width=Inches(9), height=Inches(0.6),
    size=28, color=WHITE)

txt(s, "TJP Computational Group · UT Dallas",
    left=Inches(0.7), top=Inches(4.1),
    width=Inches(9), height=Inches(0.45),
    size=18, color=MUTED)

txt(s, "April 2026  ·  Architecture Review",
    left=Inches(0.7), top=Inches(4.55),
    width=Inches(9), height=Inches(0.45),
    size=16, color=MUTED, italic=True)

# Right-side accent bar
bar = box(s, Inches(11.6), Inches(0), Inches(1.73), H, fill_color=SLATE)

txt(s, "15 MIN\nDECISION\nBRIEF",
    left=Inches(11.65), top=Inches(3.1),
    width=Inches(1.6), height=Inches(1.4),
    size=13, bold=True, color=TEAL, align=PP_ALIGN.CENTER)


# ── 2. THE PROBLEM ────────────────────────────────────────────────────────────
s = blank_slide(prs)
bg(s)
heading(s, "The Problem")
divider(s)
slide_num(s, 2)

problems = [
    ("Data duplication",
     "Users copy FASTQs to personal directories. Same 200 GB run → 5 copies across the lab."),
    ("No metadata",
     "Data is findable only by path and memory. No way to query by tissue, assay, or QC status."),
    ("No provenance",
     "Can't answer: which reference genome? which pipeline version? which parameters?"),
    ("No lifecycle management",
     "Storage fills indefinitely. No distinction between active, warm, and archivable data."),
    ("Biological interpretations are lost",
     "Cell type labels, DE gene lists, spatial niches — live in notebooks. Lost when people leave."),
]

for i, (title, body) in enumerate(problems):
    top = Inches(1.3) + i * Inches(1.12)
    b = box(s, Inches(0.55), top, Inches(12.2), Inches(0.95),
            fill_color=SLATE)
    txt(s, title,
        left=Inches(0.85), top=top + Inches(0.08),
        width=Inches(3.2), height=Inches(0.38),
        size=16, bold=True, color=TEAL)
    txt(s, body,
        left=Inches(4.0), top=top + Inches(0.08),
        width=Inches(8.6), height=Inches(0.8),
        size=15, color=OFFWHITE)


# ── 3. WHAT WE ARE BUILDING ───────────────────────────────────────────────────
s = blank_slide(prs)
bg(s)
heading(s, "What We're Building")
divider(s)
slide_num(s, 3)

txt(s, "Titan is the data layer. Juno is the compute layer. They are separate systems.",
    left=Inches(0.6), top=Inches(1.25),
    width=Inches(12.1), height=Inches(0.45),
    size=18, color=OFFWHITE)

# Titan box
box(s, Inches(0.55), Inches(1.85), Inches(5.5), Inches(4.5), fill_color=SLATE)
txt(s, "TITAN  (new)",
    left=Inches(0.75), top=Inches(1.95),
    width=Inches(5), height=Inches(0.45),
    size=20, bold=True, color=TEAL)
bullet_block(s,
    ["Canonical filesystem  /store/",
     "PostgreSQL metadata database",
     "labdata CLI",
     "View generator  /views/",
     "Neo4j knowledge graph  (Phase 4)"],
    left=Inches(0.85), top=Inches(2.5),
    width=Inches(5.1), height=Inches(3.2),
    size=16, marker="◆", color=OFFWHITE)

# Arrow
txt(s, "mounts\n⟵  reads/writes  ⟶",
    left=Inches(6.25), top=Inches(3.5),
    width=Inches(1.0), height=Inches(0.9),
    size=12, color=MUTED, align=PP_ALIGN.CENTER)

# Juno box
box(s, Inches(7.45), Inches(1.85), Inches(5.35), Inches(4.5), fill_color=SLATE)
txt(s, "JUNO HPC  (existing)",
    left=Inches(7.65), top=Inches(1.95),
    width=Inches(5), height=Inches(0.45),
    size=20, bold=True, color=AMBER)
bullet_block(s,
    ["SLURM job scheduler",
     "Apptainer containers",
     "Hyperion Compute framework",
     "Nextflow pipelines",
     "/scratch/ ephemeral compute"],
    left=Inches(7.75), top=Inches(2.5),
    width=Inches(4.9), height=Inches(3.2),
    size=16, marker="◆", color=OFFWHITE)


# ── 4. FILESYSTEM LAYOUT ──────────────────────────────────────────────────────
s = blank_slide(prs)
bg(s)
heading(s, "Filesystem: The Store")
divider(s)
slide_num(s, 4)

txt(s, "ID-based canonical paths. Biology goes in the database, not the directory tree.",
    left=Inches(0.6), top=Inches(1.2),
    width=Inches(12.1), height=Inches(0.4),
    size=17, color=MUTED, italic=True)

code_box(s, """
/store/
  raw/
    {project_id}/{sample_id}/{library_id}/{run_id}/   ← read-only after ingest
  processed/
    {project_id}/{pipeline}/{version}/{sample_id}/    ← new version = new dir, never overwrite
    {project_id}/{pipeline}/{version}/_aggregate/     ← multi-sample outputs (MultiQC, merged matrices)
  references/
    {species}/{assembly}/{source}/{version}/
      PROVENANCE.yaml                                 ← URL, date, md5, modifications
  containers/
    singularity_cache/                                ← shared .sif files, one copy for all users

/views/                                               ← generated from DB, fully regenerable
  by_biology/{species}/{tissue}/{modality}/{project}  ← symlinks into /store/raw/
  by_project/{project_id}/raw/, processed/            ← project-centric view
""",
    left=Inches(0.55), top=Inches(1.7),
    width=Inches(12.2), height=Inches(5.45),
    size=14)


# ── 5. ID SCHEME ──────────────────────────────────────────────────────────────
s = blank_slide(prs)
bg(s)
heading(s, "Identity: How We Name Everything")
divider(s)
slide_num(s, 5)

txt(s, "Four entity types. Opaque IDs. No human-chosen names in paths — ever.",
    left=Inches(0.6), top=Inches(1.2),
    width=Inches(12), height=Inches(0.4),
    size=17, color=MUTED, italic=True)

# ID examples
id_rows = [
    ("PRJ-a4f2", "Project",          "Administrative unit, maps to a PI / funding source"),
    ("SMP-b7e9", "Biological Sample","The actual tissue / cell suspension / environmental sample"),
    ("LIB-c3d1", "Library",          "One assay type from one sample (scRNA-seq, Visium, WGS…)"),
    ("RUN-e8f4", "Sequencing Run",   "One sequencing run of one library; maps to a flowcell"),
]

for i, (id_, type_, desc) in enumerate(id_rows):
    top = Inches(1.75) + i * Inches(1.22)
    box(s, Inches(0.55), top, Inches(12.2), Inches(1.05), fill_color=SLATE)
    txt(s, id_,  Inches(0.75), top + Inches(0.12), Inches(1.6), Inches(0.45),
        size=22, bold=True, color=TEAL)
    txt(s, type_, Inches(2.5), top + Inches(0.12), Inches(2.4), Inches(0.45),
        size=18, bold=True, color=WHITE)
    txt(s, desc,  Inches(0.85), top + Inches(0.58), Inches(11.7), Inches(0.4),
        size=15, color=MUTED)

txt(s, "Generated by  labdata new-id  · 4-char random alphanumeric · never reused · never semantic",
    left=Inches(0.6), top=Inches(6.85),
    width=Inches(12), height=Inches(0.4),
    size=13, color=MUTED, italic=True, align=PP_ALIGN.CENTER)


# ── 6. BEFORE / AFTER ─────────────────────────────────────────────────────────
s = blank_slide(prs)
bg(s)
heading(s, "Before vs. After: No More Copying")
divider(s)
slide_num(s, 6)

# Before
box(s, Inches(0.55), Inches(1.3), Inches(5.85), Inches(5.9), fill_color=SLATE)
txt(s, "TODAY  ✗",
    left=Inches(0.75), top=Inches(1.42),
    width=Inches(5.4), height=Inches(0.42),
    size=18, bold=True, color=RED)
code_box(s, """# User A
cp /work/labshare/fastq/ ~/myproject/

# User B (same data)
cp /scratch/juno/user_a/fastq/ ~/bulkseq_jan/

# User C (same data again)
scp sequencer:/runs/H7LMT/ ~/data/

# 3 users × 200 GB = 600 GB of duplicates
# No metadata. No provenance. No QC status.
# When someone leaves → data is uninterpretable.
""",
    left=Inches(0.6), top=Inches(1.9),
    width=Inches(5.7), height=Inches(5.1), size=12)

# After
box(s, Inches(7.0), Inches(1.3), Inches(5.85), Inches(5.9), fill_color=SLATE)
txt(s, "WITH TITAN  ✓",
    left=Inches(7.2), top=Inches(1.42),
    width=Inches(5.4), height=Inches(0.42),
    size=18, bold=True, color=GREEN)
code_box(s, """# Admin ingests once
labdata import fastq \\
  --library LIB-c3d1 \\
  --path /incoming/H7LMT/

# All users query and run
labdata samplesheet \\
  --project PRJ-a4f2 \\
  --assay scrna-seq > ss.csv

# Nextflow reads directly from /store/raw/
# No copies. One source of truth.
# Full provenance in DB.
""",
    left=Inches(7.05), top=Inches(1.9),
    width=Inches(5.7), height=Inches(5.1), size=12)

txt(s, "→",
    left=Inches(6.3), top=Inches(3.9),
    width=Inches(0.6), height=Inches(0.6),
    size=28, bold=True, color=TEAL, align=PP_ALIGN.CENTER)


# ── 7. DATABASE ───────────────────────────────────────────────────────────────
s = blank_slide(prs)
bg(s)
heading(s, "Metadata Database: PostgreSQL")
divider(s)
slide_num(s, 7)

txt(s, "The database is the source of truth for what exists, where it is, and what was done to it.",
    left=Inches(0.6), top=Inches(1.2),
    width=Inches(12), height=Inches(0.4),
    size=17, color=MUTED, italic=True)

# Schema overview boxes
tables = [
    ("projects",           "PRJ-a4f2, PI, name, organism",              Inches(0.55),  Inches(1.75)),
    ("biological_samples", "SMP-, donor_id, Uberon tissue, condition",  Inches(0.55),  Inches(2.65)),
    ("libraries",          "LIB-, assay_type (EFO), protocol",          Inches(0.55),  Inches(3.55)),
    ("sequencing_runs",    "RUN-, flowcell, store_path, QC status",     Inches(0.55),  Inches(4.45)),
    ("pipeline_runs",      "UUID, pipeline+version, params hash, SLURM job", Inches(6.7), Inches(1.75)),
    ("output_files",       "store_path, file_type, checksum, is_aggregate", Inches(6.7), Inches(2.65)),
    ("annotations",        "cell type, gene program, spatial niche → ontology term", Inches(6.7), Inches(3.55)),
    ("reference_genomes",  "species/assembly/source/version, store_path, provenance", Inches(6.7), Inches(4.45)),
]

for name, desc, left, top in tables:
    box(s, left, top, Inches(6.0), Inches(0.75), fill_color=SLATE)
    txt(s, name, left + Inches(0.2), top + Inches(0.06),
        Inches(2.4), Inches(0.35), size=15, bold=True, color=TEAL)
    txt(s, desc, left + Inches(2.65), top + Inches(0.06),
        Inches(3.2), Inches(0.6), size=13, color=OFFWHITE)

txt(s, "Queries it enables:",
    left=Inches(0.6), top=Inches(5.5),
    width=Inches(3.5), height=Inches(0.35),
    size=15, bold=True, color=WHITE)
bullet_block(s,
    ["All scRNA-seq samples from human brain, QC passed",
     "Every pipeline run that used Cell Ranger < 8.0.0",
     "All output files derived from a specific FASTQ",
     "Which samples have both Visium and scRNA-seq data"],
    left=Inches(0.6), top=Inches(5.9),
    width=Inches(12.1), height=Inches(1.5),
    size=14, marker="→", color=OFFWHITE)


# ── 8. LABDATA CLI ────────────────────────────────────────────────────────────
s = blank_slide(prs)
bg(s)
heading(s, "The  labdata  CLI")
divider(s)
slide_num(s, 8)

txt(s, "Runs on Titan (admin) and Juno login nodes (users). The only way to interact with the store.",
    left=Inches(0.6), top=Inches(1.2),
    width=Inches(12), height=Inches(0.4),
    size=17, color=MUTED, italic=True)

cols = [
    ("Admin / Ingestion",
     ["labdata import project  --name ... --pi ...",
      "labdata import sample   --project PRJ-a4f2 ...",
      "labdata import library  --sample SMP-b7e9 --assay visium",
      "labdata import fastq    --library LIB-c3d1 --path /incoming/",
      "  → checksums, places in /store/raw/, locks read-only"],
     Inches(0.55)),
    ("User / Discovery",
     ["labdata find  --project PRJ-a4f2 --assay scrna-seq --qc passed",
      "labdata samplesheet  --project PRJ-a4f2 --assay visium",
      "  → generates samplesheet.csv for Nextflow",
      "labdata show  --sample SMP-b7e9",
      "labdata status  --project PRJ-a4f2"],
     Inches(6.7)),
]

for title, cmds, left in cols:
    box(s, left, Inches(1.7), Inches(6.0), Inches(4.0), fill_color=SLATE)
    txt(s, title,
        left + Inches(0.2), Inches(1.82),
        Inches(5.6), Inches(0.38),
        size=16, bold=True, color=TEAL)
    code_box(s, "\n".join(cmds),
        left + Inches(0.1), Inches(2.25),
        Inches(5.8), Inches(3.3), size=13)

# Bottom row
bottom_cmds = [
    ("Pipeline hook  (Nextflow onComplete)",
     "labdata register-run  --project PRJ-a4f2 --pipeline cellranger --version 8.0.0  --status completed  --trace-file trace.txt"),
    ("Semantic layer",
     "labdata annotate  --file <file_id>  --type cell_type  --label \"CD8+ TRM\"  --ontology CL:0000625"),
    ("Maintenance",
     "labdata rebuild-views  ·  labdata verify  ·  labdata qc-status --run RUN-e8f4 --set passed"),
]
for i, (label, cmd) in enumerate(bottom_cmds):
    top = Inches(5.85) + i * Inches(0.52)
    txt(s, label, Inches(0.6), top, Inches(2.9), Inches(0.4),
        size=13, bold=True, color=TEAL)
    txt(s, cmd, Inches(3.6), top, Inches(9.1), Inches(0.4),
        size=12, color=OFFWHITE)


# ── 9. NEXTFLOW INTEGRATION ───────────────────────────────────────────────────
s = blank_slide(prs)
bg(s)
heading(s, "Nextflow Integration")
divider(s)
slide_num(s, 9)

txt(s, "Every pipeline reads from /store/raw/, writes to /store/processed/, registers into the DB.",
    left=Inches(0.6), top=Inches(1.2),
    width=Inches(12), height=Inches(0.4),
    size=17, color=MUTED, italic=True)

# Flow diagram
steps = [
    ("1  tjp-launch",  "labdata samplesheet\ngenerates input CSV",   Inches(0.3)),
    ("2  SLURM submits", "Nextflow runs inside\nApptainer on Juno",   Inches(3.15)),
    ("3  publishDir",  "outputs go directly\nto /store/processed/",   Inches(6.0)),
    ("4  onComplete",  "labdata register-run\npopulates DB",          Inches(8.85)),
]

for label, sub, left in steps:
    box(s, left, Inches(1.85), Inches(2.65), Inches(1.55), fill_color=SLATE)
    txt(s, label, left+Inches(0.15), Inches(1.95),
        Inches(2.35), Inches(0.45), size=15, bold=True, color=TEAL)
    txt(s, sub, left+Inches(0.15), Inches(2.4),
        Inches(2.35), Inches(0.85), size=13, color=OFFWHITE)
    if left < Inches(8.85):
        txt(s, "→", left+Inches(2.7), Inches(2.45),
            Inches(0.4), Inches(0.5), size=22, bold=True, color=TEAL)

code_box(s, """# lab.config  (stored on Titan, inherited by ALL pipelines)
workDir    = "/scratch/juno/$USER/nxf_work/${params.project_id}"   # scratch only — ephemeral
singularity { enabled=true; runOptions="--bind /store,/scratch/juno" }
process    { executor="slurm"; cache="lenient"; cleanup=true }

# Every process
publishDir = [ path: "/store/processed/${params.project_id}/${pipeline}/${version}/${meta.id}",
               mode: "copy", overwrite: false ]

# After completion
workflow.onComplete {
    ["labdata","register-run","--project-id",params.project_id,
     "--pipeline",workflow.manifest.name,"--version",workflow.manifest.version,
     "--status", workflow.success ? "completed":"failed",
     "--trace-file","${workflow.launchDir}/trace.txt"].execute().waitFor()
}""",
    left=Inches(0.55), top=Inches(3.6),
    width=Inches(12.2), height=Inches(3.65), size=12)


# ── 10. SEMANTIC LAYER ────────────────────────────────────────────────────────
s = blank_slide(prs)
bg(s)
heading(s, "The Semantic Layer: Capturing Biological Meaning")
divider(s)
slide_num(s, 10)

txt(s, "The most valuable output of the lab — biological interpretations — is currently lost when people leave.",
    left=Inches(0.6), top=Inches(1.2),
    width=Inches(12), height=Inches(0.4),
    size=17, color=MUTED, italic=True)

# Four levels
levels = [
    ("Phase 1–2", "Controlled vocabulary",
     "Structured fields for organism, tissue, assay using CL / Uberon / EFO / NCBITaxon ontology IDs.",
     GREEN),
    ("Phase 2–3", "Ontology hierarchies",
     "Query 'all T cells' and get CD4+, CD8+, γδ, NKT automatically via the Cell Ontology IS-A tree.",
     GREEN),
    ("Phase 3",   "Annotation entities",
     "Cell type labels, DE programs, spatial niches, trajectories stored as first-class DB records with provenance — who, when, what evidence.",
     AMBER),
    ("Phase 4",   "Neo4j knowledge graph",
     "Cross-modal links: same donor across assays, gene programs → GO terms, cell types → clinical ontologies. Cypher queries.",
     AMBER),
]

for i, (phase, title, body, col) in enumerate(levels):
    top = Inches(1.75) + i * Inches(1.3)
    box(s, Inches(0.55), top, Inches(12.2), Inches(1.15), fill_color=SLATE)
    box(s, Inches(0.55), top, Inches(0.12), Inches(1.15), fill_color=col)
    txt(s, phase, Inches(0.8),  top+Inches(0.08), Inches(1.3), Inches(0.38),
        size=12, bold=True, color=col)
    txt(s, title, Inches(2.2),  top+Inches(0.08), Inches(2.8), Inches(0.38),
        size=16, bold=True, color=WHITE)
    txt(s, body,  Inches(0.8),  top+Inches(0.55), Inches(11.7), Inches(0.52),
        size=14, color=OFFWHITE)

txt(s, "★  Phases 1–3 live in PostgreSQL.  Phase 4 adds Neo4j.  No RDF / triple stores — Cypher is enough.",
    left=Inches(0.6), top=Inches(7.1),
    width=Inches(12), height=Inches(0.3),
    size=12, color=MUTED, italic=True, align=PP_ALIGN.CENTER)


# ── 11. BUILD PHASES ──────────────────────────────────────────────────────────
s = blank_slide(prs)
bg(s)
heading(s, "Build Phases")
divider(s)
slide_num(s, 11)

phases = [
    ("Phase 1", "Foundation",
     ["Provision Titan hardware + OS",
      "Deploy /store/ filesystem layout",
      "Stand up PostgreSQL, apply schema",
      "Build core labdata CLI  (import, find, samplesheet, new-id)",
      "Mount Titan on Juno; add /store/ to Apptainer bind mounts"],
     GREEN),
    ("Phase 2", "Ingest and Run",
     ["Import existing data into /store/raw/ via labdata import fastq",
      "Update Hyperion Compute SLURM templates  (bind mount, drop rsync stage-out)",
      "Wire Nextflow publishDir → /store/processed/",
      "Add workflow.onComplete → labdata register-run to all pipelines",
      "Ship lab.config on Titan; reference from all pipelines"],
     GREEN),
    ("Phase 3", "Views and Lifecycle",
     ["labdata rebuild-views  (cron daemon on Titan)",
      "labdata verify  (weekly checksum audit)",
      "Work directory auto-purge cron on Juno  (14-day TTL)",
      "Populate PROVENANCE.yaml for all reference data",
      "Implement archive tier policy (cold storage after 90 days)"],
     AMBER),
    ("Phase 4", "Semantic Layer",
     ["Ontology tables: CL, Uberon, NCBITaxon, EFO hierarchies",
      "labdata annotate CLI",
      "Deploy Neo4j; mirror relational data as property graph",
      "Build interpretive annotation workflows for scRNA-seq, spatial, DE"],
     AMBER),
]

for i, (phase, title, bullets, col) in enumerate(phases):
    col_left = Inches(0.3) + (i % 2) * Inches(6.55)
    row_top  = Inches(1.3)  + (i // 2) * Inches(3.0)
    box(s, col_left, row_top, Inches(6.3), Inches(2.75), fill_color=SLATE)
    box(s, col_left, row_top, Inches(6.3), Inches(0.08), fill_color=col)
    txt(s, f"{phase}  ·  {title}",
        col_left+Inches(0.2), row_top+Inches(0.15),
        Inches(5.9), Inches(0.45),
        size=16, bold=True, color=col)
    bullet_block(s, bullets,
        col_left+Inches(0.2), row_top+Inches(0.65),
        Inches(5.9), Inches(2.0),
        size=13, marker="·", color=OFFWHITE, spacing=3)


# ── 12. DECISIONS NEEDED ──────────────────────────────────────────────────────
s = blank_slide(prs)
bg(s)
heading(s, "Decisions Needed — Today")
divider(s)
slide_num(s, 12)

txt(s, "Phase 1 cannot start until these are resolved. Everything else is already decided.",
    left=Inches(0.6), top=Inches(1.2),
    width=Inches(12), height=Inches(0.4),
    size=17, color=RED, italic=True)

decisions = [
    ("Titan hardware",
     "What server / NAS?",
     "Determines storage capacity, expansion path, and reliability model."),
    ("Filesystem export",
     "NFS  vs.  BeeGFS / Lustre",
     "NFS = simple. BeeGFS = better parallel I/O for HPC. Choose based on network and workload."),
    ("Network to Juno",
     "1GbE / 10GbE / 25GbE / InfiniBand",
     "Sets throughput ceiling. 20 SLURM jobs reading BAMs simultaneously needs ≥ 10GbE."),
    ("PostgreSQL hosting",
     "On Titan  vs.  separate DB server",
     "On Titan is simplest. Separate server needed only if HA / DR is a hard requirement."),
    ("Auth model",
     "Standalone  vs.  sync with Juno LDAP/AD",
     "LDAP sync means one user identity across both systems. Standalone = separate management."),
    ("Phase 1 owner",
     "Who builds and administers Titan?",
     "Single person or shared. Determines how much operational complexity is acceptable."),
]

for i, (title, options, implication) in enumerate(decisions):
    top = Inches(1.75) + i * Inches(0.91)
    box(s, Inches(0.55), top, Inches(12.2), Inches(0.82), fill_color=SLATE)
    txt(s, title,    Inches(0.75), top+Inches(0.07), Inches(2.3), Inches(0.35),
        size=15, bold=True, color=TEAL)
    txt(s, options,  Inches(3.15), top+Inches(0.07), Inches(2.6), Inches(0.35),
        size=15, bold=True, color=AMBER)
    txt(s, implication, Inches(0.75), top+Inches(0.46), Inches(11.7), Inches(0.3),
        size=13, color=MUTED)


# ── 13. SUCCESS CRITERIA ──────────────────────────────────────────────────────
s = blank_slide(prs)
bg(s)
heading(s, "What Success Looks Like")
divider(s)
slide_num(s, 13)

criteria = [
    ("One copy",
     "Every FASTQ the lab produces has exactly one copy in /store/raw/, read-only after ingest."),
    ("Full traceability",
     "Any output file traces back to: inputs, pipeline version, parameters, container, reference genome, and who ran it."),
    ("Queryable",
     "Any lab member finds data by biology — species, tissue, assay, QC status — without knowing filesystem paths."),
    ("Safe reprocessing",
     "Running a new pipeline version creates a parallel directory. Old results are never overwritten."),
    ("Day-one productivity",
     "A new lab member runs labdata samplesheet and submits a pipeline without learning directory conventions."),
    ("Zero data loss on departure",
     "When someone leaves, their projects, samples, annotations, and interpretations remain in the database."),
]

for i, (title, body) in enumerate(criteria):
    top = Inches(1.35) + i * Inches(0.99)
    box(s, Inches(0.55), top, Inches(12.2), Inches(0.87), fill_color=SLATE)
    box(s, Inches(0.55), top, Inches(0.12), Inches(0.87),
        fill_color=GREEN)
    txt(s, title, Inches(0.85), top+Inches(0.08),
        Inches(2.3), Inches(0.38), size=15, bold=True, color=WHITE)
    txt(s, body, Inches(3.3), top+Inches(0.08),
        Inches(9.3), Inches(0.68), size=14, color=OFFWHITE)

txt(s, "Full spec: /mnt/c/users/mwild/firebase2/titan1/ARCHITECTURE.md",
    left=Inches(0.6), top=Inches(7.1),
    width=Inches(12), height=Inches(0.3),
    size=12, color=MUTED, italic=True, align=PP_ALIGN.CENTER)


# ── SAVE ─────────────────────────────────────────────────────────────────────
out = "/mnt/c/users/mwild/firebase2/titan1/titan_deck.pptx"
prs.save(out)
print(f"Saved → {out}")
print(f"Slides: {len(prs.slides)}")

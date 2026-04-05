# Ontologies and Controlled Vocabularies

This document covers the biological ontologies used in Titan's semantic layer —
what they are, why they matter, how they connect, and how they are adopted across
the build phases.

---

## What an Ontology Actually Is

A controlled vocabulary with structure. Not just a list of terms, but a directed
acyclic graph where every term has:

- A stable, permanent ID (e.g. `CL:0000625`)
- A human-readable label (`CD8-positive, alpha-beta T cell`)
- Relationships to other terms (`is_a`, `part_of`, `has_part`, `capable_of`)
- Synonyms, definitions, cross-references

The relationships are what make ontologies powerful. A flat controlled vocabulary
can tell you whether two people used the same term. An ontology can tell you
whether one term is a subtype of another — enabling queries that flat vocabularies
cannot answer.

---

## The OBO Foundry

All of the ontologies described here are part of the **OBO Foundry** — a
coordinated effort to build interoperable biological ontologies using shared
design principles. OBO ontologies:

- Use the same relationship vocabulary (RO — see below)
- Cross-reference each other formally
- Are versioned, machine-readable, and freely available
- Are maintained by active curation communities

This interoperability is what makes cross-ontology graph traversal possible.

---

## Core Ontologies

### Gene Ontology (GO)

The oldest and most widely used biological ontology. Describes what genes and
gene products **do**, not what they are. Three orthogonal branches:

- **Biological Process (BP)** — what pathway or process:
  `GO:0034340` interferon-beta response, `GO:0006955` immune response
- **Molecular Function (MF)** — what the protein does biochemically:
  `GO:0003700` DNA-binding transcription factor activity
- **Cellular Component (CC)** — where it acts:
  `GO:0005886` plasma membrane, `GO:0005634` nucleus

Every gene in a counts matrix has GO annotations. GSEA, fgsea, and clusterProfiler
all query GO. The hierarchy means enrichment at `GO:0006955 immune response`
implies enrichment across all its children — T cell activation, B cell activation,
cytokine production, etc.

**How it connects:** GO terms annotate gene products. When a differentially
expressed gene set is interpreted as "interferon response," that interpretation
links the result to `GO:0034340`. That link belongs in the `annotations` table as
a first-class record.

---

### Cell Ontology (CL)

Defines cell types across all organisms. Maintained by the OBO Foundry and
actively curated in collaboration with the Human Cell Atlas. Example hierarchy:

```
CL:0000000  cell
  └── CL:0000548  animal cell
        └── CL:0000842  mononuclear cell
              └── CL:0000738  leukocyte
                    └── CL:0000542  lymphocyte
                          └── CL:0000084  T cell
                                ├── CL:0000624  CD4+ T cell
                                └── CL:0000625  CD8+ alpha-beta T cell
                                      └── CL:0001202  CD8+ TRM
```

The `is_a` hierarchy enables "give me all samples with any T cell annotation"
without enumerating every subtype. CL also uses `has_marker` relationships linking
cell types to their canonical marker genes — formally connecting CL to gene
identifiers.

CL cross-references Uberon (cell types are found in tissues), GO (cell types are
capable of certain processes), and PRO/UniProt (cell types express certain
proteins).

**Why it matters for this lab:** every scRNA-seq, Visium, and Xenium run produces
cell type annotations. Without CL, "CD8 T cell," "CD8+ T," and "cytotoxic T
lymphocyte" are three different strings that will never be reconciled across
projects. With CL, they all resolve to `CL:0000625`.

---

### Uberon

A multi-species anatomy ontology covering tissues, organs, body parts, and
developmental structures. Cross-species by design — the same term covers human,
mouse, zebrafish, etc. because it describes the abstract anatomical structure,
not the species-specific instance.

```
UBERON:0000062  organ
  └── UBERON:0000955  brain
        └── UBERON:0001851  cerebral cortex
              └── UBERON:0005396  prefrontal cortex
                    └── UBERON:0006101  dorsolateral prefrontal cortex
```

Also covers developmental stages, cell layers, and anatomical systems. For spatial
transcriptomics — where data is literally mapped onto anatomy — Uberon terms are
the natural annotation vocabulary.

Uberon cross-references CL (`cerebral cortex` `has_part` `neuron CL:0000540`),
MeSH (PubMed), FMA (Foundational Model of Anatomy), and MA (Mouse Anatomy). A
Uberon-annotated sample is automatically connected to the broader biomedical
literature.

---

### NCBITaxon

The NCBI taxonomy database represented as an ontology. Covers all sequenced
organisms with their full phylogenetic hierarchy:

```
NCBITaxon:1       root
  └── NCBITaxon:131567  cellular organisms
        └── NCBITaxon:2759  Eukaryota
              └── NCBITaxon:9606  Homo sapiens
        └── NCBITaxon:10239  Viruses
              └── NCBITaxon:11234  Mononegavirales
                    └── NCBITaxon:11270  Paramyxoviridae
```

For virome work this is non-optional. "All herpesviruses in the dataset" is a
trivial query against the NCBITaxon hierarchy. Without it, virus names are a
manual list that will be incomplete and inconsistently formatted.

Every other ontology uses NCBITaxon to scope its terms. CL:0000625 is valid for
`NCBITaxon:9606`. Uberon terms are cross-species but link to species-specific
anatomy ontologies (MA for mouse, ZFA for zebrafish) via NCBITaxon scoping.

---

### EFO (Experimental Factor Ontology)

Maintained by EMBL-EBI. Covers experimental variables, assay types, technologies,
and disease/phenotype terms relevant to functional genomics. It deliberately
imports and reuses terms from other ontologies (OBI, CL, Uberon, MONDO) to serve
as a practical hub for annotating experiments.

```
EFO:0002772  assay
  └── EFO:0008913  single-cell RNA sequencing
        ├── EFO:0009899  10x 3' v3
        ├── EFO:0009900  10x 5' v2
        └── EFO:0010961  Visium Spatial Gene Expression
```

EFO is what ArrayExpress, GEO, and the HCA use for experiment metadata.
Annotating libraries with EFO terms makes the data immediately compatible with
those databases for deposition or federation.

EFO is the integrating ontology for the experimental layer. It imports CL for
cell types, Uberon for tissues, MONDO for diseases, OBI for protocols, and
NCBITaxon for organisms — making it the natural vocabulary for the `libraries`
table's `assay_type` field.

---

## Additional Ontologies

### OBI (Ontology for Biomedical Investigations)

Covers experimental processes, instruments, protocols, and roles. More granular
than EFO for the process itself: `OBI:0000070` assay, `OBI:0000626` DNA
sequencing, `OBI:0002117` whole genome sequencing. Where EFO describes *what
kind* of experiment, OBI describes *how* it was performed. Relevant for formally
modelling library preparation protocols.

### MONDO (Monarch Disease Ontology)

The current best-practice disease ontology, integrating OMIM, Orphanet, DOID,
and MeSH disease terms under a unified hierarchy. Relevant when donors have
clinical diagnoses — neurological disease, autoimmune conditions, etc. MONDO
terms go on the `biological_samples` record.

### HPO (Human Phenotype Ontology)

Clinical phenotypes at finer granularity than MONDO. Where MONDO says
`MONDO:0005560 Alzheimer disease`, HPO describes specific features:
`HP:0002354 memory impairment`, `HP:0000726 dementia`. Useful when samples have
clinical phenotype data beyond diagnosis.

### PRO (Protein Ontology)

Covers proteins and protein complexes including post-translational modifications
and specific isoforms. Most relevant for proteomics or CITE-seq, where antibody
targets need to be formally linked to protein identities distinct from their gene
names.

### RO (Relation Ontology)

Not a biological ontology but the shared vocabulary of relationships used by all
OBO ontologies: `is_a`, `part_of`, `has_part`, `regulates`, `capable_of`,
`located_in`. RO is what makes OBO ontologies interoperable — they all use the
same relationship types, enabling cross-ontology reasoning.

---

## How They All Connect

```
         NCBITaxon
         (organism)
              ↕  scopes
    Uberon ←──────────→ CL
   (tissue)   part_of   (cell type)
     ↕ found_in          ↕ capable_of
    EFO                  GO
 (assay type)        (gene function)
     ↕ used_in           ↕ annotates
    OBI               Gene / Protein
  (protocol)              ↕
                         PRO
                      (protein)

Disease context:
  MONDO → HPO → Uberon / CL
```

A single biological sample can be annotated with:

- `NCBITaxon:9606` — human
- `UBERON:0001851` — cerebral cortex
- `EFO:0010961` — Visium assay
- `MONDO:0005560` — Alzheimer disease (if applicable)

A cell type annotation within that sample links to:

- `CL:0000625` — CD8+ T cell
- `GO:0034340` — interferon response (from DE analysis)
- `GO:0006915` — apoptotic process (if relevant)

Because all these ontologies cross-reference each other through RO relationships,
a graph database query can traverse from "what tissues contain CD8+ T cells in
our datasets" to "what GO processes are enriched in those cells" to "which donors
have the relevant disease" — all in a single Cypher traversal. That is the full
semantic layer working.

---

## Adoption Across Build Phases

You do not need all of these on day one. The sequence matches the build phases:

**Phase 1–2 — Controlled strings**
Use plain labels (`"scrna-seq"`, `"homo sapiens"`, `"cortex"`) enforced by the
database as an ENUM or foreign key into a `controlled_vocabulary` table. No
ontology machinery yet — just prevent free text.

**Phase 3 — Ontology IDs**
Add ID columns (`tissue_uberon`, `assay_efo`, `organism_taxon`) alongside the
labels and populate them. Import the CL, Uberon, NCBITaxon, and EFO term tables
so foreign keys validate against real terms. The label stays for human
readability; the ID is the stable machine-readable anchor.

**Phase 4 — Hierarchy edges**
Import the `is_a` and `part_of` relationship edges into Neo4j. Now subsumption
queries work — "all T cells" resolves via the CL hierarchy automatically. Connect
annotations to GO terms. Add MONDO where samples have clinical diagnoses. This is
when the full graph becomes queryable across modalities.

---

## Technical Notes

**Downloads:** The OBO Foundry provides machine-readable downloads of all
ontologies in OWL (`.owl`) and OBO (`.obo`) format at `obofoundry.org`.

**Parsing:** The `pronto` Python library parses both formats cleanly. Loading a
full ontology hierarchy into PostgreSQL or Neo4j is a one-time ETL job, not
ongoing maintenance.

**Versioning:** Ontologies release new versions regularly. Pin to a specific
release when loading into the DB and record the version in the `ontology_terms`
table. Update deliberately, not automatically — term IDs are stable across
versions but hierarchies change.

**Validation:** The `assay_label` and `tissue_uberon` columns in the schema use
foreign keys into the `ontology_terms` table. Invalid terms are rejected at insert
time, not discovered later during analysis.

---

## Lab-Specific Assay Label → EFO Mapping

| assay_label     | EFO term                | EFO ID         |
|-----------------|-------------------------|----------------|
| bulk-rnaseq     | RNA sequencing          | EFO:0008896    |
| scrna-seq       | single-cell RNA seq     | EFO:0008913    |
| visium          | Visium Spatial GEX      | EFO:0010961    |
| xenium          | Xenium In Situ          | EFO:0022858    |
| virome          | metagenome sequencing   | EFO:0002640    |
| long-read-rnaseq| long read RNA seq       | EFO:0030005    |
| wgs             | whole genome sequencing | EFO:0002552    |
| snrnaseq        | single-nucleus RNA seq  | EFO:0009747    |
| snatacseq       | single-nucleus ATAC seq | EFO:0010891    |

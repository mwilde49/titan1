# Titan: Genomics Data Management Platform
## Architectural Planning Report

**Version:** 0.1.0-draft
**Date:** 2026-04-01
**Author:** TJP Computational Group, UT Dallas
**Status:** Design specification -- pre-implementation

---

## Table of Contents

1. [Executive Summary](#1-executive-summary)
2. [Design Principles](#2-design-principles)
3. [System Architecture Overview](#3-system-architecture-overview)
4. [Titan Platform: Components and Responsibilities](#4-titan-platform-components-and-responsibilities)
5. [Filesystem Design](#5-filesystem-design)
6. [Identity and Naming System](#6-identity-and-naming-system)
7. [PostgreSQL Schema](#7-postgresql-schema)
8. [Ontology and Controlled Vocabulary Strategy](#8-ontology-and-controlled-vocabulary-strategy)
9. [The labdata CLI: Complete Specification](#9-the-labdata-cli-complete-specification)
10. [Data Flows](#10-data-flows)
11. [Nextflow Integration Architecture](#11-nextflow-integration-architecture)
12. [Hyperion Compute Integration](#12-hyperion-compute-integration)
13. [Semantic Layer Architecture](#13-semantic-layer-architecture)
14. [Reference Data Management](#14-reference-data-management)
15. [Data Lifecycle and Storage Tiers](#15-data-lifecycle-and-storage-tiers)
16. [Security and Access Control](#16-security-and-access-control)
17. [Build Sequence and Dependencies](#17-build-sequence-and-dependencies)
18. [Open Decisions](#18-open-decisions)
19. [Failure Modes and Mitigations](#19-failure-modes-and-mitigations)
20. [Appendix A: Controlled Vocabulary Reference](#appendix-a-controlled-vocabulary-reference)
21. [Appendix B: File Naming Conventions](#appendix-b-file-naming-conventions)

---

## 1. Executive Summary

### What Titan Is

Titan is a data management platform for the TJP genomics research group at UT Dallas. It is the canonical storage and metadata system for all sequencing data produced by the lab -- raw reads, processed outputs, reference genomes, and the biological interpretations derived from them. Titan provides a structured filesystem, a relational metadata database, a command-line interface for data operations, and (in later phases) a knowledge graph for cross-modal biological reasoning.

Titan is not a compute platform. It does not run pipelines, schedule jobs, or manage containers. Those responsibilities belong to Juno, the lab's existing HPC cluster running SLURM. Titan and Juno form a two-system architecture: Titan owns data, Juno owns compute. Juno mounts Titan's filesystem over the network, reads inputs from it, writes outputs to it, and registers metadata into Titan's database upon pipeline completion.

### Why Titan Is Being Built

The TJP group currently has no data management system. The consequences are concrete and accumulating:

**Data duplication.** When a user needs FASTQs for analysis, they copy them to their personal `/work/$USER/` directory. Three users working on the same project produce three copies of the same FASTQ set. With a single 10x Chromium run producing 50-200 GB of raw data and the lab running multiple assay types (bulk RNA-seq, scRNA-seq, Visium spatial, Xenium in situ, virome, long-read RNA-seq), this duplication consumes storage at a rate proportional to headcount rather than data production.

**No metadata.** Data is locatable only by path convention and human memory. There is no way to answer "show me all Visium samples from human dorsal root ganglia processed with Space Ranger 3.1" without manually inspecting directory trees or asking the person who ran the pipeline. When people leave the lab, their knowledge of where data lives and what it represents leaves with them.

**No provenance.** The existing Hyperion Compute framework generates a `manifest.json` per run that records the git commit, container checksum, SLURM job ID, and input/output paths. This is better than nothing, but the manifests are disconnected files scattered across `/work/$USER/pipelines/` directories. There is no system that can answer "which reference genome version was used to process sample X" or "has this sample been reprocessed since the pipeline bug was fixed in commit abc123."

**No lifecycle management.** Data accumulates indefinitely. There is no policy for archiving old runs, no distinction between hot and cold data, no mechanism for reclaiming storage from superseded processing outputs.

**No semantic layer.** Biological interpretations -- cell type annotations, differentially expressed gene lists, spatial niche definitions, trajectory analyses -- exist only in individual researchers' Jupyter notebooks and manuscript drafts. These interpretations are the highest-value intellectual output of the lab, yet they are the least systematically managed.

### What Success Looks Like

Titan succeeds when the following conditions hold:

1. **Every FASTQ the lab produces or receives has exactly one canonical copy**, stored in a predictable location under `/store/raw/`, with read-only permissions after ingestion.

2. **Every pipeline run is traceable** from output back to inputs, pipeline version, parameters, container, reference genome, and the human who launched it.

3. **Any lab member can find data by biological query** -- by species, tissue, assay type, project, sample -- without knowing filesystem paths, using `labdata find`.

4. **Reprocessing is safe.** Running a new pipeline version creates a parallel output directory, never overwriting previous results. The database tracks which pipeline versions have been applied to which samples.

5. **A new lab member can become productive within one day**, using `labdata` commands and generated samplesheets rather than learning the lab's directory conventions by oral tradition.

6. **When someone leaves the lab, zero data or metadata is lost.** Their projects, samples, annotations, and interpretations persist in the database. Their processing outputs remain in the canonical filesystem.

---

## 2. Design Principles

These are the non-negotiable constraints that govern every design decision in Titan. They are ordered by priority -- when principles conflict, higher-numbered principles yield to lower-numbered ones.

### Principle 1: Single Source of Truth

**Statement:** Every piece of data -- raw sequencing reads, processed outputs, reference genomes -- exists in exactly one canonical location on Titan's filesystem. All other copies are derived, temporary, or explicitly managed as lifecycle transitions.

**Rationale:** The core problem Titan solves is data fragmentation. In the current system, the same FASTQ set may exist in `/scratch/juno/$USER/`, `/work/$USER/pipelines/cellranger/runs/2026-03-15/inputs/`, and `/work/$COLLEAGUE/my_project/fastqs/`. None of these locations is authoritative. Nobody knows which copy is complete, which has been modified, or which can safely be deleted.

The single-source-of-truth principle eliminates this class of problem by making the question "where is the data?" trivially answerable: it is in `/store/`. Juno compute nodes read inputs directly from `/store/raw/` over the network mount. Pipeline outputs are written directly to `/store/processed/`. There is no "copy to my directory" step.

**Operational implication:** Users never `cp` or `rsync` data out of `/store/` for routine work. Pipelines read from and write to `/store/` directly via NFS/SMB mount. The only legitimate copy is the archive tier (Section 15).

### Principle 2: Immutable Raw Data

**Statement:** Once a FASTQ file (or other raw instrument output) is ingested into `/store/raw/`, its content never changes. Files are set to read-only (mode 0440) after ingestion. The directory structure is set to read-only plus execute for traversal (mode 0550). Deletion requires administrative privilege and a documented reason recorded in the database.

**Rationale:** Raw sequencing data is the irreplaceable foundation of all downstream analysis. If a FASTQ is corrupted, silently truncated, or accidentally deleted, every analysis derived from it becomes suspect, and there is no way to recover. This is not a theoretical concern -- `rsync` with wrong flags, accidental `rm -rf`, or filesystem corruption can destroy data silently.

Immutability provides two guarantees. First, data integrity: a FASTQ that was correct at ingestion remains correct indefinitely. Second, reproducibility: any pipeline can be re-run against the original inputs with confidence that those inputs have not changed.

**Operational implication:** The `labdata import fastq` command handles the permission lockdown as its final step. The ingestion process computes and stores checksums (MD5 and SHA-256) before setting permissions. Any subsequent checksum mismatch triggers an alert. Re-ingestion of the same data (e.g., from a backup) is detected by checksum match and rejected as a duplicate.

### Principle 3: Filesystem Encodes Physical Reality; Metadata Layer Encodes Biological Relationships

**Statement:** The directory hierarchy under `/store/` reflects the physical and administrative structure of data production: which project funded it, which sample it came from, which library preparation was performed, which sequencing run produced the files. Biological relationships -- this sample is human DRG tissue, this library used 10x Chromium 3' v3 chemistry, this sample came from a diabetic patient -- are stored in the PostgreSQL database and exposed through the `/views/` layer.

**Rationale:** Filesystem paths are inflexible. You can organize files by one hierarchy: either by project or by tissue or by species, but not all three simultaneously. If you embed biological information in directory names (e.g., `/data/human/drg/visium/`), you must choose one taxonomic axis and sacrifice all others. You also create a maintenance nightmare when classifications change (a sample initially annotated as "control" turns out to be "diabetic").

By keeping the filesystem hierarchy opaque (ID-based), Titan avoids encoding any single biological interpretation into the path structure. The metadata database can represent arbitrary many-to-many relationships (a sample belongs to multiple projects; a tissue has multiple cell types; an assay type spans multiple modalities). The `/views/` symlink tree materializes any subset of these relationships as navigable directory structures, regenerable at any time from the database.

**Operational implication:** A researcher looking for "all Visium data from human DRG" does not browse `/store/raw/` (which is organized by opaque IDs). They use `labdata find --species human --tissue DRG --assay visium` or browse `/views/by_biology/homo_sapiens/dorsal_root_ganglion/visium/`.

### Principle 4: Nextflow as the Universal Pipeline Wrapper

**Statement:** All pipelines -- including those that currently run as monolithic SLURM scripts (Cell Ranger, Space Ranger, Xenium Ranger) -- will eventually be wrapped in Nextflow workflows. This provides a uniform interface for job execution, logging, resource management, and Titan integration.

**Rationale:** The current Hyperion Compute system has per-pipeline SLURM templates that duplicate significant boilerplate: pre-flight checks, bind mount setup, stage-out rsync, manifest generation. The virome pipeline already uses Nextflow with DSL2, per-process containers, and structured resource profiles -- a pattern that is strictly superior to the monolithic SLURM approach.

Nextflow provides: (a) automatic work directory management on scratch, (b) `publishDir` for writing outputs to canonical locations, (c) `workflow.onComplete` hooks for database registration, (d) native Apptainer integration, (e) resume capability from intermediate checkpoints, (f) execution trace/timeline/DAG reports for provenance.

**Operational implication:** During the migration period (Phases 1-2), existing SLURM templates continue to work with minor modifications to stage-out paths. New pipelines are written in Nextflow from day one. Existing pipelines are wrapped in Nextflow as they are next modified. The Nextflow lab config at `/store/config/nextflow/lab.config` standardizes resource profiles, publishDir patterns, and Titan integration hooks.

### Principle 5: Pipeline Version in the Processed Path

**Statement:** Processed output paths include the pipeline name and version: `/store/processed/{project_id}/{pipeline}/{version}/{sample_id}/`. Reprocessing with a new pipeline version creates a new directory tree alongside the old one.

**Rationale:** In the current system, reprocessing a sample overwrites the previous output. This makes it impossible to compare results across pipeline versions, to determine whether a biological finding is robust to pipeline changes, or to revert to a previous processing state.

Version-in-path means that `/store/processed/PRJ-a4f2/cellranger/10.0.0/SMP-b7e9/` and `/store/processed/PRJ-a4f2/cellranger/9.0.1/SMP-b7e9/` coexist. The database tracks which version is "current" for each sample, and the view layer can symlink to whichever version is preferred. Old versions can be archived to cold storage without losing the ability to reference them.

**Operational implication:** Disk usage grows with reprocessing. This is intentional. Storage is cheaper than re-running pipelines, and much cheaper than discovering that a year-old figure in a submitted manuscript cannot be reproduced because the pipeline output was overwritten. Lifecycle management (Section 15) handles the eventual archival of superseded versions.

### Principle 6: Views Are Materialized Metadata

**Statement:** The `/views/` directory tree is generated from database queries. It contains only symlinks pointing into `/store/`. It is never the authoritative location of any data. It can be deleted and regenerated at any time without data loss.

**Rationale:** Views solve the discoverability problem without compromising the single-source-of-truth principle. A researcher can browse `/views/by_biology/homo_sapiens/dorsal_root_ganglion/` like a normal directory tree, but every file they find is actually a symlink to its canonical location in `/store/`. This means:

- Multiple organizational schemes can coexist (by biology, by project, by date, by PI)
- When metadata is corrected (a tissue annotation is updated), the views regenerate to reflect the correction
- No data moves when organizational schemes change
- Views provide a human-readable interface to the opaque ID-based filesystem

**Operational implication:** `labdata rebuild-views` regenerates the entire `/views/` tree. A cron job or file-system watcher runs this periodically. Users are trained to understand that paths under `/views/` are symlinks and should not be used in pipeline configs (use `/store/` paths instead, obtained via `labdata find --path`).

### Principle 7: Biological Interpretations Are First-Class Entities

**Statement:** Cell type annotations, differentially expressed gene sets, spatial niche definitions, trajectory orderings, and other biological interpretations are stored as structured Annotation entities in the database, not as free-form notes or ephemeral notebook outputs.

**Rationale:** The highest-value output of a genomics lab is not data -- it is interpretation. A list of FASTQs has no scientific value. A cell type annotation of a single-cell dataset does. Yet in most labs, interpretations are the least systematically managed data type: they live in individual notebooks, are described in methods sections of papers, and are lost when people graduate.

By giving interpretations a formal schema (who annotated, when, using which tool and parameters, on which dataset version), Titan makes them queryable, versionable, and attributable. This is the foundation for the later knowledge graph (Phase 4) that connects interpretations across datasets.

**Operational implication:** `labdata annotate` stores structured annotation records. Each annotation references a specific pipeline output version, a specific tool/method, and a specific user. Annotations are versioned -- updating a cell type annotation creates a new version, not an overwrite.

---

## 3. System Architecture Overview

### The Two-System Model

```
+========================================================================+
|                        TITAN (Data Platform)                            |
|                                                                         |
|  +------------------+  +------------------+  +---------------------+    |
|  |  /store/         |  |  PostgreSQL      |  |  labdata CLI        |    |
|  |  Canonical       |  |  Metadata DB     |  |  (admin commands)   |    |
|  |  Filesystem      |  |                  |  |                     |    |
|  |  - raw/          |  |  - projects      |  |  - import           |    |
|  |  - processed/    |  |  - samples       |  |  - rebuild-views    |    |
|  |  - references/   |  |  - libraries     |  |  - verify           |    |
|  |  - containers/   |  |  - runs          |  |  - annotate         |    |
|  |  - config/       |  |  - annotations   |  |  - lifecycle ops    |    |
|  +--------+---------+  +--------+---------+  +----------+----------+    |
|           |                     |                        |              |
|  +--------+---------+  +-------+--------+                |              |
|  |  /views/         |  |  Neo4j         |                |              |
|  |  Symlink Trees   |  |  Knowledge     |                |              |
|  |  (generated)     |  |  Graph         |                |              |
|  +------------------+  |  (Phase 4)     |                |              |
|                        +----------------+                |              |
+========================|=================================|==============+
                         |                                 |
                    NFS/SMB Mount                  SSH / DB connection
                         |                                 |
+========================|=================================|==============+
|                   JUNO (HPC Cluster)                     |              |
|                                                          |              |
|  +------------------+  +------------------+  +-----------+----------+   |
|  |  SLURM           |  |  Apptainer       |  |  labdata CLI         |   |
|  |  Scheduler        |  |  Containers      |  |  (user commands)     |   |
|  |                   |  |  (from /store/   |  |                      |   |
|  |  - job queue      |  |   containers/)   |  |  - find              |   |
|  |  - resource mgmt  |  |                  |  |  - samplesheet       |   |
|  |  - job accounting |  |  - bulkrnaseq    |  |  - show              |   |
|  +------------------+  |  - virome         |  |  - status            |   |
|                        |  - psoma          |  |  - register-run      |   |
|  +------------------+  |  - sqanti3        |  |  - new-id            |   |
|  |  Nextflow         |  +------------------+  +-----------+----------+   |
|  |  Runtime          |                                    |              |
|  |                   |  +------------------+              |              |
|  |  - workDir on     |  |  Hyperion        |              |              |
|  |    /scratch/      |  |  Compute CLI     |              |              |
|  |  - publishDir to  |  |                  |              |              |
|  |    /store/        |  |  - tjp-launch    |              |              |
|  |  - onComplete     |  |  - tjp-setup     |              |              |
|  |    → labdata      |  |  - tjp-edit      |              |              |
|  |    register-run   |  |  - tjp-test      |              |              |
|  +------------------+  +------------------+              |              |
|                                                          |              |
|  /scratch/juno/$USER/   (ephemeral compute, Nextflow work dirs)         |
|  /work/$USER/           (user durable storage, legacy data)             |
|  /groups/tprice/        (shared group space, pipelines code)            |
+=========================================================================+
```

### Responsibility Boundaries

**Titan owns:**
- The canonical filesystem (`/store/`, `/views/`)
- The PostgreSQL metadata database
- The Neo4j knowledge graph (Phase 4)
- The `labdata` CLI (installed on both Titan and Juno)
- View generation and lifecycle management
- Reference genome storage and versioning
- Container image storage (Apptainer .sif files)
- Lab-wide Nextflow configuration

**Juno owns:**
- Compute scheduling (SLURM)
- Job execution (Apptainer runtime)
- Pipeline orchestration (Nextflow runtime)
- Ephemeral work directories (`/scratch/juno/$USER/`)
- The Hyperion Compute CLI (`tjp-launch`, `tjp-setup`, `tjp-edit`, `tjp-test`)
- User-facing pipeline configuration (config.yaml templates)

**The boundary contract:**
- Juno reads from `/store/raw/` and `/store/references/` for pipeline inputs
- Juno writes to `/store/processed/` via Nextflow `publishDir` or SLURM stage-out
- Juno calls `labdata register-run` to record pipeline execution metadata
- Juno calls `labdata samplesheet` to generate input CSVs from database queries
- Titan never submits SLURM jobs or runs Nextflow processes
- Juno never modifies `/store/raw/` or the PostgreSQL schema directly

### Network Architecture

Titan exports its filesystem to Juno via NFS (or potentially SMB/CIFS; see Section 18 for the open decision on filesystem export protocol). The mount point on Juno is `/store/`, matching the local path on Titan, so that all paths are identical regardless of whether you are on Titan or Juno. This path-transparency is critical: paths stored in the database, recorded in provenance logs, and used in samplesheets work on both systems without translation.

The PostgreSQL database on Titan is accessible from Juno login nodes over TCP (port 5432). Compute nodes do not connect to the database directly -- only the `labdata register-run` post-processing step, which runs on the login node after the SLURM job completes, writes to the database.

---

## 4. Titan Platform: Components and Responsibilities

### 4.1 The Canonical Filesystem (`/store/`)

The root of all managed data. Subdivided into five top-level directories (Section 5). Exported via NFS to Juno. Backed by whatever storage hardware is selected (Section 18). The filesystem is the physical manifestation of Principle 1 -- every file has exactly one canonical location.

### 4.2 PostgreSQL Metadata Database

The relational database that tracks every entity in the system: projects, samples, libraries, sequencing runs, pipeline runs, output files, reference genomes, and annotations. It is the source of truth for metadata -- the filesystem stores bytes, the database stores meaning.

PostgreSQL was chosen over alternatives for specific reasons:
- **Over SQLite:** Multi-user concurrent access from Juno login nodes requires a server-mode database. SQLite's file-level locking would serialize all metadata operations.
- **Over MySQL/MariaDB:** PostgreSQL's native JSONB support enables flexible metadata storage without schema migrations for every new field. Its partial indexes and GIN indexes on JSONB are essential for querying heterogeneous metadata efficiently.
- **Over MongoDB:** The core entity relationships (project contains samples, sample has libraries, library produces runs) are fundamentally relational. A document database would require denormalization that makes consistency maintenance harder.

### 4.3 The `labdata` CLI

A Python command-line tool installed on both Titan (for admin operations) and Juno login nodes (for user operations). It is the primary interface between humans and Titan. Every data operation -- importing data, finding samples, generating samplesheets, registering pipeline runs, annotating datasets -- goes through `labdata`.

The CLI connects to PostgreSQL directly (using `psycopg2` or `asyncpg`). It reads and writes the `/store/` filesystem for import and verification operations. It does not run pipelines, schedule jobs, or interact with SLURM.

### 4.4 The View Generator

A daemon or cron job that reads the database and generates the `/views/` symlink tree. It runs on Titan. It can be triggered manually (`labdata rebuild-views`), on a schedule (hourly cron), or by database triggers (via LISTEN/NOTIFY when metadata changes).

### 4.5 The Verification System

A scheduled process that audits the consistency between the database and the filesystem. It checks:
- Every file referenced in the database exists on disk at the expected path
- Every file on disk under `/store/raw/` and `/store/processed/` has a corresponding database record
- Checksums of raw files match the values recorded at ingestion
- File permissions on `/store/raw/` are correctly locked down (0440/0550)

### 4.6 Neo4j Knowledge Graph (Phase 4)

A property graph database for storing cross-modal biological relationships that do not fit naturally into the relational model. Connected to PostgreSQL via shared entity IDs. Accessed by `labdata` CLI extensions for graph queries.

### 4.7 Lab-Wide Configuration (`/store/config/`)

Nextflow configuration, pipeline parameter defaults, and other shared configuration files that apply across all users and projects. Stored on Titan so they are versioned, backed up, and accessible from any Juno node.

---

## 5. Filesystem Design

### 5.1 Complete Layout

```
/store/
  raw/
    {project_id}/
      {sample_id}/
        {library_id}/
          {run_id}/
            *.fastq.gz
            MANIFEST.json
            checksums.sha256

  processed/
    {project_id}/
      {pipeline}/
        {version}/
          {sample_id}/
            [pipeline-specific output tree]
          _aggregate/
            [multi-sample aggregate outputs]

  references/
    {species}/
      {assembly}/
        {source}/
          {version}/
            PROVENANCE.yaml
            [reference files: .fa, .gtf, .idx, etc.]

  containers/
    singularity_cache/
      {pipeline_name}/
        {container_name}_{version}.sif

  config/
    nextflow/
      lab.config
    labdata/
      labdata.yaml

/views/
  by_biology/
    {species}/
      {tissue}/
        {modality}/
          {project_id} -> /store/raw/{project_id}/{sample_id}/...
  by_project/
    {project_id}/
      raw/ -> symlinks into /store/raw/{project_id}/
      processed/ -> symlinks into /store/processed/{project_id}/
  by_date/
    {year}/
      {month}/
        {run_id} -> /store/raw/.../{run_id}/
  by_pipeline/
    {pipeline}/
      {version}/
        {project_id}_{sample_id} -> /store/processed/.../
```

### 5.2 Rationale for Each Hierarchy Level

#### `/store/raw/{project_id}/{sample_id}/{library_id}/{run_id}/`

This four-level hierarchy mirrors the physical chain of data production:

1. **`project_id`**: The top-level administrative grouping. A project is funded by a grant, has a PI, and encompasses a set of experiments. This is the coarsest access control boundary -- a collaborator may have access to one project but not another. Using project as the first level means filesystem ACLs can be set per-project with a single rule.

2. **`sample_id`**: A biological sample -- a piece of tissue, a cell suspension, a patient biopsy. One project has many samples. Samples are the entity that carries biological metadata (species, tissue, condition, genotype).

3. **`library_id`**: A library preparation from a sample. One sample can yield multiple libraries: a 10x scRNA-seq library and a 10x scATAC-seq library from the same cell suspension, or technical replicates of the same bulk RNA-seq library. The library level captures the assay type and preparation protocol.

4. **`run_id`**: A sequencing run that produced FASTQ files from a library. One library can be sequenced multiple times (e.g., to increase depth, or because the first run had low quality). The run level is where the actual FASTQ files live.

This hierarchy means you never have ambiguity about what a FASTQ represents: the path itself encodes the full provenance chain project -> sample -> library -> run.

#### `/store/processed/{project_id}/{pipeline}/{version}/{sample_id}/`

Processed data adds pipeline and version to the hierarchy:

1. **`project_id`**: Groups processed data by the same project boundary as raw data, maintaining access control alignment.

2. **`pipeline`**: The pipeline name (e.g., `cellranger`, `spaceranger`, `virome`, `bulkrnaseq`). Separating by pipeline means that different pipeline types for the same sample do not interfere with each other.

3. **`version`**: The pipeline version string (e.g., `10.0.0`, `1.3.0`). This is the critical design decision from Principle 5. Reprocessing creates a new version directory, preserving all previous results.

4. **`sample_id`**: Per-sample outputs within a version. The `_aggregate` subdirectory holds outputs that span multiple samples (e.g., a combined count matrix, a multi-sample QC report).

#### `/store/references/{species}/{assembly}/{source}/{version}/`

Reference data uses a semantic hierarchy because references are shared across projects and their identity is inherently tied to their biological and source provenance:

1. **`species`**: Common name, lowercase, underscore-separated (e.g., `homo_sapiens`, `mus_musculus`). References are fundamentally species-specific.

2. **`assembly`**: Genome assembly name (e.g., `GRCh38`, `GRCm39`, `T2T-CHM13`). One species may have multiple assemblies in active use.

3. **`source`**: The provider of the reference (e.g., `gencode`, `ensembl`, `10x`, `ncbi`). The same assembly can be packaged differently by different providers (GENCODE vs. Ensembl gene models, 10x pre-built references vs. custom builds).

4. **`version`**: The release version of the reference (e.g., `v48`, `2024-A`, `112`). This distinguishes between updates to the same reference source.

There is no "current" or "latest" symlink. Every pipeline execution records the exact reference version it used. A "current" symlink creates a silent provenance break: if someone updates the symlink, all new runs use the new reference, but there is no record that the reference changed. Explicit version paths force explicit version specification.

### 5.3 Permission Model

```
/store/                         root:titan-admin  0755
  raw/                          root:titan-admin  0755
    {project_id}/               root:prj-{id}     2750  (setgid)
      {sample_id}/              root:prj-{id}     0550  (after ingestion)
        {library_id}/           root:prj-{id}     0550  (after ingestion)
          {run_id}/             root:prj-{id}     0550  (after ingestion)
            *.fastq.gz          root:prj-{id}     0440  (after ingestion)

  processed/                    root:titan-admin  0755
    {project_id}/               root:prj-{id}     2770  (setgid, group-writable)
      {pipeline}/{version}/     root:prj-{id}     0770
        {sample_id}/            root:prj-{id}     0770

  references/                   root:titan-admin  0755
    (all subdirs)               root:titan-ref    0755
    (all files)                 root:titan-ref    0444

  containers/                   root:titan-admin  0755
    singularity_cache/          root:titan-admin  0755
      *.sif                     root:titan-admin  0444

  config/                       root:titan-admin  0755
    nextflow/lab.config         root:titan-admin  0644
```

Key design decisions in the permission model:

- **Setgid on project directories**: The setgid bit (2xxx) ensures that all files created under a project directory inherit the project group, regardless of the creating user's primary group. This is essential for multi-user access to project data.

- **Raw data is 0440/0550 after ingestion**: Read-only for group members, no access for others. The `labdata import` command creates directories with 0770 during the ingestion process, then locks them down to 0550/0440 after verification. This two-phase approach prevents partial ingestions from being treated as complete.

- **Processed data is group-writable (0770)**: Pipelines running as different users must be able to write to project-scoped processed directories. The setgid bit ensures new files inherit the project group.

- **References and containers are world-readable (0444/0755)**: These are shared resources, not project-scoped. Any user on the system can read any reference genome or container image.

### 5.4 What "Immutable Raw Data" Means Operationally

Immutability is enforced at three levels:

1. **Filesystem permissions**: Files are 0440, directories are 0550. Even the owning group cannot write. Only root (the `labdata` admin process) can modify permissions.

2. **Checksum verification**: At ingestion, MD5 and SHA-256 checksums are computed for every file and stored in both `checksums.sha256` (filesystem) and the database (`sequencing_runs.checksums` JSONB column). The verification daemon periodically recomputes checksums and alerts on mismatch.

3. **Database record of ingestion**: The database records the timestamp, user, and source of every ingested file. Deletion requires: (a) admin privilege, (b) a recorded reason in the database, and (c) an explicit `labdata admin delete-raw` command that logs the action.

Immutability does NOT mean that raw data can never be deleted. It means that raw data cannot be accidentally modified or silently corrupted. Intentional deletion for lifecycle management (e.g., archiving a completed project) follows a formal process with database logging.

---

## 6. Identity and Naming System

### 6.1 ID Format Specification

```
Format:  {TYPE}-{random}
TYPE:    3-letter uppercase prefix
random:  4 lowercase alphanumeric characters [a-z0-9]
```

Entity types and prefixes:

| Entity             | Prefix | Example   |
|--------------------|--------|-----------|
| Project            | PRJ    | PRJ-a4f2  |
| Biological Sample  | SMP    | SMP-b7e9  |
| Library            | LIB    | LIB-c3d1  |
| Sequencing Run     | RUN    | RUN-e8f4  |
| Pipeline Run       | PLR    | PLR-f1a3  |
| Reference Genome   | REF    | REF-d2b8  |
| Annotation         | ANN    | ANN-g5c7  |

### 6.2 Why This Format Over Alternatives

**Over UUIDs (e.g., `550e8400-e29b-41d4-a716-446655440000`):**
UUIDs are 36 characters. They are unpronounceable, unreadable, and unmemorable. In a lab of 5-15 people who discuss samples in meetings, Slack, and emails, the ability to say "SMP-b7e9" verbally is a material advantage. UUIDs also create excessively deep directory trees when used as path components. The collision probability of 4 alphanumeric characters (36^4 = 1,679,616 combinations per type) is negligible for a lab-scale system (hundreds to low thousands of entities per type over its lifetime).

**Over sequential integers (e.g., `PRJ-0001`, `SMP-0042`):**
Sequential IDs leak information: they reveal creation order and total count. More importantly, they invite humans to assign meaning to the sequence ("sample 1 came before sample 2, so..."). They also create coordination problems in concurrent systems -- two simultaneous imports could conflict on the next integer.

**Over semantic names (e.g., `DRG_human_10x_batch2`):**
Semantic names embed metadata in identifiers. When metadata changes (the tissue annotation is corrected, the batch is renumbered), the ID becomes misleading but cannot be changed (because it is used in paths, database keys, and external references). Opaque IDs avoid this class of error entirely. Humans can always look up the metadata for SMP-b7e9; they cannot un-see the false implication that "DRG_human" means it is definitely human DRG tissue.

### 6.3 ID Generation

IDs are generated by `labdata new-id {type}`:

```python
import secrets
import string

ALPHABET = string.ascii_lowercase + string.digits  # a-z0-9, 36 chars

def generate_id(entity_type: str) -> str:
    """Generate a unique, opaque entity ID.

    Args:
        entity_type: One of 'PRJ', 'SMP', 'LIB', 'RUN', 'PLR', 'REF', 'ANN'

    Returns:
        ID string in format '{TYPE}-{random4}'

    The function retries until it generates an ID not already present
    in the database for the given entity type.
    """
    prefix = entity_type.upper()
    while True:
        random_part = ''.join(secrets.choice(ALPHABET) for _ in range(4))
        candidate = f"{prefix}-{random_part}"
        if not id_exists_in_db(prefix, candidate):
            return candidate
```

The retry loop handles the (rare) case of collision. With 36^4 = 1,679,616 possible values per prefix and expected usage of <10,000 entities per type over the system's lifetime, the probability of even one collision during generation is negligible. The retry exists as a safety net, not an expected path.

IDs are stored as the primary key in their respective database tables. They are never reused, even after entity deletion (soft delete).

### 6.4 Naming Conventions Within Run Directories

Within a `/store/raw/{project_id}/{sample_id}/{library_id}/{run_id}/` directory, files retain their original names from the sequencer or vendor. Titan does not rename FASTQ files on ingestion.

Rationale: FASTQ filenames often encode lane, read number, and index information in their names (e.g., `SampleName_S1_L001_R1_001.fastq.gz` for Illumina). Pipeline tools (Cell Ranger, Space Ranger, STAR) parse these filenames to extract metadata. Renaming files would break these tools or require additional configuration.

Titan adds two files to every run directory:
- `MANIFEST.json`: Ingestion provenance (timestamp, source, user, labdata version)
- `checksums.sha256`: One SHA-256 checksum per file, in `sha256sum` format

---

## 7. PostgreSQL Schema

### 7.1 Design Rationale

**JSONB for flexible metadata**: Genomics metadata is inherently heterogeneous. A bulk RNA-seq sample has strandedness and read length. A 10x scRNA-seq sample has chemistry version and expected cell count. A Visium sample has slide serial number and capture area. Rather than creating per-assay-type columns (most of which would be NULL for any given row), the schema uses a `metadata` JSONB column for assay-specific fields. Core fields shared across all entity types are structured columns with proper types and constraints.

**Ontology term IDs as strings**: Ontology terms (CL:0000540 for "neuron", UBERON:0002756 for "dorsal root ganglion") are stored as text strings with a CHECK constraint validating the format (`PREFIX:digits`). They are not stored as foreign keys to an ontology table because the full ontology hierarchy is too large and complex for relational storage; it will move to Neo4j in Phase 4. The text representation is sufficient for exact-match queries, and prefix-based queries (all CL terms, all UBERON terms) use B-tree indexes efficiently.

**The `pipeline_run_inputs` junction table**: A pipeline run can consume multiple input entities (a bulk RNA-seq run uses FASTQs from one run; a multi-sample integration uses outputs from many pipeline runs). The junction table captures this many-to-many relationship with a role label (e.g., "fastq_input", "reference_genome", "prior_annotation").

**Soft deletes**: All tables have an `is_deleted` boolean and a `deleted_at` timestamp. Deletion sets these fields rather than removing rows. This preserves referential integrity and provenance -- you can always trace the history of a deleted entity. Physical deletion is a separate admin operation for GDPR or storage reclamation purposes.

### 7.2 Complete Schema

```sql
-- ============================================================================
-- Titan PostgreSQL Schema
-- Version: 1.0.0
-- ============================================================================

-- Extensions
CREATE EXTENSION IF NOT EXISTS "pgcrypto";   -- for gen_random_uuid() if needed
CREATE EXTENSION IF NOT EXISTS "pg_trgm";    -- for trigram text search on names

-- ============================================================================
-- ENUM TYPES
-- ============================================================================

CREATE TYPE lifecycle_state AS ENUM (
    'active',       -- data is on hot/warm storage, fully accessible
    'archiving',    -- data is being moved to cold storage
    'archived',     -- data is on cold storage, not immediately accessible
    'restoring',    -- data is being restored from cold storage
    'pending_delete', -- marked for deletion, awaiting confirmation
    'deleted'       -- soft-deleted, metadata retained
);

CREATE TYPE run_status AS ENUM (
    'pending',      -- run has been registered but not started
    'running',      -- pipeline is currently executing
    'completed',    -- pipeline finished successfully
    'failed',       -- pipeline failed
    'cancelled'     -- pipeline was manually cancelled
);

CREATE TYPE annotation_status AS ENUM (
    'draft',        -- annotation is in progress, not finalized
    'published',    -- annotation is finalized and citable
    'superseded',   -- a newer version of this annotation exists
    'retracted'     -- annotation was found to be incorrect
);

-- ============================================================================
-- CORE TABLES
-- ============================================================================

-- Projects: top-level administrative grouping
CREATE TABLE projects (
    project_id      TEXT PRIMARY KEY,           -- PRJ-xxxx
    name            TEXT NOT NULL,
    description     TEXT,
    pi_name         TEXT NOT NULL,              -- principal investigator
    pi_email        TEXT,
    grant_id        TEXT,                       -- funding source
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    lifecycle_state lifecycle_state NOT NULL DEFAULT 'active',
    is_deleted      BOOLEAN NOT NULL DEFAULT FALSE,
    deleted_at      TIMESTAMPTZ,
    metadata        JSONB NOT NULL DEFAULT '{}',

    CONSTRAINT valid_project_id CHECK (project_id ~ '^PRJ-[a-z0-9]{4}$')
);

CREATE INDEX idx_projects_lifecycle ON projects (lifecycle_state) WHERE NOT is_deleted;
CREATE INDEX idx_projects_pi ON projects (pi_name) WHERE NOT is_deleted;
CREATE INDEX idx_projects_metadata ON projects USING GIN (metadata);

-- Biological samples: the physical material
CREATE TABLE biological_samples (
    sample_id       TEXT PRIMARY KEY,           -- SMP-xxxx
    project_id      TEXT NOT NULL REFERENCES projects(project_id),
    name            TEXT NOT NULL,              -- human-readable label
    description     TEXT,
    species         TEXT NOT NULL,              -- NCBITaxon ID, e.g., 'NCBITaxon:9606'
    tissue          TEXT,                       -- UBERON ID, e.g., 'UBERON:0002756'
    disease         TEXT,                       -- MONDO ID, e.g., 'MONDO:0005015' or NULL for healthy
    cell_type       TEXT,                       -- CL ID if sample is a sorted population
    sex             TEXT,                       -- 'male', 'female', 'mixed', 'unknown'
    age_value       NUMERIC,                    -- numeric age
    age_unit        TEXT,                       -- 'years', 'months', 'days', 'gestational_weeks'
    donor_id        TEXT,                       -- links samples from the same individual
    collection_date DATE,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    lifecycle_state lifecycle_state NOT NULL DEFAULT 'active',
    is_deleted      BOOLEAN NOT NULL DEFAULT FALSE,
    deleted_at      TIMESTAMPTZ,
    metadata        JSONB NOT NULL DEFAULT '{}',

    CONSTRAINT valid_sample_id CHECK (sample_id ~ '^SMP-[a-z0-9]{4}$'),
    CONSTRAINT valid_species CHECK (species ~ '^NCBITaxon:\d+$'),
    CONSTRAINT valid_tissue CHECK (tissue IS NULL OR tissue ~ '^UBERON:\d+$'),
    CONSTRAINT valid_disease CHECK (disease IS NULL OR disease ~ '^MONDO:\d+$'),
    CONSTRAINT valid_cell_type CHECK (cell_type IS NULL OR cell_type ~ '^CL:\d+$'),
    CONSTRAINT valid_sex CHECK (sex IS NULL OR sex IN ('male', 'female', 'mixed', 'unknown'))
);

CREATE INDEX idx_samples_project ON biological_samples (project_id) WHERE NOT is_deleted;
CREATE INDEX idx_samples_species ON biological_samples (species) WHERE NOT is_deleted;
CREATE INDEX idx_samples_tissue ON biological_samples (tissue) WHERE NOT is_deleted;
CREATE INDEX idx_samples_disease ON biological_samples (disease) WHERE NOT is_deleted;
CREATE INDEX idx_samples_donor ON biological_samples (donor_id) WHERE NOT is_deleted;
CREATE INDEX idx_samples_metadata ON biological_samples USING GIN (metadata);

-- Libraries: a specific preparation from a sample
CREATE TABLE libraries (
    library_id      TEXT PRIMARY KEY,           -- LIB-xxxx
    sample_id       TEXT NOT NULL REFERENCES biological_samples(sample_id),
    name            TEXT NOT NULL,
    assay_type      TEXT NOT NULL,              -- EFO ID, e.g., 'EFO:0009922'
    assay_label     TEXT NOT NULL,              -- lab-specific label, from controlled vocab
    chemistry       TEXT,                       -- e.g., 'SC3Pv3', 'NexteraPE', null
    prep_date       DATE,
    prep_protocol   TEXT,                       -- free-text or protocol DOI
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    is_deleted      BOOLEAN NOT NULL DEFAULT FALSE,
    deleted_at      TIMESTAMPTZ,
    metadata        JSONB NOT NULL DEFAULT '{}',

    CONSTRAINT valid_library_id CHECK (library_id ~ '^LIB-[a-z0-9]{4}$'),
    CONSTRAINT valid_assay_type CHECK (assay_type ~ '^EFO:\d+$'),
    CONSTRAINT valid_assay_label CHECK (assay_label IN (
        'bulk_rnaseq',
        'bulk_rnaseq_psomagen',
        'scrna_10x_3prime',
        'scrna_10x_5prime',
        'snrna_10x_3prime',
        'visium',
        'visium_hd',
        'xenium',
        'virome',
        'longreads_nanopore',
        'longreads_pacbio'
    ))
);

CREATE INDEX idx_libraries_sample ON libraries (sample_id) WHERE NOT is_deleted;
CREATE INDEX idx_libraries_assay_type ON libraries (assay_type) WHERE NOT is_deleted;
CREATE INDEX idx_libraries_assay_label ON libraries (assay_label) WHERE NOT is_deleted;
CREATE INDEX idx_libraries_metadata ON libraries USING GIN (metadata);

-- Sequencing runs: a run of the sequencer producing FASTQs
CREATE TABLE sequencing_runs (
    run_id          TEXT PRIMARY KEY,           -- RUN-xxxx
    library_id      TEXT NOT NULL REFERENCES libraries(library_id),
    sequencer       TEXT,                       -- e.g., 'NovaSeq 6000', 'NextSeq 2000'
    flow_cell_id    TEXT,
    lane            TEXT,                       -- e.g., 'L001', 'L002', or NULL if not applicable
    read_length     INTEGER,                    -- e.g., 150, 100
    read_config     TEXT,                       -- e.g., '2x150', '1x50', '28+10+10+90'
    run_date        DATE,
    vendor          TEXT,                       -- 'in_house', 'psomagen', 'novogene', etc.
    fastq_path      TEXT NOT NULL,              -- /store/raw/{project}/{sample}/{library}/{run}/
    file_count      INTEGER NOT NULL,
    total_bytes     BIGINT NOT NULL,
    total_reads     BIGINT,                     -- total read count if known
    checksums       JSONB NOT NULL DEFAULT '{}', -- {"filename": {"md5": "...", "sha256": "..."}}
    ingested_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
    ingested_by     TEXT NOT NULL,              -- username who ran labdata import
    source_path     TEXT,                       -- original path before ingestion
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    lifecycle_state lifecycle_state NOT NULL DEFAULT 'active',
    is_deleted      BOOLEAN NOT NULL DEFAULT FALSE,
    deleted_at      TIMESTAMPTZ,
    metadata        JSONB NOT NULL DEFAULT '{}',

    CONSTRAINT valid_run_id CHECK (run_id ~ '^RUN-[a-z0-9]{4}$')
);

CREATE INDEX idx_runs_library ON sequencing_runs (library_id) WHERE NOT is_deleted;
CREATE INDEX idx_runs_lifecycle ON sequencing_runs (lifecycle_state) WHERE NOT is_deleted;
CREATE INDEX idx_runs_date ON sequencing_runs (run_date) WHERE NOT is_deleted;
CREATE INDEX idx_runs_metadata ON sequencing_runs USING GIN (metadata);
CREATE UNIQUE INDEX idx_runs_fastq_path ON sequencing_runs (fastq_path) WHERE NOT is_deleted;

-- Pipeline runs: an execution of a pipeline
CREATE TABLE pipeline_runs (
    pipeline_run_id TEXT PRIMARY KEY,           -- PLR-xxxx
    pipeline_name   TEXT NOT NULL,              -- 'cellranger', 'spaceranger', 'virome', etc.
    pipeline_version TEXT NOT NULL,             -- '10.0.0', '1.3.0', etc.
    project_id      TEXT NOT NULL REFERENCES projects(project_id),
    sample_id       TEXT REFERENCES biological_samples(sample_id), -- NULL for aggregate runs
    output_path     TEXT NOT NULL,              -- /store/processed/{project}/{pipeline}/{version}/{sample}/
    status          run_status NOT NULL DEFAULT 'pending',
    parameters      JSONB NOT NULL DEFAULT '{}', -- full parameter set
    parameters_hash TEXT NOT NULL,              -- SHA-256 of canonical JSON parameters
    container_image TEXT,                       -- path to .sif or 'native:{tool_path}'
    container_hash  TEXT,                       -- checksum of container
    nextflow_run_name TEXT,                     -- Nextflow's unique run name
    nextflow_session_id TEXT,                   -- Nextflow session UUID
    slurm_job_id    TEXT,
    reference_id    TEXT REFERENCES reference_genomes(reference_id),
    started_at      TIMESTAMPTZ,
    completed_at    TIMESTAMPTZ,
    duration_seconds INTEGER,
    exit_code       INTEGER,
    error_message   TEXT,
    launched_by     TEXT NOT NULL,              -- username
    launched_from   TEXT,                       -- hostname (juno login node)
    hyperion_manifest JSONB,                   -- full Hyperion manifest.json content
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    lifecycle_state lifecycle_state NOT NULL DEFAULT 'active',
    is_deleted      BOOLEAN NOT NULL DEFAULT FALSE,
    deleted_at      TIMESTAMPTZ,
    metadata        JSONB NOT NULL DEFAULT '{}',

    CONSTRAINT valid_pipeline_run_id CHECK (pipeline_run_id ~ '^PLR-[a-z0-9]{4}$')
);

CREATE INDEX idx_plr_pipeline ON pipeline_runs (pipeline_name, pipeline_version) WHERE NOT is_deleted;
CREATE INDEX idx_plr_project ON pipeline_runs (project_id) WHERE NOT is_deleted;
CREATE INDEX idx_plr_sample ON pipeline_runs (sample_id) WHERE NOT is_deleted;
CREATE INDEX idx_plr_status ON pipeline_runs (status) WHERE NOT is_deleted;
CREATE INDEX idx_plr_reference ON pipeline_runs (reference_id) WHERE NOT is_deleted;
CREATE INDEX idx_plr_params_hash ON pipeline_runs (parameters_hash) WHERE NOT is_deleted;
CREATE INDEX idx_plr_output_path ON pipeline_runs (output_path) WHERE NOT is_deleted;
CREATE INDEX idx_plr_metadata ON pipeline_runs USING GIN (metadata);

-- Pipeline run inputs: many-to-many link between pipeline runs and their inputs
CREATE TABLE pipeline_run_inputs (
    id              SERIAL PRIMARY KEY,
    pipeline_run_id TEXT NOT NULL REFERENCES pipeline_runs(pipeline_run_id),
    input_type      TEXT NOT NULL,              -- 'sequencing_run', 'pipeline_run', 'reference', 'annotation'
    input_id        TEXT NOT NULL,              -- the ID of the input entity
    role            TEXT NOT NULL,              -- 'fastq_input', 'reference_genome', 'prior_result', etc.
    input_path      TEXT,                       -- resolved filesystem path at time of run

    CONSTRAINT valid_input_type CHECK (input_type IN (
        'sequencing_run', 'pipeline_run', 'reference', 'annotation', 'external'
    ))
);

CREATE INDEX idx_pri_pipeline_run ON pipeline_run_inputs (pipeline_run_id);
CREATE INDEX idx_pri_input ON pipeline_run_inputs (input_type, input_id);

-- Output files: individual files produced by pipeline runs
CREATE TABLE output_files (
    id              SERIAL PRIMARY KEY,
    pipeline_run_id TEXT NOT NULL REFERENCES pipeline_runs(pipeline_run_id),
    file_path       TEXT NOT NULL,              -- absolute path under /store/processed/
    file_type       TEXT NOT NULL,              -- 'h5ad', 'bam', 'bai', 'html', 'csv', 'h5', 'cloupe', etc.
    file_size_bytes BIGINT,
    checksum_sha256 TEXT,
    description     TEXT,                       -- human-readable description of this output
    is_primary      BOOLEAN NOT NULL DEFAULT FALSE, -- TRUE for the "main" output (e.g., filtered_feature_bc_matrix.h5)
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    metadata        JSONB NOT NULL DEFAULT '{}'
);

CREATE INDEX idx_outfiles_plr ON output_files (pipeline_run_id);
CREATE INDEX idx_outfiles_type ON output_files (file_type);
CREATE INDEX idx_outfiles_primary ON output_files (pipeline_run_id) WHERE is_primary;
CREATE UNIQUE INDEX idx_outfiles_path ON output_files (file_path);

-- Reference genomes
CREATE TABLE reference_genomes (
    reference_id    TEXT PRIMARY KEY,           -- REF-xxxx
    species         TEXT NOT NULL,              -- NCBITaxon ID
    assembly        TEXT NOT NULL,              -- e.g., 'GRCh38', 'GRCm39'
    source          TEXT NOT NULL,              -- 'gencode', 'ensembl', '10x', 'ncbi'
    version         TEXT NOT NULL,              -- e.g., 'v48', '2024-A', '112'
    reference_path  TEXT NOT NULL,              -- /store/references/{species}/{assembly}/{source}/{version}/
    file_manifest   JSONB NOT NULL DEFAULT '{}', -- {"genome.fa": {"size": ..., "sha256": "..."}, ...}
    index_status    JSONB NOT NULL DEFAULT '{}', -- {"star": "built", "hisat2": "built", "bwa": "not_built"}
    build_date      DATE,
    download_url    TEXT,                       -- source URL
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    is_deleted      BOOLEAN NOT NULL DEFAULT FALSE,
    deleted_at      TIMESTAMPTZ,
    metadata        JSONB NOT NULL DEFAULT '{}',

    CONSTRAINT valid_reference_id CHECK (reference_id ~ '^REF-[a-z0-9]{4}$'),
    CONSTRAINT valid_ref_species CHECK (species ~ '^NCBITaxon:\d+$')
);

CREATE UNIQUE INDEX idx_ref_unique ON reference_genomes (species, assembly, source, version) WHERE NOT is_deleted;
CREATE INDEX idx_ref_species ON reference_genomes (species) WHERE NOT is_deleted;
CREATE INDEX idx_ref_assembly ON reference_genomes (assembly) WHERE NOT is_deleted;

-- Annotations: biological interpretations as first-class entities
CREATE TABLE annotations (
    annotation_id   TEXT PRIMARY KEY,           -- ANN-xxxx
    annotation_type TEXT NOT NULL,              -- see controlled vocabulary below
    target_type     TEXT NOT NULL,              -- 'pipeline_run', 'sample', 'project'
    target_id       TEXT NOT NULL,              -- ID of the annotated entity
    version         INTEGER NOT NULL DEFAULT 1, -- annotation version (incrementing)
    status          annotation_status NOT NULL DEFAULT 'draft',
    created_by      TEXT NOT NULL,              -- username
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    tool_name       TEXT,                       -- e.g., 'scanpy', 'seurat', 'celltypist'
    tool_version    TEXT,                       -- e.g., '1.10.0'
    method          TEXT,                       -- e.g., 'leiden_clustering', 'manual_curation'
    parameters      JSONB NOT NULL DEFAULT '{}', -- tool parameters used
    content         JSONB NOT NULL,             -- the annotation payload (schema varies by type)
    evidence        JSONB NOT NULL DEFAULT '{}', -- supporting evidence (marker genes, scores, etc.)
    parent_id       TEXT REFERENCES annotations(annotation_id), -- previous version of this annotation
    superseded_by   TEXT REFERENCES annotations(annotation_id), -- newer version
    is_deleted      BOOLEAN NOT NULL DEFAULT FALSE,
    deleted_at      TIMESTAMPTZ,
    metadata        JSONB NOT NULL DEFAULT '{}',

    CONSTRAINT valid_annotation_id CHECK (annotation_id ~ '^ANN-[a-z0-9]{4}$'),
    CONSTRAINT valid_annotation_type CHECK (annotation_type IN (
        'cell_type_annotation',
        'gene_program',
        'de_result',
        'spatial_niche',
        'trajectory',
        'cluster_labels',
        'qc_assessment',
        'custom'
    )),
    CONSTRAINT valid_target_type CHECK (target_type IN (
        'pipeline_run', 'sample', 'project', 'annotation'
    ))
);

CREATE INDEX idx_ann_target ON annotations (target_type, target_id) WHERE NOT is_deleted;
CREATE INDEX idx_ann_type ON annotations (annotation_type) WHERE NOT is_deleted;
CREATE INDEX idx_ann_created_by ON annotations (created_by) WHERE NOT is_deleted;
CREATE INDEX idx_ann_status ON annotations (status) WHERE NOT is_deleted;
CREATE INDEX idx_ann_content ON annotations USING GIN (content);
CREATE INDEX idx_ann_parent ON annotations (parent_id);

-- ============================================================================
-- ONTOLOGY SUPPORT TABLES (Phase 3)
-- ============================================================================

-- Cached ontology terms for validation and display
CREATE TABLE ontology_terms (
    term_id         TEXT PRIMARY KEY,           -- e.g., 'CL:0000540', 'UBERON:0002756'
    ontology        TEXT NOT NULL,              -- 'CL', 'UBERON', 'EFO', 'NCBITaxon', 'MONDO', 'GO'
    label           TEXT NOT NULL,              -- human-readable label, e.g., 'neuron'
    definition      TEXT,
    synonyms        TEXT[],                     -- alternative names
    is_obsolete     BOOLEAN NOT NULL DEFAULT FALSE,
    metadata        JSONB NOT NULL DEFAULT '{}',
    loaded_at       TIMESTAMPTZ NOT NULL DEFAULT now(),

    CONSTRAINT valid_ontology CHECK (ontology IN ('CL', 'UBERON', 'EFO', 'NCBITaxon', 'MONDO', 'GO'))
);

CREATE INDEX idx_ont_ontology ON ontology_terms (ontology);
CREATE INDEX idx_ont_label ON ontology_terms USING GIN (label gin_trgm_ops);

-- Ontology hierarchy (parent-child relationships)
CREATE TABLE ontology_hierarchy (
    child_id        TEXT NOT NULL REFERENCES ontology_terms(term_id),
    parent_id       TEXT NOT NULL REFERENCES ontology_terms(term_id),
    relationship    TEXT NOT NULL DEFAULT 'is_a', -- 'is_a', 'part_of', 'develops_from'

    PRIMARY KEY (child_id, parent_id, relationship)
);

CREATE INDEX idx_hier_parent ON ontology_hierarchy (parent_id);
CREATE INDEX idx_hier_child ON ontology_hierarchy (child_id);

-- ============================================================================
-- AUDIT AND LIFECYCLE TABLES
-- ============================================================================

-- Audit log: tracks all state-changing operations
CREATE TABLE audit_log (
    id              BIGSERIAL PRIMARY KEY,
    timestamp       TIMESTAMPTZ NOT NULL DEFAULT now(),
    user_name       TEXT NOT NULL,
    action          TEXT NOT NULL,              -- 'import', 'register_run', 'annotate', 'delete', 'archive', etc.
    entity_type     TEXT NOT NULL,              -- 'project', 'sample', 'library', 'run', 'pipeline_run', etc.
    entity_id       TEXT NOT NULL,
    details         JSONB NOT NULL DEFAULT '{}', -- action-specific details
    client_host     TEXT,                       -- hostname of the machine that made the request
    client_version  TEXT                        -- labdata CLI version
);

CREATE INDEX idx_audit_entity ON audit_log (entity_type, entity_id);
CREATE INDEX idx_audit_user ON audit_log (user_name);
CREATE INDEX idx_audit_time ON audit_log (timestamp);
CREATE INDEX idx_audit_action ON audit_log (action);

-- Verification results: checksum audit history
CREATE TABLE verification_results (
    id              BIGSERIAL PRIMARY KEY,
    run_id          TEXT NOT NULL REFERENCES sequencing_runs(run_id),
    verified_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
    verified_by     TEXT NOT NULL,              -- 'system' for automated, username for manual
    status          TEXT NOT NULL,              -- 'pass', 'fail', 'error'
    files_checked   INTEGER NOT NULL,
    files_passed    INTEGER NOT NULL,
    files_failed    INTEGER NOT NULL DEFAULT 0,
    failure_details JSONB,                     -- {"filename": "expected X got Y"} for failures
    duration_ms     INTEGER
);

CREATE INDEX idx_verify_run ON verification_results (run_id);
CREATE INDEX idx_verify_status ON verification_results (status);

-- ============================================================================
-- VIEWS
-- ============================================================================

-- Denormalized view for common queries: "show me everything about a sample"
CREATE VIEW sample_overview AS
SELECT
    s.sample_id,
    s.name AS sample_name,
    s.species,
    s.tissue,
    s.disease,
    p.project_id,
    p.name AS project_name,
    p.pi_name,
    l.library_id,
    l.assay_label,
    l.assay_type,
    r.run_id,
    r.fastq_path,
    r.total_reads,
    r.run_date,
    s.lifecycle_state,
    s.metadata AS sample_metadata,
    l.metadata AS library_metadata
FROM biological_samples s
JOIN projects p ON s.project_id = p.project_id
LEFT JOIN libraries l ON l.sample_id = s.sample_id AND NOT l.is_deleted
LEFT JOIN sequencing_runs r ON r.library_id = l.library_id AND NOT r.is_deleted
WHERE NOT s.is_deleted AND NOT p.is_deleted;

-- View: pipeline run provenance chain
CREATE VIEW pipeline_run_provenance AS
SELECT
    pr.pipeline_run_id,
    pr.pipeline_name,
    pr.pipeline_version,
    pr.status,
    pr.output_path,
    pr.parameters_hash,
    pr.launched_by,
    pr.started_at,
    pr.completed_at,
    pr.duration_seconds,
    s.sample_id,
    s.name AS sample_name,
    p.project_id,
    p.name AS project_name,
    ref.reference_id,
    ref.assembly,
    ref.source AS ref_source,
    ref.version AS ref_version,
    pr.container_image,
    pr.container_hash
FROM pipeline_runs pr
JOIN projects p ON pr.project_id = p.project_id
LEFT JOIN biological_samples s ON pr.sample_id = s.sample_id
LEFT JOIN reference_genomes ref ON pr.reference_id = ref.reference_id
WHERE NOT pr.is_deleted;

-- View: latest pipeline run per sample per pipeline
CREATE VIEW latest_pipeline_runs AS
SELECT DISTINCT ON (pr.sample_id, pr.pipeline_name)
    pr.pipeline_run_id,
    pr.pipeline_name,
    pr.pipeline_version,
    pr.sample_id,
    pr.project_id,
    pr.output_path,
    pr.status,
    pr.completed_at
FROM pipeline_runs pr
WHERE pr.status = 'completed'
  AND NOT pr.is_deleted
ORDER BY pr.sample_id, pr.pipeline_name, pr.completed_at DESC;

-- ============================================================================
-- FUNCTIONS
-- ============================================================================

-- Trigger function to update updated_at timestamp
CREATE OR REPLACE FUNCTION update_timestamp()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = now();
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

-- Apply update_timestamp trigger to all core tables
CREATE TRIGGER trg_projects_updated BEFORE UPDATE ON projects
    FOR EACH ROW EXECUTE FUNCTION update_timestamp();
CREATE TRIGGER trg_samples_updated BEFORE UPDATE ON biological_samples
    FOR EACH ROW EXECUTE FUNCTION update_timestamp();
CREATE TRIGGER trg_libraries_updated BEFORE UPDATE ON libraries
    FOR EACH ROW EXECUTE FUNCTION update_timestamp();
CREATE TRIGGER trg_runs_updated BEFORE UPDATE ON sequencing_runs
    FOR EACH ROW EXECUTE FUNCTION update_timestamp();
CREATE TRIGGER trg_plr_updated BEFORE UPDATE ON pipeline_runs
    FOR EACH ROW EXECUTE FUNCTION update_timestamp();
CREATE TRIGGER trg_ref_updated BEFORE UPDATE ON reference_genomes
    FOR EACH ROW EXECUTE FUNCTION update_timestamp();
CREATE TRIGGER trg_ann_updated BEFORE UPDATE ON annotations
    FOR EACH ROW EXECUTE FUNCTION update_timestamp();

-- Function to compute parameters hash for reproducibility tracking
CREATE OR REPLACE FUNCTION compute_parameters_hash(params JSONB)
RETURNS TEXT AS $$
BEGIN
    -- Canonical JSON: sorted keys, no whitespace
    RETURN encode(digest(params::text, 'sha256'), 'hex');
END;
$$ LANGUAGE plpgsql IMMUTABLE;
```

### 7.3 Key Schema Design Decisions Explained

**Why `parameters_hash` on `pipeline_runs`:** Two pipeline runs with identical parameters should be identifiable as such without comparing the full JSONB blobs. The hash enables efficient queries like "has this sample been processed with these exact parameters before?" This is critical for avoiding redundant reprocessing and for determining whether two outputs are expected to be identical.

**Why `pipeline_run_inputs` is a separate table:** A pipeline run's inputs are a set of heterogeneous entities: some are sequencing runs (FASTQs), some are reference genomes, some are outputs from prior pipeline runs (e.g., a downstream analysis that takes Cell Ranger output as input). A junction table with `input_type` and `role` columns captures this heterogeneity cleanly. The alternative -- multiple nullable foreign key columns on `pipeline_runs` -- would not scale as new input types are added.

**Why `annotations.content` is JSONB rather than structured columns:** Annotation types are fundamentally different in structure. A cell type annotation contains a mapping of cluster IDs to cell type labels. A DE result contains gene lists with log-fold-changes and p-values. A spatial niche definition contains coordinates and boundary polygons. No single columnar schema can represent all of these. JSONB with a GIN index allows each annotation type to have its own schema within the `content` field, while still being queryable (e.g., "find all annotations where content contains cell_type = 'neuron'").

**Why `output_files.is_primary`:** A Cell Ranger run produces dozens of output files: BAMs, BAIs, h5 matrices, cloupe files, HTML reports, CSV summaries. For most downstream purposes, a user wants "the filtered feature-barcode matrix." The `is_primary` flag marks the key output file(s) per pipeline run, enabling `labdata find` to return the most useful path without requiring users to navigate the full output tree.

---

## 8. Ontology and Controlled Vocabulary Strategy

### 8.1 Ontology Selection

| Domain | Ontology | Why This One |
|--------|----------|-------------|
| Cell types | Cell Ontology (CL) | The standard cell type ontology. Used by HCA, CZI cellxgene, and the Single Cell Expression Atlas. CL provides a hierarchical classification where "T cell" is a parent of "CD4-positive alpha-beta T cell," enabling queries at any level of specificity. |
| Tissues/Anatomy | UBERON | Cross-species anatomy ontology. Used by ENCODE, GTEx, and HCA. UBERON links human anatomical structures to their mouse homologs, which is essential for cross-species comparative analysis. |
| Assay types | Experimental Factor Ontology (EFO) | EFO covers experimental assay types, including sequencing-specific terms. It distinguishes "10x 3' v3" from "10x 5'" from "Smart-seq2" at a level of specificity that generic ontologies lack. Used by the EBI Expression Atlas and ArrayExpress. |
| Organisms | NCBI Taxonomy (NCBITaxon) | The authoritative taxonomy for organisms. Every organism has a unique numeric ID. Using NCBITaxon IDs rather than common names avoids ambiguity ("rat" could be Rattus norvegicus or Rattus rattus). |
| Diseases | Mondo Disease Ontology (MONDO) | MONDO unifies disease nomenclature across ICD, OMIM, DOID, and other sources. Enables queries like "find all samples with neuropathic pain conditions" that span specific diagnosis codes. |
| Gene functions | Gene Ontology (GO) | For annotating gene programs and DE results with biological process, molecular function, and cellular component terms. Used in the semantic layer (Phase 4), not in the core relational schema. |

### 8.2 Ontology Term Storage and Validation

Ontology terms are stored as text strings in entity tables (e.g., `biological_samples.species = 'NCBITaxon:9606'`). The format is validated by CHECK constraints ensuring the `PREFIX:digits` pattern.

In Phase 3, the `ontology_terms` table is populated with a curated subset of each ontology -- not the full ontology (CL alone has >2,500 terms), but the terms actually used or likely to be used by this lab. This subset is loaded by a `labdata admin load-ontology` command that parses OBO/OWL files and extracts relevant branches.

Validation at insert time works in two phases:
- **Phase 1-2:** Format validation only (CHECK constraint). Any well-formed ontology ID is accepted.
- **Phase 3+:** Referential validation via the `ontology_terms` table. The `labdata` CLI warns (but does not block) when an ID is not in the loaded ontology subset, preventing typos while allowing new terms to be added.

### 8.3 Controlled Vocabulary for `assay_label`

The `assay_label` field on the `libraries` table uses a lab-specific controlled vocabulary that maps to EFO terms. This vocabulary covers the exact set of assay types the TJP group runs:

| `assay_label` value | EFO Term | EFO ID | Pipeline |
|---------------------|----------|--------|----------|
| `bulk_rnaseq` | RNA-seq of coding RNA from single cells | EFO:0008896 | BulkRNASeq (STAR/HTSeq) |
| `bulk_rnaseq_psomagen` | RNA-seq of coding RNA from single cells | EFO:0008896 | Psoma (HISAT2/HTSeq) |
| `scrna_10x_3prime` | 10x 3' v3 | EFO:0009922 | Cell Ranger |
| `scrna_10x_5prime` | 10x 5' v2 | EFO:0009900 | Cell Ranger |
| `snrna_10x_3prime` | 10x 3' v3 (nuclei) | EFO:0009922 | Cell Ranger |
| `visium` | 10x Visium Spatial Gene Expression | EFO:0010961 | Space Ranger |
| `visium_hd` | 10x Visium HD Spatial Gene Expression | EFO:0022857 | Space Ranger |
| `xenium` | 10x Xenium In Situ Gene Expression | EFO:0022855 | Xenium Ranger |
| `virome` | metagenomics sequencing | EFO:0010002 | Virome pipeline |
| `longreads_nanopore` | Oxford Nanopore long read sequencing | EFO:0030059 | SQANTI3 |
| `longreads_pacbio` | PacBio long read sequencing | EFO:0030058 | SQANTI3 |

The distinction between `bulk_rnaseq` and `bulk_rnaseq_psomagen` exists because the two pipelines use different aligners (STAR vs. HISAT2), different read naming conventions (Illumina `_R1_001` vs. Psomagen `_1`), and different trimming parameters. They map to the same EFO term because the assay biology is identical; the pipeline difference is an implementation detail captured in the `assay_label` rather than the `assay_type`.

### 8.4 How Ontology Hierarchy Enables Query Patterns

Flat metadata supports only exact-match queries. With ontology hierarchy, Titan supports subsumption queries:

**Example without hierarchy:**
"Find all samples from nervous system tissue" requires listing every specific nervous tissue term: DRG, spinal cord, brain cortex, trigeminal ganglion, etc.

**Example with hierarchy (Phase 3+):**
UBERON:0001016 ("nervous system") is a parent of UBERON:0002756 ("dorsal root ganglion"), UBERON:0002240 ("spinal cord"), etc. A query for `tissue IS_A UBERON:0001016` automatically includes all descendants:

```sql
-- Find all samples from any nervous system tissue
SELECT s.*
FROM biological_samples s
WHERE s.tissue IN (
    SELECT child_id FROM ontology_hierarchy
    WHERE parent_id = 'UBERON:0001016'
    -- recursive CTE for transitive closure
)
OR s.tissue = 'UBERON:0001016';
```

This is not possible with free-text tissue labels or even with a flat controlled vocabulary. It requires the hierarchy table loaded from the UBERON ontology.

---

## 9. The labdata CLI: Complete Specification

### 9.1 Design Philosophy

`labdata` is a **thin wrapper** over PostgreSQL and filesystem operations. It does not contain business logic that could diverge between instances. All validation rules, controlled vocabularies, and schema constraints are enforced by the database. The CLI is responsible for:

1. Parsing command-line arguments
2. Connecting to PostgreSQL
3. Translating user intent into SQL operations and filesystem operations
4. Formatting output for human consumption

The CLI is a Python package (`labdata`) installable via pip. It reads its configuration (database connection string, filesystem root) from `/store/config/labdata/labdata.yaml` or the environment variable `LABDATA_CONFIG`.

### 9.2 Authentication Model

`labdata` uses the Unix username of the invoking user as the identity for all database operations. There is no separate login system. The database connection uses a shared service account with PostgreSQL row-level security (Section 16) filtering data by the user's group memberships.

On Juno, the user is identified by `$USER`. On Titan, admin operations use a dedicated `labdata-admin` system account.

### 9.3 Command Reference

---

#### `labdata import project`

Create a new project in the database and create the filesystem directory.

```
labdata import project \
    --name "DRG Pain Atlas" \
    --pi "Theodore Price" \
    --pi-email "theodore.price@utdallas.edu" \
    --grant "R01-NS123456" \
    --description "Single-cell and spatial atlas of human DRG in neuropathic pain"
```

**Actions:**
1. Generates a new `PRJ-xxxx` ID
2. Creates `/store/raw/PRJ-xxxx/` and `/store/processed/PRJ-xxxx/`
3. Creates a POSIX group `prj-xxxx` (or uses an existing one if specified via `--group`)
4. Sets directory ownership and permissions (Section 5.3)
5. Inserts a row into `projects`
6. Logs to `audit_log`

**Output:** `Created project PRJ-a4f2 "DRG Pain Atlas" at /store/raw/PRJ-a4f2/`

---

#### `labdata import sample`

Register a biological sample under a project.

```
labdata import sample \
    --project PRJ-a4f2 \
    --name "DRG-L5-donor1" \
    --species NCBITaxon:9606 \
    --tissue UBERON:0002756 \
    --disease MONDO:0005015 \
    --sex female \
    --age 52 --age-unit years \
    --donor donor-001 \
    --collection-date 2025-11-15 \
    --metadata '{"condition": "diabetic_neuropathy", "laterality": "left"}'
```

**Actions:**
1. Validates `--project` exists and user has write access
2. Validates ontology term formats
3. Generates `SMP-xxxx` ID
4. Creates `/store/raw/PRJ-a4f2/SMP-xxxx/`
5. Inserts into `biological_samples`
6. Logs to `audit_log`

**Flags:**
- `--species` (required): NCBITaxon ID
- `--tissue` (optional): UBERON ID
- `--disease` (optional): MONDO ID, omit for healthy controls
- `--cell-type` (optional): CL ID, for sorted cell populations
- `--sex` (optional): male/female/mixed/unknown
- `--age`, `--age-unit` (optional): numeric age with unit
- `--donor` (optional): donor identifier for linking samples from the same individual
- `--metadata` (optional): arbitrary JSONB

---

#### `labdata import library`

Register a library preparation from a sample.

```
labdata import library \
    --sample SMP-b7e9 \
    --name "DRG-L5-donor1-10x-3prime" \
    --assay-label scrna_10x_3prime \
    --chemistry SC3Pv3 \
    --prep-date 2025-12-01 \
    --metadata '{"10x_chip_id": "A2B3C4", "target_cells": 10000}'
```

**Actions:**
1. Validates sample exists, resolves project from sample
2. Validates `--assay-label` against controlled vocabulary
3. Derives `assay_type` (EFO ID) from `assay_label` lookup
4. Generates `LIB-xxxx` ID
5. Creates `/store/raw/{project_id}/{sample_id}/LIB-xxxx/`
6. Inserts into `libraries`

---

#### `labdata import fastq`

Ingest FASTQ files from a source directory into the canonical filesystem.

```
labdata import fastq \
    --library LIB-c3d1 \
    --source /scratch/juno/mwilde/sequencer_output/run_20251210/ \
    --sequencer "NovaSeq 6000" \
    --flow-cell "HXXXXXXX" \
    --read-config "2x150" \
    --run-date 2025-12-10 \
    --vendor in_house
```

**Actions:**
1. Validates library exists, resolves project and sample from library
2. Generates `RUN-xxxx` ID
3. Creates target directory: `/store/raw/{project_id}/{sample_id}/{library_id}/RUN-xxxx/`
4. Copies (not moves) FASTQ files from source to target using `rsync --checksum`
5. Computes SHA-256 checksums for all copied files
6. Writes `checksums.sha256` to the run directory
7. Writes `MANIFEST.json` with ingestion metadata
8. Verifies copy integrity by re-reading checksums
9. Sets file permissions to 0440, directory permissions to 0550
10. Counts files, computes total bytes
11. Inserts into `sequencing_runs` with checksums in JSONB
12. Logs to `audit_log`

**Important behaviors:**
- If `--source` contains non-FASTQ files, they are copied too (e.g., Xenium bundle files). The file type filter is controlled by `--file-pattern` (default: `*.fastq.gz`).
- If the source contains files matching checksums of an already-ingested run, the command aborts with an error explaining that this data has already been ingested as `RUN-xxxx`.
- The `--move` flag (if implemented) would delete source files after verified copy. This is NOT implemented in Phase 1 to avoid accidental data loss.
- The `--dry-run` flag shows what would be copied without copying.

---

#### `labdata register-run`

Register a completed pipeline run in the database. Called by Nextflow's `workflow.onComplete` hook or by the Hyperion stage-out block.

```
labdata register-run \
    --pipeline cellranger \
    --version 10.0.0 \
    --project PRJ-a4f2 \
    --sample SMP-b7e9 \
    --output-path /store/processed/PRJ-a4f2/cellranger/10.0.0/SMP-b7e9/ \
    --status completed \
    --params '{"chemistry": "SC3Pv3", "include_introns": true, "create_bam": true}' \
    --container "native:/groups/tprice/opt/cellranger-10.0.0" \
    --container-hash "cellranger-10.0.0" \
    --reference REF-d2b8 \
    --inputs "RUN-e8f4:sequencing_run:fastq_input" \
    --slurm-job-id 1234567 \
    --started-at "2026-03-15T10:30:00-06:00" \
    --completed-at "2026-03-15T14:45:00-06:00" \
    --nextflow-run-name "happy_darwin" \
    --nextflow-session-id "a1b2c3d4-e5f6-7890-abcd-ef1234567890"
```

**Actions:**
1. Generates `PLR-xxxx` ID
2. Computes `parameters_hash` from canonical JSON of `--params`
3. Inserts into `pipeline_runs`
4. Parses `--inputs` (format: `{id}:{type}:{role}`) and inserts into `pipeline_run_inputs`
5. Scans the output directory for files and inserts into `output_files` with file sizes
6. Marks the "primary" output file(s) based on pipeline-specific rules:
   - Cell Ranger: `filtered_feature_bc_matrix.h5`
   - Space Ranger: `filtered_feature_bc_matrix.h5`
   - Virome: `bracken_species_merged.tsv`
   - BulkRNASeq: `raw_counts.tsv`
   - SQANTI3: `*_rescue_classification.txt`
7. Logs to `audit_log`

---

#### `labdata find`

Query the database for samples, libraries, runs, or pipeline outputs matching criteria.

```
# Find all Visium samples from human DRG
labdata find samples --species NCBITaxon:9606 --tissue UBERON:0002756 --assay visium

# Find all completed Cell Ranger runs
labdata find pipeline-runs --pipeline cellranger --status completed

# Find FASTQ paths for a specific library
labdata find fastqs --library LIB-c3d1

# Find the primary output of the latest Cell Ranger run for a sample
labdata find output --sample SMP-b7e9 --pipeline cellranger --latest --primary

# Full-text search across sample names
labdata find samples --name-contains "DRG"
```

**Output formats:**
- `--format table` (default): human-readable table
- `--format csv`: CSV for piping to other tools
- `--format json`: JSON for programmatic use
- `--format paths`: one path per line (for `xargs`, shell loops)

---

#### `labdata samplesheet`

Generate a pipeline-ready samplesheet CSV from a database query.

```
# Generate Cell Ranger samplesheet for all 10x 3' libraries in a project
labdata samplesheet cellranger --project PRJ-a4f2 --assay scrna_10x_3prime

# Generate virome samplesheet for specific samples
labdata samplesheet virome --samples SMP-b7e9,SMP-c3d1

# Generate bulk RNA-seq samplesheet for a project
labdata samplesheet bulkrnaseq --project PRJ-a4f2
```

**Output:** A CSV file in the format expected by the target pipeline. Each pipeline type has its own samplesheet schema (see Section 11).

---

#### `labdata show`

Display detailed information about a specific entity.

```
labdata show project PRJ-a4f2
labdata show sample SMP-b7e9
labdata show library LIB-c3d1
labdata show run RUN-e8f4
labdata show pipeline-run PLR-f1a3
labdata show reference REF-d2b8
labdata show annotation ANN-g5c7
```

**Output:** All database fields for the entity, including related entities. For a sample, this includes its project, all libraries, all runs per library, and all pipeline runs.

---

#### `labdata status`

Show the processing status of samples in a project.

```
labdata status --project PRJ-a4f2
```

**Output:** A table showing each sample, its libraries, which pipelines have been run, the status and version of each pipeline run, and which samples have not yet been processed.

```
Sample     Library    Assay              Cell Ranger  Space Ranger  Virome
SMP-b7e9   LIB-c3d1   scrna_10x_3prime   v10.0.0 OK   -            -
SMP-c4e2   LIB-d5f3   visium             -            v3.1.1 OK    -
SMP-a1b2   LIB-e6g4   virome             -            -            v1.3.0 OK
SMP-f7h8   LIB-i9j0   scrna_10x_3prime   PENDING      -            -
```

---

#### `labdata annotate`

Store a biological interpretation as a first-class annotation.

```
labdata annotate \
    --type cell_type_annotation \
    --target PLR-f1a3 \
    --tool scanpy --tool-version 1.10.0 \
    --method leiden_clustering \
    --params '{"resolution": 0.8, "n_neighbors": 15}' \
    --content '{"clusters": {"0": "Nociceptor", "1": "Proprioceptor", "2": "A-beta mechanoreceptor", "3": "Satellite glia", "4": "Schwann cell"}}' \
    --evidence '{"marker_genes": {"0": ["SCN10A", "TRPV1", "CALCA"], "1": ["PVALB", "RUNX3"], "2": ["NTRK2", "RET"]}}' \
    --status published
```

**Actions:**
1. Validates target entity exists
2. Generates `ANN-xxxx` ID
3. If a published annotation of the same type for the same target exists, prompts for confirmation and sets the old annotation's status to `superseded`, linking via `superseded_by`
4. Inserts into `annotations`
5. Logs to `audit_log`

---

#### `labdata rebuild-views`

Regenerate the `/views/` symlink tree from the database.

```
labdata rebuild-views                    # rebuild all views
labdata rebuild-views --view by_biology  # rebuild only the biology view
labdata rebuild-views --project PRJ-a4f2 # rebuild views for one project
```

**Actions:**
1. Queries the database for all active (non-deleted, non-archived) entities
2. Deletes the target view directory tree
3. Creates symlinks according to the view schema (Section 5.1)
4. Logs rebuild timestamp and statistics

---

#### `labdata verify`

Run checksum verification on raw data.

```
labdata verify --run RUN-e8f4            # verify one run
labdata verify --project PRJ-a4f2        # verify all runs in a project
labdata verify --all                     # verify everything (slow)
labdata verify --since 2026-01-01        # verify runs ingested since a date
```

**Actions:**
1. For each file in the target run(s), reads the stored checksum from the database
2. Recomputes SHA-256 on disk
3. Compares and reports mismatches
4. Inserts result into `verification_results`
5. On failure: outputs the failing files, does NOT modify anything

---

#### `labdata qc-status`

Report the QC metrics for processed data.

```
labdata qc-status --pipeline-run PLR-f1a3
labdata qc-status --project PRJ-a4f2 --pipeline cellranger
```

**Output:** Extracts and displays QC metrics from pipeline output files. For Cell Ranger: estimated cells, reads per cell, median genes per cell, sequencing saturation. For Virome: total classified reads, top taxa, host removal rate. The metrics are read from the pipeline output files at query time (not stored separately in the database) to avoid duplication.

---

#### `labdata new-id`

Generate a new ID without creating any entity. Used for scripting and pre-allocation.

```
labdata new-id PRJ   # PRJ-a4f2
labdata new-id SMP   # SMP-b7e9
```

---

#### `labdata admin delete-raw`

Admin-only command to delete raw data. Requires explicit confirmation and reason.

```
labdata admin delete-raw --run RUN-e8f4 --reason "Duplicate of RUN-d3c2, confirmed by checksum match"
```

**Actions:**
1. Requires `labdata-admin` role
2. Logs the deletion reason to `audit_log`
3. Sets `is_deleted = TRUE`, `deleted_at = now()` on the run
4. Removes the filesystem directory
5. Updates any views that referenced this run

---

## 10. Data Flows

### 10.1 Raw Data Ingestion: Sequencer to /store/raw/

```
    Sequencer / Vendor Delivery
           |
           v
    Landing Zone on Juno
    /scratch/juno/$USER/incoming/{flow_cell_id}/
           |
           |  [User runs labdata import commands on Juno login node]
           |
           v
    (1) labdata import project --name "..." --pi "..."
           |  -> creates PRJ-xxxx in DB and /store/raw/PRJ-xxxx/
           v
    (2) labdata import sample --project PRJ-xxxx --species ... --tissue ...
           |  -> creates SMP-xxxx in DB and /store/raw/PRJ-xxxx/SMP-xxxx/
           v
    (3) labdata import library --sample SMP-xxxx --assay-label scrna_10x_3prime
           |  -> creates LIB-xxxx in DB and .../SMP-xxxx/LIB-xxxx/
           v
    (4) labdata import fastq --library LIB-xxxx --source /scratch/.../incoming/
           |
           |  Internally:
           |  a. rsync --checksum from source to /store/raw/.../LIB-xxxx/RUN-xxxx/
           |  b. Compute SHA-256 for every file
           |  c. Write checksums.sha256 and MANIFEST.json
           |  d. Verify copy by checksum comparison
           |  e. chmod 0440 files, 0550 directories
           |  f. INSERT into sequencing_runs
           |  g. INSERT into audit_log
           v
    Data is now in /store/raw/PRJ-xxxx/SMP-xxxx/LIB-xxxx/RUN-xxxx/
    Read-only, checksummed, registered in DB
           |
           |  [User can now delete the source on scratch]
           v
    /scratch/juno/$USER/incoming/ cleared
```

Steps 1-3 are typically done once per project/sample/library. Step 4 is done for each sequencing run delivery. For a new project with new samples, all four steps are needed. For additional sequencing of existing libraries, only step 4 is needed.

### 10.2 Pipeline Execution: tjp-launch to /store/processed/ to DB

```
    User on Juno login node
           |
    (1)    |  labdata samplesheet cellranger --project PRJ-a4f2 --assay scrna_10x_3prime
           |  -> writes /scratch/juno/$USER/samplesheets/cellranger_PRJ-a4f2.csv
           |     (contains sample IDs and FASTQ paths from /store/raw/)
           v
    (2)    |  tjp-setup cellranger
           |  -> copies config template to /work/$USER/pipelines/cellranger/config.yaml
           |  -> user edits config (or config is pre-populated from labdata output)
           v
    (3)    |  tjp-launch cellranger
           |  -> validates config (validate.sh)
           |  -> generates manifest.json
           |  -> sbatch cellranger_slurm_template.sh <config> <run_dir> <scratch_out> <fastq_dir>
           v
    SLURM Job Executing on Compute Node
           |
           |  [Nextflow-wrapped pipeline]
           |  - workDir: /scratch/juno/$USER/nf_work/
           |  - reads FASTQs from /store/raw/ (NFS mount)
           |  - reads reference from /store/references/ (NFS mount)
           |  - publishDir: /store/processed/PRJ-xxxx/cellranger/10.0.0/SMP-xxxx/
           |
           v
    Pipeline Completes
           |
    (4)    |  workflow.onComplete {
           |      labdata register-run \
           |        --pipeline cellranger --version 10.0.0 \
           |        --project PRJ-xxxx --sample SMP-xxxx \
           |        --output-path /store/processed/... \
           |        --status completed --params '{...}' \
           |        --inputs "RUN-xxxx:sequencing_run:fastq_input" \
           |        --reference REF-xxxx
           |  }
           v
    DB Updated:
    - pipeline_runs: new PLR-xxxx row
    - pipeline_run_inputs: links to RUN-xxxx, REF-xxxx
    - output_files: enumerated files with sizes and primary flag
    - audit_log: "register_run" entry
```

### 10.3 View Generation: DB to /views/ Symlink Tree

```
    Trigger: cron (hourly), manual (labdata rebuild-views), or DB LISTEN/NOTIFY
           |
    (1)    |  Query DB for all active entities:
           |  SELECT s.species, s.tissue, l.assay_label, p.project_id, r.fastq_path
           |  FROM sample_overview
           |  WHERE lifecycle_state = 'active'
           v
    (2)    |  Delete existing /views/ tree (or specific subtree)
           |  rm -rf /views/by_biology/ /views/by_project/ ...
           v
    (3)    |  Create by_biology symlinks:
           |  For each (species, tissue, assay, project, sample, run):
           |    mkdir -p /views/by_biology/{species}/{tissue}/{assay}/
           |    ln -s /store/raw/{project}/{sample}/{library}/{run} \
           |          /views/by_biology/{species}/{tissue}/{assay}/{project}_{sample}_{run}
           v
    (4)    |  Create by_project symlinks:
           |  For each project:
           |    mkdir -p /views/by_project/{project}/raw/
           |    mkdir -p /views/by_project/{project}/processed/
           |    ln -s /store/raw/{project}/* /views/by_project/{project}/raw/
           |    ln -s /store/processed/{project}/* /views/by_project/{project}/processed/
           v
    (5)    |  Create by_pipeline symlinks:
           |  For each (pipeline, version, project, sample):
           |    mkdir -p /views/by_pipeline/{pipeline}/{version}/
           |    ln -s /store/processed/{project}/{pipeline}/{version}/{sample} \
           |          /views/by_pipeline/{pipeline}/{version}/{project}_{sample}
           v
    (6)    |  Log rebuild to audit_log
           |  Total symlinks: N, Duration: Xms
```

The species and tissue names used in view paths are human-readable labels resolved from ontology IDs in the database. For example, `NCBITaxon:9606` becomes `homo_sapiens` and `UBERON:0002756` becomes `dorsal_root_ganglion`. These label lookups use the `ontology_terms` table (Phase 3) or a hardcoded mapping table (Phases 1-2).

### 10.4 User Data Access: Researcher to Pipeline

```
    Researcher wants to run differential expression on all DRG Visium samples
           |
    (1)    |  labdata find samples --tissue UBERON:0002756 --assay visium --format table
           |
           |  OUTPUT:
           |  sample_id  name             project    pipeline     version  status
           |  SMP-b7e9   DRG-L5-donor1    PRJ-a4f2   spaceranger  3.1.1    completed
           |  SMP-c4e2   DRG-L4-donor2    PRJ-a4f2   spaceranger  3.1.1    completed
           |  SMP-d5f3   DRG-L5-donor3    PRJ-a4f2   spaceranger  3.1.1    completed
           v
    (2)    |  labdata find output --project PRJ-a4f2 --pipeline spaceranger --primary --format paths
           |
           |  OUTPUT:
           |  /store/processed/PRJ-a4f2/spaceranger/3.1.1/SMP-b7e9/outs/filtered_feature_bc_matrix.h5
           |  /store/processed/PRJ-a4f2/spaceranger/3.1.1/SMP-c4e2/outs/filtered_feature_bc_matrix.h5
           |  /store/processed/PRJ-a4f2/spaceranger/3.1.1/SMP-d5f3/outs/filtered_feature_bc_matrix.h5
           v
    (3)    |  Researcher uses these paths in their Scanpy/Squidpy analysis notebook
           |  (directly referencing /store/processed/ paths)
           |
           |  OR:
           |
    (3')   |  labdata samplesheet custom \
           |    --project PRJ-a4f2 --pipeline spaceranger \
           |    --columns sample_id,name,output_path,tissue,disease
           |
           |  OUTPUT (CSV):
           |  sample_id,name,output_path,tissue,disease
           |  SMP-b7e9,DRG-L5-donor1,/store/processed/.../SMP-b7e9/,UBERON:0002756,MONDO:0005015
           |  SMP-c4e2,DRG-L4-donor2,/store/processed/.../SMP-c4e2/,UBERON:0002756,
           |  SMP-d5f3,DRG-L5-donor3,/store/processed/.../SMP-d5f3/,UBERON:0002756,MONDO:0005015
```

---

## 11. Nextflow Integration Architecture

### 11.1 Lab-Wide Configuration

The file `/store/config/nextflow/lab.config` is included by all Nextflow pipelines. It is the single source of shared settings.

```groovy
/*
 * Titan Lab-Wide Nextflow Configuration
 * /store/config/nextflow/lab.config
 *
 * Include in pipeline configs via:
 *   includeConfig '/store/config/nextflow/lab.config'
 *
 * This file ONLY sets parameters that apply to ALL pipelines.
 * Pipeline-specific settings belong in the pipeline's own nextflow.config.
 */

// ---------------------------------------------------------------------------
// Apptainer settings (all pipelines)
// ---------------------------------------------------------------------------
apptainer {
    enabled     = true
    autoMounts  = true
    runOptions  = '--cleanenv --bind /store:/store'
    cacheDir    = '/store/containers/singularity_cache'
}

// ---------------------------------------------------------------------------
// SLURM executor (Juno profile)
// ---------------------------------------------------------------------------
profiles {
    juno {
        process {
            executor        = 'slurm'
            queue           = 'normal'
            clusterOptions  = '--account=tprice'
            beforeScript    = 'module load apptainer && echo "SLURM_JOB_ID: $SLURM_JOB_ID"'
        }

        executor {
            name            = 'slurm'
            queueSize       = 50
            pollInterval    = '30 sec'
            submitRateLimit = '10/1min'
        }

        workDir = "/scratch/juno/${System.getenv('USER')}/nf_work"
    }
}

// ---------------------------------------------------------------------------
// Execution reports (all pipelines)
// ---------------------------------------------------------------------------
report {
    enabled   = true
    overwrite = true
}

timeline {
    enabled   = true
    overwrite = true
}

dag {
    enabled   = true
    overwrite = true
}

trace {
    enabled   = true
    overwrite = true
    fields    = 'task_id,process,tag,status,exit,submit,start,complete,duration,realtime,%cpu,peak_rss,peak_vmem,rchar,wchar'
}

// ---------------------------------------------------------------------------
// Error handling defaults
// ---------------------------------------------------------------------------
process {
    errorStrategy = { task.exitStatus in [143, 137, 104, 134, 139] ? 'retry' : 'finish' }
    maxRetries    = 2
    maxErrors     = '-1'
}

// ---------------------------------------------------------------------------
// Titan registration hook
// ---------------------------------------------------------------------------
// Individual pipelines must define workflow.onComplete to call labdata register-run
// with pipeline-specific parameters. This config provides the shared structure.
//
// Example in pipeline's main.nf:
//
// workflow.onComplete {
//     def status = workflow.success ? 'completed' : 'failed'
//     def cmd = [
//         'labdata', 'register-run',
//         '--pipeline', 'cellranger',
//         '--version', '10.0.0',
//         '--project', params.project_id,
//         '--sample', params.sample_id,
//         '--output-path', params.outdir,
//         '--status', status,
//         '--params', groovy.json.JsonOutput.toJson(params),
//         '--started-at', workflow.start.format("yyyy-MM-dd'T'HH:mm:ssXXX"),
//         '--completed-at', workflow.complete.format("yyyy-MM-dd'T'HH:mm:ssXXX"),
//         '--nextflow-run-name', workflow.runName,
//         '--nextflow-session-id', workflow.sessionId
//     ]
//     cmd.execute()
// }
```

### 11.2 publishDir Configuration by Pipeline Type

Each pipeline writes outputs to a standardized location under `/store/processed/`:

#### Cell Ranger (scRNA-seq)

```groovy
params.publishDir = "/store/processed/${params.project_id}/cellranger/${params.pipeline_version}/${params.sample_id}"

process CELLRANGER_COUNT {
    publishDir "${params.publishDir}", mode: 'copy', overwrite: false
    // Cell Ranger produces: outs/ directory with filtered_feature_bc_matrix.h5,
    // raw_feature_bc_matrix.h5, possorted_genome_bam.bam, web_summary.html, etc.
}
```

Output structure:
```
/store/processed/PRJ-xxxx/cellranger/10.0.0/SMP-xxxx/
    outs/
        filtered_feature_bc_matrix.h5    <- primary output
        filtered_feature_bc_matrix/
            barcodes.tsv.gz
            features.tsv.gz
            matrix.mtx.gz
        raw_feature_bc_matrix.h5
        possorted_genome_bam.bam
        possorted_genome_bam.bam.bai
        molecule_info.h5
        web_summary.html
        metrics_summary.csv
        cloupe.cloupe
```

#### Space Ranger (Visium)

```groovy
params.publishDir = "/store/processed/${params.project_id}/spaceranger/${params.pipeline_version}/${params.sample_id}"
```

Output structure:
```
/store/processed/PRJ-xxxx/spaceranger/3.1.1/SMP-xxxx/
    outs/
        filtered_feature_bc_matrix.h5    <- primary output
        spatial/
            aligned_fiducials.jpg
            detected_tissue_image.jpg
            tissue_positions.csv
            scalefactors_json.json
            tissue_hires_image.png
            tissue_lowres_image.png
        raw_feature_bc_matrix.h5
        possorted_genome_bam.bam
        possorted_genome_bam.bam.bai
        molecule_info.h5
        web_summary.html
        metrics_summary.csv
        cloupe.cloupe
```

#### Xenium Ranger (in situ)

```groovy
params.publishDir = "/store/processed/${params.project_id}/xeniumranger/${params.pipeline_version}/${params.sample_id}"
```

Output structure depends on the command (resegment vs. import-segmentation):
```
/store/processed/PRJ-xxxx/xeniumranger/xenium4.0/SMP-xxxx/
    outs/
        cells.csv.gz                     <- primary output
        cell_feature_matrix.h5
        cell_feature_matrix/
            barcodes.tsv.gz
            features.tsv.gz
            matrix.mtx.gz
        cell_boundaries.csv.gz
        nucleus_boundaries.csv.gz
        metrics_summary.csv
        analysis/
            clustering/
            umap/
```

#### Virome

```groovy
params.publishDir = "/store/processed/${params.project_id}/virome/${params.pipeline_version}"
// Note: virome is inherently multi-sample; individual sample outputs go
// in per-sample subdirectories, aggregate outputs go in _aggregate/
```

Output structure:
```
/store/processed/PRJ-xxxx/virome/1.3.0/
    SMP-xxxx/
        trimmed/
            SMP-xxxx_trimmed_R1.fastq.gz
            SMP-xxxx_trimmed_R2.fastq.gz
        host_removed/
            SMP-xxxx_unmapped_R1.fastq.gz
            SMP-xxxx_unmapped_R2.fastq.gz
        kraken2/
            SMP-xxxx.kraken2.report
            SMP-xxxx.kraken2.output
        bracken/
            SMP-xxxx.bracken.report
    _aggregate/
        bracken_species_merged.tsv       <- primary output
        filtered_abundance_matrix.tsv
        multiqc/
            multiqc_report.html
        pipeline_info/
            execution_report.html
            execution_timeline.html
            execution_trace.tsv
```

#### Bulk RNA-seq (BulkRNASeq and Psoma)

```groovy
params.publishDir = "/store/processed/${params.project_id}/bulkrnaseq/${params.pipeline_version}"
// OR for Psoma:
params.publishDir = "/store/processed/${params.project_id}/psoma/${params.pipeline_version}"
```

Output structure:
```
/store/processed/PRJ-xxxx/bulkrnaseq/1.0.0/
    SMP-xxxx/
        alignment/
            SMP-xxxx_Aligned.sortedByCoord.out.bam
            SMP-xxxx_Aligned.sortedByCoord.out.bam.bai
        counts/
            SMP-xxxx_htseq_counts.tsv
            SMP-xxxx_stringtie_counts.tsv
        qc/
            SMP-xxxx_fastqc.html
            SMP-xxxx_qualimap/
    _aggregate/
        raw_counts.tsv                   <- primary output
        stringtie_counts.tsv
        multiqc_report.html
```

#### SQANTI3 (Long-read RNA-seq)

```groovy
params.publishDir = "/store/processed/${params.project_id}/sqanti3/${params.pipeline_version}/${params.sample_id}"
```

Output structure:
```
/store/processed/PRJ-xxxx/sqanti3/5.5.4/SMP-xxxx/
    qc/
        SMP-xxxx_classification.txt
        SMP-xxxx_junctions.txt
        SMP-xxxx_corrected.fasta
    refqc/
        SMP-xxxx_ref_classification.txt
    filter/
        SMP-xxxx_filter_classification.txt
        SMP-xxxx_filtered.gtf
    rescue/
        SMP-xxxx_rescue_classification.txt  <- primary output
        SMP-xxxx_rescued.gtf
```

### 11.3 Samplesheet Schemas by Assay Type

#### Cell Ranger Samplesheet

```csv
sample,fastqs,transcriptome,sample_name,project_id,library_id,run_id
SMP-b7e9,/store/raw/PRJ-a4f2/SMP-b7e9/LIB-c3d1/RUN-e8f4,/store/references/homo_sapiens/GRCh38/10x/2024-A,MySample,PRJ-a4f2,LIB-c3d1,RUN-e8f4
```

#### Space Ranger Samplesheet

```csv
sample,fastqs,transcriptome,image,slide,area,sample_name,project_id,library_id,run_id
SMP-c4e2,/store/raw/PRJ-a4f2/SMP-c4e2/LIB-d5f3/RUN-f1a3,/store/references/homo_sapiens/GRCh38/10x/2024-A,/store/raw/PRJ-a4f2/SMP-c4e2/LIB-d5f3/RUN-f1a3/image.tif,V19J25-123,A1,MySample,PRJ-a4f2,LIB-d5f3,RUN-f1a3
```

#### Virome Samplesheet

```csv
sample,fastq_r1,fastq_r2,project_id,library_id,run_id
SMP-a1b2,/store/raw/PRJ-a4f2/SMP-a1b2/LIB-e6g4/RUN-g5c7/Sample1_R1_001.fastq.gz,/store/raw/PRJ-a4f2/SMP-a1b2/LIB-e6g4/RUN-g5c7/Sample1_R2_001.fastq.gz,PRJ-a4f2,LIB-e6g4,RUN-g5c7
```

#### Bulk RNA-seq Samplesheet

```csv
sample,fastq_r1,fastq_r2,strandedness,project_id,library_id,run_id
SMP-h8i9,/store/raw/PRJ-a4f2/SMP-h8i9/LIB-j0k1/RUN-l2m3/Sample1_R1_001.fastq.gz,/store/raw/PRJ-a4f2/SMP-h8i9/LIB-j0k1/RUN-l2m3/Sample1_R2_001.fastq.gz,reverse,PRJ-a4f2,LIB-j0k1,RUN-l2m3
```

#### SQANTI3 Samplesheet

```csv
sample,isoforms,project_id,library_id,run_id
SMP-n4o5,/store/raw/PRJ-a4f2/SMP-n4o5/LIB-p6q7/RUN-r8s9/collapsed_isoforms.gtf,PRJ-a4f2,LIB-p6q7,RUN-r8s9
```

All samplesheets include `project_id`, `library_id`, and `run_id` columns even though the pipelines may not consume them. These columns enable the `workflow.onComplete` hook to pass provenance information back to `labdata register-run` without re-querying the database.

### 11.4 workflow.onComplete Registration Pattern

Every Nextflow pipeline implements the same registration pattern in its `main.nf`:

```groovy
workflow.onComplete {
    if (!params.project_id) {
        log.warn "No project_id set -- skipping Titan registration"
        return
    }

    def status = workflow.success ? 'completed' : 'failed'

    // Build register-run command
    def cmd = [
        'labdata', 'register-run',
        '--pipeline', manifest.name,
        '--version', manifest.version,
        '--project', params.project_id,
        '--output-path', params.outdir,
        '--status', status,
        '--params', groovy.json.JsonOutput.toJson(params.findAll { k, v ->
            // Exclude internal/path params, keep biologically relevant params
            !k.startsWith('_') && k != 'outdir' && k != 'project_id'
        }),
        '--started-at', workflow.start.format("yyyy-MM-dd'T'HH:mm:ssXXX"),
        '--completed-at', workflow.complete.format("yyyy-MM-dd'T'HH:mm:ssXXX"),
        '--nextflow-run-name', workflow.runName,
        '--nextflow-session-id', workflow.sessionId
    ]

    // Add sample if this is a per-sample run
    if (params.sample_id) {
        cmd += ['--sample', params.sample_id]
    }

    // Add reference if applicable
    if (params.reference_id) {
        cmd += ['--reference', params.reference_id]
    }

    // Add input run IDs (comma-separated)
    if (params.input_run_ids) {
        params.input_run_ids.split(',').each { runId ->
            cmd += ['--inputs', "${runId}:sequencing_run:fastq_input"]
        }
    }

    def proc = cmd.execute()
    proc.waitFor()
    if (proc.exitValue() != 0) {
        log.error "Titan registration failed: ${proc.err.text}"
    } else {
        log.info "Titan registration successful: ${proc.text.trim()}"
    }
}
```

### 11.5 Work Directory and Resume Behavior

Nextflow's `workDir` is set to `/scratch/juno/$USER/nf_work/` (ephemeral compute storage on Juno). This directory contains intermediate files, hash-based task directories, and Nextflow's execution cache.

**Resume behavior:** Nextflow's `-resume` flag re-uses completed tasks from the work directory. This is important when a pipeline fails partway through -- the user can fix the issue and resume without re-running completed tasks. However, `-resume` depends on the work directory being intact. The scratch purge policy (Section 15) must account for this: active Nextflow work directories should not be purged while a pipeline is running or recently failed.

**publishDir interaction:** `publishDir` is set to `mode: 'copy'` (not `'move'` or `'link'`), which copies final outputs from the work directory to `/store/processed/`. This means the work directory can be safely deleted after the pipeline completes and outputs have been verified. The `overwrite: false` setting prevents a resumed run from corrupting previously published outputs.

---

## 12. Hyperion Compute Integration

### 12.1 What Changes

The existing Hyperion Compute framework (`tjp-launch`, `tjp-setup`, `tjp-edit`, `tjp-test`) continues to function during the migration period. The following changes are needed:

#### SLURM Templates: Stage-Out Block Modification

The current stage-out block in SLURM templates rsyncs outputs to `/work/$USER/pipelines/{pipeline}/runs/{timestamp}/`. This changes to write directly to `/store/processed/`:

**Current (e.g., `cellranger_slurm_template.sh`):**
```bash
# --- Stage-out: archive results from scratch to work ---
if [ -n "$RUN_DIR" ] && [ -n "$SCRATCH_OUTPUT_DIR" ]; then
    echo "Copying outputs: $SCRATCH_OUTPUT_DIR/ -> $RUN_DIR/outputs/"
    mkdir -p "$RUN_DIR/outputs"
    rsync -a --checksum "$SCRATCH_OUTPUT_DIR/" "$RUN_DIR/outputs/"
    ...
fi
```

**New:**
```bash
# --- Stage-out: publish results to Titan /store/ ---
TITAN_OUTPUT_DIR="/store/processed/${PROJECT_ID}/${PIPELINE}/${VERSION}/${SAMPLE_ID}"
if [ -n "$SCRATCH_OUTPUT_DIR" ]; then
    echo "[HYPERION] Publishing to Titan: $TITAN_OUTPUT_DIR"
    mkdir -p "$TITAN_OUTPUT_DIR"
    rsync -a --checksum "$SCRATCH_OUTPUT_DIR/" "$TITAN_OUTPUT_DIR/"

    echo "Verifying publish integrity..."
    VERIFY_DIFF=$(rsync -a --checksum --dry-run "$SCRATCH_OUTPUT_DIR/" "$TITAN_OUTPUT_DIR/" 2>&1)
    if [ -z "$VERIFY_DIFF" ]; then
        echo "[HYPERION] Publish verification PASSED"
    else
        echo "[HYPERION] WARNING: Publish verification detected differences."
        echo "$VERIFY_DIFF"
    fi
fi

# --- Register in Titan DB ---
labdata register-run \
    --pipeline "$PIPELINE" \
    --version "$VERSION" \
    --project "$PROJECT_ID" \
    --sample "$SAMPLE_ID" \
    --output-path "$TITAN_OUTPUT_DIR" \
    --status completed \
    --slurm-job-id "$SLURM_JOB_ID" \
    --container "$CONTAINER" \
    --container-hash "$(compute_sif_checksum "$CONTAINER")"
```

#### tjp-launch: Samplesheet Generation Integration

`tjp-launch` gains the ability to call `labdata samplesheet` to generate pipeline input files automatically:

```bash
# In tjp-launch, after config validation:
if command -v labdata &>/dev/null && yaml_has "$config" "project_id"; then
    PROJECT_ID=$(yaml_get "$config" "project_id")
    ASSAY_LABEL=$(yaml_get "$config" "assay_label" 2>/dev/null || echo "")
    if [ -n "$PROJECT_ID" ] && [ -n "$ASSAY_LABEL" ]; then
        info "Generating samplesheet from Titan DB..."
        labdata samplesheet "$pipeline" \
            --project "$PROJECT_ID" \
            --assay "$ASSAY_LABEL" \
            --output "$run_dir/samplesheet.csv"
    fi
fi
```

#### Config Templates: New Fields

Config templates gain two new optional fields:

```yaml
# Titan integration (optional -- leave blank to use manual paths)
project_id: PRJ-a4f2    # Titan project ID for output path and DB registration
sample_id: SMP-b7e9     # Titan sample ID (for per-sample pipelines)
```

When these fields are populated, `tjp-launch` uses them to compute the output path and enable DB registration. When they are blank, the pipeline runs in legacy mode with user-specified paths.

### 12.2 What Stays the Same

- `tjp-setup` continues to copy config templates and create run directories
- `tjp-edit` continues to open configs in the user's editor
- `tjp-test` continues to run validation tests
- The config YAML format is backward-compatible (new fields are optional)
- The manifest.json is still generated (now also stored as JSONB in the DB)
- Container and tool path discovery is unchanged
- SLURM resource profiles are unchanged

### 12.3 Migration Path for Existing Data

Existing processed data under `/work/$USER/pipelines/` can be migrated to Titan in two phases:

**Phase A: Register existing runs (metadata only).**
A migration script scans existing `manifest.json` files, extracts provenance information, creates the corresponding DB records (projects, samples, libraries, pipeline_runs), and records the current `/work/` paths. No data is moved.

**Phase B: Move outputs to /store/processed/ (optional).**
For runs worth preserving, rsync outputs from `/work/$USER/pipelines/{pipeline}/runs/{timestamp}/outputs/` to `/store/processed/{project_id}/{pipeline}/{version}/{sample_id}/`. Update the DB record with the new path.

Phase B is optional -- old runs that will never be referenced again can be left in place or deleted. The migration script generates a report listing all existing runs and their recommended disposition (migrate, archive, or delete).

---

## 13. Semantic Layer Architecture

### 13.1 The Four Levels

The semantic layer matures across four levels, each building on the previous:

**Level 1: Controlled String Fields (Phase 1)**
Core entity tables have structured columns with CHECK constraints: `species`, `tissue`, `disease`, `assay_label`. These enable exact-match queries. No hierarchy, no inference.

**Level 2: JSONB Metadata (Phase 1)**
The `metadata` JSONB columns on every table enable arbitrary key-value pairs without schema changes. This is the "escape valve" for metadata that does not fit into structured columns. GIN indexes enable querying into JSONB.

**Level 3: Ontology-Grounded Hierarchy (Phase 3)**
The `ontology_terms` and `ontology_hierarchy` tables are loaded with curated subsets of CL, UBERON, EFO, NCBITaxon, and MONDO. Queries can now traverse the hierarchy: "find all samples from nervous system tissue" returns DRG, spinal cord, brain, and every other nervous tissue the lab has profiled.

Recursive CTEs in PostgreSQL enable transitive closure queries:

```sql
WITH RECURSIVE descendants AS (
    SELECT child_id, parent_id, 1 AS depth
    FROM ontology_hierarchy
    WHERE parent_id = 'UBERON:0001016'  -- nervous system

    UNION ALL

    SELECT h.child_id, h.parent_id, d.depth + 1
    FROM ontology_hierarchy h
    JOIN descendants d ON h.parent_id = d.child_id
    WHERE d.depth < 10  -- safety limit
)
SELECT DISTINCT s.*
FROM biological_samples s
JOIN descendants d ON s.tissue = d.child_id;
```

**Level 4: Knowledge Graph (Phase 4)**
Neo4j property graph captures cross-modal relationships that are awkward in the relational model:

- "Cell type X in dataset A corresponds to cell type Y in dataset B" (cross-dataset annotation alignment)
- "Gene program P is active in spatial niche N" (spatial-transcriptomic integration)
- "Trajectory T in scRNA-seq maps to region R in Visium" (cross-modal projection)
- "Finding F from paper P supports annotation A" (literature evidence linking)

### 13.2 The Annotation Entity Model

Annotations are biological interpretations stored as first-class database entities. Each annotation has:

**Identity:** `ANN-xxxx` ID, type, version, status (draft/published/superseded/retracted)

**Provenance:** who created it (`created_by`), when, using what tool (`tool_name`, `tool_version`), with what method and parameters

**Target:** what entity is being annotated (`target_type`, `target_id`). The target is typically a `pipeline_run` (annotations are tied to a specific version of processed data)

**Content:** the annotation payload as JSONB, whose schema varies by annotation type:

#### Cell Type Annotation

```json
{
    "annotation_type": "cell_type_annotation",
    "content": {
        "method": "leiden_clustering",
        "resolution": 0.8,
        "n_clusters": 12,
        "clusters": {
            "0": {"label": "Nociceptor", "cell_ontology_id": "CL:0000198", "n_cells": 2340},
            "1": {"label": "Proprioceptor", "cell_ontology_id": "CL:0000512", "n_cells": 1856},
            "2": {"label": "A-beta mechanoreceptor", "cell_ontology_id": "CL:0000199", "n_cells": 1203},
            "3": {"label": "Satellite glial cell", "cell_ontology_id": "CL:0000683", "n_cells": 3421},
            "4": {"label": "Schwann cell", "cell_ontology_id": "CL:0002573", "n_cells": 2100}
        }
    },
    "evidence": {
        "marker_genes": {
            "0": ["SCN10A", "TRPV1", "CALCA", "SCN9A"],
            "1": ["PVALB", "RUNX3", "NTRK3"],
            "2": ["NTRK2", "RET", "MAFA"]
        },
        "reference_atlas": "Tavares-Ferreira et al. 2022, DOI:10.1126/scitranslmed.abj8186"
    }
}
```

#### Differential Expression Result

```json
{
    "annotation_type": "de_result",
    "content": {
        "comparison": "diabetic_neuropathy_vs_control",
        "method": "DESeq2",
        "test": "Wald",
        "n_up": 342,
        "n_down": 287,
        "top_up_genes": [
            {"gene": "SCN9A", "log2fc": 2.34, "padj": 1.2e-15},
            {"gene": "TRPV1", "log2fc": 1.87, "padj": 3.4e-12}
        ],
        "top_down_genes": [
            {"gene": "PVALB", "log2fc": -1.95, "padj": 2.1e-10}
        ],
        "full_results_path": "/store/processed/PRJ-xxxx/bulkrnaseq/1.0.0/_aggregate/de_results.csv"
    }
}
```

#### Spatial Niche Definition

```json
{
    "annotation_type": "spatial_niche",
    "content": {
        "method": "squidpy.gr.spatial_neighbors + leiden",
        "n_niches": 5,
        "niches": {
            "0": {"label": "Neuronal core", "dominant_cell_types": ["Nociceptor", "Proprioceptor"]},
            "1": {"label": "Glial envelope", "dominant_cell_types": ["Satellite glia", "Schwann cell"]},
            "2": {"label": "Vascular zone", "dominant_cell_types": ["Endothelial", "Pericyte"]}
        }
    }
}
```

#### Trajectory / Pseudotime

```json
{
    "annotation_type": "trajectory",
    "content": {
        "method": "diffusion_pseudotime",
        "root_cell_type": "Neural crest progenitor",
        "terminal_states": ["Nociceptor", "Proprioceptor", "Mechanoreceptor"],
        "n_branch_points": 2,
        "key_transition_genes": {
            "branch_1": ["RUNX3", "NTRK3"],
            "branch_2": ["SCN10A", "TRPV1"]
        }
    }
}
```

### 13.3 Neo4j Graph Schema (Phase 4)

#### Node Types

| Node Label | Properties | Maps From |
|-----------|-----------|-----------|
| `:Project` | `id`, `name`, `pi_name` | `projects` table |
| `:Sample` | `id`, `name`, `species`, `tissue`, `disease` | `biological_samples` table |
| `:Library` | `id`, `assay_label`, `chemistry` | `libraries` table |
| `:SequencingRun` | `id`, `run_date`, `sequencer` | `sequencing_runs` table |
| `:PipelineRun` | `id`, `pipeline`, `version`, `status` | `pipeline_runs` table |
| `:Reference` | `id`, `assembly`, `source`, `version` | `reference_genomes` table |
| `:Annotation` | `id`, `type`, `status`, `version` | `annotations` table |
| `:CellType` | `cl_id`, `label` | CL ontology |
| `:Tissue` | `uberon_id`, `label` | UBERON ontology |
| `:Gene` | `symbol`, `ensembl_id` | gene reference |
| `:GeneProgram` | `id`, `name`, `n_genes` | annotation content |
| `:SpatialNiche` | `id`, `label` | annotation content |
| `:OntologyTerm` | `term_id`, `ontology`, `label` | `ontology_terms` table |

#### Relationship Types

```
(:Project)-[:CONTAINS]->(:Sample)
(:Sample)-[:HAS_LIBRARY]->(:Library)
(:Library)-[:PRODUCED]->(:SequencingRun)
(:SequencingRun)-[:INPUT_TO]->(:PipelineRun)
(:PipelineRun)-[:USED_REFERENCE]->(:Reference)
(:PipelineRun)-[:PRODUCED_OUTPUT {file_type, path}]->(:OutputFile)
(:Annotation)-[:ANNOTATES]->(:PipelineRun)
(:Annotation)-[:SUPERSEDES]->(:Annotation)
(:Annotation)-[:IDENTIFIES_CELL_TYPE]->(:CellType)
(:Annotation)-[:DEFINES_NICHE]->(:SpatialNiche)
(:Annotation)-[:CONTAINS_GENE]->(:Gene)
(:CellType)-[:IS_A]->(:CellType)                     -- ontology hierarchy
(:Tissue)-[:PART_OF]->(:Tissue)                       -- ontology hierarchy
(:CellType)-[:FOUND_IN]->(:Tissue)                    -- cross-ontology
(:GeneProgram)-[:ACTIVE_IN]->(:CellType)
(:GeneProgram)-[:ACTIVE_IN_NICHE]->(:SpatialNiche)
(:Sample)-[:FROM_TISSUE]->(:Tissue)
(:Sample)-[:HAS_DISEASE]->(:Disease)
```

#### PROV-O Mapping

The W3C PROV-O vocabulary (Entity, Activity, Agent) maps to Titan entities:

| PROV-O Concept | Titan Entity | Example |
|---------------|-------------|---------|
| `prov:Entity` | Sample, SequencingRun, PipelineRun output, Reference, Annotation | A FASTQ file set, a count matrix |
| `prov:Activity` | PipelineRun | Cell Ranger count execution |
| `prov:Agent` | User (launched_by), Pipeline (software agent), Container | mwilde, cellranger 10.0.0 |
| `prov:wasGeneratedBy` | OutputFile -> PipelineRun | Count matrix was generated by PLR-f1a3 |
| `prov:used` | PipelineRun -> SequencingRun, Reference | PLR-f1a3 used RUN-e8f4 and REF-d2b8 |
| `prov:wasAssociatedWith` | PipelineRun -> User, Pipeline | PLR-f1a3 was launched by mwilde using cellranger |
| `prov:wasDerivedFrom` | Annotation -> PipelineRun output | Cell type annotation derived from scRNA-seq output |
| `prov:wasRevisionOf` | Annotation -> Annotation (parent) | v2 cell type annotation revises v1 |

### 13.4 PostgreSQL to Neo4j Synchronization

The graph is populated from the relational database by a sync process:

1. **Initial load:** A `labdata admin sync-graph` command reads all entities from PostgreSQL and creates corresponding nodes and relationships in Neo4j.
2. **Incremental sync:** After each `labdata` write operation (import, register-run, annotate), the CLI optionally pushes the affected entities to Neo4j via the Neo4j Python driver.
3. **Consistency:** The relational DB is always authoritative. If the graph drifts, `sync-graph` can rebuild it from scratch.

Entity IDs (PRJ-xxxx, SMP-xxxx, etc.) are used as the shared key between PostgreSQL and Neo4j.

---

## 14. Reference Data Management

### 14.1 The /store/references/ Hierarchy

```
/store/references/
    homo_sapiens/
        GRCh38/
            gencode/
                v48/
                    PROVENANCE.yaml
                    gencode.v48.primary_assembly.annotation.gtf
                    GRCh38.primary_assembly.genome.fa
                    GRCh38.primary_assembly.genome.fa.fai
                v47/
                    PROVENANCE.yaml
                    ...
            10x/
                2024-A/
                    PROVENANCE.yaml
                    refdata-gex-GRCh38-2024-A/
                        fasta/
                        genes/
                        star/
                    refdata-gex-GRCh38-2024-A.tar.gz  (kept for re-extraction)
            ensembl/
                112/
                    PROVENANCE.yaml
                    ...
        T2T-CHM13/
            ncbi/
                v2.0/
                    PROVENANCE.yaml
                    ...
    mus_musculus/
        GRCm39/
            gencode/
                vM35/
                    PROVENANCE.yaml
                    ...
            10x/
                2024-A/
                    PROVENANCE.yaml
                    refdata-gex-GRCm39-2024-A/
                    ...
    rattus_norvegicus/
        mRatBN7.2/
            ensembl/
                112/
                    PROVENANCE.yaml
                    ...
    kraken2_dbs/
        viral/
            v1/
                PROVENANCE.yaml
                hash.k2d
                opts.k2d
                taxo.k2d
        pluspf/
            v1/
                PROVENANCE.yaml
                ...
```

### 14.2 PROVENANCE.yaml Schema

Every reference directory contains a `PROVENANCE.yaml` that records exactly how the reference was obtained and built:

```yaml
# PROVENANCE.yaml — Reference provenance record
# This file is the authoritative record of how this reference was obtained.

reference_id: REF-d2b8
species: NCBITaxon:9606
assembly: GRCh38
source: gencode
version: v48

download:
    url: https://ftp.ebi.ac.uk/pub/databases/gencode/Gencode_human/release_48/
    date: 2025-10-15
    downloaded_by: mwilde
    files:
        - name: gencode.v48.primary_assembly.annotation.gtf
          url: https://ftp.ebi.ac.uk/pub/databases/gencode/Gencode_human/release_48/gencode.v48.primary_assembly.annotation.gtf.gz
          sha256: abc123...
          size_bytes: 1234567890
        - name: GRCh38.primary_assembly.genome.fa
          url: https://ftp.ebi.ac.uk/pub/databases/gencode/Gencode_human/release_48/GRCh38.primary_assembly.genome.fa.gz
          sha256: def456...
          size_bytes: 9876543210

indexes:
    star:
        built_date: 2025-10-16
        built_by: mwilde
        star_version: "2.7.11b"
        parameters:
            sjdbOverhang: 149
            genomeSAindexNbases: 14
        index_path: star_index/
        index_sha256: ghi789...
    hisat2:
        built_date: 2025-10-16
        built_by: mwilde
        hisat2_version: "2.2.1"
        index_prefix: hisat2_index/gencode48
        index_sha256: jkl012...

notes: |
    Primary assembly only (no ALT contigs, no patches).
    GTF filtered to protein_coding, lncRNA, and miRNA biotypes for bulk RNA-seq.
    Full GTF retained in gencode.v48.primary_assembly.annotation.full.gtf.
```

### 14.3 Current Lab References Mapped to New Structure

| Current Path | New Path | REF ID |
|-------------|----------|--------|
| `/groups/tprice/pipelines/references/star_index` | `/store/references/homo_sapiens/GRCh38/gencode/v48/star_index/` | REF-xxxx |
| `/groups/tprice/pipelines/references/gencode.v48.primary_assembly.annotation.gtf` | `/store/references/homo_sapiens/GRCh38/gencode/v48/gencode.v48.primary_assembly.annotation.gtf` | (same REF) |
| `/groups/tprice/pipelines/references/hisat2_index/gencode48` | `/store/references/homo_sapiens/GRCh38/gencode/v48/hisat2_index/gencode48` | (same REF) |
| `/groups/tprice/pipelines/references/filter.bed` | `/store/references/homo_sapiens/GRCh38/gencode/v48/filter.bed` | (same REF) |
| `/groups/tprice/pipelines/references/blacklist.bed` | `/store/references/homo_sapiens/GRCh38/gencode/v48/blacklist.bed` | (same REF) |
| `/groups/tprice/pipelines/references/refdata-gex-GRCh38-2024-A` | `/store/references/homo_sapiens/GRCh38/10x/2024-A/refdata-gex-GRCh38-2024-A/` | REF-xxxx |
| `/groups/tprice/pipelines/references/kraken2_viral_db` | `/store/references/kraken2_dbs/viral/v1/` | REF-xxxx |

### 14.4 The No-"current"-Symlink Rule

There is no `/store/references/homo_sapiens/GRCh38/gencode/current` symlink. This is a deliberate design decision.

A "current" symlink creates a silent provenance break. Consider: a user writes a pipeline config pointing to `.../gencode/current/annotation.gtf`. The symlink points to `v48`. Six months later, the lab loads `v49` and updates the symlink. Now all new pipeline runs use a different reference, but nothing in the config or pipeline logs records this change. The provenance is broken.

Instead, every pipeline config and samplesheet must specify the exact version path. The `labdata samplesheet` command resolves the correct reference path from the database based on the reference ID associated with the library.

### 14.5 Index Building Strategy

Aligner indexes (STAR, HISAT2, BWA, minimap2) are built centrally and stored alongside the reference they are derived from. They are not built per-user.

Index building is recorded in `PROVENANCE.yaml` with the aligner version and parameters. If a new aligner version requires a new index format, the old index is retained (for reproducibility of old pipeline runs) and the new index is built alongside it:

```
/store/references/homo_sapiens/GRCh38/gencode/v48/
    star_index_2.7.11b/    # STAR 2.7.11b index
    star_index_2.8.0a/     # STAR 2.8.0a index (if needed)
    hisat2_index/           # HISAT2 index
```

The `reference_genomes.index_status` JSONB column tracks which indexes have been built:

```json
{
    "star_2.7.11b": {"path": "star_index_2.7.11b/", "built": "2025-10-16"},
    "hisat2_2.2.1": {"path": "hisat2_index/", "built": "2025-10-16"}
}
```

---

## 15. Data Lifecycle and Storage Tiers

### 15.1 Storage Tier Definitions

| Tier | Location | Access Speed | Cost | Retention |
|------|----------|-------------|------|-----------|
| **Hot** | `/store/raw/`, `/store/processed/` on Titan primary storage | NFS read speed (100+ MB/s) | Highest | Active projects |
| **Warm** | Same filesystem, flagged in DB | Same | Same | Completed projects, still referenced |
| **Cold** | Compressed archive (tar.gz) on high-density storage or tape | Minutes to hours for retrieval | Lower | Completed and published projects |
| **Archive** | Off-site backup (cloud or tape) | Hours to days | Lowest | Legal/grant compliance retention |
| **Scratch** | `/scratch/juno/$USER/` | Local disk speed | Ephemeral | Active compute; purged after 30 days of inactivity |

### 15.2 Lifecycle State Transitions

```
    active --> archiving --> archived --> restoring --> active
       |                       |
       v                       v
    pending_delete          pending_delete
       |                       |
       v                       v
    deleted                  deleted
```

Transitions are recorded in `audit_log` and reflected in the `lifecycle_state` column on entity tables.

### 15.3 Policies

**Raw data:**
- Remains `active` for the duration of the project
- Transitions to `archived` when the project is marked complete AND the PI approves archival
- Archived raw data is compressed (tar.gz), moved to cold storage, and the original files are replaced with a placeholder file indicating the archive location
- Raw data is NEVER deleted without PI written approval
- Retention: minimum 10 years after publication, or as required by grant terms

**Processed data:**
- The latest version for each (pipeline, sample) pair remains `active`
- Previous versions transition to `warm` (still accessible but candidates for archival) after 90 days
- `warm` processed data transitions to `archived` after 1 year with no access
- Superseded pipeline versions (e.g., Cell Ranger 9.x after 10.x is run) are candidates for `pending_delete` after PI approval
- The aggregate outputs (`_aggregate/`) are retained longer than per-sample outputs because they contain the summary data used in publications

**Work directory purge (Juno /scratch/):**
- Nextflow work directories on `/scratch/juno/$USER/nf_work/` are purged after 14 days of inactivity (no file modifications)
- Exception: work directories with a `.keep` marker file are exempt from purge until the marker is removed
- The purge is a cron job on Juno, not managed by Titan
- `tjp-launch` outputs a reminder: "Your work directory will be purged in 14 days. Use -resume before then if you need to restart."

### 15.4 Lifecycle State Tracking

The `lifecycle_state` column exists on `projects`, `biological_samples`, `sequencing_runs`, and `pipeline_runs`. When a project transitions to `archived`, all its samples, runs, and pipeline runs also transition.

A project-level lifecycle change cascades:

```sql
-- Archive a project and all its children
UPDATE projects SET lifecycle_state = 'archiving' WHERE project_id = 'PRJ-a4f2';
UPDATE biological_samples SET lifecycle_state = 'archiving'
    WHERE project_id = 'PRJ-a4f2' AND lifecycle_state = 'active';
UPDATE sequencing_runs SET lifecycle_state = 'archiving'
    WHERE library_id IN (
        SELECT library_id FROM libraries
        WHERE sample_id IN (
            SELECT sample_id FROM biological_samples WHERE project_id = 'PRJ-a4f2'
        )
    ) AND lifecycle_state = 'active';
UPDATE pipeline_runs SET lifecycle_state = 'archiving'
    WHERE project_id = 'PRJ-a4f2' AND lifecycle_state = 'active';
```

### 15.5 Audit and Verification System

**Scheduled verification:**
- Weekly: random 10% sample of raw data files, checksum verification
- Monthly: full checksum verification of all raw data
- On-demand: `labdata verify --project PRJ-xxxx`

**Verification results** are stored in the `verification_results` table, enabling trend analysis (increasing failure rate could indicate storage hardware degradation).

**Filesystem-DB consistency check:**
- Daily: compare the set of paths in `sequencing_runs.fastq_path` against the actual filesystem under `/store/raw/`. Report orphaned directories (on disk but not in DB) and missing data (in DB but not on disk).
- The check runs as a cron job and sends alerts via email or Slack webhook.

---

## 16. Security and Access Control

### 16.1 Filesystem Permission Model (POSIX + ACLs)

The primary access control mechanism is Unix groups. Each project has a corresponding POSIX group (`prj-{project_id}`). Users are added to project groups by an administrator.

```
Group: prj-PRJ-a4f2
Members: mwilde, jsmith, agarcia

Group: titan-admin
Members: mwilde

Group: titan-ref
Members: (system group, no human members needed)
```

The setgid bit on project directories ensures that files created by any group member are accessible to all group members.

**POSIX ACL extensions** (if the filesystem supports them) enable finer-grained control:

```bash
# Give a collaborator read-only access to a specific project
setfacl -R -m u:collaborator:rx /store/raw/PRJ-a4f2/
setfacl -R -d -m u:collaborator:rx /store/raw/PRJ-a4f2/
```

### 16.2 PostgreSQL Access Control

**Roles:**

```sql
-- Service role used by labdata CLI (all read, controlled write)
CREATE ROLE labdata_service LOGIN PASSWORD 'configured_in_labdata.yaml';
GRANT SELECT ON ALL TABLES IN SCHEMA public TO labdata_service;
GRANT INSERT ON projects, biological_samples, libraries, sequencing_runs,
    pipeline_runs, pipeline_run_inputs, output_files, annotations, audit_log,
    verification_results TO labdata_service;
GRANT UPDATE ON projects, biological_samples, libraries, sequencing_runs,
    pipeline_runs, annotations TO labdata_service;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO labdata_service;

-- Admin role for schema changes, data deletion, ontology management
CREATE ROLE labdata_admin LOGIN PASSWORD 'configured_separately';
GRANT ALL PRIVILEGES ON ALL TABLES IN SCHEMA public TO labdata_admin;
GRANT ALL PRIVILEGES ON ALL SEQUENCES IN SCHEMA public TO labdata_admin;

-- Read-only role for reporting and views
CREATE ROLE labdata_readonly LOGIN PASSWORD 'configured_separately';
GRANT SELECT ON ALL TABLES IN SCHEMA public TO labdata_readonly;
```

**Row-level security (RLS) considerations:**
RLS could restrict users to seeing only projects they belong to. However, for a lab of 5-15 people where all data is collaborative, RLS adds complexity without clear benefit in Phase 1. It is deferred to Phase 3 or later, when multi-PI scope may require true data isolation.

### 16.3 Authentication Model

**Titan to Juno:** The `labdata` CLI on Juno connects to PostgreSQL on Titan using the `labdata_service` role. The password is stored in `/store/config/labdata/labdata.yaml` (readable by the `titan-admin` group). The connection string is:

```yaml
# /store/config/labdata/labdata.yaml
database:
    host: titan.utdallas.edu   # or IP address
    port: 5432
    dbname: titan
    user: labdata_service
    password: "${LABDATA_DB_PASSWORD}"  # resolved from environment variable
    sslmode: require

filesystem:
    store_root: /store
    views_root: /views

logging:
    level: INFO
    file: /var/log/labdata/labdata.log
```

**User identity:** The `labdata` CLI records the invoking user's Unix `$USER` in all audit log entries and `launched_by`/`created_by` fields. It does not maintain its own user accounts. This means the security boundary is Unix authentication -- if you can SSH to Juno as user X, you can run `labdata` commands as user X.

**Admin privilege:** Admin commands (`labdata admin *`) require membership in the `titan-admin` Unix group, checked by the CLI before executing.

### 16.4 Principle of Least Privilege

- Regular users can read all data (the lab is collaborative) but can only write to their own project directories (enforced by filesystem permissions)
- Regular users can INSERT into the database (import, register-run, annotate) but cannot UPDATE or DELETE records outside the `labdata` CLI's controlled operations
- The `labdata` CLI enforces business rules (e.g., only the creator of an annotation can supersede it) at the application level
- Direct SQL access to the database is available for read-only queries but not for writes (the `labdata_readonly` role)
- Root/admin access is required for: raw data deletion, filesystem permission changes, schema migrations, ontology loading

---

## 17. Build Sequence and Dependencies

### Phase 1: Foundation (Weeks 1-6)

**Goal:** Titan is a working server with a filesystem, database, and basic CLI. No data has been ingested yet, but the infrastructure is ready.

```
Week 1-2: Hardware + OS
    [DECISION REQUIRED: hardware selection (Section 18)]
    -> Install OS (Ubuntu Server 24.04 LTS recommended)
    -> Configure storage (ZFS recommended for checksums and snapshots)
    -> Configure NFS export of /store/
    -> Mount /store/ on Juno login + compute nodes

Week 2-3: Filesystem + PostgreSQL
    -> Create /store/ directory tree (raw, processed, references, containers, config)
    -> Install PostgreSQL 16+
    -> Run schema creation SQL (Section 7)
    -> Create roles and permissions
    -> Write labdata.yaml configuration
    -> Install labdata CLI (pip install from private repo)

Week 3-4: Core labdata CLI
    -> Implement: new-id, import project/sample/library/fastq
    -> Implement: show, find (basic queries)
    -> Implement: register-run
    -> Unit tests for all commands
    -> Integration test: import a test project end-to-end

Week 5-6: Reference migration
    -> Copy existing references from /groups/tprice/pipelines/references/ to /store/references/
    -> Write PROVENANCE.yaml for each reference
    -> Register references in DB
    -> Update Hyperion config templates to point to /store/references/

MILESTONE: labdata import project + sample + library + fastq works end-to-end.
A user on Juno can create a project, import FASTQs, and see them in the DB.
```

**Dependencies:** Hardware selection must be completed before any other work. NFS mount must work before labdata CLI can be tested from Juno. PostgreSQL must be running before labdata CLI can be implemented.

**Can be parallelized:**
- PostgreSQL schema design (already done in this document) and labdata CLI coding can start before hardware arrives, using a local PostgreSQL instance for development
- PROVENANCE.yaml authoring for existing references can start immediately

### Phase 2: Ingest and Run (Weeks 7-12)

**Goal:** Existing data is migrated into Titan. New pipeline runs write to `/store/processed/` and register in the DB. Titan is delivering value to the lab.

```
Week 7-8: Existing data migration
    -> Migration script: scan /work/$USER/pipelines/ for manifest.json files
    -> Register existing projects, samples, libraries, runs in DB
    -> Selectively migrate important processed outputs to /store/processed/
    -> Import active project FASTQs to /store/raw/

Week 8-10: Nextflow + Hyperion integration
    -> Write lab.config (/store/config/nextflow/lab.config)
    -> Modify virome pipeline: add publishDir to /store/, add workflow.onComplete
    -> Modify SLURM templates: stage-out to /store/processed/, call labdata register-run
    -> Add project_id/sample_id fields to config templates
    -> Integration test: tjp-launch cellranger with Titan integration

Week 10-11: Samplesheet generation
    -> Implement labdata samplesheet for all pipeline types
    -> Test with each pipeline: cellranger, spaceranger, xeniumranger, virome, bulkrnaseq, psoma, sqanti3
    -> Integrate samplesheet generation into tjp-launch

Week 11-12: User training + stabilization
    -> Document new workflow
    -> Train lab members on labdata CLI
    -> Run real projects through the new system
    -> Fix issues discovered during real use

MILESTONE: All new pipeline runs go through Titan. Samplesheets are generated from
the DB. Outputs are written to /store/processed/. Every run has a DB record.
This is the Minimum Viable System -- the point at which Titan delivers value.
```

**Dependencies:** Phase 1 must be complete. The NFS mount must handle concurrent access from multiple SLURM jobs (performance testing needed). The labdata CLI must be stable enough for production use.

### Phase 3: Views and Lifecycle (Weeks 13-18)

**Goal:** Views make data browsable. Lifecycle management prevents unbounded storage growth. Checksums provide data integrity assurance.

```
Week 13-14: View generator
    -> Implement labdata rebuild-views
    -> Set up hourly cron job
    -> Test all view types (by_biology, by_project, by_pipeline, by_date)

Week 15-16: Verification system
    -> Implement labdata verify
    -> Set up weekly cron for random sampling
    -> Set up monthly full verification
    -> Implement filesystem-DB consistency check
    -> Set up alerting (email or Slack)

Week 17-18: Lifecycle management
    -> Implement lifecycle state transitions in labdata
    -> Implement work directory purge cron on Juno
    -> Define and document lifecycle policies per data type
    -> Implement labdata admin archive and labdata admin restore

MILESTONE: Views are live and regenerating. Checksums are verified weekly.
The lab has a policy for data lifecycle.
```

### Phase 4: Semantic Layer (Weeks 19-30)

**Goal:** Ontology-grounded queries and the knowledge graph enable biological reasoning over the data.

```
Week 19-22: Ontology integration
    -> Load curated subsets of CL, UBERON, EFO, NCBITaxon, MONDO into ontology_terms
    -> Load hierarchy relationships into ontology_hierarchy
    -> Implement subsumption queries in labdata find
    -> Implement ontology validation warnings in labdata import

Week 23-26: Annotation system
    -> Implement labdata annotate for all annotation types
    -> Implement annotation versioning (supersede workflow)
    -> Implement labdata find annotations --type ... --target ...
    -> Import existing annotations from lab notebooks/papers

Week 27-30: Neo4j knowledge graph
    -> Install and configure Neo4j
    -> Implement labdata admin sync-graph
    -> Implement graph queries in labdata (labdata graph query ...)
    -> Build cross-modal relationship discovery tools

MILESTONE: A researcher can query "find all cell types annotated in DRG tissue
across all datasets" and get a unified answer from the knowledge graph.
```

### Critical Path

The critical path runs through: **hardware selection -> OS install -> NFS mount -> PostgreSQL -> labdata CLI core -> SLURM template modification -> samplesheet generation**. Every subsequent feature depends on this chain being completed first.

The single highest-risk item is the NFS mount performance. If NFS is too slow for pipelines to read multi-gigabyte FASTQ files during processing, the architecture must be revised (e.g., adding a pre-stage copy to /scratch/ before pipeline execution, which partially undermines Principle 1).

---

## 18. Open Decisions

### 18.1 Storage Hardware

**Decision:** What storage system does Titan use?

**Options:**
- **NAS appliance** (Synology, QNAP, TrueNAS): Easy to set up, ZFS support, limited scalability
- **DIY server with ZFS**: Maximum control, requires sysadmin expertise
- **Networked storage from UT Dallas OIT**: Managed by the university, may have capacity/performance limitations
- **Cloud storage** (AWS S3 + gateway, Azure Blob): Elastic capacity, recurring cost, latency concerns

**Criteria:**
- Must support NFS export with reasonable performance for 100+ MB/s sequential reads (FASTQ streaming)
- Must support POSIX permissions and ACLs
- Capacity: minimum 50 TB usable, expandable to 200+ TB
- Reliability: RAID, checksums, snapshots
- Budget: capital vs. operating expense constraints

**What it unlocks:** Everything. No Titan development can proceed to production deployment without storage hardware.

### 18.2 Filesystem Export Protocol

**Decision:** NFS v4 or SMB/CIFS?

**Options:**
- **NFS v4.2:** Native Unix permission model, low overhead, standard for HPC. Requires kerberized NFS for secure auth (complex setup).
- **SMB 3.x:** Better Windows interoperability, encrypted transport built-in. Higher overhead, POSIX permission mapping is imperfect.

**Criteria:**
- Juno is a Linux HPC cluster; NFS is the natural choice
- Some lab members may want Windows desktop access to data (for Loupe Browser, etc.)
- Both can coexist: NFS for Juno, SMB for Windows desktops

**Recommendation:** NFS v4 as the primary protocol for Juno. SMB as an optional secondary export for Windows workstations if needed.

### 18.3 Network Connectivity

**Decision:** How does Titan connect to Juno?

**Options:**
- **Direct Ethernet link** (10GbE or 25GbE): Lowest latency, requires physical co-location
- **Campus network**: Uses existing UT Dallas infrastructure, subject to other traffic
- **Dedicated VLAN**: Logically isolated on campus network

**Criteria:**
- Bandwidth: NFS reads of large FASTQ files (10-100 GB per pipeline invocation) require sustained throughput. A single Cell Ranger run reading 100 GB of FASTQs at 10 Gbps takes ~80 seconds; at 1 Gbps, ~800 seconds.
- Latency: Nextflow performs many small file operations (staging, hash checks) that are latency-sensitive.
- Multiple concurrent jobs: if 10 SLURM jobs are reading from /store/ simultaneously, bandwidth per job drops linearly.

**Recommendation:** 10GbE minimum, preferably with a direct link or dedicated VLAN to Juno.

### 18.4 Authentication Integration

**Decision:** How does Titan's user model integrate with Juno's?

**Options:**
- **Shared LDAP/AD:** Both Titan and Juno authenticate against the same directory. UIDs and GIDs are consistent.
- **NFS ID mapping:** UIDs on Titan are mapped to UIDs on Juno via NFS ID mapping (nfsidmap).
- **Local accounts:** Titan has its own user accounts, manually synchronized with Juno. Fragile.

**Criteria:**
- For NFS permission model to work correctly, UIDs must match between Titan and Juno
- UT Dallas likely runs LDAP or AD for campus authentication

**Recommendation:** Use the same LDAP directory as Juno. If Juno uses UT Dallas campus LDAP, Titan should join the same domain.

### 18.5 Backup Strategy

**Decision:** How is Titan backed up?

**Options:**
- **ZFS snapshots + replication:** ZFS can send incremental snapshots to a remote pool. Very efficient for large filesystems.
- **rsync to backup server:** Simple but slow for large datasets.
- **Cloud backup (AWS S3 Glacier, Backblaze B2):** Off-site, durable, pay-per-GB.
- **UT Dallas OIT backup service:** If available, reduces administrative burden.

**Criteria:**
- RPO (Recovery Point Objective): How much data loss is acceptable? For raw sequencing data (irreplaceable), RPO should be < 24 hours.
- RTO (Recovery Time Objective): How quickly must data be restored? For active projects, < 4 hours. For archived data, < 24 hours.
- Cost: Cloud egress charges can be significant for 50+ TB datasets.

---

## 19. Failure Modes and Mitigations

### 19.1 Database Corruption or Loss

**Failure:** PostgreSQL data loss due to hardware failure, OS crash, or human error (`DROP TABLE`).

**Mitigation:**
- Automated daily `pg_dump` to a separate filesystem (not on the same storage as the database data directory)
- WAL archiving for point-in-time recovery (PITR)
- Weekly test restore of the backup to a temporary database to verify backup integrity
- `labdata admin backup` command for on-demand backup before major operations
- The filesystem is the ultimate fallback: if the database is lost, `MANIFEST.json` files in each run directory contain enough information to partially reconstruct the database. This reconstruction is lossy (no metadata beyond what's in the manifest) but preserves the ability to locate data.

### 19.2 Filesystem-Database Inconsistency

**Failure:** Data exists on disk but not in the database (orphaned files), or exists in the database but not on disk (dangling references).

**Causes:** Interrupted `labdata import`, failed `labdata register-run`, manual file manipulation.

**Mitigation:**
- The daily consistency check (Section 15.5) detects both directions of inconsistency
- `labdata import fastq` uses a transactional pattern: filesystem write first, then database insert. If the database insert fails, the filesystem directory is removed (cleanup). If the filesystem write fails, no database insert is attempted.
- `labdata register-run` is idempotent: calling it twice with the same parameters updates the existing record rather than creating a duplicate
- Orphaned files are reported but not automatically deleted; manual review is required
- Dangling references are flagged with `lifecycle_state = 'deleted'` and a note in the audit log

### 19.3 Stale Views

**Failure:** The `/views/` symlink tree does not reflect the current database state.

**Causes:** View rebuild cron failed, new data was imported since last rebuild.

**Mitigation:**
- Views are explicitly documented as "eventually consistent" -- they may lag behind the database by up to one hour (the cron interval)
- `labdata rebuild-views` can be run manually for immediate consistency
- Views are never used as authoritative paths -- they are a convenience layer. Pipeline configs and samplesheets use `/store/` paths from `labdata find`
- The rebuild is atomic at the directory level: the old tree is replaced entirely, not incrementally patched

### 19.4 Path Drift

**Failure:** Paths recorded in the database no longer match the actual filesystem layout, because someone moved or renamed directories outside of `labdata`.

**Mitigation:**
- Filesystem permissions prevent non-admin users from modifying `/store/raw/` (0550/0440)
- The daily consistency check detects path mismatches
- `labdata verify` can be extended to check path validity
- Documentation and training emphasize that the filesystem should NEVER be manipulated directly
- Processed data is group-writable (to allow pipeline output), but the database path is set at registration time and should not change. If a directory is moved, `labdata admin update-path` can correct the database record.

### 19.5 ID Collision

**Failure:** Two entities receive the same ID.

**Probability:** With 4 alphanumeric characters (36^4 = 1,679,616 combinations per prefix), the probability of collision follows the birthday paradox. After 1,000 entities of a single type, collision probability is approximately 1 - e^(-1000^2 / (2 * 1679616)) = approximately 0.0003 (0.03%). After 5,000 entities: approximately 0.7%.

**Mitigation:**
- The `generate_id()` function checks for existing IDs in the database before returning
- The database PRIMARY KEY constraint prevents insertion of duplicate IDs
- If the lab grows beyond ~5,000 entities of any type, the ID length can be extended to 5 or 6 characters (a schema migration)
- Monitoring: log a warning if ID generation requires more than one retry (indicating the ID space is getting crowded)

### 19.6 Annotation Loss

**Failure:** Biological interpretations are lost because they were stored only in notebooks, not in the database.

**Mitigation:**
- `labdata annotate` is designed to be easy to use -- lower friction than writing a notebook entry
- Lab protocol: annotations must be registered in Titan before they can be cited in manuscripts
- Annotations are versioned and soft-deleted, never physically removed
- The annotation model supports importing from existing notebooks/csvs via batch commands

### 19.7 NFS Mount Failure

**Failure:** The Juno NFS mount of `/store/` becomes unavailable during pipeline execution.

**Impact:** Running pipelines fail because they cannot read inputs or write outputs. New jobs cannot start.

**Mitigation:**
- NFS client-side caching for read-heavy workloads (but not for write paths)
- Nextflow's retry mechanism will re-attempt failed tasks (OOM, node failure, etc.), but NFS outage typically affects all tasks simultaneously
- For critical pipelines, the existing pattern of copying FASTQs to `/scratch/` before processing can be retained as a fallback
- Monitoring: NFS mount health check cron on Juno login nodes; alert if mount is stale or unreachable
- Document the procedure for remounting NFS after Titan maintenance

### 19.8 Bus Factor One

**Failure:** The person who built and administers Titan (mwilde) is unavailable (illness, leaves the lab, changes roles).

**Mitigation:**
- This document. A comprehensive architectural specification enables another engineer to understand, maintain, and extend the system.
- All configuration is in `/store/config/`, not in anyone's home directory
- Database backups are automated and documented
- At least one other lab member is trained as backup administrator
- All administrative operations are performed through `labdata` commands (which are self-documenting and logged), not through ad-hoc scripts
- The codebase is version-controlled in Git with complete commit history

---

## Appendix A: Controlled Vocabulary Reference

### A.1 Assay Labels to EFO Mapping

| `assay_label` | Description | EFO ID | EFO Label |
|---------------|-------------|--------|-----------|
| `bulk_rnaseq` | In-house bulk RNA-seq (STAR alignment) | EFO:0008896 | RNA-seq of coding RNA |
| `bulk_rnaseq_psomagen` | Psomagen-processed bulk RNA-seq (HISAT2 alignment) | EFO:0008896 | RNA-seq of coding RNA |
| `scrna_10x_3prime` | 10x Genomics Chromium 3' gene expression (v2, v3, v3.1) | EFO:0009922 | 10x 3' v3 |
| `scrna_10x_5prime` | 10x Genomics Chromium 5' gene expression (v2) | EFO:0009900 | 10x 5' v2 |
| `snrna_10x_3prime` | 10x Genomics Chromium 3' single-nucleus RNA-seq | EFO:0009922 | 10x 3' v3 |
| `visium` | 10x Genomics Visium Spatial Gene Expression (v1, v2) | EFO:0010961 | 10x Visium |
| `visium_hd` | 10x Genomics Visium HD Spatial Gene Expression | EFO:0022857 | 10x Visium HD |
| `xenium` | 10x Genomics Xenium In Situ Gene Expression | EFO:0022855 | 10x Xenium |
| `virome` | Virome/metagenomics analysis from bulk RNA-seq data | EFO:0010002 | metagenomics sequencing |
| `longreads_nanopore` | Oxford Nanopore long-read RNA-seq (direct RNA or cDNA) | EFO:0030059 | Nanopore sequencing |
| `longreads_pacbio` | PacBio long-read RNA-seq (Iso-Seq) | EFO:0030058 | PacBio sequencing |

### A.2 Tissue Vocabulary to UBERON Mapping

The following tissues are currently used or anticipated by the TJP group:

| Common Name | UBERON ID | UBERON Label |
|------------|-----------|-------------|
| Dorsal root ganglion | UBERON:0002756 | dorsal root ganglion |
| Trigeminal ganglion | UBERON:0001675 | trigeminal ganglion |
| Spinal cord | UBERON:0002240 | spinal cord |
| Dorsal horn of spinal cord | UBERON:0002256 | dorsal horn of spinal cord |
| Sciatic nerve | UBERON:0001322 | sciatic nerve |
| Skin of body | UBERON:0002097 | skin of body |
| Skeletal muscle | UBERON:0001134 | skeletal muscle tissue |
| Brain | UBERON:0000955 | brain |
| Cerebral cortex | UBERON:0000956 | cerebral cortex |
| Hippocampus | UBERON:0002421 | hippocampal formation |
| Blood | UBERON:0000178 | blood |
| Liver | UBERON:0002107 | liver |
| Kidney | UBERON:0002113 | kidney |
| Lung | UBERON:0002048 | lung |
| Heart | UBERON:0000948 | heart |

### A.3 Organism Vocabulary to NCBITaxon Mapping

| Common Name | NCBITaxon ID | Scientific Name |
|------------|-------------|-----------------|
| Human | NCBITaxon:9606 | Homo sapiens |
| Mouse | NCBITaxon:10090 | Mus musculus |
| Rat | NCBITaxon:10116 | Rattus norvegicus |
| Rhesus macaque | NCBITaxon:9544 | Macaca mulatta |

### A.4 Disease Vocabulary to MONDO Mapping

| Common Name | MONDO ID | MONDO Label |
|------------|----------|-------------|
| Diabetic neuropathy | MONDO:0005015 | diabetic neuropathy |
| Chemotherapy-induced peripheral neuropathy | MONDO:0021077 | chemotherapy-induced peripheral neuropathy |
| Postherpetic neuralgia | MONDO:0006483 | postherpetic neuralgia |
| Complex regional pain syndrome | MONDO:0008173 | complex regional pain syndrome |
| Fibromyalgia | MONDO:0005546 | fibromyalgia |
| Osteoarthritis | MONDO:0005178 | osteoarthritis |
| Neuropathic pain | MONDO:0021668 | neuropathic pain |
| Healthy control | (NULL) | (no disease term; use NULL in the database) |

### A.5 Annotation Types

| `annotation_type` | Description | Typical target | Content schema |
|-------------------|-------------|---------------|----------------|
| `cell_type_annotation` | Assignment of cell type labels to clusters or cells | pipeline_run (scRNA-seq) | cluster-to-label map with CL IDs |
| `gene_program` | A set of co-regulated genes (e.g., from NMF, scHPF) | pipeline_run | gene list with weights |
| `de_result` | Differential expression analysis result | pipeline_run or annotation | gene lists with statistics |
| `spatial_niche` | Spatial domain or niche definition | pipeline_run (Visium/Xenium) | niche labels with spatial coordinates |
| `trajectory` | Pseudotime or lineage trajectory | pipeline_run (scRNA-seq) | trajectory structure with gene dynamics |
| `cluster_labels` | Raw cluster assignments without cell type interpretation | pipeline_run | cluster IDs and cell counts |
| `qc_assessment` | Quality control assessment (pass/fail/flag) | sample or pipeline_run | QC metrics with thresholds |
| `custom` | Any annotation not covered by standard types | any | free-form JSONB |

---

## Appendix B: File Naming Conventions

### B.1 FASTQ Files

FASTQ files retain their original names from the sequencer or vendor. Titan does NOT rename FASTQs. Common patterns the lab encounters:

**Illumina BCL Convert / Cell Ranger mkfastq:**
```
{SampleName}_S{SampleNumber}_L{LaneNumber}_R{ReadNumber}_001.fastq.gz
Example: MySample_S1_L001_R1_001.fastq.gz
```

**Psomagen delivery:**
```
{SampleName}_{ReadNumber}.fastq.gz
Example: MySample_1.fastq.gz, MySample_2.fastq.gz
```

**Nanopore (MinKNOW / Guppy):**
```
{FlowCellID}_{RunID}_{BatchNumber}.fastq.gz
Example: FAO12345_abc123_0.fastq.gz
```

### B.2 Run Directory Contents (Raw)

Every run directory under `/store/raw/` contains:

```
{run_id}/
    *.fastq.gz             # FASTQ files (original names)
    MANIFEST.json          # Ingestion provenance
    checksums.sha256       # SHA-256 checksums (sha256sum format)
```

#### MANIFEST.json Schema

```json
{
    "run_id": "RUN-e8f4",
    "library_id": "LIB-c3d1",
    "sample_id": "SMP-b7e9",
    "project_id": "PRJ-a4f2",
    "ingested_at": "2026-03-15T10:30:00-06:00",
    "ingested_by": "mwilde",
    "labdata_version": "0.1.0",
    "source_path": "/scratch/juno/mwilde/sequencer_output/run_20251210/",
    "file_count": 4,
    "total_bytes": 52428800000,
    "files": [
        {"name": "MySample_S1_L001_R1_001.fastq.gz", "bytes": 13107200000, "sha256": "abc..."},
        {"name": "MySample_S1_L001_R2_001.fastq.gz", "bytes": 13107200000, "sha256": "def..."},
        {"name": "MySample_S1_L002_R1_001.fastq.gz", "bytes": 13107200000, "sha256": "ghi..."},
        {"name": "MySample_S1_L002_R2_001.fastq.gz", "bytes": 13107200000, "sha256": "jkl..."}
    ]
}
```

#### checksums.sha256 Format

```
abc123def456...  MySample_S1_L001_R1_001.fastq.gz
def456ghi789...  MySample_S1_L001_R2_001.fastq.gz
ghi789jkl012...  MySample_S1_L002_R1_001.fastq.gz
jkl012mno345...  MySample_S1_L002_R2_001.fastq.gz
```

### B.3 Cell Ranger Output Structure

Under `/store/processed/{project_id}/cellranger/{version}/{sample_id}/`:

```
{sample_id}/
    outs/
        web_summary.html
        metrics_summary.csv
        possorted_genome_bam.bam
        possorted_genome_bam.bam.bai
        filtered_feature_bc_matrix.h5         <- PRIMARY OUTPUT
        filtered_feature_bc_matrix/
            barcodes.tsv.gz
            features.tsv.gz
            matrix.mtx.gz
        raw_feature_bc_matrix.h5
        raw_feature_bc_matrix/
            barcodes.tsv.gz
            features.tsv.gz
            matrix.mtx.gz
        molecule_info.h5
        cloupe.cloupe
        analysis/
            clustering/
                graphclust/
                    clusters.csv
                kmeans/
                    ...
            diffexp/
                graphclust/
                    differential_expression.csv
            pca/
                10_components/
                    ...
            tsne/
                2_components/
                    projection.csv
            umap/
                2_components/
                    projection.csv
    _log                                      # Cell Ranger execution log
```

### B.4 h5ad File Naming

When Scanpy/AnnData h5ad files are produced by downstream analysis (not by the primary pipeline), they follow this convention:

```
{sample_id}_{analysis_stage}.h5ad
```

Examples:
```
SMP-b7e9_raw.h5ad                    # Raw counts loaded from Cell Ranger
SMP-b7e9_filtered.h5ad               # After QC filtering
SMP-b7e9_normalized.h5ad             # After normalization
SMP-b7e9_annotated.h5ad              # With cell type annotations in .obs
PRJ-a4f2_integrated.h5ad             # Multi-sample integrated object
```

These downstream h5ad files are typically outputs of custom analysis pipeline runs and would be registered as `output_files` associated with a `pipeline_run` of type `custom_scanpy` or similar.

### B.5 PROVENANCE.yaml Location

`PROVENANCE.yaml` files appear in two contexts:

1. **Reference directories:** `/store/references/{species}/{assembly}/{source}/{version}/PROVENANCE.yaml` -- records how the reference was obtained and what indexes have been built (see Section 14.2).

2. **Processed output directories (optional):** A pipeline may write a `PROVENANCE.yaml` to its output directory summarizing the run parameters and inputs. This is supplementary to the database record -- the database is authoritative, but the PROVENANCE.yaml provides a filesystem-local record that survives database loss.

---

*End of Architectural Planning Report*

*This document should be treated as a living specification. As implementation proceeds, decisions recorded here may be revised based on operational experience. All revisions should be tracked in version control with rationale for changes.*

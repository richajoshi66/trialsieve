# 3. Load pgvector from the checkout, not from the system installation

Date: 2026-12-26. Status: accepted.

## Context

Dense retrieval stores half-precision vectors in PostgreSQL with pgvector (`halfvec` and an HNSW index). Production will be Neon, which offers pgvector, and CI uses the official `pgvector/pgvector:pg18` image. Locally, the project runs its own PostgreSQL 18 cluster on port 54333 from the binaries already installed (as the earlier projects do), and that installation has no pgvector. The machine's system PostgreSQL service must not be touched.

## Options considered

1. **Install pgvector into the system PostgreSQL.** One copy of a DLL and some SQL files under `C:\Program Files\PostgreSQL\18`. Needs administrator rights and changes the installation the system service runs from.
2. **Run the development database in Docker** with the pgvector image. Simple, but it moves local development off the native cluster the other projects use, and adds a container disk image on a nearly full drive.
3. **Build pgvector into the checkout and point the cluster at it.** PostgreSQL 18 added `extension_control_path`, which with the long-standing `dynamic_library_path` lets a server load an extension from any folder. pgvector is built from its pinned source with the Visual Studio 2022 Build Tools already on the machine.

## Decision

Option 3. `scripts/build_pgvector.py` downloads pgvector 1.0.0, checks the archive's SHA-256 and that it is the tagged commit, builds it with `nmake`, and installs it into `apps/api/.data/pgvector` (ignored by git). The control file is rewritten to load the library by name, so `dynamic_library_path` finds it. `scripts/dev_db.py` passes both settings when it starts the cluster. Nothing is written under the PostgreSQL installation.

## Consequences

- The local extension (1.0.0) and the CI image's may differ in version. Both have `halfvec` and HNSW, which is all the pipeline uses; a migration test in CI runs against the image on every pull request.
- The build needs Windows with the Visual Studio Build Tools. Elsewhere, use the Docker image.
- A fresh checkout needs one extra command before the dense stage works locally.

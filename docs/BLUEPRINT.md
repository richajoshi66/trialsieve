# P2. TrialSieve

**Clinical trial matching that explains itself criterion by criterion, scored on a public benchmark.**

| | |
|---|---|
| Role in the portfolio | The retrieval project. Turns "RAG" on your resume into numbers |
| Effort | 5 weeks, about 55 hours |
| Stack | Python, FastAPI, PostgreSQL with pgvector, an open embedding model and reranker, Next.js |
| Proves | Hybrid retrieval, reranking, schema-enforced reasoning, evaluation against official relevance judgments, cost-aware cascades |
| Headline metrics | NDCG@10 and precision@10 on the TREC Clinical Trials tracks, by pipeline stage, with cost and latency per patient |

The design as written before the build, kept unchanged apart from this line. The system as built is described in [ARCHITECTURE.md](ARCHITECTURE.md) once it exists; decisions that departed from this design are in [adr/](adr/).

## 1. Problem and users

Clinical trials routinely miss their enrolment targets, and patients who could benefit never hear about them. The reason is mundane: eligibility is written as long free-text lists of inclusion and exclusion criteria, there are tens of thousands of recruiting trials, and nobody has time to read them against a patient's history.

**Users**

- A clinical research coordinator screening patients for the trials their site runs.
- A referring physician or patient navigator looking for options for one patient.
- A trial sponsor who wants to know why patients are being excluded.

**Why it is worth solving.** Slow enrolment delays treatments and wastes research money, and the matching step is one a machine can prepare and a clinician can then check quickly.

**Why this and not a document chatbot.** Retrieval quality here can be measured objectively. The US standards institute NIST ran a Clinical Trials track at TREC in 2021 and 2022: synthetic patient descriptions, a snapshot of ClinicalTrials.gov, and human judgments of which trials each patient is eligible for, excluded from, or irrelevant to. Topics and judgments are public. Your numbers can be put beside published ones.

## 2. What a visitor sees

1. **Pick a patient** from a library of synthetic cases, or paste a description.
2. **Results stream in**: first the retrieved candidates, then each trial fills in as it is assessed.
3. **Each trial card** shows a verdict (likely eligible, likely excluded, uncertain) and expands to every criterion: met, not met, or unknown, with the sentence from the patient description that supports it.
4. **"What would help decide"**: the three questions whose answers would change the ranking most. Answer them and the list reorders.
5. **Filters**: distance, phase, recruiting status.
6. **An evaluation page**: the benchmark table by stage, the cost of each stage, and a link to reproduce it.
7. **A pipeline view**: how many trials survived each stage for this query, and how long each took.

A clear notice says this is decision support for professionals and not medical advice.

**Not in scope:** real patient records, integration with hospital systems, contacting trial sites.

## 3. Why it is technically interesting

- **A cascade where each stage earns its cost.** Lexical and dense retrieval are nearly free; reranking is cheap; criterion-level reasoning with a language model is expensive. The pipeline spends in that order, and an ablation table shows what each stage adds and what it costs.
- **Parse once, match many times.** Each trial's eligibility text is split into atomic criteria once, offline, cached by a hash of the trial's content. Online work is only patient against criteria.
- **Structured verdicts.** For each criterion the model must return one of four labels and the identifiers of supporting sentences. The ranking score is computed from those labels in code.
- **Unknown is a first-class answer.** A missing lab value is "unknown", not "not met". Unknowns across the top trials drive the follow-up questions.
- **Fitting a large corpus in a free database.** Half-precision vectors and a two-stage search keep tens of thousands of recruiting trials within a 1 GB limit. The sizing is worth a decision record.
- **Careful measurement.** New systems retrieve trials nobody judged, and standard metrics count those as wrong. You report the share of judged results alongside every score. Knowing to do this marks someone who understands evaluation.
- **Freshness.** A nightly incremental sync from ClinicalTrials.gov re-embeds only trials whose content hash changed.

## 4. Architecture

```mermaid
flowchart TB
    subgraph Offline["Offline (nightly)"]
      SRC["ClinicalTrials.gov API"] --> NORM["Normalise,<br/>hash content"]
      NORM -->|"changed trials only"| PARSE["Parse eligibility into<br/>atomic criteria (cached)"]
      NORM --> EMB["Embed"]
      PARSE --> DB[("PostgreSQL<br/>tsvector + halfvec")]
      EMB --> DB
    end
    subgraph Online["Online (per patient)"]
      PT["Patient description"] --> SUM["Structured summary<br/>and search terms"]
      SUM --> LEX["Lexical search"]
      SUM --> DEN["Dense search"]
      LEX --> FUSE["Fuse ranks,<br/>apply hard filters"]
      DEN --> FUSE
      FUSE -->|"top 200"| RR["Rerank"]
      RR -->|"top 30"| CRIT["Criterion-level verdicts<br/>(one call per trial, parallel)"]
      CRIT --> AGG["Aggregate score<br/>in code"]
      AGG --> OUT["Ranked trials<br/>with explanations"]
      AGG --> Q["Most informative<br/>follow-up questions"]
    end
    DB --> LEX
    DB --> DEN
    Q -->|"answers"| CRIT
```

**Stage notes**

| Stage | Detail |
|---|---|
| Summary | A fast model turns the description into structured facts (age, sex, conditions, treatments, key values) and a keyword list. Age and sex become hard filters |
| Lexical | PostgreSQL full-text search over title, conditions, summary and eligibility |
| Dense | An open biomedical or general embedding model, vectors stored at half precision, HNSW index |
| Fusion | Reciprocal rank fusion |
| Rerank | A small cross-encoder exported to ONNX and run on CPU |
| Verdicts | One call per trial with its pre-parsed criteria; labels are `met`, `not_met`, `unknown`, `not_applicable` |
| Aggregate | Share of inclusion criteria met, minus a penalty for exclusion criteria met, with unknowns lowering confidence. A pure function with unit tests |
| Questions | Rank unknown criteria by how many top trials they would resolve |

## 5. Data model and flow

```sql
CREATE TABLE trials (
  nct_id        text PRIMARY KEY,
  content_hash  text NOT NULL,
  title         text NOT NULL,
  conditions    text[] NOT NULL,
  status        text NOT NULL,
  phase         text,
  min_age_years numeric,
  max_age_years numeric,
  sex           text CHECK (sex IN ('all','female','male')),
  locations     jsonb NOT NULL DEFAULT '[]',
  summary       text,
  eligibility   text NOT NULL,
  search        tsvector GENERATED ALWAYS AS (
                  setweight(to_tsvector('english', title), 'A') ||
                  setweight(to_tsvector('english', array_to_string(conditions,' ')), 'A') ||
                  setweight(to_tsvector('english', coalesce(summary,'')), 'B') ||
                  setweight(to_tsvector('english', eligibility), 'C')) STORED,
  embedding     halfvec(384),
  updated_at    timestamptz NOT NULL
);
CREATE INDEX ON trials USING gin (search);
CREATE INDEX ON trials USING hnsw (embedding halfvec_cosine_ops);

CREATE TABLE criteria (
  nct_id   text NOT NULL REFERENCES trials(nct_id) ON DELETE CASCADE,
  idx      int  NOT NULL,
  kind     text NOT NULL CHECK (kind IN ('inclusion','exclusion')),
  text     text NOT NULL,
  parsed   jsonb,              -- concept, comparator, value, unit, time window
  PRIMARY KEY (nct_id, idx)
);
```

Supporting tables: `match_runs` (a hash of the input, pipeline configuration, stage timings, cost; **never the patient text**), `match_results` (per trial: stage scores, verdicts, final rank), `eval_runs`, `sync_state`, `llm_calls`.

Adjust the vector dimension to the model you choose, and confirm that the `array_to_string` expression is accepted in a generated column on your PostgreSQL version; if not, maintain the column with a trigger.

## 6. API

| Method | Path | Purpose |
|---|---|---|
| POST | `/v1/match` | Body: a patient description or a library patient id, plus filters. Streams events: `summary`, `retrieved`, `reranked`, `trial_scored` (one per trial), `questions`, `done` |
| POST | `/v1/match/{run_id}/answers` | Supply answers to follow-up questions; re-scores affected trials and streams the new order |
| GET | `/v1/trials/{nct_id}` | Trial details |
| GET | `/v1/trials/{nct_id}/criteria` | Parsed criteria |
| GET | `/v1/patients` | The synthetic patient library |
| GET | `/v1/eval/results` | Latest benchmark results by configuration |
| GET | `/v1/pipeline/{run_id}` | Stage counts, timings and cost for one run |

## 7. Technology

| Layer | Choice | Reason |
|---|---|---|
| Retrieval store | PostgreSQL on Neon with pgvector | One store for lexical and dense search |
| Embeddings and reranker | Open models, embedded offline, served with ONNX Runtime on CPU | Reproducible and free |
| Language models | A fast model for the summary; a stronger one for verdicts | Cascade |
| Evaluation | `ir_datasets` for the benchmark data, `ir_measures` for metrics | The standard tools, so results are comparable |
| API | FastAPI with server-sent events | Streaming partial results |
| Frontend | Next.js App Router | Server-rendered trial pages and a streaming match view. This is your server-side-rendering evidence |
| Scheduling | GitHub Actions nightly for the sync | |

## 8. Repository layout

```text
apps/api/src/trialsieve/
├── features/   match/  trials/  patients/  evalresults/
├── pipeline/
│   ├── summarise.py  lexical.py  dense.py  fuse.py  rerank.py
│   ├── criteria.py       # verdict call and schema
│   ├── aggregate.py      # pure scoring function
│   └── questions.py
├── ingest/               # sync.py parse_criteria.py embed.py
└── ai/
apps/web/                 # Next.js
evals/
├── trec.py               # load topics and judgments, run a configuration, compute metrics
├── configs/              # one file per pipeline configuration
├── cassettes/
└── results/
```

## 9. Evaluation and testing

**Benchmarks.** TREC Clinical Trials 2021 (75 patient topics) and 2022 (50 topics), which share one corpus snapshot. Judgments are graded: not relevant, excluded, eligible.

**The ablation table is the deliverable.**

| Configuration | NDCG@10 | P@10 | Judged@10 | Cost per patient | p95 latency |
|---|---|---|---|---|---|
| Lexical only | | | | | |
| Dense only | | | | | |
| Hybrid | | | | | |
| Hybrid + rerank | | | | | |
| Hybrid + rerank + criterion verdicts | | | | | |

Add a comparison with published results: track medians and the NIH TrialGPT paper, which reports on the same data. Read those papers first and describe exactly how your setup differs. Where the full pipeline does not beat a simpler one, say so; that finding is as useful as a win.

**Criterion-level accuracy.** If the TrialGPT authors' criterion annotations are available under a licence you can use, score against them. Otherwise label 150 patient-criterion pairs yourself, say that you are not a clinician, and report agreement.

**Running cost.** The full verdict stage over 125 topics is several thousand model calls. On a free tier that takes days of rate-limited running; on a paid small model it is a few dollars. Record what you spent.

**Tests.** Unit tests for the scoring function and fusion. A golden test: for five topics, the lexical stage returns a fixed top ten. Property test: adding an "unknown" never raises a trial's confidence. Contract tests for the event stream. Playwright for the match and answer flow.

## 10. Deployment

- The live demo indexes **currently recruiting trials only**, synced from the ClinicalTrials.gov API. That is what a real user needs and it fits in a free database. The full benchmark corpus is used offline for evaluation.
- API on Cloud Run at 1 to 2 GiB (the reranker is in memory); web on Vercel Hobby or Cloudflare.
- Replays: the fifteen most instructive synthetic patients. Live: five matches per visitor per day.
- **Privacy:** patient text is processed in memory and not stored or logged; only a hash is kept. The interface says not to enter real patient information, and the notice about free model tiers applies.
- Extra variables: `CTGOV_API_BASE`, `EMBEDDING_MODEL`, `RERANKER_MODEL_PATH`, `TOP_K_RETRIEVE`, `TOP_K_VERDICT`.

## 11. Milestones

| Week | Deliverable |
|---|---|
| 1 | Benchmark loader, lexical baseline, metrics, first results row committed |
| 2 | Dense retrieval, fusion, reranker, ablation rows two to four |
| 3 | Criteria parsing with cache, verdict stage, scoring function, final ablation row |
| 4 | API with streaming, Next.js interface, follow-up questions |
| 5 | Live sync of recruiting trials, replays, evaluation page, documentation, deploy, write-up |

**Cut line:** follow-up questions and location filtering can move to 1.1. The ablation table cannot.

## 12. What to publish

- **README headline:** "NDCG@10 of X on TREC Clinical Trials 2021, up from Y for lexical search alone, at $Z per patient."
- **Video:** choose a patient, watch trials fill in, open one criterion list, answer a question and watch the order change.
- **Write-up:** "What each stage of a retrieval pipeline is worth, measured."

## 13. How it stands out

Almost every retrieval project in a portfolio is evaluated by the author looking at a few answers. This one is scored against official judgments and compared with published work, including the cost of each improvement. A hiring manager who has been burned by an unevaluated RAG system will notice.

## 14. Risks and limits

- **Medical domain.** Synthetic patients only. Decision support, not advice. No claim of clinical validation.
- **You are not a clinician.** The benchmark supplies the ground truth; do not substitute your own judgement for it.
- **Prior work exists** and is open. That is a strength: you are reproducing, measuring and productionising published research, which is what applied AI teams do. Cite it prominently.
- **Unjudged results** make scores conservative for new systems. Report the judged share.
- **Benchmark terms.** Check the terms for the TREC data and the ClinicalTrials.gov API before publishing derived files.

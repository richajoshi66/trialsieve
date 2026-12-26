# Data sources and terms

What this project uses, where it comes from, what the terms say, and what is committed. Checked on 26 December 2026.

## TREC Clinical Trials 2021 and 2022

| File | Source | Size | Pinned by |
|---|---|---|---|
| `topics2021.xml` | https://www.trec-cds.org/topics2021.xml | 64,618 bytes | MD5 published by `ir_datasets` |
| `topics2022.xml` | https://www.trec-cds.org/topics2022.xml | 32,423 bytes | MD5 published by `ir_datasets` |
| `qrels2021.txt` | https://trec.nist.gov/data/trials/qrels2021.txt | 676,496 bytes | MD5 published by `ir_datasets` |
| `qrels2022.txt` | https://trec.nist.gov/data/trials/qrels2022.txt | 666,030 bytes | SHA-256 pinned at first download (not listed by `ir_datasets`) |
| `ClinicalTrials.2021-04-27.part1.zip` to `part5.zip` | https://www.trec-cds.org/2021_data/ | 1,794,720,444 bytes in all | MD5s published by `ir_datasets` |

`scripts/download_trec.py` downloads them into `data/raw/trec-ct/`, checks size and hash, and refuses anything that differs. The corpus is only downloaded with `--corpus`, after a free-space check.

**Terms.** Neither the track pages (trec-cds.org/2021.html, 2022.html) nor NIST's data pages (trec.nist.gov/data/trials2021.html, trials2022.html) state a licence or terms of use for the topics, the judgments or the corpus. The topics are synthetic patient descriptions written for the track; the corpus is a snapshot of ClinicalTrials.gov.

**What is committed.** None of the downloaded files. Committed are the ranked lists this system produced (NCT ids, which are public identifiers) and the scores computed from them. CI downloads the topics and judgments from the sources above to rescore the committed runs.

## ClinicalTrials.gov

The corpus snapshot and, from milestone 5, the live index of recruiting trials come from ClinicalTrials.gov, maintained by the U.S. National Library of Medicine (NLM).

- **Not yet verified:** the ClinicalTrials.gov terms and conditions page (clinicaltrials.gov/about-site/terms-conditions) renders only with JavaScript, and an archived copy could not be fetched, so its exact wording has not been read. **This must be read in a browser before anything derived from the live API is published.**
- What NLM's general pages say: works produced by the U.S. government are not subject to copyright in the United States, but content from non-government sources may be (nlm.nih.gov/web_policies.html). NLM asks that it be acknowledged as the source ("Source: National Library of Medicine") and that users not imply NLM endorses their product; redistributors must keep data current or say clearly that it may not be (nlm.nih.gov/databases/download/terms_and_conditions.html). Trial records are submitted by sponsors, so the second point (non-government content) may apply to their text.
- Until the specific terms are read, this project: shows trial text only for reading next to a link to the ClinicalTrials.gov record, credits NLM as the source, states the snapshot date or sync date, and does not imply endorsement.

## Synthetic patients

Every patient in this project is synthetic: the TREC topics, and the demo library (written for this project in a later milestone). No real patient information is used, stored or logged, and the interface says not to enter any.

## TrialGPT criterion annotations

The TrialGPT paper's criterion-level annotations (1,015 patient–criterion pairs from the SIGIR 2016 cohort) are deposited at huggingface.co/datasets/ncbi/TrialGPT-Criterion-Annotations. Their licence will be checked before milestone 3 uses them; if it does not allow use, the criterion-level evaluation falls back to a hand-labelled set, as the blueprint plans.

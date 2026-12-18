# r_t = P(X_t, B_t)

SOC-THREAD-119 | 2026-12-14 | research notes, not runtime policy

X_t: available source / working state. B_t: current criterion. P: projection.
r_t = W_t: criterion-conditioned working representation. It may equal X_t.
Projection leaves X_t unchanged. Sufficiency for B_t does not imply sufficiency for a different criterion. Source deletion is a separate authorized mutation, not a consequence of exclusion from r_t.

## Retained caveats from the prior turn

- Manual host invocation may be omitted; persistent notes can contain errors, reinforce previous errors, displace the current criterion, or grow into redundant context. A note is recoverable context, not authority. A blank note is legitimate.
- Xiong et al., ACL 2026, https://aclanthology.org/2026.acl-long.27/ ; inspected https://arxiv.org/html/2505.16067 §§2–4: experience-following, error propagation, misaligned replay; task-specific feedback can inform memory selection. Their evaluator/deletion setup is not a mandate to introduce a Dao evaluator or delete original records.
- Shinn et al., Reflexion, 2023, https://arxiv.org/html/2303.11366 §§4.3,5: feedback and bounded memory, risk of false feedback and nonoptimal convergence. Reflection alone performed worse than baseline on the reported Rust subset.
- Huang et al., ICLR 2024, https://arxiv.org/abs/2310.01798 : intrinsic correction without external feedback can degrade reasoning.
- Chen et al., HaluMem, EMNLP 2026, https://aclanthology.org/2026.emnlp-main.220/ : memory extraction/update hallucinations propagate to answers.
- Prior references to MemGPT and LLMs Get Lost in Multi-Turn Conversation remain in the prior response at event 7; not separately reexamined here.

## New sources and caveats

- Liu et al., Lost in the Middle, TACL 2024, https://aclanthology.org/2024.tacl-1.9/ : performance varies with position of relevant evidence, including deterioration in the middle of long inputs. Availability is distinct from effective use.
- Lee et al., ReadAgent, ICML 2024, https://proceedings.mlr.press/v235/lee24c.html ; inspected https://arxiv.org/html/2402.09727 §§3,4.4: compact gists with original-passage lookup; excessive compression can make later lookup less effective. Reading tasks, not longitudinal judgment.
- Wu et al., LongMemEval, ICLR 2025, https://proceedings.iclr.cc/paper_files/paper/2025/hash/d813d324dbf0598bbdc9c8e79740ed01-Abstract-Conference.html : extraction, multi-session reasoning, temporal reasoning, updates, abstention are distinct capabilities. Benchmark not Dao's objective.
- Rusu et al., Selective Forgetting, Aug 2026 preprint, https://arxiv.org/html/2608.28978 §§4–5: one pruning pass removed 9.8% of graph nodes and 9.5% of bytes; token F1 +0.001, judged correctness -1.6 percentage points. Graph extraction performed especially poorly at recall of specific prior assistant statements relative to raw text retrieval. Single extractor/benchmark, single pruning pass, not evidence of safety for repeated pruning or Dao judgment. No adoption of recency/frequency/centrality score.
- Fawcett & Hoos, Journal of Heuristics 2016, https://doi.org/10.1007/s10732-014-9275-9 ; author project https://www.cs.ubc.ca/labs/algorithms/Projects/Ablation/ : compare incremental configuration changes. NIST https://www.itl.nist.gov/div898/handbook/pri/section2/pri212.htm : one-factor-at-a-time changes can miss interactions. Adapt attribution logic to actual necessary work, not a standing assay.

## Existing kernel and research direction

Local pinned combined kernel DAO_ENVIRONMENT_PLUS_NOTEPAD.md, Environment §§16,18 (inspected exact text). §16 already separates projection from mutation, permits identity-equivalence, and directs recovery toward richer source when insufficient. §18 already distinguishes runtime from patch-time ablation, retains ambiguous components until ordinary work discriminates, restores sufficient form on material regression, and limits scope.

Proposed application: keep exact originals, corrections, timestamps, evidence links and recovery paths; exclude stale or irrelevant material from active projection rather than destroy source. Keep only material next-inference notes and preserve superseded notes as historical observations. Recover contradictory evidence when consequential. Distinguish pruning a working projection, retiring a derivative/index entry, ablating a runtime component, and actually deleting source. For component removal, compare exact predecessor/successor on relevant ordinary work, hold other material factors stable where possible, preserve unfavorable outcomes and recoverability, and consider interactions if they matter. No permanent deletion or new architecture proposed. No new standing rubric, score, controller or behavioral assay. Actual user-authorized erasure is a separate matter, not blocked by this research preference for recoverability.

Research notes are visible in the current response and locally recoverable; the next checkpoint carries a compact pointer and governing distinction. No repository write or live graph change requested in this turn.

## Distribution addendum - 2026-12-14

The preceding dated note is preserved verbatim as historical research. Its local event reference is not a public recovery route. The two remaining source locators recovered from the earlier response are:

- Laban et al., LLMs Get Lost In Multi-Turn Conversation, https://arxiv.org/html/2505.06120 : early assumptions can anchor later responses; consolidation of user requirements helped in the reported experiments.
- Packer et al., MemGPT, https://arxiv.org/html/2310.08560 : model-directed memory operations combined with runtime-managed events and function chaining.

The original no-repository-write statement describes that earlier turn. This addendum accompanies authorized distribution to both repositories, not a new literature review.

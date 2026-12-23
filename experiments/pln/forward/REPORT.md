# What attention changes in PLN forward reasoning

**ECAN × PLN · Smokes benchmark · Forward inference report**

The Economic Attention Network (ECAN) changed which evidence PeTTa’s Probabilistic Logic Networks (PLN) examined first while preserving the benchmark answers. In one 96-distractor case, friendship-group stimulation brought a smoking inference forward by **11 selections** and reduced the work to that answer by **37%**. Across five cases and both starting orders, guided runs matched all final benchmark answers, but most answers appeared later and attention added runtime. The clearest benefit was earlier access to particular evidence under a fixed reasoning budget.

## The question

When PLN has more facts than it can use promptly, can ECAN bring useful evidence forward? Harrigan, Goertzel, Iklé, Belayneh, and Yu proposed adding irrelevant evidence about the *same people* in Smokes to test whether attention could still find the relationships that matter. We tested that idea with hobby facts. Stimulating Anna could bring either her friendship with Bob or one of her hobbies into focus. The selector received no answer labels to tell them apart. [Original paper, section 6](https://agi-conf.org/2014/wp-content/uploads/2014/08/harrigan-guiding-agi14.pdf)

## What the benchmark established

Ordinary PLN eventually reached the same conclusion about Bob's cancer in both cases below. What changed was the price of reaching it. These are complete runs with a 500-selection ceiling, roomy buffers, and input-order seed 17. Both queues emptied before the ceiling.

| PLN-only measurement | Original Smokes | Smokes + 2 hobby rules and 96 hobby facts |
|---|---:|---:|
| First step with a Bob-cancer answer | 5 | 59 |
| Total task selections | 30 | 320 |
| Total inference dispatcher calls | 740 | 103,288 |
| Final strength / confidence | 0.252 / 0.6561 | 0.252 / 0.6561 |

A **selection** gives one pending statement a turn. A **dispatcher call** asks PLN to try inference on one statement or a pair of statements. One selection can therefore trigger many calls. Both quantities matter to a system with a limited reasoning budget. [Baseline design](../baseline/README.md)

## How attention entered the reasoning loop

Every five selections, the controller stimulates a scheduled person or friendship group and runs one round of attentional-focus diffusion. People connect to statements that mention them, including distractors. Four selection slots in five prefer pending statements in focus, ranked by short-term importance. The fifth allows exploration outside focus. PLN then applies its own rules, combines evidence, and calculates strength and confidence. Tasks, beliefs, and attention carry over when the schedule switches.

| Comparison | What it tests |
|---|---|
| PLN alone | What the original confidence-based selector achieves on the same inputs and budget |
| ECAN shadow | Whether running attention while retaining PLN's selector changes the reasoning trace |
| Individual stimulation | Whether directing the full batch stimulus to one person helps |
| Friendship-group stimulation | Whether sharing the same budget across connected people helps |
| Size-matched shuffled groups | Whether the *membership* of the friendship groups adds value beyond group size and timing |

Positive friendship facts yield two groups. **Anna, Bob, Edward, Frank** form one group and **Gary, Helen** form the other. The four-person group receives 0.25 stimulus per person and the pair receives 0.50. These are requested stimulus units. The bank calculates the actual STI payment. Both starting orders were tested. Grouping treats positive friendships as undirected, while PLN retains the directed statements, including the zero-strength Gary–Frank fact. [Group schedule](community/schedule.py) · [Stimulation and diffusion](ecan.metta) · [PLN selection](controller.metta)

## Inside one successful inference

On the 24-distractor case, with Anna stimulated first, the individual policy selected the Anna–Bob friendship at step 3. It still spent steps 4 and 5 on hobby evidence. At step 6 it selected a derived statement carrying the friendship rule and Anna–Bob evidence. By the end of that step, PLN had inferred that Bob smokes. The ordinary selector first reached that answer at step 23.

| Work up to the first Bob-smoking answer | PLN alone | Individual ECAN |
|---|---:|---:|
| Task selections | 23 | 6 |
| Dispatcher calls through that step | 2,437 | 452 |
| Final strength / confidence | 0.4 / 0.729 | 0.4 / 0.729 |
| Final evidence IDs | 1, 3, 9 | 1, 3, 9 |

That is **17 fewer selections and 81% fewer dispatcher calls up to this answer**. The distinction between a first answer and a whole run matters. On the same input and schedule, Bob's cancer answer arrived at step 38 with individual attention and step 26 with PLN alone. Prioritizing one useful inference can delay another. [Smokes facts and evidence IDs](../baseline/cases/smokes_seed.metta) · [Evaluation questions](../baseline/cases/questions.json)

## What friendship adds

At **96 distractor facts**, stimulating Anna's group first brought the Bob-smoking answer forward from **step 52 to 41**. By that step, PLN had made **10,323 dispatcher calls**, down from **16,412** with ordinary selection. Both runs finished with the same answer strength, confidence, and evidence. In the reverse group order the same answer arrived at step 83. Stimulating the group that contains the relevant friendship makes a measurable difference on this query, but the other questions still compete for the same budget.

The size-matched controls ask a sharper question. At **24 distractors**, starting with the four-person slot, the real friendship groups produced all three derived answers earlier than either shuffled partition. Every group condition used the same requested stimulus per batch and the same group sizes.

| First-answer step, 24 distractors | PLN alone | Friendship groups | Shuffled, seed 17 | Shuffled, seed 41 |
|---|---:|---:|---:|---:|
| Bob smokes | 23 | **21** | 22 | 32 |
| Bob has cancer | **26** | 35 | 37 | 40 |
| Edward has cancer | **26** | 35 | 37 | 40 |

At 96 distractors with the same starting slot, both shuffles found the Bob-smoking answer at step 22, ahead of the real groups at step 41. Connectivity was useful in the 24-fact comparison. Membership alone gave an unreliable guide to relevance as the case and starting group changed.

## Results across all five cases and both orders

Each row below covers **30 paired first-answer comparisons** at the 100-selection limit (five cases × two starting orders × three questions requiring inference). Anna smoking is supplied as an input fact. Helen's cancer has no known supporting smoking premise. Both remain in the separate five-question check of final answers. Each comparison counts a question once per case and order, regardless of how many timing repetitions ran.

| Policy being evaluated | Compared with | Earlier | Same step | Later |
|---|---|---:|---:|---:|
| Individual ECAN | PLN alone | 6 | 1 | 23 |
| Friendship-group ECAN | PLN alone | 2 | 0 | 28 |
| Friendship-group ECAN | Shuffled groups, seed 17 | 8 | 11 | 11 |
| Friendship-group ECAN | Shuffled groups, seed 41 | 11 | 3 | 16 |

**Final answers.** For both individual and friendship-group guidance, **all 50 final query records** per policy matched the generous-budget PLN reference on answer availability, strength, confidence, and evidence IDs. That includes the unsupported Helen question remaining unanswered in all ten settings. The reference is a reproducible result from PLN on this fixture. Independent accuracy on real-world data is a separate question.

**Reasoning effort and elapsed time.** Community guidance used fewer total dispatcher calls than matched PLN in **7 of 10** case/order settings. With 96 hobby facts and the four-person group first, calls over the 100 selections fell from **40,306 to 36,422**. End-to-end time rose from **2.69 s to 6.12 s** in that same comparison. Across the ten settings, the median of the paired guided/PLN runtime ratios was **1.60×** for community guidance and **1.38×** for individual guidance. These are machine-specific results from the recorded runner, including startup, attention updates, selection, and enabled instrumentation.

**Checks on the integration.** The shadow control runs ECAN while keeping PLN's ordinary task selector. Its selection sequence and final state matched PLN alone in all **30** individual-matrix control pairs across the 10-, 100-, and 500-selection limits. The community matrix completed **200 of 200 trials**. The runner checked that each repeat matched its detailed run's reasoning and attention records. This lets a reviewer attribute changes in reasoning to the enabled selection policy, including its exploration slots.

**Role of rent.** Rent was disabled in the main comparisons. A separate paired individual experiment activated STI rent at a shared bank target of 99,990. Rent returns some previously allocated STI to the attention bank. With 96 distractors and Helen first, rent brought Edward's cancer answer from step 73 to 17 while delaying Bob's cancer answer from 73 to 90. Reclaiming attention changes which conclusion benefits. [Rent comparison configuration](person/configs/rent_matrix.json)

## What this closes

The forward integration delivers a working choice point inside PeTTa's PLN scheduler. ECAN can advance a particular conclusion, reduce the inference work required to reach it, and keep the result traceable to the same evidence. On this benchmark, ordinary PLN reached most derived answers sooner overall. The clearest limit is visible within a single run. A person's friendships and hobbies can both receive attention, even though only one helps answer a smoking question. The logical next experiment is to let an active question identify which premises deserve stimulation. That belongs to the backward-informed phase. Dynamic goal changes, strict focus filtering, and learned Hebbian links were outside the fixed-case comparison.

## Reproducing the comparison

Run these commands from the repository root with the PeTTa checkout described in the [forward experiment guide](README.md). The budget comparison below uses the 100-selection cells from each forward matrix. The separate baseline example uses its 500-selection cells.

```bash
python3 experiments/pln/baseline/run_matrix.py
python3 experiments/pln/forward/run_matrix.py --config experiments/pln/forward/person/configs/matrix.json
python3 experiments/pln/forward/run_matrix.py --config experiments/pln/forward/community/configs/matrix.json
```

| Source used in this report | Recorded matrix ID | Coverage |
|---|---|---|
| PLN-only baseline | `matrix_20261111T222648_738f655a` | 60 conditions, 300 trials |
| Person-by-person forward | `matrix_20261130_af_diffusion` | 90 conditions, 450 trials |
| Individual rent comparison | `matrix_20261214_rent_fluid_main` | 8 conditions, 40 trials |
| Friendship and shuffled groups | `matrix_20261222T080704_5fefea9a` | 40 conditions, 200 trials |

The groups matrix uses stimulus 1.0, focus capacity 10, one diffusion round, no rent, task/belief capacities 512/1,024, and input-order seed 17. The community matrix ran at code revision `bb5c725`. Both forward matrices used the same PeTTa PLN library (SHA-256 prefix `6b980321bbe9`) and the same `fluid-main` focus implementation (`c6e25f1419d4`). The alternate archived focus-fix measurements are a separate series. The reported community results describe six people, one input ordering, two group orders, and two shuffled partitions. Repetitions check deterministic reasoning and timing variability; they reuse the same knowledge.

For a trace audit, find the observed cell in `summary.json`. Use its run ID to look up the question in `query_results.csv`. Sum `rule_attempt_count` in `task_trace.csv` through its `first_answer_step` to reproduce the work-to-answer figures. For wall time use the median of the three timed repetitions in that cell. Each comparison uses its own contemporaneous PLN control. Generated matrices live under `experiments/output/pln/`. [Individual configuration](person/configs/matrix.json) · [Community configuration](community/configs/matrix.json) · [Measurement definitions](README.md#output-and-measurements)

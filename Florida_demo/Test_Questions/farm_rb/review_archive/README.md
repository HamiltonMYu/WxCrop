# Review records of the WxCrop benchmark

This folder holds the records of every review a specialist made of the benchmark questions, reference answers and assistant answers while the benchmark was developed. It is published so that a reader can see what was checked by hand, what the checks found, and what was changed as a result.

Each test set listed here was run and reviewed, and its questions were then retired. Every set was generated afresh with new parameters. Round 5 is the review of the final test set, the one the paper reports.

## The rounds

| Round | Date | Test set | What the specialist saw | Items the specialist judged | Specialist's verdicts |
|---|---|---|---|---|---|
| 1 | 2026-12-07 | `variant_20261207` | question and reference answer, before the run | 28 | 23 Pass, 5 Problem |
| 2 | 2026-12-07 | `variant_20261207b` | question and reference answer, before the run | 26 | 26 Pass |
| 3 | 2026-12-09 | `variant_20261209` | question, reference answer and assistant answer, after the run | 13 | answer Right 10, Partly right 3 |
| 4 | 2026-12-10 | `variant_20261209b` | question, reference answer and assistant answer, after the run | 23 | answer Right 23 |
| 5 | 2026-12-11 | `variant_20261211` (final) | question, reference answer and assistant answer, after the run | 48 | answer Right 47, Wrong 1 |

This record holds 138 items judged by the specialist in the five rounds. Over the five rounds the specialist examined at least one question of every one of the 56 item families of the final set.

## The test sets

Five test sets were run, each once. Every set was generated afresh, and no item of one set appears in another. Six short questions about the map recur in wording, each time with a different map state and a different answer.

| Set | Run | Questions | Correct |
|---|---|---|---|
| 1 `variant_20261207b` | 2026-12-07 | 230 | 229 |
| 2 `variant_20261207c` | 2026-12-07 | 231 | 228 |
| 3 `variant_20261209` | 2026-12-09 | 46 | 46 |
| 4 `variant_20261209b` | 2026-12-09 and 2026-12-10 | 233 | 231 |
| 5 `variant_20261211` (final) | 2026-12-11 | 231 | 228 |

Set 3 holds the questions on the daily hazard index, generated anew after the rule for that index changed. Review rounds 1 and 2 were made before set 1 was run. Round 3 covers set 3, round 4 covers set 4 and round 5 covers set 5.

## The Agent of each test set

Before a set was run, its Agent code, scorers, runners, questions, labels and protocol were hashed into a freeze manifest. A manifest holds a path and a SHA-256 for each file. The run script checked the manifest once before the first question. The manifest of each set is in `freeze_manifests/`.

| Set | Frozen (US Eastern time) | Run | Correct | SHA-256 of the freeze manifest | Agent files | Agent digest |
|---|---|---|---|---|---|---|
| `variant_20261207b` | 2026-12-07 18:40 | 2026-12-07 | 229 of 230 | `80bf3c61d45d0556dfa35481ebfe760df6226f5bd7b35042cbe75b9e2ce2cc95` | 52 | `8a0b3e34ed44fe23dc18c97ae3c9bdbf68f4cccdb4cd63d8069bdec899015b8b` |
| `variant_20261207c` | 2026-12-07 20:51 | 2026-12-07 | 228 of 231 | `15fb365da3119ed85aa42d6315fbf1f01e6b8194e25c71c03c850946ebd5f985` | 52 | `3cac0df51a35c3a239df790a936f98a3e09d94ba6ede45e1939f57747dd9758d` |
| `variant_20261209` | 2026-12-09 15:17 | 2026-12-09 | 46 of 46 | `4f26b689c6036cebcad7ed714c15d8fc462b341feb61317a6c14a28146a9e5dd` | 52 | `df17f29ebc885d71e494b9fe2c30ed8151726310437b7e357039eaac05afd1d7` |
| `variant_20261209b` | 2026-12-09 22:30 | 2026-12-09 and 2026-12-10 | 231 of 233 | `6f1df77cd58a5993b591e80ed9e7a4d65435b65f89d2c2637a968dd9d8afe0e5` | 53 | `053d80665fc6efa797cb3b53da7f6d4bd7cd1d59a46d80df402b2ea781e1caaf` |
| `variant_20261211` | 2026-12-11 11:32 | 2026-12-11 | 228 of 231 | `20f39488ea3e4f8f2f903c66d1d92b3667acbec76a7d51dc52c97785b62a65ac` | 54 | `9a4c55b1063d5a05e5c35db304c85ac9407ef7dca48805606fccbf49224196f1` |

The Agent digest is the SHA-256 of a text that holds one line `path<TAB>SHA-256` for every Agent file of the manifest (each `Agents/*.py` file and `api.py`). The lines are sorted by path and each ends with a newline. `verify_agent_freeze.py` prints the digest of a manifest.

**The Agent of the final set in this repository.** The first commit of this repository, tagged `benchmark-final-agent`, holds the Agent of `variant_20261211`. `verify_agent_freeze.py` compares its 54 Agent files with `freeze_manifests/variant_20261211.json`, and 52 of them agree byte for byte. `Agents/County_Daily_Drought.py` differs in 2 comment lines, where a path on the development machine is replaced by a short note. `api.py` differs in 8 lines, where the optional plug-in for sharing a chat is removed. The second commit holds the changes made after the run. The difference between the two commits is the change of the Agent after the reported result.

```
python Florida_demo/Test_Questions/farm_rb/review_archive/verify_agent_freeze.py
python Florida_demo/Test_Questions/farm_rb/review_archive/verify_agent_freeze.py --worktree
```

The first command reads the files from the tag. At the tag the folder `Florida_demo` is still called `Florida_Agriculture`, so a reader who checks out the tag runs the script from that path. The second reads the files of the working folder, which at the second commit differ from the manifest in the files changed after the run.

**The other files of a manifest.** A manifest also lists the SHA-256 of the scorers, the runners, the questions, the reference answers, the oracle traces and the protocol of its set. These files are not part of this repository. The round files in this folder give the questions, the reference answers and the answers item by item, and a reader compares those with the review records by reading them. The hashes identify the files used in the run and cannot be recomputed from this repository.

## How the rounds were done

**Rounds 1 and 2 (before the run).** A program writes every question and computes its reference answer from the underlying data. The item families were sorted into three tiers. A family is "must review" when a person has to judge whether the wording can be read in only one way or whether the expected behaviour is right. A family is "spot check" when the wording follows directly from the query that computes the answer. The remaining families are checked by two independent programs that agree on every value. The specialist read one item from each must-review family (round 1), and after the set was rebuilt, 17 must-review and 9 spot-check items of the suites that had changed (round 2). For each item the form showed the question, the reference answer in words, its basis where one was computed, and one or two questions to the specialist. The verdict is Pass or Problem, with a free note.

**Rounds 3 to 5 (after the run).** Each test set was frozen and run once. Every item then became a card with the question, the map state when it was asked, the reference answer, where the reference comes from, and the assistant's answer. Two AI reviewers (a Claude subagent and Codex) each read every card without seeing the automatic score and gave three judgements: whether the question is clear, whether the reference answer is right, and whether the assistant's answer is right. The specialist's form listed first every card where a reviewer did not give Yes / Yes / Right or where the automatic score was below full credit. The specialist judged those cards. A card the specialist left empty carries no objection. In round 5 the form also marked one or two cards from each item family the specialist had not read by hand in an earlier round, and every card on which a reviewer left a side note. The specialist read all 46 marked cards and judged 39 of them one by one. For the other 7 the judgement and its reasons are the same as for another card of the same family, and the file names that card. Two item families had not come up in any round. One card of each was shown to the specialist after the form was returned, and the specialist judged both Yes / Yes / Right. The specialist's judgement of the reference answer was optional in round 5, because the reference values are verified by programs (see the next section).

| Round | Cards | Automatic score | AI reviewer 1 (Claude): answer | AI reviewer 2 (Codex): answer | Listed for the specialist | Judged by the specialist |
|---|---|---|---|---|---|---|
| 3 | 46 | 46 correct | Right 45, Partly right 1 | Right 38, Partly right 2, Wrong 1, Cannot judge 5 | 14 | 13 |
| 4 | 233 | 231 correct | Right 225, Partly right 8 | Right 226, Partly right 7 | 24 | 23 |
| 5 | 231 | 228 correct | Right 229, Partly right 1, Wrong 1 | Right 229, Wrong 2 | 48 | 48 |

In round 4 the two AI reviewers gave the same three judgements on 219 of the 233 cards and the same judgement of the answer on 232. The two cards the automatic scorer rejected in round 4 (`cal-type-Strawberries` and `ctx-layer-off-0-s2`) were judged Right by both AI reviewers and by the specialist. The automatic score is reported as scored.

In round 5 the two AI reviewers gave the same three judgements on 218 of the 231 cards and the same judgement of the answer on 230. Of the three cards the automatic scorer rejected, two (`J-06-a-v` and `ctx-layer-off-0`) were judged Right by both AI reviewers and by the specialist: the answers are correct and the scorer did not recognise their wording. The third (`tax-class-moved-0-s1`) was judged Wrong by everyone. On `view-share-1-s2` the answer (7.728%) is the correctly rounded value of 7.72848%. The card showed a reference that had been rounded twice (7.729%), and the two AI reviewers judged against the card. The specialist first marked the answer Partly right, and changed this to Right after the double rounding was pointed out, with the note that the rounding difference is within the acceptable range. The file records both the first judgement and the change. The specialist marked the reference of `tax-n-0-s3` as not right: the card wrote the count of distinct crops as a count of fields, and the number itself agrees with the answer. Twelve cards are questions left unclear on purpose (no ranking measure or no area stated). Codex and the specialist marked their clarity as Partly and their answers as Right.

## How the reference answers were checked

A person cannot verify a computed value by reading a card, so the reference values are checked by computation.

- **Crop statistics.** Two independent programs compute every value when a set is built, and they agree on every item. For the final set a second check was added. Two checkers from different model families (a Claude subagent and Codex) each received only the questions, the stated conventions and the raw inventory file. Each wrote its own program. Both reproduced all 78 reference answers that follow directly from the inventory (113 values): county crop statistics, place and map-view statistics, crop classes, and questions with no stated area.
- **Hazard items.** Every label is compared item by item with the output of the system's own tools.
- **Weather-layer items.** The label is the value stored from the layer when the set was built.

The two checkers also reported where a question allows a second reading. Six questions name "Hay" or "Livestock", which is both a crop class and a specific crop. The reference answer and the assistant both use the crop class, the name shown in the map legend. Three questions ask for the classes with the fewest fields. The reference answer ranks the classes that have a field in the county.

## What each round changed

**Round 1.** Five items were marked Problem and one passed with a comment. Each led to a change of the question generators, and two led to a change of the Agent.

- Questions named the data version ("FSAID XII"), which a user does not do. Version names were removed from every question, and the newest inventory is the default.
- Questions stated whether fallow land counts. A user does not know that this matters. Questions no longer state it, the reference answer holds both cases, and the Agent gives both cases in one turn.
- Place questions used technical wording ("polygons that intersect the bounding box"). They now read "How many acres of X are mapped in <place>?".
- The specialist asked for a new item family: the map is zoomed in and the question names no area. The family was added, and the Agent gives the current view and the whole state, each labelled.
- A question that the data cannot answer named the dataset. It no longer does.

**Round 2.** All 26 items passed without a note. The set was frozen and run once (229 of 230 correct).

**Round 3.** The specialist judged three answers Partly right and wrote down two causes. Numbers were rounded by different rules in different places, and the first sentence of several answers stated something other than what was asked. Both were changed in the shared answer wording: every number is shown to at most three decimals, and the first sentence states what the request asks for. The next test set was generated afresh and run on the changed Agent (round 4).

**Round 4.** The specialist judged all 23 listed cards Right. After the review the specialist raised two points on the rules. The comparison of hazards follows the tier when no crop is named and the expected loss when a crop is named. The dry-heat answer for October to March was made the same on both paths. The dry-heat rule was later replaced by an index over two half-years, which the final test set covers.

**Round 5.** The one wrong answer was traced to a shared function that resolves crop names: the newest inventory holds one crop under two spellings ("DryBeans" and "Dry Beans"), and the function accepted neither. One pair of the 428 crop names is affected. The specialist also asked for a refusal that showed raw tool text to be cleaned up. Both changes are in the second commit of this repository. They were made after the benchmark was complete, and the benchmark was not run again. The reported result is that of the frozen version: 228 of 231.

## Files

- `round1_2026-12-07_variant_20261207.json`, `round2_2026-12-07_variant_20261207b.json`: one entry per item the specialist judged, with the question, the reference answer, what the form asked the specialist, the verdict, the note, and for round 1 the change the note led to.
- `round3_2026-12-09_variant_20261209.json`, `round4_2026-12-10_variant_20261209b.json`, `round5_2026-12-11_variant_20261211.json`: one entry per card of the test set, with the automatic score, the judgements of the two AI reviewers, and the specialist's judgement where one was given.

The forms of rounds 1 and 2 and the specialist's notes were written in Chinese. This folder gives them in English translation. A note that addressed the developer directly is given in neutral wording. What the specialist said outside the review forms is not part of the record.

Dates and time windows in the reference answers follow the rules in force on the day of each round. The rules changed between rounds.

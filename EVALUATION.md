# ComplexityLens evaluation

## Repeated sorted-list insertion

Python's bisect insertion functions locate a position by binary search, then insert into the list. Inserting near the start of a growing list can shift a linear number of elements. A sequence of q such insertions can therefore cost O(q²). Auto recognizes direct and aliased bisect calls in a single traversal, checks that the target is a local list, and declines this estimate when the list is removed from, rebound, or passed to unfamiliar code. It displays the structural estimate alongside the learned scores.

| Problem | Previous Auto | Updated Auto |
| --- | --- | --- |
| ABC241 D, Sequence Query | O(1) | O(n²) |
| ABC217 D, Cutting Woods, fresh | O(1) | O(n²) |
| ABC308 C, Standings, fresh | O(n log n) | O(n log n) |

The fresh Cutting Woods solution uses a list and can be driven into quadratic behavior by descending cut positions. The Standings solution sorts once, providing a control against a blanket quadratic classification. The bounded-list regression declines the quadratic evidence when each insertion may be followed by a removal. The exact solution snippets and their task links are in the external audit.

## Indexed position lists

For append-only dictionary buckets built with increasing indices from enumerate, the buckets are already sorted. A single build pass costs O(n) under ordinary hashing. A pass over q queries with a constant number of binary searches per query costs O(q log n) in the worst case, giving O(n + q log n). The analyzer displays O(n log n) under the contest convention that both lengths grow together. It checks the build and query structure, including imported aliases, and declines to apply this estimate if the query code mutates the index.

ABC248 D now reports O(n log n). The first pass on the new ABC138 E example showed that a linear learned prediction can also hide a logarithmic search cost. Allowing the same structural evidence to correct that case raised it to O(n log n). ABC258 C remained correctly linear. The ABC241 D list-insertion control still misses its quadratic cost. The latter two examples were not used to tune the indexed-search rule. See the external audit for the exact solution variants and assumptions.

## Set construction and binary-search follow-up

The Auto estimate now recognizes sorting followed by binary searches in a loop or comprehension, and construction of a set from a growing input under ordinary hashing assumptions. The static estimate is shown alongside the original learned scores when it corrects a constant-time prediction.

| AtCoder problem | Previous Auto | Updated Auto |
| --- | --- | --- |
| ABC077 C, Snuke Festival | O(1) | O(n log n) |
| ABC212 C, Min Difference | O(1) | O(n log n) |
| ABC154 C, Distinct or Not | O(1) | O(n) |
| ABC085 B, fresh | O(1) | O(n) |
| ABC205 C, fresh | O(1) | O(1) |
| ABC248 D, fresh | O(1) | O(1) |

The fresh set improved from 1/3 to 2/3. ABC248 D expects O(n log n) when input and query counts scale together. Its solution indexes occurrence positions by value, a pattern the current rule does not track. Exact snippets, task links and input assumptions are available in the external audit.

## AtCoder constant-time errors

Auto now recognizes two narrow patterns when its contest classifier predicts constant time and the classroom route declines. ABC231 C sorts heights and runs a binary search per query. The cost is O(n log n) when heights and queries scale together. ABC081 B scans every input value to compute trailing zeros under the task’s bounded-width assumption, giving O(n). The analyzer displays the static estimate and the original model distribution.

The original external set improved from 4/6 to 6/6. A fresh set of four additional AtCoder tasks scored 1/4 both before and after. ABC140 C passed. ABC077 C and ABC212 C still missed despite sorting and searching, because their solution structures fall outside the recognized pattern. ABC154 C still missed on set construction. The fresh results provide no measured generalization gain for these rules. All classroom audit examples retained their expected labels.

    python audit_unseen_contests.py

## Linear versus linearithmic follow-up

The prior contest classifier assigned O(n) to 26 submissions labeled O(n log n). Thirteen ranked both classes in the top two. Twenty-three lacked all three direct cues checked here, which are an apparent input-dependent sort, a bisect call inside iteration or a heap push or pop inside iteration. These cues are syntactic and do not establish the size of the collection or propagate across helper calls.

Inspection showed different causes. Codeforces 957C calls bisect inside a helper and invokes that helper in a loop. For the submitted Codeforces 160A code, repeated max, removal and summation over a shrinking list can take quadratic work. The Codeforces 981B submission uses dictionary updates and no sorting, consistent with expected linear work under ordinary hashing assumptions. The latter two cases suggest that the benchmark category and the submitted implementation can differ.

The validation-selected adjustment adds 0.75 to the linearithmic versus linear log odds when the original top two are those classes and the source contains an apparent nonliteral sort. The search also considered repeated bisect and heap cues, with validation selecting zero weight for both. Validation accuracy increased from 53.27% to 53.65%. On the reused 504-row Codeforces test split, the targeted confusion fell from 26 to 24, the reverse confusion stayed at four, and accuracy rose from 63.69% to 64.09%. No settings were selected with the external cases.

| External AtCoder task | Expected | Previous Auto | Adjusted Auto |
| --- | --- | --- | --- |
| ABC137 D | O(n log n) | O(n log n) | O(n log n) |
| ABC213 C | O(n log n) | O(n log n) | O(n log n) |
| ABC231 C | O(n log n) | O(1) | O(1) |
| ABC166 C | O(n) | O(n) | O(n) |
| ABC081 B | O(n) | O(1) | O(1) |
| ABC193 B | O(n) | O(n) | O(n) |

These are original solution snippets for six problem IDs outside the Codeforces corpus. Both versions scored 4/6 overall and 2/3 on the O(n log n) cases. For ABC137 D and ABC231 C, the two input counts are assumed to grow together. ABC166 C uses vertices plus edges as the input size. ABC081 B assumes the bounded integer width specified by the task. The problem references and exact snippets are in the reproducible external audit.

    python train_linearithmic.py codecomplex-python.jsonl embeddings.npz
    python audit_unseen_contests.py
    python audit_classroom.py codecomplex-python.jsonl embeddings.npz

## Contest accuracy update

A ridge classifier combines 1,100 normalized token n-grams, 45 AST features and the frozen CodeBERT embedding. The vocabulary and feature scaling come from training data. Validation accuracy selected a ridge penalty of 30 and a 50/50 blend with the existing three-head ensemble. The fitted model scored 53.27% validation accuracy and 63.69% accuracy on the 504 previously used contest test rows.

| Contest prediction | Accuracy | Macro-F1 |
| --- | ---: | ---: |
| Original hybrid | 59.52% | 51.35% |
| Existing ensemble | 61.90% | 53.47% |
| New classifier blend | 63.69% | 54.61% |

| True class | Incorrect prediction | Original hybrid | New blend |
| --- | --- | ---: | ---: |
| O(n log n) | O(n) | 32 | 26 |
| NP-hard* | O(n²) | 18 | 12 |
| O(n) | O(n²) | 15 | 9 |
| O(n) | O(1) | 13 | 8 |
| O(n³) | O(n²) | 13 | 6 |

The comparison reuses a previously inspected problem-group test split. A fresh problem-group benchmark would give a stronger estimate of generalization.

## Simple Python audit

The original hybrid returned constant time for ten of eleven example-library functions. A supervised classroom adapter now uses 15 structural counts, an independent-input indicator, input-dependent comprehension depth, a loop-counter reset indicator and the original hybrid's score vector. Each of the nearest three distinct template groups contributes an inverse-distance vote. It falls back when the input is outside the supported subset, the nearest distance exceeds 3, or the winning vote share is below 64%. The rule uses only the submitted source, the trained models and the training bank. Example IDs and reference answers are used for scoring the audit.

| Source of examples | Original hybrid correct | Auto correct |
| --- | ---: | ---: |
| Example library used to diagnose the issue | 1 / 11 | 11 / 11 |
| Development cases used to refine routing and training | 4 / 16 | 16 / 16 |
| Earlier check set, now used for development | 2 / 10 | 10 / 10 |
| Fresh follow-up cases | 0 / 6 | 6 / 6 |

These counts use exact category matches, normalizing input-variable names. Classroom labels include exponential and two-input product growth, which the original seven-class head cannot express. Across the eight library cases within the original label set, the improvement was 1/8 to 8/8. The audit checks that the full ASTs of evaluated functions differ from the training ASTs. Several cases intentionally share algorithmic patterns with the templates. This is a small authored evaluation under built-in sequence and unit-cost scalar assumptions.

The first classroom version missed a two-input generator and linear recursion and overrode a correct binary-search estimate. Training added generator and linear-recursion templates. The router now defers on unfamiliar while-loop updates. The previous version missed a same-input quadratic list comprehension and a linear outer loop with a halving inner loop. Both previously fell back to the hybrid. The revised classifier predicts both correctly after training on additional comprehension and geometric-loop patterns. The six new checks include fixed-width, independent-input and shared-counter controls. These small related examples assess the targeted behaviors.

On the 504 contest test submissions the classroom route activated zero times. The contest update above supplies the fallback estimate. The separate ensemble and token classifiers have their own benchmark results below.

## Token sequence experiment

A separate ridge classifier uses normalized Python token unigrams, bigrams and trigrams alongside the original 45 AST features. Training selects the 1,200 most widely occurring token sequences on the 2,337 training submissions and computes their TF-IDF weights. Most user-defined identifiers share an ID token, while keywords, built-in names and attribute names are retained. This representation captures short local sequences. [Feature extraction reference](https://scikit-learn.org/stable/modules/feature_extraction.html#text-feature-extraction)

Validation macro-F1 for ridge penalties 0.1, 1 and 10 was 43.82%, 42.40% and 44.20%, respectively. The validation-selected penalty of 10 gave 54.57% macro-F1 and 62.70% accuracy on the 504 previously used test rows. The equal-weight ensemble scored 52.28% validation macro-F1 and 53.47% test macro-F1. The ordering changes across splits, so the product presents this classifier as an additional estimate. Its linear decision scores have no probability calibration.

## Original neural and structural baselines

Among the three original heads, AST-only had the highest held-out macro-F1. Fusion improved on CodeBERT-only by 1.68 percentage points and trailed AST-only by 2.01 points. The project's 65% macro-F1 target remains open.

| Model | Validation macro-F1 | Held-out macro-F1 | Held-out accuracy | Held-out calibration error |
| --- | ---: | ---: | ---: | ---: |
| AST only | 48.94% | 53.36% | 61.71% | 11.72% |
| CodeBERT only | 45.24% | 49.67% | 56.35% | 4.23% |
| CodeBERT + AST | 51.23% | 51.35% | 59.52% | 6.11% |

Each head was selected on validation macro-F1, then evaluated on the same 504 held-out samples from 40 problem groups. Scores are descriptive for this split. Calibration error uses ten equal-width top-score bins.

## Dataset flow

| Step | Rows |
| --- | ---: |
| Published Python rows | 4,900 |
| Excluded above the 512-token limit | 1,198 |
| Redundant AST duplicates removed | 240 |
| Rows removed because exact AST duplicates had conflicting labels | 101 |
| Usable rows | 3,361 |
| Training | 2,337 |
| Validation | 520 |
| Held-out test | 504 |

## Where the hybrid struggled

The v1.2.0 audit uses small Python probes to check what happens when the classifier's label set or the static analyzer's assumptions are insufficient. The goal is to improve the result users see without retraining. The review behavior uses the existing ensemble operating point, following the idea of accepting fewer predictions when the evidence is weak. [Selective classification paper](https://proceedings.neurips.cc/paper/2017/hash/4a8423d5e91fda00bb7e46540e2b0cf1-Abstract.html)

| Probe | Learned category | Static bound in v1.2.0 |
| --- | --- | --- |
| Sort an input list in place | O(n log n) | O(n log n) |
| Append once per input item and sort the output | O(n log n) | O(n log n) |
| Build a cross product and sort it | O(1) | O(nm log(nm)) |
| Collect qualifying pairs from one list and sort them | Existing seven-class estimate | O(n² log n) |
| Call an unknown function for each item, then sort | O(1), review suggested | No static bound |
| Append to a list while iterating over it | O(n) | No static bound |
| Sort using an unknown key function | O(n log n) | No static bound |

The prior release did not derive a static bound for these probes. The cross-product bound is displayed as a sum of equivalent terms in the workbench. Auto places derived bounds above the learned category. When certainty is low and neither static path applies, Auto leads with **Review suggested** and still shows the candidate and scores. Confident errors remain possible for unknown callbacks, custom operators and mutable iteration. These probes distinguish the newly supported cases from those requiring manual analysis. They do not measure an accuracy gain over an independent contest population.

| True category | Predicted category | Test rows |
| --- | --- | ---: |
| O(n log n) | O(n) | 32 |
| NP-hard* | O(n²) | 18 |
| O(n) | O(n²) | 15 |
| O(n) | O(1) | 13 |
| O(n³) | O(n²) | 13 |

The linearithmic-to-linear errors are a useful case to investigate. Code that only counts visible loops can miss costs introduced by sorting, repeated searches, or imported operations. The confusion matrix records these mistakes at the class level. Identifying the causes of individual errors requires reviewing the upstream rows using the split manifest.

The Model Lab includes per-class precision, recall, F1 and support, a confusion matrix for each branch, and mean rank error within the six ordered Big-O categories. The benchmark’s seventh label, NP-hard*, is excluded from that rank-distance calculation. The app’s no-truncation policy also limits this experiment to snippets within 512 tokens.

### Expanded AtCoder audit

Run `python audit_contest_batch.py` for 26 new original Python solution kernels with functional spot checks. The labels describe these implementations under bounded-width contest arithmetic. The sample emphasizes short arithmetic, reduction, sorting and enumeration solutions. ABC101 A always supplies exactly four characters.

Against release `1648839`, discovery improved from 8/12 to 11/12. The next eight improved from 3/8 to 5/8. Both batches informed development. The final six, reserved until the two rules were implemented, scored 5/6 on both versions. ABC143 A improved, while ABC101 A regressed because the function signature omits the external fixed-length constraint. The other remaining misses were ABC124 B (a prefix scan inside a loop), ABC192 B and ABC113 B (iteration hidden inside calls), and ABC132 C (sorting inside indexed expressions). See `models/contest_batch.json` for all paired predictions.

The changes apply to Auto routing. They recognize bounded-width scalar arithmetic with fixed-argument extrema and independent flat reductions over scalar collections. The learned weights are unchanged. Classroom accuracy remained 43/43 and grouped Codeforces accuracy remained 323/504.

### Fixed lengths and nested reductions

The follow-up compares Auto against 46bff2d on the same source for each row in models/contest_batch.json. The original 26 now score 26/26, up from 22/26 with the same constraints. The previous 21/26 result used an unconstrained ABC101 A function. Adding the problem's four-character assertion already changed that prediction in the previous release. Auto now explicitly explains the fixed bound. Removing the assertion gives O(n) for arbitrary strings.

ABC124 B scans growing prefixes and takes O(n²). ABC192 B inspects enumerated characters and ABC113 B evaluates a constant-cost key across indices, both O(n) in the worst case. ABC132 C indexes sorted copies and takes O(n log n). These rules assume ordinary scalar elements and bounded-width arithmetic.

All six additional checks and five further holdout kernels passed on both versions. The latter cover ABC141 B, ABC324 A, ABC088 A, ABC164 A and ABC142 B. This small sample establishes regression coverage. The earlier AtCoder suite retained 18/18, classroom retained 43/43 and grouped Codeforces retained 323/504.

### Structural review follow-up

Auto and Quick check now flag caller-supplied callbacks and list growth during iteration regardless of the model score. In a fresh probe, max(xs, key=key) received an O(n) candidate with a 98% model score. Auto now requests review because the cost depends on the function passed in. A loop mutating an alias of the sequence being enumerated also requests review. The new checks distinguish those cases from iterating over a slice, collecting into a separate list, and supplying a local scalar lambda as a key. The mutation warning describes possible growth without concluding that the loop runs forever.

Quick check and Auto showed both review reasons in the Windows UI. All 43 classroom and 37 AtCoder regression cases kept their expected categories and none triggered the new checks. Dynamically selected callables, complex aliases and custom iterators still require manual analysis.

### Input assumptions and confident errors

Run `python audit_confident_errors.py` to compare the raw learned candidate, Auto without assumptions, and Auto with the declared assumptions. The 12 fresh diagnostic snippets include nine bounded cases and three where a supported time bound is unavailable. A confident wrong prediction is a confident learned headline whose growth class differs from the expected bound. The raw candidate uses a top score of at least 55% and a margin of at least 15 percentage points. Auto also considers its review rules and uses the ensemble review cutoff for contest predictions. We count confident headlines separately when the expected decision is review.

| Measurement | Raw candidate | Auto without assumptions | Auto with assumptions |
| --- | ---: | ---: | ---: |
| Expected bounds matched, out of 9 | 5 | 2 | 9 |
| Confident wrong predictions | 4 | 2 | 0 |
| Confident headlines among 3 cases requiring review | 3 | 0 | 0 |
| Review headlines | 0 | 7 | 3 |
| Bounds derived using supplied assumptions | 0 | 0 | 7 |

All seven assumption cases returned the expected conditional bound in Quick check and full analysis. The cases covered fixed-length scans, a fixed inner loop, and callbacks with constant, symbolic and input-dependent cost. A fixed initial length still triggered review when the loop could grow its input. This small suite measures behavior on the supported patterns. It does not estimate how often arbitrary submissions will be classified correctly. The 43 classroom checks retained their Auto headlines and all 37 AtCoder classifier checks passed.

### Time and space breakdown

For the pair collection example, the outer loop and its body take O(n²), the append site can add O(n²) items, and the final sort takes O(n² log n) time. The returned list holds up to O(n²) newly allocated output. Python's list sort can use O(n²) temporary workspace on that list.

Fresh checks covered constant-space accumulation, a returned cross product with constant auxiliary space, a sorted copy consumed inside a function, a returned sorted copy, sorting an input list in place, and a conditional exit. Output space counts allocations returned to the caller. It excludes storage that already belonged to the input. Auxiliary space is a conservative peak bound, and callback time assumptions alone do not supply space bounds. The Windows app showed the same breakdown for the pair example in Quick check and full analysis. All 43 classroom headlines and 37 AtCoder classifier checks held.

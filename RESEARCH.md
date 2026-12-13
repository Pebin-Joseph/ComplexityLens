# When should ComplexityLens ask for review?

## Question and design

Can the three trained branches combine their information, and can a teacher use the combined score to prioritize cases for manual review? The original hybrid made 204 errors in 504 test submissions. A seven-class prediction on every submission gives the teacher little guidance about where to look first.

The experiment uses the temperature-scaled scores already produced by the three branches. Temperature scaling adjusts the distribution of class scores using validation observations. Score-based selective classification measures how accepting fewer predictions changes the error rate. These papers motivate the design. Their results concern different models and datasets. [Guo et al., 2017](https://proceedings.mlr.press/v70/guo17a.html) · [Geifman and El-Yaniv, 2017](https://arxiv.org/abs/1705.08500)

## Plan and assumptions

1. Reuse the existing frozen encoder, three heads and problem-group split. For each class, take the arithmetic mean of its three scaled scores. Equal weights avoid fitting another weight vector to 520 validation rows.
2. Choose the class with the largest mean. Rank validation submissions by this winning score. Assume a reviewer can handle roughly half of submissions. Choose the score at rank 260 of 520 as the default cutoff, accepting ties. Also compute 25%, 75% and full-coverage operating points for exploration.
3. Apply the fixed cutoffs to the existing 504-row test split. Record accepted count, correct predictions among accepted cases, review workload and acceptance by true class. A new problem distribution can change all four quantities.
4. Surface the default decision beside each prediction. Put the operating-point comparison in Model Lab so a presenter can inspect which classes lose coverage.

## Results

| Validation acceptance target | Test accepted | Test sent for review | Correct among accepted | Accepted accuracy |
| --- | ---: | ---: | ---: | ---: |
| 100% | 504 | 0 | 312 | 61.90% |
| 75% | 398 | 106 | 286 | 71.86% |
| 50% | 300 | 204 | 241 | 80.33% |
| 25% | 186 | 318 | 166 | 89.25% |

The default cutoff was 0.43041. It accepted 260 validation cases with 161 correct, or 61.92%. On test, coverage was 300/504 = 59.52%. It referred 133 of the ensemble’s 192 errors to review and also referred 71 correct predictions. The remaining 59 accepted errors illustrate the limits of a high score. At this setting 78 of 92 constant-time examples passed, compared with 12 of 42 examples in the benchmark’s seventh category.

Across every example, ensemble macro-F1 was 52.28% on validation and 53.47% on test. The AST-only test result was 53.36%. The small difference on this reused test split gives little evidence for preferring the ensemble on future problems. A stronger follow-up would freeze the design and evaluate on independently labeled classroom programs grouped by algorithm family.

## Reproduce and demonstrate

After the embedding and training steps in README.md, run the following from the project folder. The script checks dataset identity, encoder revision and the AST fingerprints of the evaluated rows.

    python reliability.py codecomplex-python.jsonl embeddings.npz

In the analyzer, expand **Ensemble** to see the predicted class, score, branch agreement and review status. Open **Model lab → Accuracy and review workload** to compare the four operating points. The selector explores saved benchmark outcomes. Live inference uses the default cutoff.

# Weighted scores

The scores of the evaluation are the aspect score $S_{\mathrm{asp}}$, the
reading score $S_{\mathrm{read}}$, the endpoint score $S_{\mathrm{ep}}$ and the
F1 score. $S_{\mathrm{asp}}$ and $S_{\mathrm{read}}$ are also reported weighted
with the ratings of the annotators. $S_{\mathrm{ep}}$ and $F_1$ are not
weighted. The implementation is `baseline/riddle_baseline/benchmark/weights.py`
and `baseline/riddle_baseline/benchmark/paper_results.py`.

## Ratings

For an aspect $a$ of a question $q$, the annotators distribute 100 points over
its readings $R_a(q)$. Let $\bar{p}(r)$ be the mean share of the points that the
annotators gave to a reading $r$ of $a$ in the cell of $q$, and $m_a$ the number
of readings of $a$. An annotator can also state that they cannot judge a cell or
that no reading fits. Both judgments are left out of $\bar{p}$. The judgments of
the annotators and the resulting $\bar{p}$ and $\alpha_a$ are in `ratings/`.

The weight of $a$ is its ambiguity

$$\alpha_a = \frac{1 - \max_{r \in R_a(q)} \bar{p}(r)}{1 - 1/m_a},$$

which is 0 if all points go to one reading and 1 if they are distributed
evenly.

## Unweighted scores

Let $\hat{A}$ be the aspects of $A(q)$ that the agent asked about in a run,
$\hat{A}_R$ those of them that are not vague measures, and $\hat{R}_a$ the
readings of $a$ that the options of the clarification questions of the run
describe. Both scores are taken over all aspects of a set of runs $Q$ on
questions with $A(q) \neq \emptyset$, so that an aspect does not count less
because its question has further aspects:

$$S_{\mathrm{asp}}(Q) = \frac{\sum_{q \in Q} |\hat{A} \cap A(q)|}{\sum_{q \in Q} |A(q)|}, \qquad S_{\mathrm{read}}(Q) = \frac{\sum_{q \in Q} \sum_{a \in \hat{A}_R} |\hat{R}_a \cap R_a(q)| / |R_a(q)|}{\sum_{q \in Q} |\hat{A}_R|}.$$

## Weighted scores

In the weighted aspect score, every aspect counts with its ambiguity:

$$S_{\mathrm{asp}}^{w}(Q) = \frac{\sum_{q \in Q} \sum_{a \in A(q)} \alpha_a\, [a \in \hat{A}]}{\sum_{q \in Q} \sum_{a \in A(q)} \alpha_a}.$$

In the weighted reading score, the share of the readings of an asked aspect is
replaced by the share of the points on the offered readings, so that leaving
out a reading that the annotators found unlikely costs little:

$$S_{\mathrm{read}}^{w}(Q) = \frac{\sum_{q \in Q} \sum_{a \in \hat{A}_R} \sum_{r \in \hat{R}_a \cap R_a(q)} \bar{p}(r)}{\sum_{q \in Q} |\hat{A}_R|}.$$

If the points of every aspect are distributed evenly, the weighted scores
equal the unweighted ones. Questions with $A(q) = \emptyset$ have no ratings.

## Repetitions and intervals

Each question is answered several times. For each question, the numerator and
the denominator of a score are first averaged over the repetitions, and the
score of a set of questions is the sum of these numerators over the sum of
these denominators. $S_{\mathrm{ep}}$ and $F_1$ are the mean over questions of
the mean over repetitions. The 95 % intervals come from a two-stage bootstrap:
questions are drawn with replacement, then the repetitions within each drawn
question. The difference between a weighted and an unweighted score is
computed on the same runs, with the same draws for both scores.

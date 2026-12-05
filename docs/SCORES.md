# Weighted scores

The scores of the evaluation are the aspect score $S_{\mathrm{asp}}$, the
reading score $S_{\mathrm{read}}$, the endpoint score $S_{\mathrm{ep}}$ and the
F1 score. Each of them is also reported weighted with the ratings of the
annotators. The implementation is `baseline/riddle_baseline/benchmark/weights.py`.

## Ambiguity of an aspect

For an aspect $a$ of a question $q$, the annotators distribute 100 points over
its readings $R_a(q)$. Let $\bar{p}(r)$ be the mean share of the points that the
annotators gave to a reading $r$ of $a$ in the cell of $q$, and $m_a$ the number
of readings of $a$. The weight of $a$ is its ambiguity

$$\alpha_a = \frac{1 - \max_{r \in R_a(q)} \bar{p}(r)}{1 - 1/m_a},$$

which is 0 if all points go to one reading and 1 if they are distributed
evenly.

An annotator can also state that they cannot judge a cell or that no reading
fits. Both judgments are left out of $\alpha_a$. In the weights of a run, a
judgment "no reading fits" counts as zero points for $r_a^{*}$.

## Weights of a run

The weight of a run for the F1 score is the probability that the annotators
would not choose the intent, where $r_a^{*}$ is the intended reading of $a$:

$$w = 1 - \prod_{a \in A(q)} \bar{p}(r_a^{*}).$$

The weight for the endpoint score differs from 1 only if $A(q)$ contains an
aspect $a_{\mathrm{src}}$ whose readings are the data of different
participants:

$$w_{\mathrm{ep}} = \frac{1 - \bar{p}(r_{a_{\mathrm{src}}}^{*})}{1 - 1/m_{a_{\mathrm{src}}}} \text{ if } a_{\mathrm{src}} \in A(q), \qquad w_{\mathrm{ep}} = 1 \text{ otherwise.}$$

If the points for $a_{\mathrm{src}}$ are distributed evenly,
$w_{\mathrm{ep}} = 1$.

## Weighted scores

The aspect score and the reading score of a run are weighted per aspect. Let
$\hat{A}$ be the aspects that the agent asked about, $\hat{A}_R$ those of them
that are not vague measures, and $s_a$ the share of the readings of $a$ that
the agent offered:

$$S_{\mathrm{asp}}^{w} = \frac{\sum_{a \in A(q)} \alpha_a\, [a \in \hat{A}]}{\sum_{a \in A(q)} \alpha_a}, \qquad S_{\mathrm{read}}^{w} = \frac{\sum_{a \in \hat{A}_R} \alpha_a s_a}{\sum_{a \in \hat{A}_R} \alpha_a}.$$

The F1 score and the endpoint score are weighted over a set of runs $Q$:

$$F_1^{w}(Q) = \frac{\sum_{q \in Q} w(q)\, F_1(q)}{\sum_{q \in Q} w(q)}, \qquad S_{\mathrm{ep}}^{w}(Q) = \frac{\sum_{q \in Q} w_{\mathrm{ep}}(q)\, S_{\mathrm{ep}}(q)}{\sum_{q \in Q} w_{\mathrm{ep}}(q)}.$$

Questions with $A(q) = \emptyset$ have no ratings and count only in the
weighted endpoint score, with $w_{\mathrm{ep}} = 1$.

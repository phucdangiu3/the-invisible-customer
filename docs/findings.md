# How much did the emails change purchasing?

[Project overview](../README.md) · [Campaign report](campaign-overview.webp) · [Audience report](audience-insights.webp) · [Budget report](budget-decision.webp)

## Decision for the next campaign

Test a uniform random sample of eligible customers with the men's merchandise email. Keep a randomized no-email group. Defer the segment ranking until a prospective test shows it can outperform uniform selection at the same contact volume.

The [Hillstrom retail experiment](https://blog.minethatdata.com/2008/03/minethatdata-e-mail-analytics-and-data.html) recorded purchases for two weeks. The analysis answers two different questions. Random assignment lets us estimate the effect of sending each email. A separate simulation estimates what might happen under a smaller budget.

## 1. Which spending can we attribute to email?

Of 21,306 people assigned to no email, 122 made a purchase. Their mean spend of $0.6528 per assignment includes every zero. Multiplying the unrounded mean by the size of each email arm estimates the sales that arm would have generated without the campaign.

| Merchandise email | Observed sales | Estimated sales without email | Estimated incremental sales | Additional buyers per 1,000 |
|---|---:|---:|---:|---:|
| Men's | $30,311.69 | $13,908.98 | $16,402.71 | 6.81 |
| Women's | $23,038.11 | $13,961.21 | $9,076.90 | 3.11 |
| **Both email groups** | **$53,349.80** | **$27,870.19** | **$25,479.61** | **4.95** |

The incremental share is $25,479.61 divided by $53,349.80. Total sales across all three arms were $67,258.13, including $13,908.33 from the control group. Neither the aggregate lift nor the purchase flags identify which individuals would have bought anyway.

### Statistical evidence

| Email vs no email | Purchase-rate lift | Individual 95% interval | Holm-adjusted p | Extra sales per assignment |
|---|---:|---:|---:|---:|
| Men's | +0.681 pp | +0.501 to +0.864 pp | 3.05 × 10⁻¹³ | $0.7698 |
| Women's | +0.311 pp | +0.150 to +0.475 pp | 0.000157 | $0.4244 |

Each difference uses the purchase rate across everyone assigned. A percentage point (pp) is an absolute rate difference. Conditioning on a visit would select on behavior the campaign itself could change.

The two primary tests use pooled, two-sided proportion z-tests and a Holm correction across both comparisons. The Newcombe intervals are individual 95% intervals. They do not provide simultaneous 95% coverage. Both comparisons cleared the 5% threshold. The men's creative has the larger point estimate, but a direct comparison of the two creatives was outside the planned tests.

For spending, [notebook 02](../notebooks/02_AB_Testing_Bootstrap.ipynb) resamples each arm 20,000 times, including non-buyers. With a hypothetical 40% contribution margin, estimated break-even delivery costs are **$0.308** per men's email and **$0.170** per women's email. Those figures use the full experimental population.

## The budget decision

Suppose the next campaign can contact 30% of a comparable 64,000-person audience. Both plans send 19,200 emails using the same men's creative. With a $0.05 delivery cost, each plan costs $960. The model multiplies incremental sales by 40% and subtracts delivery cost. ROI divides that net contribution by $960.

| Policy | Projected incremental sales | Net contribution | 95% bootstrap interval for net | ROI |
|---|---:|---:|---:|---:|
| Uniform selection | +$10,731.58 | +$3,332.63 | −$84.93 to +$6,718.78 | +347.15% |
| Segment ranking | −$3,532.18 | −$2,372.87 | −$9,044.94 to +$4,281.44 | −247.17% |

**The distinction that matters.** Uniform selection led by $5,705.50 in the main split. The paired 95% interval for uniform minus ranked was **+$346.79 to +$10,871.79**. Each bootstrap draw uses the same underlying customers for both policies, so their difference can be more precise than either standalone estimate. Both standalone intervals still include zero. The relative advantage supports testing uniform selection, while the absolute return remains uncertain.

### Why the ranking struggled

- **Learn.** [Notebook 03](../notebooks/03_Segmentation_ROI_Budget.ipynb) used 38,400 assignments for training. It crossed customer tenure with prior purchase channel and blended each audience mean with its arm-wide mean using a weight of 1,000 observations.
- **Allocate.** Existing multichannel and existing web customers took 17,658 of 19,200 slots. The remaining 1,542 went to new web customers. Uniform selection gave each eligible customer the same contact probability.
- **Evaluate.** On 25,600 held-out assignments, the sales lift for existing multichannel customers moved from +$1.59 in training to −$0.59 per assignment. The email and control groups in this cell had only three and four buyers, respectively. The existing web estimate also turned negative.
- **Repeat.** After refitting across five folds, uniform selection led in four. Across the five held-out groups it led by $2,699.07. These folds reuse the same dataset and training observations overlap. They are sensitivity checks, not five independent experiments.

The comparison uses 10,000 paired bootstrap draws within held-out audience and treatment cells. Its uncertainty is conditional on the trained rule, fixed audience sizes, margin and delivery cost. All five reach levels are alternative scenarios. Summing them would count the same customers repeatedly.

## What to measure in the pilot

1. Randomize comparable eligible customers into a no-email control, a uniform policy pool and a ranked policy pool. Fix the policies and target 30% within each policy pool. Size the test in advance using a minimum worthwhile improvement.
2. Evaluate **14-day contribution per eligible customer** in each randomized pool, including people left uncontacted. Track actual margin, delivery costs, returns and unsubscribes.
3. Compare uniform outreach with no email to establish viability. Require an additional, commercially meaningful gain over uniform selection before adopting a ranking rule. Predefine the two comparisons and how to control multiple testing.

## Data checks and limits

- Group sizes were consistent with equal allocation (chi-square p = 0.9037). Across 36 baseline comparisons, the largest absolute standardized mean difference was 0.0164. These are diagnostics and cannot establish randomization on their own.
- The source has no persistent customer identifier. Removing identical profiles would discard 6,562 non-buyers. The analysis assumes independent assignments and retains every row.
- The historical experiment measures two weeks of sales. Future response, lifetime value, refunds and delivery economics remain uncertain. All budget results are projections.
- [SQL Q01–Q10](../sql/01_business_analysis.sql) cover campaign rates, expected baseline spending, funnel behavior, duplicate profiles, segments and break-even costs. The [Python checks](../scripts/check_quality.py) independently reconcile the CSVs, statistical estimates and simulated budgets. They do not connect to a live PostgreSQL database.

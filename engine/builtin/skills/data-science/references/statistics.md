# Statistical reasoning

## Build the model

Define random variables, support, conditioning information and dependence. Derive the target from the joint distribution. State when independence permits factorisation. For a likelihood, show the observation model, log likelihood, constraints, stationary points and boundary checks. For an estimator, examine bias, variance, consistency and finite-sample behaviour. Check units, normalisation and a tractable special case. State regularity conditions before invoking a large-sample approximation.

For study planning specify the smallest meaningful effect, expected variability or event rate, allocation, attrition, significance level and desired power or interval width. For two independent equal groups with common SD σ and a two-sided normal approximation, plan approximately 2σ²(z₁₋α/₂ + z₁₋β)²/δ² per group. Round up and check with the intended test. For equal cluster sizes m, the approximate variance inflation is 1 + (m − 1)ρ for intraclass correlation ρ. Simulate the actual design when clusters are few, sizes vary or censoring matters.

## Match method to design

| Question | Starting point | Check or adapt |
| --- | --- | --- |
| Difference in means | Welch interval for independent groups, paired differences for matched units | Inspect influential observations and the distribution of differences |
| Several conditions | Planned contrasts in a linear model or ANOVA | Check interactions, unequal variance and repeated measures. Use mixed models or appropriate marginal models for dependence |
| Ordinal or skewed responses | Ordinal regression, quantile regression or rank procedures | State the target. A rank test generally compares distributions and needs extra assumptions for a median interpretation |
| Binary outcomes and tables | Risk difference or ratio with interval, logistic model for conditional odds | Check sparse cells, separation and expected counts. Use exact methods where appropriate. Distinguish odds from risks |
| Counts and time to event | Poisson with log exposure offset, negative binomial for overdispersion, survival methods for censoring | Check exposure, excess zeros, censoring and proportional hazards |
| Association or calibration | Scatterplot, Pearson for linear association, Spearman for monotone patterns, regression for conditional means | Check residuals, leverage, heteroscedasticity, collinearity and predictor error. Assess agreement with differences and bias |
| Unknown functional shape | Splines, kernels or local regression | Tune smoothness on development data. Inspect boundary behaviour and extrapolation |

## Quantify uncertainty

Define the null, alternative, statistic, reference distribution and decision rule before testing. Report estimate, interval, exact p-value where computable and practical relevance. A large p-value leaves uncertainty. For equivalence specify margins in advance and test both bounds. For multiple decisions define the family and use Holm for familywise control or a justified false discovery procedure for screening.

Resample independent units, preserving pairs, clusters, strata or time blocks. For permutation tests exchange only labels permitted by the design. State repetitions, seed, interval method and failure rate. For a survey, carry weights, strata and primary sampling units through uncertainty estimation. For a Bayesian analysis specify priors on meaningful scales, inspect prior predictive implications, convergence, effective sample size, divergences, posterior predictive fit and sensitivity. Explain the interpretation of each interval.

## Causal claims

Specify intervention, comparator, eligibility, time zero, follow-up and effect population. Draw a causal graph before adjustment. Identify common causes, mediators and colliders. For an observational adjustment justify exchangeability, positivity and consistency. Inspect overlap and balance, assess unmeasured confounding and avoid unsupported extrapolation. For difference in differences assess parallel trends, anticipation and staggered adoption. If identification fails, report the association and explain what design or measurement is missing.

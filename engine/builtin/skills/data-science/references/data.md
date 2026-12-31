# Data and evidence

## Establish the denominator

Write down what one row means and which records could have appeared. Compare the sampling frame and achieved coverage by place, time and group. A proportion needs a numerator, an eligible denominator and a period. Distinguish events per exposure from people with at least one event. Aggregate counts before forming a pooled rate. Averaging site rates gives equal influence to sites and answers a different question.

## Audit before changing values

- Inspect schema, encodings, delimiters, decimal conventions, timestamps, coordinate systems and units. Read identifiers as strings. Preserve leading zeros. Test ranges, category vocabularies, internal identities and monotonic constraints.
- Define candidate keys and check uniqueness at the intended grain. Separate exact copies, revisions and genuine repeated observations. Validate join cardinality, unmatched keys on both sides, row counts and totals before and after each join. A doubled total after a lookup requires resolving key multiplicity.
- Preserve zero, missing, below detection, suppressed and inapplicable states separately. Tabulate missingness by outcome, batch and time on development data. Model plausible reasons. Under defensible missing-at-random assumptions use appropriate multiple imputation for inference, pool within and between imputation variance and vary assumptions for unobserved values. For prediction, fit imputation within each training fold using available features.
- Investigate extremes against source records and physical limits. Preserve valid rare events. Compare robust estimates against the primary analysis and report exclusions with counts. Maintain a transformation log with old and new units, reasons and affected rows.
- For SQL, check NULL handling, ordering ties, date boundaries and join filters. Parameterise inputs. For larger data project columns early, push filters into storage, partition on common filters and test a bounded sample against an exact aggregate. Use distributed processing only after identifying a bottleneck.

## Explore and communicate

Summarise numeric distributions with counts, quantiles and robust spread alongside mean and standard deviation where meaningful. Examine conditional relationships and confounding. Check whether pooled trends reverse within strata. Compare rates using appropriate weights. Distinguish uncertainty about a mean from variation among observations.

Use dots with intervals for estimates, histograms or empirical CDFs for distributions, scatter or hexbin plots for relationships, and lines for ordered time. For maps choose units and denominators explicitly. Mark missing areas. Display gaps, sample sizes, axis transforms, uncertainty definitions and sources. Start bars at zero. Use accessible colours and redundant labels. Verify plotted values against the analysis table and inspect the rendered figure at its intended size.

For a dashboard, define each metric once. Test empty filters, partial periods, double counting and subgroup disclosure. For a paper, write a caption that states the population, comparison, scale, independent n and what each interval means. Keep the interpretation proportional to the design.

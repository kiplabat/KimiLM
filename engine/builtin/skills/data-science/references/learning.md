# Learning and validation

## Establish what must generalise

Choose the split that mimics use. Use stratification for rare outcomes when observations are independent. Hold out whole patients, products, sites or campaigns when predicting new ones. For forecasting, use rolling origins, realistic information delays, a gap for overlapping label windows and horizon-specific errors against a seasonal naive forecast. For spatial transfer use geographic blocks. Test duplicate and near-duplicate records across partitions. Exclude fields generated after prediction time.

Reserve the final evaluation set. With limited data, use nested cross-validation with group or temporal constraints at both levels. In each training fold fit imputation, encoders, scaling, feature selection, PCA, augmentation, resampling and model parameters. Use inner validation for hyperparameters, thresholds, calibration and early stopping. Keep natural prevalence in evaluation. Track trial budgets. Refit the selected pipeline on development data and evaluate once. Repeated inspection consumes the holdout.

## Compare on the same cases

- Regression. Start with the training mean or median matched to the loss, then a regularised linear model. Compare trees or boosting for nonlinear effects. Report MAE, RMSE, signed bias and residuals across the target range. Use original units after back transformation. Avoid percentage errors near zero. For interval predictions check coverage and width by group. Split conformal intervals are a simple baseline, but their coverage rests on exchangeability, so calibrate on independent groups when predicting new ones.
- Classification. Compare prevalence and a simple logistic baseline. For rare events include precision, recall, PR-AUC with prevalence, confusion counts at the selected threshold and costs of both error types. For probabilities inspect reliability plots and Brier score or log loss. Evaluate subgroup performance with counts and uncertainty.
- Unsupervised learning. Choose distance and scaling from measurement meaning. Compare K-means for compact groups, hierarchical methods for nested structure and density methods for irregular clusters. Examine stability under resampling and parameter changes. Check PCA loadings and retained variance. A two-dimensional embedding alone cannot establish distinct populations.
- Text and retrieval. Split by source, author or document family when needed. Compare a sparse lexical baseline with learned representations. Evaluate ranking with recall at k or reciprocal rank and inspect hard negatives. For generative models check held-out quality, diversity, memorisation and failure cases. For sequential decisions distinguish prediction from control, define reward and horizon and evaluate offline assumptions before claiming policy improvement.

Compare paired errors on identical evaluation units. Bootstrap independent units for a conditional interval on a fixed test set, for which [the grouped comparison](../scripts/grouped_compare.py) is ready to use. To assess training variability repeat the full fitting process. Cross-validation folds share training data. Avoid treating fold scores as independent experiments.

## Neural networks

Specify input dimensions, scale and masks. Trace shapes through each layer, count trainable parameters and estimate memory for activations, gradients and optimiser state. Start with a small MLP for tabular inputs, a convolution for local structure or a recurrent or attention model for ordered dependencies. Use autoencoders for a defined representation or reconstruction objective. Verify that reconstruction preserves features relevant to the downstream question.

For a derivation show z = Wx + b, a = f(z), loss and chain rule. For a single example and upstream gradient g, the local gradient is d = g ⊙ f′(z), the weight gradient d xᵀ and input gradient Wᵀd for elementwise f. Check a small smooth example by central differences. Use numerically stable losses on logits and match output constraints to label support.

Test shapes and labels, overfit a tiny clean batch, then monitor training and validation curves, gradient norms and numerical failures. Check train/evaluation modes, padding and causal masks. Tune learning rate before adding complexity. Compare regularisation, dropout, data augmentation and early stopping by controlled ablations. Record initialisation, optimiser, schedule, batch size, precision, hardware, seeds and checkpoint rule. Verify reloaded predictions. Report variability across seeds separately from sampling uncertainty.

## Operational use

Package preprocessing with the model and expected schema. Test missing, extreme and unseen cases. Check inference latency, memory and cost. Define when to abstain, review or fall back. Monitor input drift, delayed-label errors, calibration and subgroup gaps. Specify retraining criteria and retain a validated rollback version. Feature importance describes model behaviour. Check stability under correlated predictors before interpreting it.

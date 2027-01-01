# Phase 8 explained (interview notes)

## Short version

AgentIQ can now look ahead. It **predicts** a column with tested models, **forecasts** a figure
over time, answers **what-if** questions and **recommends** actions. A predictive agent and a
prescriptive agent run these, from the Ask page or the Predict page.

## Words used here

| Word | Meaning |
|---|---|
| Target | The column being predicted |
| Input (feature) | A column the model learns from |
| Regression / classification | Predicting a number / an outcome such as yes or no |
| Baseline | The dumbest reasonable guess: the average, or the usual outcome |
| Test rows | Rows the model never saw, used to measure how good it is |
| Leakage | An input that secretly contains the answer |

## Predicting a column

1. **Check the target.** At least 50 rows, and at least 10 of each outcome.
2. **Choose inputs.** Row ids, empty or constant columns and near copies of the target are left
   out, each with a written reason. A date becomes month, weekday and days since the start.
3. **Split.** With dates, the model learns from the earlier 80% and is tested on the latest 20%.
   Without dates the split is random. Repeated rows are removed first.
4. **Compare.** Linear, ridge, lasso, decision tree, random forest, gradient boosting and (if
   installed) XGBoost. The winner is chosen by cross-validation on the training rows only.
5. **Test once.** The test rows are only used to report how good the choice is.
6. **Explain.** Permutation importance: shuffle one input and see how much worse the model gets.

| Measure | Plain meaning |
|---|---|
| MAE | Average size of the miss |
| RMSE | Like MAE, but big misses count more |
| R² | Share of the ups and downs explained. 1 is perfect, 0 is no better than the average |
| Accuracy | Share of rows labelled correctly |
| Precision | Of the rows flagged "Yes", how many really were |
| Recall | Of the real "Yes" rows, how many were found |
| ROC-AUC | How well it ranks "Yes" rows above "No" rows. 0.5 is a coin toss |

On the churn sample, accuracy is 80% but always guessing "No" already gives 78%. Saying both
numbers is the honest part.

## Forecasting

The rows are added up per day, week, month or quarter. Unfinished periods are left out. Several
methods (repeat the last value, recent average, straight-line trend, same time last season, trend
plus season, exponential smoothing, Holt-Winters) each forecast the recent past **as if they did
not know it**. The one with the smallest miss is used. The range shown is how far off 8 in 10 of
those test forecasts were. If the miss is over 50%, the answer says the forecast is not reliable.

## What-if

In the sales sample, revenue is exactly `units × unit_price × (1 − discount_pct/100)`. AgentIQ
spots this and does the sum, because a tree model gets it wrong: it said a 10% price rise would
add about 5%, when arithmetic says 10%. For anything that is not a formula, the model is asked,
and a second model is shown beside it so you can see how unsure the answer is.

Holding other columns fixed is an assumption. A real price rise might also lower units sold, so
you can change two columns at once.

## Recommendations

Fixed rules, each tied to a number from your data:

- For a yes/no outcome: groups where it happens clearly more often than overall (checked with a
  statistical test).
- For a number: the group that fell most last quarter, discounts that do not pay, the richest
  kind of row and the group you depend on.

These are patterns, not proof of cause.

## Saved models

Each training or forecast saves its settings, result and every candidate's score in the
`ml_models` and `model_evaluations` tables. The fitted model itself is **not** saved: training is
repeatable (fixed random seed), and loading a stored model file can run code.

## Ideas worth explaining

**Why compare with a baseline?** An error of 1,700 means nothing alone. Against 2,275 for always
guessing the average, it means "a little better".

**Why is R² 1.00 on revenue not good news?** The model relearned the formula. The result says so.

**Why does the date split matter?** A random split lets the model peek at the future.

**Why does the prescriptive agent run after the others?** It reuses the model the predictive
agent has just trained.

**What if a library cannot load?** Machine learning libraries load only when first used. If
Windows blocks scikit-learn, the app still starts, forecasting uses the simple methods, and
prediction explains what is missing.

## Limits

- Models learn from at most 10,000 rows and 30 inputs.
- No tuning of model settings, no deep learning, no MLflow tracking, no budget optimisation.
- Recommendations treat a higher number as better, so they refuse targets such as cost.
- What-if changes are percentages of number columns only.

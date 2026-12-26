# T2-A1 single-anchor range error figures

Regenerate: `python make_range_figures.py` (needs numpy, matplotlib and the local captures in `tests/uwb_single_distance`).
Data: 12 Stage A runs (7,159 valid ranges) and 18 Stage B runs (10,715 valid ranges), static, one room.
Error = measured range - slant reference sqrt(D^2 + (H - h)^2). Unavailable packets are not in the error statistics.

## Suggested captions

**Figure 1** (`fig1_error_vs_distance`). Raw UWB range error versus horizontal distance for (a) equal antenna heights and (b) deployment heights. Markers show the pooled mean of three runs, bars one standard deviation, diamonds the individual run means.

**Figure 2** (`fig2_raw_vs_calibrated`). Bias and RMSE at deployment heights, raw and after constant-offset calibration. Each round is corrected with an offset fitted on the other two rounds.

**Figure 3** (`fig3_distribution`). (a) Error histogram and (b) cumulative distribution of absolute error over all deployment-height samples, raw and offset-calibrated (held out by round).

`range_error_table.csv` holds bias, standard deviation, MAE, RMSE, P95 and maximum per distance.

## Limits

- The offset model applies to the deployment setup only. Stage A reads short while Stage B reads long; the cause is unknown.
- Tag height (0 cm) is operator-entered; reference uncertainty was not quantified.
- No motion, no obstruction, no four-anchor position accuracy.

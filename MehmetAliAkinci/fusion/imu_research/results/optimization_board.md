# Random search, profile board (dev data only, seed 20261215)

Objective: mean log error ratio vs S3 (synthetic max error) plus vs Erken ZUPT (dev recordings); negative = better. Families: per-scenario mean log ratio.

| trial | objective | worst family | params |
|---|---|---|---|
| 19 | -0.054 | Z30 +1.12 | lat_force_on_m_s2=0.0818;lat_sum_on_m_s=0.0967;lat_quiet_s=1.5728;iss_release_speed_m_s=0.0516;iss_model_frac=0.3624;hold_after_s=2.4781;leak_tau_s=2.0897 |
| 4 | -0.040 | Z30 +1.28 | lat_force_on_m_s2=0.1749;lat_sum_on_m_s=0.0497;lat_quiet_s=0.4516;iss_release_speed_m_s=0.0699;iss_model_frac=0.3778;hold_after_s=1.0902;leak_tau_s=2.8602 |
| 11 | -0.039 | Z30 +1.28 | lat_force_on_m_s2=0.1244;lat_sum_on_m_s=0.102;lat_quiet_s=0.7196;iss_release_speed_m_s=0.0851;iss_model_frac=0.2943;hold_after_s=2.5131;leak_tau_s=7.5311 |
| 15 | -0.030 | Z30 +1.28 | lat_force_on_m_s2=0.1609;lat_sum_on_m_s=0.0565;lat_quiet_s=1.1139;iss_release_speed_m_s=0.0672;iss_model_frac=0.3253;hold_after_s=2.1685;leak_tau_s=3.4793 |
| 18 | -0.028 | Z30 +1.29 | lat_force_on_m_s2=0.1492;lat_sum_on_m_s=0.0493;lat_quiet_s=0.8186;iss_release_speed_m_s=0.1247;iss_model_frac=0.2928;hold_after_s=1.7659;leak_tau_s=9.935 |
| 0 | -0.026 | Z30 +1.27 | lat_force_on_m_s2=0.071;lat_sum_on_m_s=0.0588;lat_quiet_s=1.1722;iss_release_speed_m_s=0.0927;iss_model_frac=0.3665;hold_after_s=2.8053;leak_tau_s=6.7651 |
| 9 | -0.022 | Z30 +1.28 | lat_force_on_m_s2=0.1115;lat_sum_on_m_s=0.0448;lat_quiet_s=1.4452;iss_release_speed_m_s=0.1228;iss_model_frac=0.3223;hold_after_s=1.4037;leak_tau_s=4.7075 |
| default | -0.022 | Z30 +1.27 | profile default |
| 1 | -0.020 | Z30 +1.28 | lat_force_on_m_s2=0.1553;lat_sum_on_m_s=0.0642;lat_quiet_s=0.458;iss_release_speed_m_s=0.0581;iss_model_frac=0.2243;hold_after_s=1.8787;leak_tau_s=2.3843 |
| 16 | -0.014 | Z30 +1.28 | lat_force_on_m_s2=0.1559;lat_sum_on_m_s=0.0327;lat_quiet_s=1.6464;iss_release_speed_m_s=0.0562;iss_model_frac=0.3572;hold_after_s=1.324;leak_tau_s=2.2527 |
| 6 | -0.007 | Z30 +1.27 | lat_force_on_m_s2=0.0511;lat_sum_on_m_s=0.0486;lat_quiet_s=0.761;iss_release_speed_m_s=0.0432;iss_model_frac=0.2316;hold_after_s=1.726;leak_tau_s=3.2313 |
| 17 | 0.003 | Z30 +1.28 | lat_force_on_m_s2=0.1894;lat_sum_on_m_s=0.074;lat_quiet_s=1.2611;iss_release_speed_m_s=0.0503;iss_model_frac=0.1588;hold_after_s=2.0524;leak_tau_s=7.7383 |
| 8 | 0.025 | Z30 +1.27 | lat_force_on_m_s2=0.0626;lat_sum_on_m_s=0.0552;lat_quiet_s=0.9088;iss_release_speed_m_s=0.0601;iss_model_frac=0.4092;hold_after_s=1.6393;leak_tau_s=2.1337 |
| 10 | 0.026 | Z30 +1.28 | lat_force_on_m_s2=0.1948;lat_sum_on_m_s=0.052;lat_quiet_s=0.3108;iss_release_speed_m_s=0.1475;iss_model_frac=0.4254;hold_after_s=2.1749;leak_tau_s=2.833 |
| 2 | 0.037 | Z30 +1.28 | lat_force_on_m_s2=0.0937;lat_sum_on_m_s=0.0916;lat_quiet_s=0.9999;iss_release_speed_m_s=0.0756;iss_model_frac=0.5976;hold_after_s=1.621;leak_tau_s=6.7547 |
| 5 | 0.043 | Z30 +1.28 | lat_force_on_m_s2=0.0586;lat_sum_on_m_s=0.0463;lat_quiet_s=1.0402;iss_release_speed_m_s=0.0768;iss_model_frac=0.4286;hold_after_s=2.2068;leak_tau_s=9.5863 |
| 7 | 0.045 | Z30 +1.29 | lat_force_on_m_s2=0.1984;lat_sum_on_m_s=0.0314;lat_quiet_s=1.0;iss_release_speed_m_s=0.1258;iss_model_frac=0.5041;hold_after_s=1.993;leak_tau_s=4.6014 |
| 12 | 0.047 | Z30 +1.28 | lat_force_on_m_s2=0.1227;lat_sum_on_m_s=0.0344;lat_quiet_s=0.4421;iss_release_speed_m_s=0.1286;iss_model_frac=0.5258;hold_after_s=1.3613;leak_tau_s=2.9967 |
| 3 | 0.048 | Z30 +1.29 | lat_force_on_m_s2=0.0443;lat_sum_on_m_s=0.0326;lat_quiet_s=1.9518;iss_release_speed_m_s=0.0515;iss_model_frac=0.4544;hold_after_s=1.4753;leak_tau_s=2.5245 |
| 14 | 0.050 | Z30 +1.27 | lat_force_on_m_s2=0.0708;lat_sum_on_m_s=0.0305;lat_quiet_s=1.1915;iss_release_speed_m_s=0.0959;iss_model_frac=0.4498;hold_after_s=0.5644;leak_tau_s=2.1401 |
| 13 | 0.055 | Z30 +1.27 | lat_force_on_m_s2=0.0514;lat_sum_on_m_s=0.0512;lat_quiet_s=1.5988;iss_release_speed_m_s=0.1278;iss_model_frac=0.4628;hold_after_s=1.7002;leak_tau_s=3.4916 |

Decision: keep the profile default (acceptance: objective better by > 0.05 and no family worse by > 20 %). Wall 509 s.

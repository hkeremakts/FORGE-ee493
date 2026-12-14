# RINS-W S4.2 local model

The downloaded bundle is installed under `s42/` (entire directory ignored). Original filename: `raptor_imunet_s42.pt`, 319,807 bytes. Download ZIP SHA-256: `38fa133332ac55b482e42abcf2f924ec5208a5377065edf597496827ae4c8745`.

Verified all three members against the existing [manifest](../../results/rins_w/SHA256SUMS), not just the ZIP-provided manifest:

- Weights: `e170233fe146f65f53acbe739450758467f63ebcecb539faeed16a3dd2b51b76`
- Model card: `bf6122de44403bff878fff3ae3f0baf1c46569d12024d0a965965e33139a4a00`
- Normalisation: `0b3472a4470486f0c03c3bb9fdd097f4594f107713328af77ce0922b8f863488`

`load_trained_detector` succeeds: six-channel trained IMUNet, receptive field 511 samples. This verifies loading and identity, not accuracy. The synthetic pilot previously failed acceptance; no default changed and no retraining occurred. The unified evaluator requires these files and refuses a missing or incompatible learned model.

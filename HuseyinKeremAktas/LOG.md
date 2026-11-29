# HuseyinKeremAktas – Work Log

Newest entry at the top. Format is defined in [RULEBOOK.md](../RULEBOOK.md).

### 2026-11-29 – Training pipeline for the first detection model
- **What I did:** Defined the detection classes from the project description: the target can be a human, a mobile rover or an RC car
  (static obstacles are a separate topic). Selected public datasets (COCO person subset, CCTV indoor person, two RC car and three
  TurtleBot/RoboMaster sets on Roboflow Universe). Prepared `raptor-detection/` with a step-by-step plan and scripts for download,
  class mapping/merging, person pseudo-labelling, training, evaluation and a live tracking demo. The merge script was tested on
  synthetic data only. Real training will run on my Windows PC.
- **Decisions:**
  - **Decision:** Fine-tune COCO-pretrained YOLO weights. **Alternatives considered:** training from scratch, RF-DETR.
    **Reason:** our classes are ordinary camera images that COCO covers; much less data and time, higher accuracy.
  - **Decision:** YOLO11s baseline, then YOLO26s with identical settings. **Alternatives considered:** nano, medium/large sizes.
    **Reason:** detection runs on the PC (nano not needed) but must be real-time (large too slow); same API makes comparison cheap.
  - **Decision:** One merged dataset that includes person images. **Alternatives considered:** training only on RC car / rover data.
    **Reason:** fine-tuning replaces the COCO classes, so the model would otherwise forget `person`.
  - **Decision:** Pseudo-label unlabelled people in RC car / rover images with yolo11x. **Alternatives considered:** leaving them unlabelled.
    **Reason:** unlabelled people would be learned as background.
- **Results / measurements:** – (training not run yet)
- **Problems / open questions:** Which target the instructor will use; what the obstacles look like; public datasets don't match
  our camera height. Dataset class names must be checked by hand (e.g. RoboMaster "car" = robot → rover).
- **Next steps:** Run PLAN.md on the Windows PC, compare YOLO11s vs YOLO26s, prepare the live detection demo, ask the instructor about target and obstacles.

### 2026-11-14 – Folder created
- **What I did:** Folder, README.md and LOG.md created from the team template.
- **Decisions:** –
- **Results / measurements:** –
- **Problems / open questions:** –
- **Next steps:** Fill in README.md (subsystem, related FR codes) and start logging work.

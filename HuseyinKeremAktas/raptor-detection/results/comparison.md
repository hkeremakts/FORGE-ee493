# Model comparison (val split, imgsz 640)

| Model | mAP50-95 | mAP50 | Precision | Recall | mAP50-95 person | mAP50-95 rc_car | mAP50-95 rover | FPS (1 img) |
|---|---|---|---|---|---|---|---|---|
| runs/yolo11s_baseline/weights/best.pt | 0.717 | 0.931 | 0.932 | 0.906 | 0.638 | 0.688 | 0.823 | 78.2 |
| runs/yolo26s_baseline/weights/best.pt | 0.731 | 0.939 | 0.950 | 0.905 | 0.655 | 0.712 | 0.825 | 74.5 |

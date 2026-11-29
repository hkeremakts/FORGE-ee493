# Model comparison (test split, imgsz 640)

| Model | mAP50-95 | mAP50 | Precision | Recall | mAP50-95 person | mAP50-95 rc_car | mAP50-95 rover | FPS (1 img) |
|---|---|---|---|---|---|---|---|---|
| runs/yolo11s_baseline/weights/best.pt | 0.747 | 0.958 | 0.969 | 0.930 | 0.738 | 0.685 | 0.817 | 56.6 |
| runs/yolo26s_baseline/weights/best.pt | 0.751 | 0.961 | 0.960 | 0.938 | 0.740 | 0.699 | 0.816 | 60.6 |

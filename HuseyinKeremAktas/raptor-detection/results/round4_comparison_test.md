# Model comparison (test split, imgsz 640)

| Model | mAP50-95 | mAP50 | Precision | Recall | mAP50-95 person | mAP50-95 rc_car | mAP50-95 rover | FPS (1 img) |
|---|---|---|---|---|---|---|---|---|
| runs/yolo26s_round3/weights/best.pt | 0.713 | 0.962 | 0.973 | 0.938 | 0.581 | 0.724 | 0.834 | 69.4 |
| runs/yolo26s_round4/weights/best.pt | 0.754 | 0.967 | 0.967 | 0.940 | 0.712 | 0.720 | 0.830 | 72.7 |

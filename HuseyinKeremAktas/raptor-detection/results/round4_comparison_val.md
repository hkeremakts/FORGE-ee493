# Model comparison (val split, imgsz 640)

| Model | mAP50-95 | mAP50 | Precision | Recall | mAP50-95 person | mAP50-95 rc_car | mAP50-95 rover | FPS (1 img) |
|---|---|---|---|---|---|---|---|---|
| runs/yolo26s_round3/weights/best.pt | 0.731 | 0.948 | 0.954 | 0.915 | 0.614 | 0.739 | 0.840 | 70.2 |
| runs/yolo26s_round4/weights/best.pt | 0.744 | 0.948 | 0.956 | 0.914 | 0.658 | 0.735 | 0.838 | 74.0 |

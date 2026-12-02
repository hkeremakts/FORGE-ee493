# Model comparison (val split, imgsz 640)

| Model | mAP50-95 | mAP50 | Precision | Recall | mAP50-95 person | mAP50-95 rc_car | mAP50-95 rover | FPS (1 img) |
|---|---|---|---|---|---|---|---|---|
| runs/yolo26s_f1tenth_e65/weights/best.pt | 0.700 | 0.915 | 0.941 | 0.870 | 0.602 | 0.732 | 0.766 | 74.7 |
| runs/yolo26s_round3/weights/best.pt | 0.754 | 0.945 | 0.952 | 0.912 | 0.685 | 0.739 | 0.840 | 69.3 |

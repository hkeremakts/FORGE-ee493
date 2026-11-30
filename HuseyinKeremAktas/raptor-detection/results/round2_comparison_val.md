# Model comparison (val split, imgsz 640)

| Model | mAP50-95 | mAP50 | Precision | Recall | mAP50-95 person | mAP50-95 rc_car | mAP50-95 rover | FPS (1 img) |
|---|---|---|---|---|---|---|---|---|
| runs/yolo26s_baseline/weights/best.pt | 0.704 | 0.911 | 0.938 | 0.868 | 0.657 | 0.630 | 0.825 | 71.8 |
| runs/yolo26s_f1tenth_e65/weights/best.pt | 0.741 | 0.941 | 0.955 | 0.906 | 0.666 | 0.733 | 0.825 | 73.9 |

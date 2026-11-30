# Model comparison (test split, imgsz 640)

| Model | mAP50-95 | mAP50 | Precision | Recall | mAP50-95 person | mAP50-95 rc_car | mAP50-95 rover | FPS (1 img) |
|---|---|---|---|---|---|---|---|---|
| runs/yolo26s_baseline/weights/best.pt | 0.728 | 0.933 | 0.958 | 0.898 | 0.737 | 0.630 | 0.816 | 66.9 |
| runs/yolo26s_f1tenth_e65/weights/best.pt | 0.762 | 0.968 | 0.970 | 0.944 | 0.745 | 0.729 | 0.813 | 65.6 |

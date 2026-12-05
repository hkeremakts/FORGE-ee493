# Model comparison (test split, imgsz 640)

| Model | mAP50-95 | mAP50 | Precision | Recall | mAP50-95 person | mAP50-95 rc_car | mAP50-95 rover | FPS (1 img) |
|---|---|---|---|---|---|---|---|---|
| runs/yolo26s_f1tenth_e65/weights/best.pt | 0.709 | 0.933 | 0.967 | 0.889 | 0.657 | 0.728 | 0.741 | 72.6 |
| runs/yolo26s_round3/weights/best.pt | 0.772 | 0.966 | 0.967 | 0.943 | 0.758 | 0.725 | 0.834 | 71.3 |

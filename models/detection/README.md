# Bottle detection model

| Item | Details |
| --- | --- |
| Architecture | Ultralytics YOLO26m, pretrained object detection |
| Checkpoint | [yolo26m.pt](yolo26m.pt), 42.2 MiB |
| Inference size | 960 pixels |
| Target class | `bottle` |
| Default confidence threshold | 0.25 |

The detector finds bottles in a full camera frame. The inspection software selects one valid bounding box, extracts that crop, and passes it to the [label classifier](../classification/README.md). A recently selected nearby bottle is preferred to reduce unnecessary changes between candidates.

This detector was exercised on source videos during dataset preparation and on recorded frames in the integrated inspection pipeline. No separate detector accuracy or speed benchmark was recorded for this project.

For the architecture and upstream benchmarks, see the [Ultralytics YOLO26 documentation](https://docs.ultralytics.com/models/yolo26/). The included checkpoint is subject to the [upstream model terms](../UPSTREAM-LICENSE).

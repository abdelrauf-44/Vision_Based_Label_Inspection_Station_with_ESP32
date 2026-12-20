# Bottle label classifier

## Model card

| Item | Details |
| --- | --- |
| Task | Two-class image classification of detected bottle crops |
| Architecture | Ultralytics YOLO26n-cls |
| Initialization | Pretrained `yolo26n-cls.pt` |
| Deployed checkpoint | [best.pt](best.pt), 3.04 MiB |
| Output classes | `labeled`, `unlabeled` |
| Input | Cropped bottle image, 224 × 224 inference size |
| Evaluation | 30 correct out of 31 held-out crops (96.77% top-1 accuracy) |

The [YOLO26m detector](../detection/yolo26m.pt) locates a bottle in the full camera frame. This classifier evaluates its cropped image to determine label presence. The live application publishes the top-1 class through a Modbus coil.

## Dataset and limitations

Crops were extracted from two source videos, one for each class. Frames were split by time, and the preparation code used gaps between splits and image deduplication. The available image files at evaluation time were:

| Split | Labeled | Unlabeled |
| --- | ---: | ---: |
| Train | 275 | 275 |
| Validation | 47 | 47 |
| Test | 14 | 17 |

The preparation manifest recorded 678 crops. Three labeled test images were absent from the evaluated dataset, resulting in 675 available crops and 31 evaluated test images.

The test set is small and drawn from the same source videos as training, so it does not establish generalization across different bottle types or environments. No standalone bottle-detection benchmark was recorded.

## Training and evaluation artifacts

- [training_config.yaml](training_config.yaml) contains the saved training arguments. Dataset and output paths have been made portable for this repository.
- [results.csv](results.csv) contains the logged loss and validation accuracy for all 12 recorded epochs.
- [test_metrics.json](test_metrics.json) contains the held-out test outcome.

The reported test confusion matrix is:

| Actual class | Predicted labeled | Predicted unlabeled |
| --- | ---: | ---: |
| Labeled | 13 | 1 |
| Unlabeled | 0 | 17 |

## Train a replacement

Arrange a dataset with `train/`, `val/`, and `test/` directories, each containing `labeled/` and `unlabeled/` image folders. Use the settings in the saved configuration as the training reference and update the dataset path for your local training data.

A representative training command using the main experiment settings is:

```python
from ultralytics import YOLO

model = YOLO("yolo26n-cls.pt")
model.train(
    data="datasets/bottle_labels",
    imgsz=224,
    epochs=40,
    patience=10,
    batch=32,
    optimizer="AdamW",
    seed=42,
)
```

Evaluate a candidate on an independent test set, then replace `best.pt` and its evaluation records when adopting it for the inspection station.

Upstream architecture and model terms are documented by [Ultralytics YOLO26](https://docs.ultralytics.com/models/yolo26/) and its [licensing page](https://www.ultralytics.com/license).

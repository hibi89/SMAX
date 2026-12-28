# Optical Recognition of Handwritten Digits

Alpaydin, E. & Kaynak, C. (1998). Optical Recognition of Handwritten Digits [Dataset]. UCI Machine Learning Repository. <https://doi.org/10.24432/C50P49>. [Dataset and terms](https://archive.ics.uci.edu/dataset/80/optical+recognition+of+handwritten+digits) · [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).

We used the 1,797-record copy of the UCI test partition bundled with [scikit-learn 1.8.0 load_digits](https://scikit-learn.org/stable/modules/generated/sklearn.datasets.load_digits.html). Converted each observation to 64 intensity bytes followed by a class byte, row order retained, then zlib-compressed and Base64 encoded. No source code from scikit-learn is required or distributed. We introduce a new partition, masks and experimental protocol. This is not the original UCI train/test result. Attribution does not imply endorsement. License applies to the data. Retain this notice on redistribution.

# Calibration & Gaze Estimation

## Why Calibration Is Mandatory

A webcam detects facial landmarks and iris offsets relative to eye corners, not screen coordinates. User head distance, camera angle, monitor size, browser window placement, and zoom level all change how eye features map to CSS viewport pixels. Reading Tracker never claims an uncalibrated gaze estimate is accurate.

## Feature Extraction (`mp-face-iris-v1`)

`MediaPipeFaceLandmarkerProvider` extracts normalized features from 478-point Face Landmarker outputs:

- Relative left & right iris offsets normalized in each eye's local corner-to-corner coordinate frame
- Eye Aspect Ratios (EAR) + blendshape blink scores for blink rejection
- Head pose (`yaw`, `pitch`, `roll`) from the 3D facial transformation matrix
- Normalized head center (`x`, `y`) and inter-ocular scale (`head_scale`)

## Nine-Point Calibration + Holdout Validation

1. The Chrome extension displays 9 calibration targets across the active browser viewport (`(0.10, 0.50, 0.90) x (0.12, 0.50, 0.88)`) plus 4 intermediate holdout validation targets (`(0.28, 0.72) x (0.30, 0.70)`).
2. Each point discards an initial settle delay (`0.30s`), rejects blinks/multiple-faces/low-visibility frames, trims saccade outliers via MAD, and computes a robust median feature vector.
3. `NinePointCalibrator` fits a degree-2 polynomial Ridge Regression model (`poly2-ridge-v1`) on standardized features for X and Y separately.
4. Accuracy is evaluated strictly on unseen holdout samples, reporting:
   - Mean error (px)
   - Median error (px)
   - 90th-percentile and max error (px)
   - Valid prediction ratio and overall calibration confidence

## Automatic Invalidation

`PolynomialGazeEstimator` automatically invalidates an active profile and transitions tracking status to `UNCALIBRATED` if:
- Browser viewport width or height changes by more than 5%
- Browser zoom level or device pixel ratio changes
- Calibration model or feature extraction version mismatches

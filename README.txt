MEMBER 2 - YOLOv8n PERSON-DETECTION DEMO

Included files
- person2/videos/mine_worker_sample.mp4: a short synthetic underground-mine clip with one miner walking through the tunnel.
- person2/ai/person_detector.py: YOLOv8n inference script; detects only the COCO 'person' class, draws bounding boxes and confidence scores, and saves an annotated MP4 plus a JSON event report.
- person2/ai/sensor_intelligence.py: reproducible methane, carbon-monoxide, and temperature simulation with warning/critical thresholds.
- requirements.txt: Python dependencies.

About the sample clip
This is AI-generated synthetic footage for development/testing. It is not real mine footage, not a physical camera recording, and not a Gazebo recording. It is a short animated scene intended to test the video input and person-detection pipeline before Gazebo integration.

Run on Windows (from the root of your existing project/repository)
1. Extract this ZIP.
2. Copy the included 'person2' folder into your project root, merging folders. Keep your existing Person 2 files; this ZIP adds the new detector script and sample video.
3. Copy requirements.txt to your project root (or install the two packages directly).
4. Open Command Prompt / VS Code terminal at the project root and install:
   python -m pip install -r requirements.txt
5. Run:
   python person2/ai/person_detector.py

On first run, Ultralytics downloads the pretrained yolov8n.pt model weights automatically, so an internet connection is required. The output is saved to:
   person2/results/person_detection_output.mp4
   person2/results/person_detection_output.json

The JSON report uses the same event fields for both event types: `event_id`, `event_type`, `timestamp_seconds`, `source`, `severity`, `message`, and `data`. It also includes the simulated sensor samples and threshold configuration. To deliberately exercise the hazard-event path with synthetic values:
   python person2/ai/person_detector.py --sensor-scenario hazard-demo

Sensor thresholds in this demo are illustrative, not regulatory limits. Sensor readings are simulated, and video detection cannot establish that a detected person is alive or needs rescue. Do not use this demo for real mine-safety decisions.

Optional examples
   python person2/ai/person_detector.py --conf 0.35
   python person2/ai/person_detector.py --source path/to/another_video.mp4 --output person2/results/another_output.mp4

What this script does
- Loads YOLOv8n.
- Filters detections to COCO class 0 (person).
- Uses 0.25 confidence threshold by default.
- Draws bounding boxes and confidence scores on each frame.
- Saves the annotated video and prints a detection summary.

Test status in the build environment
- MP4 was created and successfully decoded: 640x480, 15 FPS, 61 frames (~4.1 seconds).
- The Python detector script passed syntax compilation.
- YOLOv8n inference was NOT run here because this environment could not access PyPI / download the Ultralytics package and model weights. Run the commands above on the Windows laptop with internet to complete the actual YOLO test.

Later Gazebo integration
When Gazebo is available again, we can replace the sample MP4 input with images from the Gazebo camera topic. Live Gazebo topic/camera-stream integration is a separate step; this demo currently reads an MP4 file.

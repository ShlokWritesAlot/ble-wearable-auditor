import os

# We use device name, service UUID, or Manufacturer ID for dynamic discovery
TARGET_MAC_ADDRESS = "16:3A:7D:A2:96:C3" 
TARGET_DEVICE_NAME = os.getenv("TARGET_DEVICE_NAME", "Number DFPM") 
TARGET_SERVICE_UUID = os.getenv("TARGET_SERVICE_UUID", None)
TARGET_MFG_ID = os.getenv("TARGET_MFG_ID", None)
if TARGET_MFG_ID is not None:
    TARGET_MFG_ID = int(TARGET_MFG_ID)

# Placeholder UUIDs (To be discovered and updated)
IMU_SERVICE_UUID = "0000ffe0-0000-1000-8000-00805f9b34fb"  # Example standard service
IMU_CHARACTERISTIC_UUID = "0000ffe1-0000-1000-8000-00805f9b34fb"  # Example notify characteristic
VOICE_SERVICE_UUID = "0000111f-0000-1000-8000-00805f9b34fb"  # Example Hands-Free Profile

# Logging Configuration
LOG_FILE = "logs/phantom.log"
TELEMETRY_LOG_FILE = "logs/telemetry_events.log"
GESTURE_LOG_FILE = "logs/gesture_events.log"
LOG_LEVEL = "INFO"

# Gesture Engine Parameters
SLIDING_WINDOW_SIZE = int(os.getenv("SLIDING_WINDOW_SIZE", "50"))
FLICK_ACCEL_THRESHOLD = float(os.getenv("FLICK_ACCEL_THRESHOLD", "2.5"))
JITTER_THRESHOLD = float(os.getenv("JITTER_THRESHOLD", "0.1"))

# Audio Capture Settings
AUDIO_SAMPLE_RATE = 44100
AUDIO_RECORD_DURATION_SEC = 10
AUDIO_OUTPUT_DIR = "data/exfiltrated/audio/"

import asyncio
import time
import struct
import math
from collections import deque
from core.logger import setup_logger
from core.config import GESTURE_LOG_FILE, TELEMETRY_LOG_FILE, SLIDING_WINDOW_SIZE, FLICK_ACCEL_THRESHOLD, JITTER_THRESHOLD

class GestureEngine:
    def __init__(self, data_queue: asyncio.Queue):
        self.data_queue = data_queue
        
        # Dedicated loggers
        self.gesture_logger = setup_logger("GestureEngine", custom_log_file=GESTURE_LOG_FILE)
        self.telemetry_logger = setup_logger("TelemetryDump", custom_log_file=TELEMETRY_LOG_FILE)
        
        # Signal processing state
        self.sliding_window = deque(maxlen=SLIDING_WINDOW_SIZE)
        
    def sanitize_signal(self, data_bytes: bytes):
        """
        Attempts to parse raw bytes into X, Y, Z accelerometer floats.
        Returns (x, y, z) if successful, or None.
        Assume standard 3x 16-bit signed integers (6 bytes total) for initial testing.
        """
        if len(data_bytes) == 6:
            try:
                # Little-endian 16-bit signed ints
                x, y, z = struct.unpack('<hhh', data_bytes)
                
                # Convert to rough 'g' (assuming standard 16g range = 2048 lsb/g or similar)
                # We'll just normalize them for HPF spikes
                return x / 2048.0, y / 2048.0, z / 2048.0
            except Exception:
                return None
        return None

    def apply_hpf(self, current: float, previous: float, alpha: float = 0.8) -> float:
        """Simple high-pass filter to isolate rapid changes."""
        # y[n] = alpha * y[n-1] + alpha * (x[n] - x[n-1])
        # For simplicity in spike detection, we just look at the delta (derivative)
        return current - previous

    async def process_queue(self):
        """Main loop to process data from the BLE Manager queue."""
        self.gesture_logger.info("Gesture Engine started. Awaiting telemetry...")
        
        last_x, last_y, last_z = 0.0, 0.0, 0.0
        
        while True:
            try:
                # Get item from queue (non-blocking wait)
                timestamp, char_uuid, data_bytes = await self.data_queue.get()
                
                # 1. Broad Telemetry Logging
                hex_data = data_bytes.hex()
                self.telemetry_logger.info(f"[{timestamp:.6f}] UUID: {char_uuid} | Data: {hex_data}")
                
                # 2. Try to process as IMU
                parsed_imu = self.sanitize_signal(data_bytes)
                if parsed_imu:
                    x, y, z = parsed_imu
                    
                    # Compute magnitude of change (HPF / derivative)
                    dx = self.apply_hpf(x, last_x)
                    dy = self.apply_hpf(y, last_y)
                    dz = self.apply_hpf(z, last_z)
                    
                    delta_mag = math.sqrt(dx**2 + dy**2 + dz**2)
                    
                    # Update window
                    self.sliding_window.append((timestamp, delta_mag))
                    
                    # Detect Flick (sharp spike in acceleration)
                    if delta_mag > FLICK_ACCEL_THRESHOLD:
                        self.gesture_logger.info(f"[{timestamp:.6f}] ⚡ FLICK DETECTED! Delta: {delta_mag:.2f}g (UUID: {char_uuid})")
                        
                        # Prevent immediate re-triggering (debounce)
                        await asyncio.sleep(0.5) 
                        
                    last_x, last_y, last_z = x, y, z
                    
                self.data_queue.task_done()
                
            except asyncio.CancelledError:
                self.gesture_logger.info("Gesture Engine stopped.")
                break
            except Exception as e:
                self.gesture_logger.error(f"Error processing queue: {e}")
                await asyncio.sleep(0.1)

import asyncio
from core.config import TARGET_MAC_ADDRESS, TARGET_DEVICE_NAME, TARGET_SERVICE_UUID, TARGET_MFG_ID, AUDIO_OUTPUT_DIR
from core.utils import ensure_directories_exist
from core.logger import setup_logger
from core.ble_manager import BLEManager
from engine.gesture_engine import GestureEngine
from api.server import WebsocketServer

logger = setup_logger(__name__)

async def main():
    logger.info("--- Project Phantom-Flick initialized ---")
    
    # Ensure necessary output directories exist
    ensure_directories_exist([
        "logs",
        AUDIO_OUTPUT_DIR,
        "engine",
        "api",
        "research",
        "ui",
        "docs"
    ])
    
    # Initialize Queue and Managers
    imu_queue = asyncio.Queue()
    gesture_engine = GestureEngine(imu_queue)
    ble_manager = BLEManager(data_queue=imu_queue)
    
    # Discover Target Device dynamically
    found = await ble_manager.discover_target_device(
        target_name=TARGET_DEVICE_NAME,
        target_service=TARGET_SERVICE_UUID,
        target_mfg_id=TARGET_MFG_ID,
        target_mac=TARGET_MAC_ADDRESS,
        timeout=15.0
    )
    
    if not found and TARGET_MAC_ADDRESS:
        logger.warning(f"Target not seen in scan. Attempting blind connection to {TARGET_MAC_ADDRESS}...")
        ble_manager.mac_address = TARGET_MAC_ADDRESS
    elif not found:
        logger.error("Could not discover target device and no MAC configured.")
        return
            
    # Connect to the watch
    logger.info(f"Attempting to connect to watch ({ble_manager.mac_address})...")
    connected = await ble_manager.connect()
    
    if connected:
        logger.info("Watch is connected and ready. Initializing engine and broad subscription...")
        # Start the GestureEngine background task
        engine_task = asyncio.create_task(gesture_engine.process_queue())
        
        # Subscribe to all NOTIFY characteristics to isolate IMU
        await ble_manager.subscribe_all_notify()
        
        # Fuzz WRITE characteristics to trigger telemetry streams
        await ble_manager.wake_up_sensors()
    else:
        logger.warning("Could not connect to the watch. Ensure it is powered on and in range.")

    logger.info("--- Setup Phase Complete ---")
    
    # Keep the program running to maintain connection (if needed)
    if connected:
        try:
            # Wait for the engine task or user interrupt
            await engine_task
        except asyncio.CancelledError:
            pass
        except KeyboardInterrupt:
            logger.info("Shutting down...")
        finally:
            engine_task.cancel()
            await ble_manager.unsubscribe_all()
            await ble_manager.disconnect()

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\nProgram terminated by user.")

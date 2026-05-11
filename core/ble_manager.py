import asyncio
import time
from bleak import BleakScanner, BleakClient
from bleak.exc import BleakError
from .logger import setup_logger

logger = setup_logger(__name__)

class BLEManager:
    def __init__(self, data_queue: asyncio.Queue = None):
        self.mac_address = None
        self.client: BleakClient = None
        self.is_connected = False
        self._reconnect_task = None
        self.data_queue = data_queue
        self._target_device_obj = None # Store for robust connection on Windows
        
    async def scan_devices(self, timeout: float = 5.0):
        """Scans for nearby BLE devices and logs them."""
        logger.info(f"Starting BLE scan for {timeout} seconds...")
        devices_dict = await BleakScanner.discover(timeout=timeout, return_adv=True)
        devices = [d for d, _ in devices_dict.values()]
        for d, adv in devices_dict.values():
            name = adv.local_name or d.name or "Unknown"
            mfg_data = {k: v.hex() for k, v in adv.manufacturer_data.items()} if adv.manufacturer_data else {}
            logger.info(f"Discovered Device - Name: {name}, Address: {d.address}, RSSI: {adv.rssi}, UUIDs: {adv.service_uuids}, MfgData: {mfg_data}")
        return devices

    async def discover_target_device(self, target_name: str = None, target_service: str = None, target_mfg_id: int = None, target_mac: str = None, timeout: float = 5.0) -> bool:
        """Scans and dynamically identifies the target wearable."""
        logger.info(f"Scanning for target device (Name: {target_name}, MAC: {target_mac}, Service: {target_service})...")
        devices_dict = await BleakScanner.discover(timeout=timeout, return_adv=True)
        
        for address, (d, adv) in devices_dict.items():
            device_name = adv.local_name or d.name or "Unknown"
            logger.info(f"Scanning... Found {device_name} ({d.address}) RSSI: {adv.rssi}")
            
            name_match = target_name and device_name and target_name.lower() in device_name.lower()
            service_match = target_service and adv.service_uuids and target_service.lower() in [s.lower() for s in adv.service_uuids]
            mfg_match = target_mfg_id and adv.manufacturer_data and target_mfg_id in adv.manufacturer_data
            mac_match = target_mac and target_mac.lower() == d.address.lower()
            
            if name_match or service_match or mfg_match or mac_match:
                logger.info(f"Found target device: {device_name} at {d.address} (RSSI: {adv.rssi})")
                self.mac_address = d.address
                self._target_device_obj = d # Save the object!
                return True
                
        logger.warning("Target device not found during dynamic discovery.")
        return False

    async def connect(self, max_retries: int = 5):
        """Connects to the configured wearable with exponential backoff."""
        if not self.mac_address:
            logger.error("Cannot connect: No MAC address assigned. Run discovery first.")
            return False

        retries = 0
        backoff = 2.0
        
        while retries < max_retries:
            try:
                target = self._target_device_obj if self._target_device_obj else self.mac_address
                logger.info(f"Attempting to connect to {self.mac_address} (Attempt {retries + 1}/{max_retries})...")
                self.client = BleakClient(target, disconnected_callback=self._handle_disconnect)
                await self.client.connect(timeout=10.0)
                
                self.is_connected = True
                logger.info(f"Successfully connected to {self.mac_address}!")
                
                # Optional: trigger placeholder subscriptions after connecting
                # await self.subscribe_imu()
                
                return True
            except Exception as e:
                logger.error(f"Connection failed ({type(e).__name__}): {e}")
                if "Access Denied" in str(e):
                    logger.error("ACCESS DENIED: This usually means another application or Windows itself is holding the connection. Try unpairing the device.")
                retries += 1
                if retries < max_retries:
                    logger.info(f"Retrying in {backoff} seconds...")
                    await asyncio.sleep(backoff)
                    backoff *= 2
        
        logger.error(f"Failed to connect to {self.mac_address} after {max_retries} attempts.")
        return False

    def _handle_disconnect(self, client):
        """Callback for when the device disconnects."""
        logger.warning(f"Device {self.mac_address} disconnected.")
        self.is_connected = False
        # Future: Trigger auto-reconnect task here if needed
        
    async def disconnect(self):
        """Disconnects from the wearable safely."""
        if self.client and self.client.is_connected:
            await self.client.disconnect()
            self.is_connected = False
            logger.info("Disconnected safely.")

    def _notification_handler(self, sender, data: bytearray):
        """Generic handler to push telemetry to the GestureEngine queue."""
        if self.data_queue:
            timestamp = time.time()
            # Push (timestamp, characteristic_uuid/handle, raw bytes)
            # sender might be an int handle or a BleakGATTCharacteristic depending on OS
            char_id = getattr(sender, 'uuid', str(sender))
            logger.info(f"Received {len(data)} bytes from {char_id}")
            self.data_queue.put_nowait((timestamp, char_id, bytes(data)))

    async def subscribe_all_notify(self):
        """Discovers all characteristics with 'notify' and subscribes to them."""
        if not self.is_connected or not self.client:
            logger.warning("Cannot subscribe: Not connected.")
            return

        logger.info("Discovering services and characteristics for broad subscription...")
        for service in self.client.services:
            for char in service.characteristics:
                if "notify" in char.properties or "indicate" in char.properties:
                    try:
                        await self.client.start_notify(char.uuid, self._notification_handler)
                        logger.info(f"Subscribed to characteristic: {char.uuid}")
                    except Exception as e:
                        logger.warning(f"Failed to subscribe to {char.uuid}: {e}")

    async def wake_up_sensors(self):
        """Attempts to send common wake-up bytes to all WRITE characteristics."""
        if not self.is_connected or not self.client:
            return

        logger.info("Fuzzing WRITE characteristics with common wake-up bytes (0x01, 0x02)...")
        magic_bytes = [b'\x01', b'\x02', b'\x00', b'\x01\x00', b'\x00\x01']
        
        # Blacklist known dangerous characteristics (e.g. power-off, factory reset)
        blacklist = [
            "0000ffd1-0000-1000-8000-00805f9b34fb", # Known to trigger shutdown!
            "0000ffd8-0000-1000-8000-00805f9b34fb", # Triggers firmware crash/reboot
            "00006387-3c17-d293-8e48-14fe2e4da212", # Triggers firmware crash/reboot
        ]
        
        for service in self.client.services:
            for char in service.characteristics:
                if char.uuid.lower() in blacklist:
                    logger.info(f"Skipping blacklisted characteristic: {char.uuid}")
                    continue
                    
                if "write" in char.properties or "write-without-response" in char.properties:
                    for payload in magic_bytes:
                        try:
                            await self.client.write_gatt_char(char.uuid, payload)
                            logger.info(f"Sent magic bytes {payload.hex()} to {char.uuid}")
                            await asyncio.sleep(0.1)
                        except Exception:
                            pass

    async def unsubscribe_all(self):
        """Placeholder for unsubscribing."""
        pass

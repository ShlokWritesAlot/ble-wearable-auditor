import asyncio
import websockets
import json
from core.logger import setup_logger

logger = setup_logger(__name__)

class WebsocketServer:
    def __init__(self, host: str = "localhost", port: int = 8765):
        self.host = host
        self.port = port
        self.clients = set()
        
    async def handler(self, websocket, path):
        """Handle incoming websocket connections."""
        self.clients.add(websocket)
        logger.info(f"New client connected: {websocket.remote_address}")
        try:
            async for message in websocket:
                logger.info(f"Received message from client: {message}")
                # Process incoming messages here if necessary
        except websockets.exceptions.ConnectionClosed as e:
            logger.info(f"Client disconnected: {e}")
        finally:
            self.clients.remove(websocket)

    async def broadcast(self, event_type: str, payload: dict):
        """Broadcast a message to all connected clients."""
        if not self.clients:
            return
            
        message = json.dumps({"type": event_type, "data": payload})
        
        # Create a set of tasks to send the message to all clients
        tasks = [asyncio.create_task(client.send(message)) for client in self.clients]
        await asyncio.wait(tasks)

    async def start(self):
        """Start the WebSocket server."""
        logger.info(f"Starting WebSocket server on ws://{self.host}:{self.port}")
        async with websockets.serve(self.handler, self.host, self.port):
            await asyncio.Future()  # Run forever

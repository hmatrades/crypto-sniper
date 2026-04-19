"""
BSC Event Monitor Module for Cryptocurrency Launch Sniper Bot

Monitors PancakeSwap V2 Factory for new token pair creation events,
fetches token information, and queues tokens for downstream processing.
"""

import asyncio
import json
from typing import Dict, List, Optional, Any
from datetime import datetime, timezone
import websockets
from web3 import Web3
from web3.middleware import ExtraDataToPOAMiddleware
from web3.contract import Contract
import time
import aiohttp
from dataclasses import dataclass

from utils.logger import get_logger, log_token_event, log_rpc_event


@dataclass
class TokenInfo:
    """Token information data structure"""
    address: str
    symbol: str
    name: str
    decimals: int
    total_supply: int
    pair_address: str
    liquidity_amount: int
    creator_address: str
    block_number: int
    transaction_hash: str
    detected_at: datetime


class RPCManager:
    """Manages multiple RPC endpoints with automatic failover"""
    
    def __init__(self):
        # List of BSC RPC endpoints (public ones)
        self.endpoints = [
            'https://bsc-dataseed1.binance.org/',
            'https://bsc-dataseed2.binance.org/',
            'https://bsc-dataseed3.binance.org/',
            'https://bsc-dataseed4.binance.org/',
            'https://bsc-dataseed.binance.org/',
            'https://bsc-dataseed1.defibit.io/',
            'https://bsc-dataseed2.defibit.io/',
            'https://bsc-dataseed3.defibit.io/',
            'https://bsc-dataseed1.ninicoin.io/',
            'https://bsc-dataseed2.ninicoin.io/',
        ]
        
        self.current_endpoint_index = 0
        self.web3_instance = None
        self.logger = get_logger(__name__)
        self._initialize_web3()
    
    def _initialize_web3(self):
        """Initialize Web3 instance with current endpoint"""
        try:
            current_endpoint = self.endpoints[self.current_endpoint_index]
            self.web3_instance = Web3(Web3.HTTPProvider(current_endpoint))
            self.web3_instance.middleware_onion.inject(ExtraDataToPOAMiddleware, layer=0)
            
            # Test connection
            if self.web3_instance.is_connected():
                log_rpc_event(self.logger, current_endpoint, 'connection_success')
                return True
            else:
                raise Exception("Connection failed")
                
        except Exception as e:
            log_rpc_event(self.logger, self.endpoints[self.current_endpoint_index], 
                         'connection_error', error=str(e))
            return False
    
    def failover(self):
        """Switch to next available RPC endpoint"""
        self.current_endpoint_index = (self.current_endpoint_index + 1) % len(self.endpoints)
        log_rpc_event(self.logger, self.endpoints[self.current_endpoint_index], 'failover_attempt')
        return self._initialize_web3()
    
    def get_web3(self) -> Web3:
        """Get Web3 instance with health check"""
        if not self.web3_instance or not self.web3_instance.is_connected():
            if not self._initialize_web3():
                for _ in range(len(self.endpoints)):
                    if self.failover():
                        break
                else:
                    raise Exception("All RPC endpoints failed")
        
        return self.web3_instance
    
    async def make_request(self, method_name: str, *args, **kwargs):
        """Make RPC request with automatic failover"""
        max_retries = len(self.endpoints)
        
        for attempt in range(max_retries):
            try:
                start_time = time.time()
                w3 = self.get_web3()
                method = getattr(w3.eth, method_name)
                result = method(*args, **kwargs)
                
                response_time = time.time() - start_time
                log_rpc_event(self.logger, self.endpoints[self.current_endpoint_index], 
                             'request_success', response_time)
                
                return result
                
            except Exception as e:
                log_rpc_event(self.logger, self.endpoints[self.current_endpoint_index], 
                             'request_error', error=str(e))
                
                if attempt < max_retries - 1:
                    self.failover()
                    await asyncio.sleep(1)  # Brief delay before retry
                else:
                    raise e


class TokenAnalyzer:
    """Analyzes token contracts for safety and information extraction"""
    
    def __init__(self, rpc_manager: RPCManager):
        self.rpc_manager = rpc_manager
        self.logger = get_logger(__name__)
        
        # Standard ERC-20/BEP-20 ABI
        self.erc20_abi = [
            {"inputs": [], "name": "name", "outputs": [{"type": "string"}], "type": "function"},
            {"inputs": [], "name": "symbol", "outputs": [{"type": "string"}], "type": "function"},
            {"inputs": [], "name": "decimals", "outputs": [{"type": "uint8"}], "type": "function"},
            {"inputs": [], "name": "totalSupply", "outputs": [{"type": "uint256"}], "type": "function"},
            {"inputs": [{"name": "account", "type": "address"}], "name": "balanceOf", 
             "outputs": [{"type": "uint256"}], "type": "function"}
        ]
    
    async def get_token_info(self, token_address: str, pair_address: str, 
                           creator_address: str, block_number: int, 
                           transaction_hash: str) -> Optional[TokenInfo]:
        """
        Fetch comprehensive token information
        
        Args:
            token_address: Token contract address
            pair_address: PancakeSwap pair address
            creator_address: Address that created the pair
            block_number: Block number of pair creation
            transaction_hash: Transaction hash of pair creation
            
        Returns:
            TokenInfo object or None if analysis fails
        """
        try:
            w3 = self.rpc_manager.get_web3()
            token_contract = w3.eth.contract(address=token_address, abi=self.erc20_abi)
            
            # Fetch basic token info
            symbol = token_contract.functions.symbol().call()
            name = token_contract.functions.name().call()
            decimals = token_contract.functions.decimals().call()
            total_supply = token_contract.functions.totalSupply().call()
            
            # Get liquidity amount (requires pair contract analysis)
            liquidity_amount = await self._get_initial_liquidity(pair_address)
            
            token_info = TokenInfo(
                address=token_address,
                symbol=symbol,
                name=name,
                decimals=decimals,
                total_supply=total_supply,
                pair_address=pair_address,
                liquidity_amount=liquidity_amount,
                creator_address=creator_address,
                block_number=block_number,
                transaction_hash=transaction_hash,
                detected_at=datetime.now(timezone.utc)
            )
            
            log_token_event(self.logger, 'token_info_fetched', {
                'address': token_address,
                'symbol': symbol,
                'name': name,
                'pair_address': pair_address,
                'liquidity_amount': liquidity_amount,
                'creator_address': creator_address,
                'block_number': block_number,
                'transaction_hash': transaction_hash
            })
            
            return token_info
            
        except Exception as e:
            self.logger.error(f"Failed to get token info for {token_address}: {e}")
            return None
    
    async def _get_initial_liquidity(self, pair_address: str) -> int:
        """Get initial liquidity amount from pair contract"""
        try:
            # PancakeSwap V2 Pair ABI (minimal)
            pair_abi = [
                {"inputs": [], "name": "getReserves", 
                 "outputs": [{"type": "uint112", "name": "_reserve0"}, 
                           {"type": "uint112", "name": "_reserve1"}, 
                           {"type": "uint32", "name": "_blockTimestampLast"}], 
                 "type": "function"},
                {"inputs": [], "name": "token0", "outputs": [{"type": "address"}], "type": "function"},
                {"inputs": [], "name": "token1", "outputs": [{"type": "address"}], "type": "function"}
            ]
            
            w3 = self.rpc_manager.get_web3()
            pair_contract = w3.eth.contract(address=pair_address, abi=pair_abi)
            
            reserves = pair_contract.functions.getReserves().call()
            token0 = pair_contract.functions.token0().call()
            token1 = pair_contract.functions.token1().call()
            
            # Determine which reserve is WBNB
            wbnb_address = '0xbb4CdB9CBd36B01bD1cBaEBF2De08d9173bc095c'
            
            if token0.lower() == wbnb_address.lower():
                return reserves[0]  # reserve0 is WBNB
            else:
                return reserves[1]  # reserve1 is WBNB
                
        except Exception as e:
            self.logger.error(f"Failed to get liquidity for pair {pair_address}: {e}")
            return 0


class MonitorService:
    """Main monitoring service for PancakeSwap new token launches"""
    
    def __init__(self):
        self.logger = get_logger(__name__)
        self.rpc_manager = RPCManager()
        self.token_analyzer = TokenAnalyzer(self.rpc_manager)
        
        # PancakeSwap V2 Factory contract details
        self.factory_address = '0xcA143Ce32Fe78f1f7019d7d551a6402fC5350c73'
        self.wbnb_address = '0xbb4CdB9CBd36B01bD1cBaEBF2De08d9173bc095c'
        
        # PairCreated event ABI
        self.pair_created_abi = [{
            "anonymous": False,
            "inputs": [
                {"indexed": True, "name": "token0", "type": "address"},
                {"indexed": True, "name": "token1", "type": "address"},
                {"indexed": False, "name": "pair", "type": "address"},
                {"indexed": False, "name": "", "type": "uint256"}
            ],
            "name": "PairCreated",
            "type": "event"
        }]
        
        # Event queue for downstream processing
        self.event_queue = asyncio.Queue()
        
        # WebSocket connection management
        self.ws_endpoints = [
            'wss://bsc-ws-node.nariox.org:443',
            'wss://bsc-mainnet.nodereal.io/ws/v1/64a9df0874fb4a93b9d0a3849de012d3',  # NodeReal
        ]
        self.current_ws_index = 0
        
        self.is_running = False
        self.reconnect_delay = 5  # seconds
        self.max_reconnect_attempts = 10
    
    async def start(self):
        """Start the monitoring service"""
        self.logger.info("Starting BSC Event Monitor Service")
        self.is_running = True
        
        # Start concurrent tasks
        tasks = [
            self._websocket_monitor(),
            self._polling_monitor(),  # Backup polling method
            self._process_event_queue()
        ]
        
        try:
            await asyncio.gather(*tasks)
        except Exception as e:
            self.logger.error(f"Monitor service error: {e}")
        finally:
            self.is_running = False
    
    async def stop(self):
        """Stop the monitoring service"""
        self.logger.info("Stopping BSC Event Monitor Service")
        self.is_running = False
    
    async def _websocket_monitor(self):
        """WebSocket-based event monitoring with reconnection logic"""
        reconnect_attempts = 0
        
        while self.is_running and reconnect_attempts < self.max_reconnect_attempts:
            try:
                ws_url = self.ws_endpoints[self.current_ws_index]
                self.logger.info(f"Connecting to WebSocket: {ws_url}")
                
                async with websockets.connect(ws_url) as websocket:
                    # Subscribe to factory logs
                    subscription_request = {
                        "jsonrpc": "2.0",
                        "id": 1,
                        "method": "eth_subscribe",
                        "params": [
                            "logs",
                            {
                                "address": self.factory_address,
                                "topics": [
                                    "0x0d3648bd0f6ba80134a33ba9275ac585d9d315f0ad8355cddefde31afa28d0e9"  # PairCreated event signature
                                ]
                            }
                        ]
                    }
                    
                    await websocket.send(json.dumps(subscription_request))
                    response = await websocket.recv()
                    
                    self.logger.info(f"WebSocket subscription response: {response}")
                    reconnect_attempts = 0  # Reset counter on successful connection
                    
                    # Listen for events
                    async for message in websocket:
                        if not self.is_running:
                            break
                            
                        try:
                            data = json.loads(message)
                            await self._handle_websocket_message(data)
                        except json.JSONDecodeError:
                            self.logger.warning(f"Invalid JSON received: {message}")
                        except Exception as e:
                            self.logger.error(f"Error processing WebSocket message: {e}")
            
            except Exception as e:
                reconnect_attempts += 1
                self.logger.error(f"WebSocket connection failed (attempt {reconnect_attempts}): {e}")
                
                if reconnect_attempts < self.max_reconnect_attempts:
                    # Try next WebSocket endpoint
                    self.current_ws_index = (self.current_ws_index + 1) % len(self.ws_endpoints)
                    await asyncio.sleep(self.reconnect_delay)
                    self.reconnect_delay = min(self.reconnect_delay * 2, 60)  # Exponential backoff
                else:
                    self.logger.error("Max WebSocket reconnection attempts reached")
                    break
    
    async def _handle_websocket_message(self, data: Dict[str, Any]):
        """Handle incoming WebSocket messages"""
        try:
            if data.get('method') == 'eth_subscription':
                params = data.get('params', {})
                result = params.get('result', {})
                
                if 'topics' in result and len(result['topics']) >= 3:
                    await self._process_pair_created_log(result)
            
        except Exception as e:
            self.logger.error(f"Error handling WebSocket message: {e}")
    
    async def _polling_monitor(self):
        """Backup polling method for event detection"""
        await asyncio.sleep(5)  # Let WebSocket start first
        
        w3 = self.rpc_manager.get_web3()
        factory_contract = w3.eth.contract(address=self.factory_address, abi=self.pair_created_abi)
        
        # Start from recent block
        from_block = await self.rpc_manager.make_request('get_block_number') - 10
        
        while self.is_running:
            try:
                current_block = await self.rpc_manager.make_request('get_block_number')
                
                if current_block > from_block:
                    # Get new events
                    event_filter = factory_contract.events.PairCreated.createFilter(
                        fromBlock=from_block + 1,
                        toBlock=current_block
                    )
                    
                    for event in event_filter.get_all_entries():
                        await self._process_pair_created_event(event)
                    
                    from_block = current_block
                
                await asyncio.sleep(3)  # Poll every 3 seconds (BSC block time)
                
            except Exception as e:
                self.logger.error(f"Polling monitor error: {e}")
                await asyncio.sleep(5)
    
    async def _process_pair_created_log(self, log_data: Dict[str, Any]):
        """Process PairCreated event from WebSocket log"""
        try:
            topics = log_data['topics']
            
            # Decode topics (indexed parameters)
            token0 = '0x' + topics[1][-40:]  # Last 40 chars (20 bytes) as address
            token1 = '0x' + topics[2][-40:]
            
            # Decode data (non-indexed parameters)
            data = log_data['data']
            pair_address = '0x' + data[-40:]  # Pair address from data
            
            block_number = int(log_data['blockNumber'], 16)
            tx_hash = log_data['transactionHash']
            
            await self._handle_pair_created(token0, token1, pair_address, block_number, tx_hash)
            
        except Exception as e:
            self.logger.error(f"Error processing pair created log: {e}")
    
    async def _process_pair_created_event(self, event):
        """Process PairCreated event from polling"""
        try:
            args = event['args']
            token0 = args['token0']
            token1 = args['token1']
            pair_address = args['pair']
            block_number = event['blockNumber']
            tx_hash = event['transactionHash'].hex()
            
            await self._handle_pair_created(token0, token1, pair_address, block_number, tx_hash)
            
        except Exception as e:
            self.logger.error(f"Error processing pair created event: {e}")
    
    async def _handle_pair_created(self, token0: str, token1: str, pair_address: str, 
                                  block_number: int, tx_hash: str):
        """Handle new pair creation"""
        try:
            # Filter for WBNB pairs only
            if token0.lower() != self.wbnb_address.lower() and token1.lower() != self.wbnb_address.lower():
                return  # Skip non-WBNB pairs
            
            # Determine which token is the new token (not WBNB)
            new_token = token0 if token1.lower() == self.wbnb_address.lower() else token1
            
            log_token_event(self.logger, 'new_pair_detected', {
                'address': new_token,
                'pair_address': pair_address,
                'block_number': block_number,
                'transaction_hash': tx_hash
            })
            
            # Get transaction details to find creator
            w3 = self.rpc_manager.get_web3()
            tx = await self.rpc_manager.make_request('get_transaction', tx_hash)
            creator_address = tx['from']
            
            # Fetch token information
            token_info = await self.token_analyzer.get_token_info(
                new_token, pair_address, creator_address, block_number, tx_hash
            )
            
            if token_info:
                # Add to event queue for downstream processing
                await self.event_queue.put(token_info)
                
                log_token_event(self.logger, 'token_queued', {
                    'address': token_info.address,
                    'symbol': token_info.symbol,
                    'name': token_info.name,
                    'pair_address': token_info.pair_address,
                    'liquidity_amount': token_info.liquidity_amount,
                    'block_number': token_info.block_number,
                    'transaction_hash': token_info.transaction_hash
                })
            
        except Exception as e:
            self.logger.error(f"Error handling pair created: {e}")
    
    async def _process_event_queue(self):
        """Process queued token events for downstream systems"""
        while self.is_running:
            try:
                # Wait for new token in queue
                token_info = await asyncio.wait_for(self.event_queue.get(), timeout=1.0)
                
                # Process token (this is where you'd integrate with your trading logic)
                await self._process_token_for_trading(token_info)
                
                # Mark task as done
                self.event_queue.task_done()
                
            except asyncio.TimeoutError:
                # No items in queue, continue
                continue
            except Exception as e:
                self.logger.error(f"Error processing event queue: {e}")
    
    async def _process_token_for_trading(self, token_info: TokenInfo):
        """
        Process token for potential trading
        This is where downstream trading logic would be integrated
        """
        self.logger.info(
            f"Processing token for trading: {token_info.symbol} ({token_info.address})",
            extra={
                'event_type': 'trading_analysis',
                'token_address': token_info.address,
                'token_symbol': token_info.symbol,
                'liquidity_amount': token_info.liquidity_amount,
                'processing_delay': (datetime.now(timezone.utc) - token_info.detected_at).total_seconds()
            }
        )
        
        # Here you would add:
        # 1. Additional safety checks
        # 2. Liquidity analysis
        # 3. Contract verification
        # 4. Trading signal generation
        # 5. Integration with trading executor
    
    async def get_recent_tokens(self, limit: int = 10) -> List[TokenInfo]:
        """Get recently detected tokens from queue (for testing/monitoring)"""
        tokens = []
        temp_queue = asyncio.Queue()
        
        # Temporarily drain queue to get items
        try:
            for _ in range(min(limit, self.event_queue.qsize())):
                token = await asyncio.wait_for(self.event_queue.get(), timeout=0.1)
                tokens.append(token)
                await temp_queue.put(token)  # Put back for processing
        except asyncio.TimeoutError:
            pass
        
        # Restore items to original queue
        while not temp_queue.empty():
            item = await temp_queue.get()
            await self.event_queue.put(item)
        
        return tokens


async def main():
    """Main function for standalone testing"""
    # Configure logging for standalone mode
    import logging
    logging.basicConfig(level=logging.INFO)
    
    monitor = MonitorService()
    
    try:
        print("Starting BSC Event Monitor...")
        print(f"Monitoring PancakeSwap Factory: {monitor.factory_address}")
        print(f"Filtering for WBNB pairs: {monitor.wbnb_address}")
        print("Press Ctrl+C to stop...")
        
        await monitor.start()
        
    except KeyboardInterrupt:
        print("\nShutting down monitor...")
        await monitor.stop()
    except Exception as e:
        print(f"Monitor error: {e}")


if __name__ == "__main__":
    asyncio.run(main())
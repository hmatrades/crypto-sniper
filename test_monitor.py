#!/usr/bin/env python3
"""
Test script for the BSC Event Monitor
"""
import asyncio
import sys
import os

# Add current directory to path for imports
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from monitor import MonitorService, RPCManager, TokenAnalyzer
from utils.logger import get_logger


async def test_rpc_manager():
    """Test RPC manager functionality"""
    print("🔧 Testing RPC Manager...")
    
    rpc_manager = RPCManager()
    
    try:
        # Test Web3 connection
        w3 = rpc_manager.get_web3()
        print(f"✓ Connected to BSC: {w3.is_connected()}")
        
        # Test a simple request
        block_number = await rpc_manager.make_request('get_block_number')
        print(f"✓ Current block number: {block_number}")
        
        # Test contract interaction
        factory_address = '0xcA143Ce32Fe78f1f7019d7d551a6402fC5350c73'
        wbnb_address = '0xbb4CdB9CBd36B01bD1cBaEBF2De08d9173bc095c'
        
        # Check if addresses are valid contracts
        factory_code = w3.eth.get_code(factory_address)
        wbnb_code = w3.eth.get_code(wbnb_address)
        
        print(f"✓ PancakeSwap Factory contract exists: {len(factory_code) > 0}")
        print(f"✓ WBNB contract exists: {len(wbnb_code) > 0}")
        
        return True
        
    except Exception as e:
        print(f"❌ RPC Manager test failed: {e}")
        return False


async def test_token_analyzer():
    """Test token analyzer functionality"""
    print("\n🔍 Testing Token Analyzer...")
    
    try:
        rpc_manager = RPCManager()
        analyzer = TokenAnalyzer(rpc_manager)
        
        # Test with WBNB token (known to exist)
        wbnb_address = '0xbb4CdB9CBd36B01bD1cBaEBF2De08d9173bc095c'
        
        w3 = rpc_manager.get_web3()
        token_contract = w3.eth.contract(address=wbnb_address, abi=analyzer.erc20_abi)
        
        # Test basic token calls
        symbol = token_contract.functions.symbol().call()
        name = token_contract.functions.name().call()
        decimals = token_contract.functions.decimals().call()
        
        print(f"✓ Token analysis works - WBNB: {name} ({symbol}), {decimals} decimals")
        
        return True
        
    except Exception as e:
        print(f"❌ Token Analyzer test failed: {e}")
        return False


async def test_monitor_service_init():
    """Test monitor service initialization"""
    print("\n📡 Testing Monitor Service...")
    
    try:
        monitor = MonitorService()
        
        print(f"✓ Monitor service created")
        print(f"✓ Factory address: {monitor.factory_address}")
        print(f"✓ WBNB address: {monitor.wbnb_address}")
        print(f"✓ Event queue created: {monitor.event_queue.qsize()} items")
        print(f"✓ WebSocket endpoints: {len(monitor.ws_endpoints)}")
        
        # Test queue operations
        from monitor import TokenInfo
        from datetime import datetime, timezone
        
        test_token = TokenInfo(
            address="0x1234567890123456789012345678901234567890",
            symbol="TEST",
            name="Test Token",
            decimals=18,
            total_supply=1000000000000000000000000,
            pair_address="0x0987654321098765432109876543210987654321",
            liquidity_amount=100000000000000000,
            creator_address="0xabcdefabcdefabcdefabcdefabcdefabcdefabcdef",
            block_number=12345678,
            transaction_hash="0xdeadbeef",
            detected_at=datetime.now(timezone.utc)
        )
        
        await monitor.event_queue.put(test_token)
        print(f"✓ Event queue test: {monitor.event_queue.qsize()} items")
        
        return True
        
    except Exception as e:
        print(f"❌ Monitor Service test failed: {e}")
        return False


async def test_websocket_availability():
    """Test WebSocket endpoints availability"""
    print("\n🌐 Testing WebSocket Endpoints...")
    
    import websockets
    
    ws_endpoints = [
        'wss://bsc-ws-node.nariox.org:443',
    ]
    
    for endpoint in ws_endpoints:
        try:
            print(f"Testing {endpoint}...")
            
            async with websockets.connect(endpoint) as websocket:
                # Send a simple JSON-RPC request
                test_request = {
                    "jsonrpc": "2.0",
                    "id": 1,
                    "method": "eth_blockNumber",
                    "params": []
                }
                
                await websocket.send(json.dumps(test_request))
                response = await asyncio.wait_for(websocket.recv(), timeout=5)
                
                data = json.loads(response)
                if 'result' in data:
                    block_number = int(data['result'], 16)
                    print(f"✓ {endpoint} - Block: {block_number}")
                else:
                    print(f"⚠️  {endpoint} - Unexpected response: {data}")
                
        except asyncio.TimeoutError:
            print(f"❌ {endpoint} - Connection timeout")
        except Exception as e:
            print(f"❌ {endpoint} - Error: {e}")


async def main():
    """Run all tests"""
    print("🚀 Starting BSC Event Monitor Tests\n")
    
    tests = [
        test_rpc_manager(),
        test_token_analyzer(), 
        test_monitor_service_init(),
        test_websocket_availability()
    ]
    
    results = await asyncio.gather(*tests, return_exceptions=True)
    
    print("\n" + "="*50)
    print("📊 Test Results Summary:")
    print("="*50)
    
    passed = sum(1 for result in results if result is True)
    total = len(tests)
    
    print(f"Tests passed: {passed}/{total}")
    
    if passed == total:
        print("🎉 All tests passed! The BSC Event Monitor is ready to use.")
        print("\nTo run the monitor:")
        print("python monitor.py")
        print("\nTo import in your code:")
        print("from monitor import MonitorService")
    else:
        print("⚠️  Some tests failed. Check the output above for details.")
    
    return passed == total


if __name__ == "__main__":
    import json  # Add missing import
    success = asyncio.run(main())
    sys.exit(0 if success else 1)
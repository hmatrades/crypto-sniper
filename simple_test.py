#!/usr/bin/env python3
"""
Simple test script for the BSC Event Monitor - Core functionality only
"""
import asyncio
import sys
import os

# Add current directory to path for imports
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from monitor import MonitorService, RPCManager, TokenAnalyzer
from utils.logger import get_logger


async def test_basic_functionality():
    """Test basic functionality without external connections"""
    print("🚀 Testing BSC Event Monitor - Basic Functionality\n")
    
    try:
        # Test 1: Module imports
        print("✓ Imports successful")
        
        # Test 2: Logger
        logger = get_logger("test")
        logger.info("Logger test message")
        print("✓ Logger working")
        
        # Test 3: Monitor Service Creation
        monitor = MonitorService()
        print(f"✓ Monitor service created")
        print(f"  - Factory address: {monitor.factory_address}")
        print(f"  - WBNB address: {monitor.wbnb_address}")
        
        # Test 4: Event Queue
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
        queue_size = monitor.event_queue.qsize()
        print(f"✓ Event queue working: {queue_size} items")
        
        # Test 5: Data structures
        print(f"✓ Token data structure: {test_token.symbol} - {test_token.address}")
        
        print("\n🎉 All basic tests passed!")
        print("\nThe BSC Event Monitor is properly configured.")
        print("\nTo run the full monitor (requires internet connection):")
        print("python monitor.py")
        
        return True
        
    except Exception as e:
        print(f"❌ Test failed: {e}")
        import traceback
        traceback.print_exc()
        return False


if __name__ == "__main__":
    success = asyncio.run(test_basic_functionality())
    sys.exit(0 if success else 1)
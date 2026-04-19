#!/usr/bin/env python3
"""
Test script for the SafetyScanner module

This script demonstrates how to use the SafetyScanner to analyze BSC tokens for safety.
"""

import asyncio
import json
from safety import SafetyScanner, BSCConfig


async def test_safety_scanner():
    """Test the SafetyScanner with some example tokens"""
    
    # Example tokens for testing (replace with actual addresses)
    test_tokens = {
        # Add some real BSC token addresses for testing
        "CAKE": "0x0E09FaBB73Bd3Ade0a17ECC321fD13a19e81cE82",  # PancakeSwap CAKE
        "BUSD": "0xe9e7CEA3DedcA5984780Bafc599bD69ADd087D56",  # Binance USD
        # "SCAM_TOKEN": "0x...",  # Add a known honeypot for testing
    }
    
    print("🔍 BSC Token Safety Scanner Test")
    print("=" * 50)
    
    async with SafetyScanner() as scanner:
        for token_name, token_address in test_tokens.items():
            try:
                print(f"\n📊 Analyzing {token_name} ({token_address[:8]}...)")
                print("-" * 30)
                
                # Perform comprehensive safety analysis
                result = await scanner.calculate_safety_score(token_address)
                
                # Display results
                print(f"🎯 Total Safety Score: {result['total_score']}/100")
                print(f"✅ Is Safe: {'YES' if result['is_safe'] else 'NO'}")
                print(f"⚠️  Risk Level: {result['risk_level']}")
                
                print(f"\n📈 Individual Scores:")
                for category, score in result['individual_scores'].items():
                    max_score = BSCConfig.SCORE_WEIGHTS.get(category, 0)
                    print(f"  • {category.replace('_', ' ').title()}: {score}/{max_score}")
                
                if result.get('warnings'):
                    print(f"\n⚠️  Warnings ({len(result['warnings'])}):")
                    for warning in result['warnings'][:3]:  # Show first 3 warnings
                        print(f"  • {warning}")
                    if len(result['warnings']) > 3:
                        print(f"  • ... and {len(result['warnings']) - 3} more")
                
                # Show detailed results
                details = result.get('details', {})
                
                # Honeypot check results
                honeypot = details.get('honeypot', {})
                if honeypot:
                    print(f"\n🍯 Honeypot Check:")
                    print(f"  • Can Buy: {'YES' if honeypot.get('can_buy', True) else 'NO'}")
                    print(f"  • Can Sell: {'YES' if honeypot.get('can_sell', True) else 'NO'}")
                    if honeypot.get('sell_tax', 0) > 0:
                        print(f"  • Sell Tax: {honeypot['sell_tax']:.1f}%")
                
                # Liquidity check results  
                liquidity = details.get('liquidity', {})
                if liquidity:
                    print(f"\n💧 Liquidity Check:")
                    liquidity_usd = liquidity.get('total_liquidity_usd', 0)
                    print(f"  • Total Liquidity: ${liquidity_usd:,.2f}")
                    print(f"  • Is Locked: {'YES' if liquidity.get('is_locked', False) else 'NO'}")
                    if liquidity.get('lock_platform'):
                        print(f"  • Lock Platform: {liquidity['lock_platform']}")
                        print(f"  • Lock Percentage: {liquidity.get('lock_percentage', 0):.1f}%")
                
                # Contract check results
                contract = details.get('contract', {})
                if contract:
                    print(f"\n📜 Contract Check:")
                    print(f"  • Verified: {'YES' if contract.get('is_verified', False) else 'NO'}")
                    print(f"  • Owner Renounced: {'YES' if contract.get('owner_renounced', False) else 'NO'}")
                    if contract.get('dangerous_functions'):
                        print(f"  • Dangerous Functions: {', '.join(contract['dangerous_functions'])}")
                
                # Holder check results
                holders = details.get('holders', {})
                if holders:
                    print(f"\n👥 Holder Distribution:")
                    print(f"  • Holder Count: {holders.get('holder_count', 'Unknown')}")
                    if holders.get('top_holder_percentage', 0) > 0:
                        print(f"  • Top Holder: {holders['top_holder_percentage']:.1f}%")
                
                print(f"\n⏱️  Analysis Duration: {result.get('analysis_duration', 0):.2f} seconds")
                
            except Exception as e:
                print(f"❌ Error analyzing {token_name}: {str(e)}")
            
            print("=" * 50)


async def test_individual_checks():
    """Test individual safety check methods"""
    
    print("\n🧪 Testing Individual Safety Checks")
    print("=" * 50)
    
    # Use CAKE token for individual tests
    test_token = "0x0E09FaBB73Bd3Ade0a17ECC321fD13a19e81cE82"  # PancakeSwap CAKE
    
    async with SafetyScanner() as scanner:
        try:
            print(f"🍯 Testing honeypot check...")
            honeypot_result = await scanner.check_honeypot(test_token)
            print(f"Result: {json.dumps(honeypot_result, indent=2)}")
            
            print(f"\n📜 Testing contract check...")  
            contract_result = await scanner.check_contract(test_token)
            print(f"Result: {json.dumps(contract_result, indent=2)}")
            
            print(f"\n👥 Testing holder check...")
            holders_result = await scanner.check_holders(test_token)
            print(f"Result: {json.dumps(holders_result, indent=2)}")
            
        except Exception as e:
            print(f"❌ Error in individual checks: {str(e)}")


def show_config():
    """Display the current BSC configuration"""
    
    print("\n⚙️  BSC Configuration")
    print("=" * 30)
    print(f"RPC URL: {BSCConfig.RPC_URL}")
    print(f"Chain ID: {BSCConfig.CHAIN_ID}")
    print(f"PancakeSwap Router: {BSCConfig.PANCAKESWAP_ROUTER}")
    print(f"WBNB Address: {BSCConfig.WBNB}")
    
    print(f"\n🔒 Lock Platforms:")
    for name, address in BSCConfig.LOCK_PLATFORMS.items():
        print(f"  • {name}: {address}")
    
    print(f"\n📊 Score Weights:")
    for category, weight in BSCConfig.SCORE_WEIGHTS.items():
        print(f"  • {category}: {weight} points")
    
    print(f"\n🎯 Safety Thresholds:")
    print(f"  • Min Liquidity: ${BSCConfig.MIN_LIQUIDITY_USD:,}")
    print(f"  • Max Top Holder: {BSCConfig.MAX_TOP_HOLDER_PERCENT}%")
    print(f"  • Safety Score Threshold: {BSCConfig.SAFETY_SCORE_THRESHOLD}")


async def main():
    """Main test function"""
    
    print("🚀 BSC Token Safety Scanner")
    print("Testing comprehensive safety analysis for cryptocurrency sniper bot")
    print("=" * 70)
    
    # Show configuration
    show_config()
    
    # Test comprehensive analysis
    await test_safety_scanner()
    
    # Test individual checks
    await test_individual_checks()
    
    print("\n✅ Testing completed!")
    print("\n💡 Usage in your sniper bot:")
    print("```python")
    print("from safety import SafetyScanner")
    print("")
    print("async with SafetyScanner() as scanner:")
    print("    result = await scanner.calculate_safety_score(token_address)")
    print("    if result['is_safe'] and result['total_score'] >= 70:")
    print("        # Safe to trade")
    print("        pass")
    print("```")


if __name__ == "__main__":
    asyncio.run(main())
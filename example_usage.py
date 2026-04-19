#!/usr/bin/env python3
"""
Example usage of the BSC Event Monitor for crypto sniping

This example shows how to extend the MonitorService with custom trading logic.
"""
import asyncio
import sys
from datetime import datetime, timezone

from monitor import MonitorService, TokenInfo
from utils.logger import get_logger


class ExampleSniper(MonitorService):
    """Example sniper bot extending the MonitorService"""
    
    def __init__(self):
        super().__init__()
        self.sniper_logger = get_logger("sniper")
        
        # Example configuration
        self.min_liquidity = 100000000000000000  # 0.1 BNB minimum
        self.max_supply = 1000000000 * 10**18    # 1B tokens max
        self.blacklisted_creators = set()        # Add known scammer addresses
        
        self.sniper_logger.info("Example Sniper initialized", extra={
            'min_liquidity': self.min_liquidity,
            'max_supply': self.max_supply
        })
    
    async def _process_token_for_trading(self, token_info: TokenInfo):
        """
        Custom token processing with safety checks and trading logic
        """
        try:
            # Log the detection
            detection_delay = (datetime.now(timezone.utc) - token_info.detected_at).total_seconds()
            
            self.sniper_logger.info(
                f"Processing token: {token_info.symbol}",
                extra={
                    'token_address': token_info.address,
                    'token_symbol': token_info.symbol,
                    'token_name': token_info.name,
                    'liquidity_amount': token_info.liquidity_amount,
                    'total_supply': token_info.total_supply,
                    'creator_address': token_info.creator_address,
                    'detection_delay': detection_delay,
                    'event_type': 'token_analysis_start'
                }
            )
            
            # Safety checks
            if not await self._safety_analysis(token_info):
                return
            
            # Liquidity check
            if not await self._liquidity_analysis(token_info):
                return
            
            # Contract analysis
            if not await self._contract_analysis(token_info):
                return
            
            # If all checks pass, this is where you'd execute the trade
            await self._execute_snipe_simulation(token_info)
            
        except Exception as e:
            self.sniper_logger.error(f"Error processing token {token_info.address}: {e}")
    
    async def _safety_analysis(self, token_info: TokenInfo) -> bool:
        """Basic safety checks"""
        
        # Check creator address blacklist
        if token_info.creator_address.lower() in self.blacklisted_creators:
            self.sniper_logger.warning(
                f"Blacklisted creator detected: {token_info.creator_address}",
                extra={
                    'token_address': token_info.address,
                    'creator_address': token_info.creator_address,
                    'event_type': 'safety_check_failed',
                    'reason': 'blacklisted_creator'
                }
            )
            return False
        
        # Check total supply
        if token_info.total_supply > self.max_supply:
            self.sniper_logger.warning(
                f"Total supply too high: {token_info.total_supply}",
                extra={
                    'token_address': token_info.address,
                    'total_supply': token_info.total_supply,
                    'max_supply': self.max_supply,
                    'event_type': 'safety_check_failed',
                    'reason': 'supply_too_high'
                }
            )
            return False
        
        # Check token name/symbol for obvious scams
        suspicious_terms = ['elon', 'moon', 'safe', 'baby', 'shib', 'doge']
        token_text = f"{token_info.name.lower()} {token_info.symbol.lower()}"
        
        if any(term in token_text for term in suspicious_terms):
            self.sniper_logger.warning(
                f"Suspicious token name/symbol: {token_info.name} ({token_info.symbol})",
                extra={
                    'token_address': token_info.address,
                    'token_name': token_info.name,
                    'token_symbol': token_info.symbol,
                    'event_type': 'safety_check_warning',
                    'reason': 'suspicious_name'
                }
            )
            # Could return False here to skip, or continue with extra caution
        
        self.sniper_logger.info(
            f"Safety checks passed for {token_info.symbol}",
            extra={
                'token_address': token_info.address,
                'event_type': 'safety_check_passed'
            }
        )
        
        return True
    
    async def _liquidity_analysis(self, token_info: TokenInfo) -> bool:
        """Analyze initial liquidity"""
        
        if token_info.liquidity_amount < self.min_liquidity:
            self.sniper_logger.warning(
                f"Insufficient liquidity: {token_info.liquidity_amount}",
                extra={
                    'token_address': token_info.address,
                    'liquidity_amount': token_info.liquidity_amount,
                    'min_liquidity': self.min_liquidity,
                    'event_type': 'liquidity_check_failed'
                }
            )
            return False
        
        # Convert to BNB for logging
        liquidity_bnb = token_info.liquidity_amount / 10**18
        
        self.sniper_logger.info(
            f"Sufficient liquidity: {liquidity_bnb:.4f} BNB",
            extra={
                'token_address': token_info.address,
                'liquidity_amount': token_info.liquidity_amount,
                'liquidity_bnb': liquidity_bnb,
                'event_type': 'liquidity_check_passed'
            }
        )
        
        return True
    
    async def _contract_analysis(self, token_info: TokenInfo) -> bool:
        """Advanced contract analysis (placeholder)"""
        
        try:
            # Here you would add:
            # 1. Contract source code verification
            # 2. Honeypot detection
            # 3. Ownership analysis
            # 4. Function analysis (mint, burn, etc.)
            # 5. Tax analysis
            
            # For now, just log that we would do this analysis
            self.sniper_logger.info(
                f"Contract analysis starting for {token_info.address}",
                extra={
                    'token_address': token_info.address,
                    'event_type': 'contract_analysis_start'
                }
            )
            
            # Simulate some analysis time
            await asyncio.sleep(0.1)
            
            # In a real implementation, you'd return False if any red flags
            self.sniper_logger.info(
                f"Contract analysis passed for {token_info.address}",
                extra={
                    'token_address': token_info.address,
                    'event_type': 'contract_analysis_passed'
                }
            )
            
            return True
            
        except Exception as e:
            self.sniper_logger.error(
                f"Contract analysis failed for {token_info.address}: {e}",
                extra={
                    'token_address': token_info.address,
                    'event_type': 'contract_analysis_error',
                    'error': str(e)
                }
            )
            return False
    
    async def _execute_snipe_simulation(self, token_info: TokenInfo):
        """Simulate trade execution (DO NOT USE FOR REAL TRADING)"""
        
        # This is just a simulation - in real usage you'd:
        # 1. Calculate optimal trade size
        # 2. Build transaction with proper gas settings
        # 3. Sign and send transaction
        # 4. Monitor for confirmation
        
        trade_amount_bnb = 0.1  # Example: 0.1 BNB
        
        self.sniper_logger.info(
            f"SIMULATION: Would snipe {token_info.symbol} with {trade_amount_bnb} BNB",
            extra={
                'token_address': token_info.address,
                'token_symbol': token_info.symbol,
                'trade_amount_bnb': trade_amount_bnb,
                'pair_address': token_info.pair_address,
                'event_type': 'snipe_simulation'
            }
        )
        
        print(f"🎯 SNIPE SIMULATION: {token_info.symbol} ({token_info.address})")
        print(f"   Liquidity: {token_info.liquidity_amount / 10**18:.4f} BNB")
        print(f"   Pair: {token_info.pair_address}")
        print(f"   Creator: {token_info.creator_address}")
        print(f"   Block: {token_info.block_number}")
        print(f"   ⚠️  THIS IS A SIMULATION - NO REAL TRADE EXECUTED")
        print("-" * 60)


async def main():
    """Main function"""
    print("🚀 Starting Example Crypto Sniper Bot")
    print("⚠️  This is for demonstration only - no real trades will be executed!")
    print("="*70)
    
    # Initialize the custom sniper
    sniper = ExampleSniper()
    
    try:
        # Start monitoring
        await sniper.start()
        
    except KeyboardInterrupt:
        print("\n\n🛑 Shutting down sniper bot...")
        await sniper.stop()
        print("✓ Sniper bot stopped")
        
    except Exception as e:
        print(f"\n❌ Sniper bot error: {e}")
        await sniper.stop()


if __name__ == "__main__":
    # Add some startup information
    print("BSC Event Monitor - Example Sniper Bot")
    print("=====================================")
    print("Monitoring: PancakeSwap V2 Factory")
    print("Filter: WBNB pairs only")
    print("Mode: SIMULATION (no real trades)")
    print()
    print("Press Ctrl+C to stop...")
    print()
    
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\nExiting...")
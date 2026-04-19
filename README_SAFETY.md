# BSC Token Safety Scanner

A comprehensive safety analysis module for BSC/PancakeSwap tokens designed for cryptocurrency sniper bots.

## Features

- 🍯 **Honeypot Detection** - Simulates buy+sell transactions and detects transfer restrictions
- 💧 **Liquidity Analysis** - Checks liquidity amount and lock status across major platforms  
- 📜 **Contract Analysis** - Verifies contracts and detects red flag functions
- 👥 **Holder Distribution** - Analyzes token holder concentration
- 🎯 **Weighted Scoring** - Comprehensive 0-100 safety score with configurable weights

## Installation

```bash
pip install web3 aiohttp
```

## Quick Start

```python
import asyncio
from safety import SafetyScanner

async def analyze_token():
    token_address = "0x..."  # BSC token address
    
    async with SafetyScanner() as scanner:
        result = await scanner.calculate_safety_score(token_address)
        
        print(f"Safety Score: {result['total_score']}/100")
        print(f"Is Safe: {result['is_safe']}")
        print(f"Risk Level: {result['risk_level']}")

asyncio.run(analyze_token())
```

## Safety Checks

### 1. Honeypot Detection (`check_honeypot`)
- Checks if token allows selling via GoPlus API
- Detects high sell taxes (>10%)
- Identifies transfer restrictions and blacklist functions
- **Score: 25 points** for no honeypot detection

### 2. Liquidity Analysis (`check_liquidity`)
- Calculates total liquidity in USD
- Checks if liquidity is locked on major platforms:
  - Unicrypt
  - PinkSale  
  - Team.Finance
  - DxSale
- **Score: 15 points** for adequate liquidity (>$5K)
- **Score: 20 points** for locked liquidity (>50%)

### 3. Contract Analysis (`check_contract`)
- Verifies contract on BSCScan
- Detects dangerous functions:
  - `mint()` - Can create new tokens
  - `pause()` - Can halt trading
  - `blacklist()` - Can block addresses
  - `setTax()` - Can change fees
- Checks if ownership is renounced
- **Score: 15 points** for verified contract
- **Score: 10 points** for renounced ownership
- **Score: 5 points** for no red flag functions

### 4. Holder Distribution (`check_holders`)
- Analyzes top holder concentration via GoPlus API
- Excludes burn/dead addresses
- Flags tokens with >50% held by single address
- **Score: 10 points** for healthy distribution

## Scoring System

Total score: **100 points maximum**

| Check | Points | Description |
|-------|--------|-------------|
| Contract Verified | 15 | Contract source code verified on BSCScan |
| No Honeypot | 25 | Token allows selling without restrictions |
| Adequate Liquidity | 15 | Liquidity pool has >$5,000 |
| Liquidity Locked | 20 | LP tokens locked on major platforms |
| Owner Renounced | 10 | Contract ownership renounced |
| Holder Distribution | 10 | No single holder >50% (excluding burns) |
| No Red Flags | 5 | No dangerous contract functions |

### Risk Levels

- **90-100**: VERY_LOW risk ✅
- **70-89**: LOW risk ✅ 
- **50-69**: MEDIUM risk ⚠️
- **30-49**: HIGH risk ❌
- **0-29**: VERY_HIGH risk 🚨

## API Integration

### GoPlus Security API
- **Free API** for token security analysis
- Endpoint: `https://api.gopluslabs.ai/api/v1/token_security/56`
- Provides honeypot detection, holder data, and tax information

### BSCScan API  
- **Free API** for contract verification
- Endpoint: `https://api.bscscan.com/api`
- No API key required for basic contract verification

## Configuration

```python
class BSCConfig:
    # Network
    RPC_URL = "https://bsc-dataseed.binance.org/"
    CHAIN_ID = 56
    
    # DEX Addresses
    PANCAKESWAP_ROUTER = "0x10ED43C718714eb63d5aA57B78B54704E256024E"
    WBNB = "0xbb4CdB9CBd36B01bD1cBaEBF2De08d9173bc095c"
    
    # Lock Platforms
    LOCK_PLATFORMS = {
        'unicrypt': '0x663A5C229c09b049E36dCc11a9B0d4a8Eb9db214',
        'pinksale': '0x7ee058420e5937496F5a2096f04caA7721cF70cc',
        # ... more platforms
    }
    
    # Safety Thresholds
    MIN_LIQUIDITY_USD = 5000
    MAX_TOP_HOLDER_PERCENT = 50
    SAFETY_SCORE_THRESHOLD = 70
```

## Individual Check Methods

```python
async with SafetyScanner() as scanner:
    # Individual checks
    honeypot = await scanner.check_honeypot(token_address)
    liquidity = await scanner.check_liquidity(pair_address) 
    contract = await scanner.check_contract(token_address)
    holders = await scanner.check_holders(token_address)
    
    # Comprehensive analysis
    result = await scanner.calculate_safety_score(token_address)
```

## Error Handling

The scanner implements robust error handling:
- If any individual check fails, it assigns 0 points but continues with other checks
- Network timeouts are handled gracefully
- API failures fall back to alternative methods where possible
- All errors are logged for debugging

## Testing

Run the test script to see the scanner in action:

```bash
python test_safety.py
```

## Integration with Sniper Bot

```python
from safety import SafetyScanner

class SniperBot:
    def __init__(self):
        self.scanner = SafetyScanner()
    
    async def should_trade_token(self, token_address: str) -> bool:
        """Check if token is safe to trade"""
        async with self.scanner as scanner:
            result = await scanner.calculate_safety_score(token_address)
            
            # Custom safety criteria
            is_safe = (
                result['total_score'] >= 70 and
                not result.get('details', {}).get('honeypot', {}).get('is_honeypot', False) and
                result.get('details', {}).get('liquidity', {}).get('total_liquidity_usd', 0) > 10000
            )
            
            if not is_safe:
                logger.warning(f"Token {token_address} failed safety check: {result['warnings']}")
            
            return is_safe
```

## Performance

- **Average analysis time**: 2-5 seconds per token
- **Concurrent analysis**: Supports multiple tokens simultaneously  
- **Rate limiting**: Respects API rate limits automatically
- **Caching**: Can be extended with Redis caching for faster repeated checks

## Limitations

1. **Transaction Simulation**: Currently uses API data only. For full honeypot simulation, a funded wallet private key is needed.

2. **Historical Data**: Does not analyze price/volume history for slow rug detection.

3. **Advanced Contracts**: Some complex proxy contracts may not be fully analyzed.

## Future Enhancements

- [ ] Full transaction simulation with funded test wallet
- [ ] Historical price/volume analysis  
- [ ] Machine learning risk scoring
- [ ] Real-time monitoring and alerts
- [ ] Support for additional DEXes (Uniswap, others)
- [ ] Gas optimization analysis

## Security Notes

- Never store private keys in code
- Use environment variables for sensitive configuration
- Be aware of API rate limits
- Always test with small amounts first

## License

MIT License - Use at your own risk. Cryptocurrency trading involves significant financial risk.
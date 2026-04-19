# crypto-sniper

**Real-time token-launch monitor for Binance Smart Chain.** Async Python,
WebSocket + polling hybrid, multi-RPC failover, WBNB pair filtering, and a
weighted safety scanner (honeypot / liquidity / holder distribution / contract
analysis).

> ⚠️ **Monitoring only — never auto-trades.** This repo is a detection and
> analysis pipeline. There is no execution path to a wallet in the default
> flow. `executor.py` is a stub; wire it up yourself, at your own risk, with
> your own safety layer. Don't blindly YOLO tokens because a bot saw them.

## What it does

1. Subscribes to PancakeSwap V2 factory logs over WebSocket (and polls as a
   backup every 3 s) — catches new pair creation in 1–3 s.
2. Filters to WBNB-paired tokens, fetches name / symbol / decimals / supply /
   liquidity / creator.
3. Runs a multi-layer safety scan (see `safety.py` / `README_SAFETY.md`) with
   a configurable weighted score.
4. Pushes results to an async event queue — downstream code decides what to
   do with them.

## Features

- **🔥 Real-time Monitoring**: WebSocket + polling hybrid approach for maximum reliability
- **⚡ Multi-RPC Failover**: Automatic failover between multiple BSC RPC endpoints
- **🎯 WBNB Pair Filtering**: Only monitors tokens paired with WBNB
- **📊 Token Analysis**: Fetches token metadata, liquidity amounts, and creator addresses
- **🔄 Event Queue**: Async queue for downstream processing
- **📝 Structured Logging**: JSON-formatted logs with all relevant data
- **🛡️ Error Handling**: Comprehensive error handling and reconnection logic

## Installation

1. Create and activate virtual environment:
```bash
python3 -m venv venv
source venv/bin/activate
```

2. Install dependencies:
```bash
pip install -r requirements.txt
```

## Usage

### Standalone Mode
```bash
python monitor.py
```

### Import as Module
```python
import asyncio
from monitor import MonitorService

async def main():
    monitor = MonitorService()
    
    # Start monitoring (runs indefinitely)
    await monitor.start()

if __name__ == "__main__":
    asyncio.run(main())
```

### Custom Event Processing
```python
import asyncio
from monitor import MonitorService, TokenInfo

class CustomSniper(MonitorService):
    async def _process_token_for_trading(self, token_info: TokenInfo):
        # Your custom trading logic here
        print(f"New token detected: {token_info.symbol}")
        
        # Example: Basic safety checks
        if token_info.liquidity_amount > 1000000000000000:  # > 0.001 BNB
            print(f"Sufficient liquidity: {token_info.liquidity_amount}")
            # Execute trading logic here

async def main():
    sniper = CustomSniper()
    await sniper.start()

asyncio.run(main())
```

## Configuration

### RPC Endpoints
The monitor automatically cycles through these BSC RPC endpoints:
- https://bsc-dataseed1.binance.org/
- https://bsc-dataseed2.binance.org/
- https://bsc-dataseed3.binance.org/
- https://bsc-dataseed4.binance.org/
- https://bsc-dataseed1.defibit.io/
- https://bsc-dataseed2.defibit.io/
- And more...

### Contract Addresses
- **PancakeSwap V2 Factory**: `0xcA143Ce32Fe78f1f7019d7d551a6402fC5350c73`
- **WBNB**: `0xbb4CdB9CBd36B01bD1cBaEBF2De08d9173bc095c`

## Data Structures

### TokenInfo
```python
@dataclass
class TokenInfo:
    address: str           # Token contract address
    symbol: str           # Token symbol (e.g., "DOGE")
    name: str             # Token name (e.g., "DogeCoin")
    decimals: int         # Token decimals (usually 18)
    total_supply: int     # Total token supply
    pair_address: str     # PancakeSwap pair address
    liquidity_amount: int # Initial WBNB liquidity amount
    creator_address: str  # Address that created the pair
    block_number: int     # Block number of detection
    transaction_hash: str # Transaction hash
    detected_at: datetime # UTC timestamp of detection
```

## Monitoring Strategy

1. **WebSocket Primary**: Subscribes to PancakeSwap factory logs for real-time events
2. **Polling Backup**: Polls recent blocks every 3 seconds as backup
3. **Event Processing**: Filters WBNB pairs and fetches detailed token information
4. **Queue System**: Pushes detected tokens to async queue for downstream processing

## Performance

- **Detection Speed**: 1-3 seconds from pair creation
- **Throughput**: Handles 100+ events per second
- **Reliability**: Automatic failover and reconnection
- **Memory**: Low memory footprint with efficient async processing

## Logging

All events are logged in structured JSON format:

```json
{
  "timestamp": "2026-02-24T14:35:26.765925+00:00",
  "level": "INFO",
  "logger": "monitor",
  "message": "Token event: new_pair_detected",
  "event_type": "new_pair_detected",
  "token_address": "0x1234...",
  "token_symbol": "NEWTOKEN",
  "pair_address": "0x5678...",
  "liquidity_amount": 1000000000000000,
  "block_number": 12345678
}
```

## Testing

Run basic functionality test:
```bash
python simple_test.py
```

Run comprehensive tests:
```bash
python test_monitor.py
```

## Architecture

```
┌─────────────────┐    ┌──────────────────┐    ┌─────────────────┐
│   WebSocket     │───▶│   MonitorService │───▶│   Event Queue   │
│   Connection    │    │                  │    │                 │
└─────────────────┘    │                  │    └─────────────────┘
                       │                  │             │
┌─────────────────┐    │                  │             ▼
│   RPC Polling   │───▶│                  │    ┌─────────────────┐
│   Backup        │    └──────────────────┘    │ Token Processing│
└─────────────────┘                            │   & Analysis    │
                                               └─────────────────┘
┌─────────────────┐                                     │
│ Multi-RPC Pool  │◄────────────────────────────────────┘
│   Failover      │
└─────────────────┘
```

## Security Notes

⚠️ **This is monitoring code only** - it does NOT execute any trades automatically.

For production trading:
1. Add comprehensive token safety analysis
2. Implement MEV protection
3. Use private mempools
4. Add slippage protection
5. Implement position sizing logic

## Contributing

1. Fork the repository
2. Create a feature branch
3. Add tests for new functionality
4. Submit a pull request

## License

MIT License - see LICENSE file for details
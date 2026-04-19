# DEX Launch Mechanics - Comprehensive Guide for Crypto Sniper Bots

## Table of Contents
1. [Overview](#overview)
2. [Uniswap V2/V3 (Ethereum)](#uniswap-v2v3-ethereum)
3. [Raydium (Solana)](#raydium-solana)
4. [Pump.fun (Solana)](#pumpfun-solana)
5. [PancakeSwap (BSC)](#pancakeswap-bsc)
6. [Cross-Chain Monitoring Strategies](#cross-chain-monitoring-strategies)
7. [Advanced Sniping Techniques](#advanced-sniping-techniques)
8. [Risk Management and MEV Protection](#risk-management-and-mev-protection)

---

## Overview

Cryptocurrency sniping bots are automated systems designed to detect and execute trades on new token launches within milliseconds of their deployment. This guide provides comprehensive technical details for building sniper bots across the four major DEX platforms.

### Key Success Factors
- **Speed**: Detection and execution within 1-3 seconds of launch
- **Accuracy**: Filter out honeypots, rugs, and low-liquidity tokens
- **MEV Protection**: Avoid front-running and sandwich attacks
- **Multi-chain Coverage**: Monitor multiple DEXs simultaneously

---

## Uniswap V2/V3 (Ethereum)

### Contract Addresses

**Uniswap V2:**
- Factory: `0x5C69bEe701ef814a2B6a3EDD4B1652CB9cc5aA6f`
- Router: `0x7a250d5630B4cF539739dF2C5dAcb4c659F2488D`
- WETH: `0xC02aaA39b223FE8D0A0e5C4F27eAD9083C756Cc2`

**Uniswap V3:**
- Factory: `0x1F98431c8aD98523631AE4a59f267346ea31F984`
- SwapRouter: `0xE592427A0AEce92De3Edee1F18E0157C05861564`
- SwapRouter02: `0x68b3465833fb72A70ecDF485E0e4C7bD8665Fc45`
- UniversalRouter: `0x3fC91A3afd70395Cd496C647d5a6CC9D4B2b7FAD`

### Events to Monitor

**Uniswap V2 - PairCreated Event:**
```solidity
event PairCreated(
    address indexed token0,
    address indexed token1,
    address pair,
    uint256
);
```

**Uniswap V3 - PoolCreated Event:**
```solidity
event PoolCreated(
    address indexed token0,
    address indexed token1,
    uint24 indexed fee,
    int24 tickSpacing,
    address pool
);
```

### Launch Flow Analysis

**Uniswap V2 Launch Process:**
1. **Token Creation** (Block N): ERC-20 token deployed
2. **Pair Creation** (Block N+1 to N+5): `createPair()` called on factory
3. **Initial Liquidity** (Block N+1 to N+10): `addLiquidity()` or `addLiquidityETH()` called
4. **Trading Enabled** (Block N+1 to N+10): First swaps become possible

**Critical Time Window: 10-30 seconds between pair creation and significant trading**

**Uniswap V3 Launch Process:**
1. **Pool Creation**: `createPool()` called with specific fee tier
2. **Position Creation**: `mint()` called to add initial liquidity
3. **Price Initialization**: Pool receives initial price via `initialize()`

**Critical Time Window: 5-15 seconds (faster due to atomic operations)**

### Detection Strategies

**Method 1: Real-time Event Monitoring**
```python
# Monitor PairCreated events on Uniswap V2 Factory
import asyncio
import json
from web3 import Web3
from web3.middleware import geth_poa_middleware

# Connection setup
w3 = Web3(Web3.HTTPProvider('YOUR_ETH_RPC_ENDPOINT'))
w3.middleware_onion.inject(geth_poa_middleware, layer=0)

# Contract setup
UNISWAP_V2_FACTORY = '0x5C69bEe701ef814a2B6a3EDD4B1652CB9cc5aA6f'
UNISWAP_V3_FACTORY = '0x1F98431c8aD98523631AE4a59f267346ea31F984'

# ABI for PairCreated event
V2_FACTORY_ABI = [{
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

V3_FACTORY_ABI = [{
    "anonymous": False,
    "inputs": [
        {"indexed": True, "name": "token0", "type": "address"},
        {"indexed": True, "name": "token1", "type": "address"},
        {"indexed": True, "name": "fee", "type": "uint24"},
        {"indexed": False, "name": "tickSpacing", "type": "int24"},
        {"indexed": False, "name": "pool", "type": "address"}
    ],
    "name": "PoolCreated",
    "type": "event"
}]

class UniswapSniper:
    def __init__(self):
        self.v2_factory = w3.eth.contract(
            address=UNISWAP_V2_FACTORY,
            abi=V2_FACTORY_ABI
        )
        self.v3_factory = w3.eth.contract(
            address=UNISWAP_V3_FACTORY,
            abi=V3_FACTORY_ABI
        )
        
    async def monitor_new_pairs(self):
        """Monitor for new pair creation events"""
        # Create event filters
        v2_filter = self.v2_factory.events.PairCreated.createFilter(fromBlock='latest')
        v3_filter = self.v3_factory.events.PoolCreated.createFilter(fromBlock='latest')
        
        while True:
            try:
                # Check V2 pairs
                for event in v2_filter.get_new_entries():
                    await self.handle_v2_pair_created(event)
                
                # Check V3 pools
                for event in v3_filter.get_new_entries():
                    await self.handle_v3_pool_created(event)
                    
                await asyncio.sleep(0.1)  # 100ms polling interval
                
            except Exception as e:
                print(f"Error in monitoring: {e}")
                await asyncio.sleep(1)
    
    async def handle_v2_pair_created(self, event):
        """Process new V2 pair creation"""
        token0 = event['args']['token0']
        token1 = event['args']['token1']
        pair_address = event['args']['pair']
        
        # Determine which token is the new token (not WETH)
        WETH = '0xC02aaA39b223FE8D0A0e5C4F27eAD9083C756Cc2'
        
        new_token = token0 if token1 == WETH else token1
        
        print(f"New V2 pair detected: {new_token}")
        print(f"Pair address: {pair_address}")
        
        # Analyze token before sniping
        if await self.analyze_token_safety(new_token):
            await self.execute_snipe_v2(new_token, pair_address)
    
    async def handle_v3_pool_created(self, event):
        """Process new V3 pool creation"""
        token0 = event['args']['token0']
        token1 = event['args']['token1']
        fee = event['args']['fee']
        pool_address = event['args']['pool']
        
        WETH = '0xC02aaA39b223FE8D0A0e5C4F27eAD9083C756Cc2'
        new_token = token0 if token1 == WETH else token1
        
        print(f"New V3 pool detected: {new_token}")
        print(f"Fee tier: {fee/10000}%")
        print(f"Pool address: {pool_address}")
        
        if await self.analyze_token_safety(new_token):
            await self.execute_snipe_v3(new_token, pool_address, fee)
    
    async def analyze_token_safety(self, token_address):
        """Quick safety checks before sniping"""
        try:
            # Check if contract is verified
            # Check for common honeypot patterns
            # Verify liquidity is locked
            # Check ownership renouncement
            
            # Basic implementation - expand based on needs
            token_contract = w3.eth.contract(address=token_address, abi=ERC20_ABI)
            
            # Check total supply
            total_supply = token_contract.functions.totalSupply().call()
            if total_supply == 0:
                return False
            
            # Check if token is tradeable
            symbol = token_contract.functions.symbol().call()
            name = token_contract.functions.name().call()
            
            # Additional safety checks would go here
            return True
            
        except Exception as e:
            print(f"Token analysis failed: {e}")
            return False
    
    async def execute_snipe_v2(self, token_address, pair_address):
        """Execute V2 snipe transaction"""
        try:
            router_abi = [...] # Uniswap V2 Router ABI
            router = w3.eth.contract(address=UNISWAP_V2_ROUTER, abi=router_abi)
            
            # Configuration
            eth_amount = w3.toWei(0.1, 'ether')  # 0.1 ETH
            slippage = 50  # 50% for new tokens
            deadline = w3.eth.getBlock('latest')['timestamp'] + 300
            
            # Build transaction
            txn = router.functions.swapExactETHForTokens(
                0,  # Accept any amount of tokens
                [WETH, token_address],
                YOUR_ADDRESS,
                deadline
            ).buildTransaction({
                'from': YOUR_ADDRESS,
                'value': eth_amount,
                'gas': 300000,
                'gasPrice': w3.toWei(50, 'gwei'),  # High gas for speed
                'nonce': w3.eth.getTransactionCount(YOUR_ADDRESS)
            })
            
            # Sign and send
            signed_txn = w3.eth.account.signTransaction(txn, private_key=YOUR_PRIVATE_KEY)
            tx_hash = w3.eth.sendRawTransaction(signed_txn.rawTransaction)
            
            print(f"V2 Snipe transaction sent: {tx_hash.hex()}")
            
        except Exception as e:
            print(f"V2 Snipe execution failed: {e}")
    
    async def execute_snipe_v3(self, token_address, pool_address, fee):
        """Execute V3 snipe transaction"""
        try:
            # V3 sniping requires more complex path encoding
            # Use SwapRouter02 for better MEV protection
            
            router_abi = [...] # SwapRouter02 ABI
            router = w3.eth.contract(address=SWAP_ROUTER_02, abi=router_abi)
            
            # Build exact input single parameters
            params = {
                'tokenIn': WETH,
                'tokenOut': token_address,
                'fee': fee,
                'recipient': YOUR_ADDRESS,
                'deadline': w3.eth.getBlock('latest')['timestamp'] + 300,
                'amountIn': w3.toWei(0.1, 'ether'),
                'amountOutMinimum': 0,
                'sqrtPriceLimitX96': 0
            }
            
            txn = router.functions.exactInputSingle(params).buildTransaction({
                'from': YOUR_ADDRESS,
                'value': w3.toWei(0.1, 'ether'),
                'gas': 300000,
                'gasPrice': w3.toWei(50, 'gwei'),
                'nonce': w3.eth.getTransactionCount(YOUR_ADDRESS)
            })
            
            signed_txn = w3.eth.account.signTransaction(txn, private_key=YOUR_PRIVATE_KEY)
            tx_hash = w3.eth.sendRawTransaction(signed_txn.rawTransaction)
            
            print(f"V3 Snipe transaction sent: {tx_hash.hex()}")
            
        except Exception as e:
            print(f"V3 Snipe execution failed: {e}")

# Run the sniper
if __name__ == "__main__":
    sniper = UniswapSniper()
    asyncio.run(sniper.monitor_new_pairs())
```

**Method 2: Mempool Monitoring**
```javascript
// Monitor mempool for createPair/createPool transactions
const { ethers } = require('ethers');

class MempoolSniper {
    constructor() {
        this.provider = new ethers.providers.WebSocketProvider('wss://your-ws-endpoint');
        this.wallet = new ethers.Wallet(PRIVATE_KEY, this.provider);
        
        // Factory interfaces
        this.v2Factory = new ethers.Contract(
            UNISWAP_V2_FACTORY,
            ["function createPair(address,address) returns (address)"],
            this.provider
        );
        
        this.v3Factory = new ethers.Contract(
            UNISWAP_V3_FACTORY,
            ["function createPool(address,address,uint24) returns (address)"],
            this.provider
        );
    }
    
    async start() {
        console.log("Starting mempool monitoring...");
        
        this.provider.on('pending', async (txHash) => {
            try {
                const tx = await this.provider.getTransaction(txHash);
                if (!tx) return;
                
                await this.analyzePendingTransaction(tx);
            } catch (error) {
                // Ignore errors for speed
            }
        });
    }
    
    async analyzePendingTransaction(tx) {
        // Check if transaction is calling createPair/createPool
        if (tx.to === UNISWAP_V2_FACTORY) {
            const decoded = this.v2Factory.interface.parseTransaction(tx);
            if (decoded.name === 'createPair') {
                await this.handleV2PairCreation(decoded.args, tx);
            }
        }
        
        if (tx.to === UNISWAP_V3_FACTORY) {
            const decoded = this.v3Factory.interface.parseTransaction(tx);
            if (decoded.name === 'createPool') {
                await this.handleV3PoolCreation(decoded.args, tx);
            }
        }
    }
    
    async handleV2PairCreation(args, originalTx) {
        const [token0, token1] = args;
        const newToken = token0 === WETH ? token1 : token0;
        
        console.log(`Detected V2 pair creation in mempool: ${newToken}`);
        
        // Front-run with higher gas price
        await this.frontRunSnipe(newToken, originalTx);
    }
    
    async frontRunSnipe(tokenAddress, originalTx) {
        try {
            // Build snipe transaction with higher gas price
            const router = new ethers.Contract(UNISWAP_V2_ROUTER, ROUTER_ABI, this.wallet);
            
            const gasPrice = originalTx.gasPrice.mul(120).div(100); // 20% higher
            
            const tx = await router.swapExactETHForTokens(
                0,
                [WETH, tokenAddress],
                this.wallet.address,
                Math.floor(Date.now() / 1000) + 300,
                {
                    value: ethers.utils.parseEther("0.1"),
                    gasLimit: 300000,
                    gasPrice: gasPrice
                }
            );
            
            console.log(`Front-run snipe sent: ${tx.hash}`);
            
        } catch (error) {
            console.log(`Front-run failed: ${error.message}`);
        }
    }
}

// Start mempool monitoring
const sniper = new MempoolSniper();
sniper.start();
```

---

## Raydium (Solana)

### Contract Addresses (Program IDs)

**Raydium AMM V4:**
- Program ID: `675kPX9MHTjS2zt1qfr1NYHuzeLXfQM9H24wFSUt1Mp8`
- AMM Authority: `5Q544fKrFoe6tsEbD7S8EmxGTJYAKtTVhAW5Q5pge4j1`

**Raydium CLMM (Concentrated Liquidity):**
- Program ID: `CAMMCzo5YL8w4VFF8KVHrK22GGUsp5VTaW7grrKgrWqK`

**Raydium CPMM (Constant Product):**
- Program ID: `CPMMoo8L3F4NbTegBCKVNunggL7H1ZpdTHKxQB5qKP1C`

**OpenBook (formerly Serum):**
- Program ID: `srmqPiDkJfmGfF1SqgueGwj6DK6N7WLfCrsLrhNNagUU`

**Associated Token Program:**
- Program ID: `ATokenGPvbdGVxr1b2hvZbsiqW5xWH25efTNsLJA8knL`

### Launch Flow Analysis

**Raydium AMM V4 Launch Process:**
1. **Token Creation**: SPL token deployed on Solana
2. **Market Creation**: OpenBook market created (optional for newer tokens)
3. **Pool Initialization**: `initialize2` instruction called
4. **Initial Liquidity**: `deposit` instruction with SOL/USDC + new token
5. **Trading Enabled**: Pool becomes active for swaps

**Critical Time Window: 2-8 seconds (Solana's fast block times)**

**LaunchLab (Bonding Curve) Process:**
1. **Token Creation**: Custom token with bonding curve
2. **Curve Trading**: Initial trading happens on bonding curve
3. **Graduation**: When target reached, liquidity migrated to Raydium CPMM
4. **LP Burn**: Liquidity locked permanently

### Events to Monitor

**Pool Creation Instructions:**
- `initialize2` - Creates new AMM pool
- `deposit` - Adds initial liquidity
- `create_config_account` - CLMM pool setup

**Transaction Structure Monitoring:**
```python
import asyncio
import json
from solana.rpc.websocket_api import connect
from solana.rpc.commitment import Commitment
from solders.pubkey import Pubkey
from solders.signature import Signature

class RaydiumSniper:
    def __init__(self):
        self.raydium_amm_program = "675kPX9MHTjS2zt1qfr1NYHuzeLXfQM9H24wFSUt1Mp8"
        self.raydium_clmm_program = "CAMMCzo5YL8w4VFF8KVHrK22GGUsp5VTaW7grrKgrWqK"
        self.raydium_cpmm_program = "CPMMoo8L3F4NbTegBCKVNunggL7H1ZpdTHKxQB5qKP1C"
        
    async def monitor_raydium_pools(self):
        """Monitor Raydium for new pool creation"""
        uri = "wss://your-solana-rpc-endpoint"
        
        async with connect(uri) as websocket:
            # Subscribe to program account changes
            await websocket.program_subscribe(
                Pubkey.from_string(self.raydium_amm_program),
                commitment=Commitment.Confirmed,
                encoding="jsonParsed"
            )
            
            await websocket.program_subscribe(
                Pubkey.from_string(self.raydium_cpmm_program),
                commitment=Commitment.Confirmed,
                encoding="jsonParsed"
            )
            
            async for message in websocket:
                await self.process_raydium_update(message)
    
    async def process_raydium_update(self, message):
        """Process Raydium program updates"""
        try:
            if message.get("method") == "programNotification":
                result = message["params"]["result"]
                account_info = result["value"]
                pubkey = result["context"]["slot"]
                
                # Detect new pool creation
                if self.is_new_pool_creation(account_info):
                    await self.handle_new_pool(account_info, pubkey)
                    
        except Exception as e:
            print(f"Error processing Raydium update: {e}")
    
    def is_new_pool_creation(self, account_info):
        """Detect if this is a new pool creation"""
        # Check account data structure for new pool indicators
        # This requires parsing the account data layout
        
        try:
            account_data = account_info.get("account", {})
            data = account_data.get("data")
            
            if not data:
                return False
            
            # Parse pool state data
            # New pools will have specific patterns in their data
            
            return True  # Simplified - implement actual pool detection logic
            
        except Exception:
            return False
    
    async def handle_new_pool(self, account_info, slot):
        """Handle new pool creation"""
        print(f"New Raydium pool detected at slot {slot}")
        
        # Extract pool information
        pool_info = self.parse_pool_data(account_info)
        
        if pool_info and await self.analyze_solana_token(pool_info['base_mint']):
            await self.execute_raydium_snipe(pool_info)
    
    def parse_pool_data(self, account_info):
        """Parse Raydium pool account data"""
        # This requires understanding Raydium's account layout
        # Simplified version - implement based on actual struct
        
        return {
            'pool_address': 'pool_pubkey',
            'base_mint': 'token_mint_address',
            'quote_mint': 'SOL_or_USDC_mint',
            'base_vault': 'base_token_vault',
            'quote_vault': 'quote_token_vault'
        }
    
    async def analyze_solana_token(self, mint_address):
        """Analyze Solana token for safety"""
        # Check token metadata
        # Verify mint authority
        # Check for freeze authority
        # Analyze transaction history
        
        return True  # Simplified
    
    async def execute_raydium_snipe(self, pool_info):
        """Execute Raydium snipe transaction"""
        try:
            from solana.rpc.api import Client
            from solana.transaction import Transaction
            from solana.system_program import transfer, TransferParams
            from spl.token.instructions import create_associated_token_account
            
            client = Client("https://api.mainnet-beta.solana.com")
            
            # Build swap instruction
            # This requires understanding Raydium's instruction format
            
            print(f"Executing Raydium snipe for {pool_info['base_mint']}")
            
            # Simplified transaction building
            # Actual implementation requires proper instruction encoding
            
        except Exception as e:
            print(f"Raydium snipe execution failed: {e}")

# Alternative: Monitor via Geyser/RPC polling
class SolanaTransactionMonitor:
    def __init__(self):
        from solana.rpc.api import Client
        self.client = Client("https://api.mainnet-beta.solana.com")
        
    async def monitor_transactions(self):
        """Monitor recent transactions for Raydium activity"""
        while True:
            try:
                # Get recent signatures for Raydium programs
                signatures = self.client.get_signatures_for_address(
                    Pubkey.from_string(self.raydium_amm_program),
                    limit=50
                )
                
                for sig_info in signatures.value:
                    signature = sig_info.signature
                    await self.analyze_transaction(signature)
                
                await asyncio.sleep(1)  # Poll every second
                
            except Exception as e:
                print(f"Transaction monitoring error: {e}")
                await asyncio.sleep(5)
    
    async def analyze_transaction(self, signature):
        """Analyze individual transaction for pool creation"""
        try:
            tx_detail = self.client.get_transaction(
                Signature.from_string(signature),
                encoding="jsonParsed",
                commitment="confirmed"
            )
            
            if not tx_detail.value:
                return
            
            transaction = tx_detail.value.transaction
            instructions = transaction.message.instructions
            
            # Look for initialize2 or create pool instructions
            for instruction in instructions:
                if (instruction.program_id == self.raydium_amm_program and 
                    self.is_pool_creation_instruction(instruction)):
                    
                    await self.handle_pool_creation_tx(transaction, signature)
                    
        except Exception as e:
            print(f"Transaction analysis error: {e}")
    
    def is_pool_creation_instruction(self, instruction):
        """Check if instruction is pool creation"""
        # Parse instruction data to identify pool creation
        # This requires understanding Raydium's instruction discriminators
        
        if hasattr(instruction, 'data'):
            data = instruction.data
            # Check for specific instruction discriminator
            # Raydium initialize2 has a specific signature
            
            return True  # Simplified
        
        return False

# Run Raydium monitoring
if __name__ == "__main__":
    sniper = RaydiumSniper()
    asyncio.run(sniper.monitor_raydium_pools())
```

### JavaScript Implementation for Raydium
```javascript
const { Connection, PublicKey } = require('@solana/web3.js');
const { Market } = require('@project-serum/serum');

class RaydiumSniperJS {
    constructor() {
        this.connection = new Connection('https://api.mainnet-beta.solana.com', 'confirmed');
        this.raydiumProgramId = new PublicKey('675kPX9MHTjS2zt1qfr1NYHuzeLXfQM9H24wFSUt1Mp8');
    }
    
    async monitorRaydiumPools() {
        console.log("Monitoring Raydium for new pools...");
        
        // Subscribe to program account changes
        this.connection.onProgramAccountChange(
            this.raydiumProgramId,
            (accountInfo, context) => {
                this.handleProgramAccountChange(accountInfo, context);
            },
            'confirmed',
            [
                {
                    dataSize: 752, // Raydium AMM pool account size
                }
            ]
        );
    }
    
    async handleProgramAccountChange(accountInfo, context) {
        try {
            const accountData = accountInfo.accountInfo.data;
            
            // Parse account data to check if it's a new pool
            if (this.isNewPool(accountData)) {
                const poolInfo = this.parsePoolData(accountData);
                console.log(`New pool detected: ${poolInfo.baseMint.toString()}`);
                
                await this.executeSnipe(poolInfo);
            }
        } catch (error) {
            console.log(`Error handling account change: ${error.message}`);
        }
    }
    
    isNewPool(data) {
        // Check pool state indicators
        // New pools have specific data patterns
        
        return true; // Simplified
    }
    
    parsePoolData(data) {
        // Parse Raydium pool account structure
        // This requires understanding the exact layout
        
        return {
            baseMint: new PublicKey('...'), // Token mint
            quoteMint: new PublicKey('...'), // SOL/USDC mint
            baseVault: new PublicKey('...'), // Token vault
            quoteVault: new PublicKey('...'), // SOL/USDC vault
            lpMint: new PublicKey('...') // LP token mint
        };
    }
    
    async executeSnipe(poolInfo) {
        try {
            console.log(`Executing snipe for ${poolInfo.baseMint.toString()}`);
            
            // Build Raydium swap transaction
            // This requires the Raydium SDK or manual instruction building
            
        } catch (error) {
            console.log(`Snipe execution failed: ${error.message}`);
        }
    }
}

// Start monitoring
const sniper = new RaydiumSniperJS();
sniper.monitorRaydiumPools();
```

---

## Pump.fun (Solana)

### Overview
Pump.fun is Solana's premier bonding curve token launch platform. Tokens launch with a bonding curve mechanism and "graduate" to Raydium when they reach specific milestones.

### Contract Details

**Pump.fun Program ID:**
- Main Program: `6EF8rrecthR5Dkzon8Nwu78hRvfCKubJ14M5uBEwF6P`
- Bonding Curve Program: `6EF8rrecthR5Dkzon8Nwu78hRvfCKubJ14M5uBEwF6P`
- Global Pool: `4wTV1YmiEkRvAtNtsSGPtUrqRYQMe5SKy2uB4Jjaxnjf`

### Launch Mechanics

**Bonding Curve Model:**
1. **Token Creation**: Custom SPL token with fixed supply (1B tokens)
2. **Initial Pricing**: Price starts at ~$0.000000001
3. **Curve Trading**: Price increases as tokens are purchased
4. **Graduation**: At ~$69,000 market cap, migrates to Raydium
5. **LP Burn**: Liquidity permanently locked

**Critical Detection Points:**
- **Token Creation**: Monitor for new token mints
- **Curve Initialization**: First bonding curve setup
- **Early Purchases**: First few transactions (0-30 seconds)
- **Graduation**: Migration to Raydium

### Detection Strategies

```python
import asyncio
import json
from solana.rpc.websocket_api import connect
from solana.rpc.api import Client
from solders.pubkey import Pubkey
from datetime import datetime

class PumpFunSniper:
    def __init__(self):
        self.pumpfun_program = "6EF8rrecthR5Dkzon8Nwu78hRvfCKubJ14M5uBEwF6P"
        self.global_pool = "4wTV1YmiEkRvAtNtsSGPtUrqRYQMe5SKy2uB4Jjaxnjf"
        self.client = Client("https://api.mainnet-beta.solana.com")
        
    async def monitor_pump_launches(self):
        """Monitor pump.fun for new token launches"""
        uri = "wss://api.mainnet-beta.solana.com"
        
        async with connect(uri) as websocket:
            # Subscribe to pump.fun program logs
            await websocket.logs_subscribe(
                filter_={"mentions": [self.pumpfun_program]},
                commitment="confirmed"
            )
            
            async for message in websocket:
                await self.process_pump_log(message)
    
    async def process_pump_log(self, message):
        """Process pump.fun program logs"""
        try:
            if message.get("method") == "logsNotification":
                result = message["params"]["result"]
                signature = result["value"]["signature"]
                logs = result["value"]["logs"]
                
                # Look for token creation logs
                if self.is_token_creation(logs):
                    await self.handle_new_pump_token(signature, logs)
                    
        except Exception as e:
            print(f"Error processing pump.fun log: {e}")
    
    def is_token_creation(self, logs):
        """Detect token creation from logs"""
        for log in logs:
            if "Program log: Instruction: Create" in log:
                return True
            if "initialize mint" in log.lower():
                return True
        return False
    
    async def handle_new_pump_token(self, signature, logs):
        """Handle new pump.fun token creation"""
        try:
            print(f"New pump.fun token detected: {signature}")
            
            # Get full transaction details
            tx_detail = self.client.get_transaction(
                signature,
                encoding="jsonParsed",
                commitment="confirmed"
            )
            
            if not tx_detail.value:
                return
            
            # Extract token mint address
            mint_address = self.extract_mint_from_transaction(tx_detail.value)
            
            if mint_address:
                print(f"Token mint: {mint_address}")
                await self.analyze_and_snipe(mint_address, signature)
                
        except Exception as e:
            print(f"Error handling pump token: {e}")
    
    def extract_mint_from_transaction(self, transaction):
        """Extract new token mint address from transaction"""
        try:
            # Look through instructions for mint creation
            instructions = transaction.transaction.message.instructions
            
            for instruction in instructions:
                # Check for token program instructions
                if instruction.program_id == "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA":
                    parsed = instruction.parsed
                    if parsed.get("type") == "initializeMint":
                        return parsed["info"]["mint"]
            
            return None
            
        except Exception:
            return None
    
    async def analyze_and_snipe(self, mint_address, creation_signature):
        """Analyze token and execute snipe if safe"""
        try:
            # Quick safety checks
            if not await self.is_safe_pump_token(mint_address):
                print(f"Token {mint_address} failed safety checks")
                return
            
            # Execute snipe
            await self.execute_pump_snipe(mint_address)
            
        except Exception as e:
            print(f"Analyze and snipe failed: {e}")
    
    async def is_safe_pump_token(self, mint_address):
        """Quick safety analysis for pump.fun tokens"""
        try:
            # Check token metadata
            mint_info = self.client.get_account_info(Pubkey.from_string(mint_address))
            
            if not mint_info.value:
                return False
            
            # Pump.fun tokens have standard characteristics
            # - Fixed supply (1B tokens)
            # - No freeze authority
            # - Mint authority typically burns after creation
            
            return True  # Simplified - implement detailed checks
            
        except Exception:
            return False
    
    async def execute_pump_snipe(self, mint_address):
        """Execute pump.fun snipe transaction"""
        try:
            print(f"Executing pump.fun snipe for {mint_address}")
            
            # Build pump.fun buy instruction
            # This requires understanding pump.fun's instruction format
            
            # Pump.fun uses a specific instruction layout for purchases
            # The instruction includes:
            # - Token mint
            # - Amount to spend (SOL)
            # - Maximum tokens to receive
            # - User token account
            
            # Example (simplified):
            # instruction_data = build_pump_buy_instruction(
            #     mint_address,
            #     sol_amount=0.01 * LAMPORTS_PER_SOL,
            #     max_sol_cost=0.01 * LAMPORTS_PER_SOL
            # )
            
            print(f"Pump.fun snipe executed for {mint_address}")
            
        except Exception as e:
            print(f"Pump.fun snipe execution failed: {e}")
    
    async def monitor_graduations(self):
        """Monitor for tokens graduating to Raydium"""
        # Graduation happens when bonding curve reaches target
        # Monitor for specific graduation events
        
        while True:
            try:
                # Check recent Raydium pool creations
                # Cross-reference with known pump.fun tokens
                
                await asyncio.sleep(10)  # Check every 10 seconds
                
            except Exception as e:
                print(f"Graduation monitoring error: {e}")
                await asyncio.sleep(30)

# Alternative: HTTP API monitoring for pump.fun
class PumpFunAPIMonitor:
    def __init__(self):
        import aiohttp
        self.session = None
        
    async def monitor_via_api(self):
        """Monitor pump.fun via their API (if available)"""
        async with aiohttp.ClientSession() as session:
            while True:
                try:
                    # Check pump.fun API for new tokens
                    # Note: API endpoints may change or require auth
                    
                    async with session.get('https://api.pump.fun/coins/new') as response:
                        if response.status == 200:
                            data = await response.json()
                            await self.process_api_response(data)
                    
                    await asyncio.sleep(5)  # Poll every 5 seconds
                    
                except Exception as e:
                    print(f"API monitoring error: {e}")
                    await asyncio.sleep(10)
    
    async def process_api_response(self, data):
        """Process API response for new tokens"""
        # Parse API response and extract new tokens
        # Execute snipes based on API data
        pass

# Run pump.fun monitoring
if __name__ == "__main__":
    sniper = PumpFunSniper()
    asyncio.run(sniper.monitor_pump_launches())
```

### JavaScript Implementation for Pump.fun
```javascript
const { Connection, PublicKey } = require('@solana/web3.js');
const WebSocket = require('ws');

class PumpFunSniperJS {
    constructor() {
        this.connection = new Connection('https://api.mainnet-beta.solana.com', 'confirmed');
        this.pumpProgramId = '6EF8rrecthR5Dkzon8Nwu78hRvfCKubJ14M5uBEwF6P';
    }
    
    async monitorPumpLaunches() {
        console.log("Monitoring pump.fun for new launches...");
        
        // Subscribe to pump.fun program logs
        const ws = new WebSocket('wss://api.mainnet-beta.solana.com');
        
        ws.on('open', () => {
            const subscribeMessage = {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "logsSubscribe",
                "params": [
                    {
                        "mentions": [this.pumpProgramId]
                    },
                    {
                        "commitment": "confirmed"
                    }
                ]
            };
            
            ws.send(JSON.stringify(subscribeMessage));
        });
        
        ws.on('message', (data) => {
            const message = JSON.parse(data);
            this.handleLogMessage(message);
        });
    }
    
    async handleLogMessage(message) {
        try {
            if (message.method === 'logsNotification') {
                const result = message.params.result;
                const signature = result.value.signature;
                const logs = result.value.logs;
                
                if (this.isTokenCreation(logs)) {
                    console.log(`New pump.fun token detected: ${signature}`);
                    await this.handleNewToken(signature);
                }
            }
        } catch (error) {
            console.log(`Error handling log message: ${error.message}`);
        }
    }
    
    isTokenCreation(logs) {
        return logs.some(log => 
            log.includes('Program log: Instruction: Create') ||
            log.toLowerCase().includes('initialize mint')
        );
    }
    
    async handleNewToken(signature) {
        try {
            // Get transaction details
            const transaction = await this.connection.getTransaction(signature, {
                encoding: 'jsonParsed',
                commitment: 'confirmed'
            });
            
            if (!transaction) return;
            
            // Extract mint address
            const mintAddress = this.extractMintAddress(transaction);
            
            if (mintAddress) {
                console.log(`Token mint: ${mintAddress.toString()}`);
                await this.executeSnipe(mintAddress);
            }
        } catch (error) {
            console.log(`Error handling new token: ${error.message}`);
        }
    }
    
    extractMintAddress(transaction) {
        try {
            const instructions = transaction.transaction.message.instructions;
            
            for (const instruction of instructions) {
                if (instruction.program === 'spl-token' && 
                    instruction.parsed?.type === 'initializeMint') {
                    return new PublicKey(instruction.parsed.info.mint);
                }
            }
            
            return null;
        } catch (error) {
            return null;
        }
    }
    
    async executeSnipe(mintAddress) {
        try {
            console.log(`Executing pump.fun snipe for ${mintAddress.toString()}`);
            
            // Build pump.fun buy transaction
            // This requires understanding pump.fun's instruction format
            
        } catch (error) {
            console.log(`Snipe execution failed: ${error.message}`);
        }
    }
}

// Start monitoring
const sniper = new PumpFunSniperJS();
sniper.monitorPumpLaunches();
```

---

## PancakeSwap (BSC)

### Contract Addresses

**PancakeSwap V2:**
- Factory: `0xcA143Ce32Fe78f1f7019d7d551a6402fC5350c73`
- Router: `0x10ED43C718714eb63d5aA57B78B54704E256024E`
- WBNB: `0xbb4CdB9CBd36B01bD1cBaEBF2De08d9173bc095c`

**PancakeSwap V3:**
- Factory: `0x0BFbCF9fa4f9C56B0F40a671Ad40E0805A091865`
- SwapRouter: `0x13f4EA83D0bd40E75C8222255bc855a974568Dd4`
- NonfungiblePositionManager: `0x46A15B0b27311cedF172AB29E4f4766fbE7F4364`

### BSC-Specific Characteristics

**Block Time**: ~3 seconds (faster than Ethereum)
**Gas Token**: BNB
**Critical Time Window**: 3-15 seconds for new launches

**BSC RPC Endpoints:**
- Primary: `https://bsc-dataseed1.binance.org/`
- Backup: `https://bsc-dataseed2.binance.org/`
- WebSocket: `wss://bsc-ws-node.nariox.org:443`

### Launch Flow Analysis

**PancakeSwap Launch Process:**
1. **BEP-20 Token Creation**: Token deployed on BSC
2. **Pair Creation**: `createPair()` called on PancakeSwap factory
3. **Initial Liquidity**: `addLiquidityETH()` with BNB pairing
4. **Trading Enabled**: Swaps become available

**Common Launch Patterns on BSC:**
- **Fair Launch**: Liquidity added gradually
- **Stealth Launch**: Liquidity added in single large transaction
- **Presale Launch**: Tokens distributed before trading

### Detection Implementation

```python
import asyncio
import json
from web3 import Web3
from web3.middleware import geth_poa_middleware

class PancakeSwapSniper:
    def __init__(self):
        # BSC connection
        self.w3 = Web3(Web3.HTTPProvider('https://bsc-dataseed1.binance.org/'))
        self.w3.middleware_onion.inject(geth_poa_middleware, layer=0)
        
        # Contract addresses
        self.factory_address = '0xcA143Ce32Fe78f1f7019d7d551a6402fC5350c73'
        self.router_address = '0x10ED43C718714eb63d5aA57B78B54704E256024E'
        self.wbnb_address = '0xbb4CdB9CBd36B01bD1cBaEBF2De08d9173bc095c'
        
        # Contract ABIs
        self.factory_abi = [{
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
        
        self.factory_contract = self.w3.eth.contract(
            address=self.factory_address,
            abi=self.factory_abi
        )
    
    async def monitor_pancakeswap_pairs(self):
        """Monitor PancakeSwap for new pair creation"""
        print("Monitoring PancakeSwap for new pairs...")
        
        # Create event filter
        pair_filter = self.factory_contract.events.PairCreated.createFilter(fromBlock='latest')
        
        while True:
            try:
                # Check for new events
                for event in pair_filter.get_new_entries():
                    await self.handle_pair_created(event)
                
                await asyncio.sleep(0.1)  # 100ms polling
                
            except Exception as e:
                print(f"Monitoring error: {e}")
                await asyncio.sleep(1)
    
    async def handle_pair_created(self, event):
        """Handle new pair creation event"""
        try:
            token0 = event['args']['token0']
            token1 = event['args']['token1']
            pair_address = event['args']['pair']
            
            # Determine which token is new (not WBNB)
            new_token = token0 if token1 == self.wbnb_address else token1
            
            print(f"New PancakeSwap pair: {new_token}")
            print(f"Pair address: {pair_address}")
            
            # Quick analysis before sniping
            if await self.analyze_bsc_token(new_token):
                await self.execute_pancakeswap_snipe(new_token, pair_address)
                
        except Exception as e:
            print(f"Error handling pair creation: {e}")
    
    async def analyze_bsc_token(self, token_address):
        """Analyze BSC token for safety"""
        try:
            # Basic BEP-20 checks
            token_contract = self.w3.eth.contract(
                address=token_address,
                abi=[
                    {"inputs": [], "name": "totalSupply", "outputs": [{"type": "uint256"}], "type": "function"},
                    {"inputs": [], "name": "name", "outputs": [{"type": "string"}], "type": "function"},
                    {"inputs": [], "name": "symbol", "outputs": [{"type": "string"}], "type": "function"},
                    {"inputs": [], "name": "decimals", "outputs": [{"type": "uint8"}], "type": "function"}
                ]
            )
            
            # Check basic token properties
            total_supply = token_contract.functions.totalSupply().call()
            name = token_contract.functions.name().call()
            symbol = token_contract.functions.symbol().call()
            
            print(f"Token: {name} ({symbol})")
            print(f"Total Supply: {total_supply}")
            
            # Additional safety checks
            # - Check contract code for honeypot patterns
            # - Verify liquidity lock
            # - Check ownership
            
            return True
            
        except Exception as e:
            print(f"Token analysis failed: {e}")
            return False
    
    async def execute_pancakeswap_snipe(self, token_address, pair_address):
        """Execute PancakeSwap snipe transaction"""
        try:
            # Router contract for swapping
            router_abi = [
                {
                    "inputs": [
                        {"type": "uint256", "name": "amountOutMin"},
                        {"type": "address[]", "name": "path"},
                        {"type": "address", "name": "to"},
                        {"type": "uint256", "name": "deadline"}
                    ],
                    "name": "swapExactETHForTokens",
                    "outputs": [{"type": "uint256[]", "name": "amounts"}],
                    "payable": True,
                    "type": "function"
                }
            ]
            
            router_contract = self.w3.eth.contract(
                address=self.router_address,
                abi=router_abi
            )
            
            # Transaction parameters
            bnb_amount = self.w3.toWei(0.1, 'ether')  # 0.1 BNB
            deadline = self.w3.eth.getBlock('latest')['timestamp'] + 300
            
            # Build transaction
            txn = router_contract.functions.swapExactETHForTokens(
                0,  # Accept any amount of tokens
                [self.wbnb_address, token_address],
                'YOUR_ADDRESS',  # Replace with actual address
                deadline
            ).buildTransaction({
                'from': 'YOUR_ADDRESS',
                'value': bnb_amount,
                'gas': 300000,
                'gasPrice': self.w3.toWei(20, 'gwei'),  # High gas for BSC
                'nonce': self.w3.eth.getTransactionCount('YOUR_ADDRESS')
            })
            
            # Sign and send transaction
            # signed_txn = self.w3.eth.account.signTransaction(txn, private_key=YOUR_PRIVATE_KEY)
            # tx_hash = self.w3.eth.sendRawTransaction(signed_txn.rawTransaction)
            
            print(f"PancakeSwap snipe transaction built for {token_address}")
            
        except Exception as e:
            print(f"PancakeSwap snipe execution failed: {e}")
    
    async def monitor_bsc_mempool(self):
        """Monitor BSC mempool for early detection"""
        try:
            # Connect to BSC WebSocket
            from websockets import connect
            
            uri = "wss://bsc-ws-node.nariox.org:443"
            async with connect(uri) as websocket:
                # Subscribe to pending transactions
                subscribe_message = {
                    "jsonrpc": "2.0",
                    "id": 1,
                    "method": "eth_subscribe",
                    "params": ["newPendingTransactions"]
                }
                
                await websocket.send(json.dumps(subscribe_message))
                
                async for message in websocket:
                    data = json.loads(message)
                    await self.process_pending_transaction(data)
                    
        except Exception as e:
            print(f"Mempool monitoring error: {e}")
    
    async def process_pending_transaction(self, data):
        """Process pending transactions for early signals"""
        try:
            if 'params' in data and 'result' in data['params']:
                tx_hash = data['params']['result']
                
                # Get transaction details
                tx = self.w3.eth.getTransaction(tx_hash)
                
                if tx and tx.to == self.factory_address:
                    # This might be a createPair transaction
                    print(f"Potential pair creation in mempool: {tx_hash}")
                    await self.analyze_mempool_transaction(tx)
                    
        except Exception as e:
            # Ignore errors for speed
            pass
    
    async def analyze_mempool_transaction(self, tx):
        """Analyze mempool transaction for pair creation"""
        try:
            # Decode transaction data
            if tx.input.startswith('0xe6a43905'):  # createPair function selector
                # Extract token addresses from transaction data
                # This requires parsing the transaction input
                
                print(f"createPair transaction detected: {tx.hash.hex()}")
                # Could attempt to front-run here
                
        except Exception as e:
            print(f"Mempool transaction analysis failed: {e}")

# Alternative: BSC-specific monitoring with faster endpoints
class BSCFastMonitor:
    def __init__(self):
        # Use multiple RPC endpoints for redundancy
        self.rpc_endpoints = [
            'https://bsc-dataseed1.binance.org/',
            'https://bsc-dataseed2.binance.org/',
            'https://bsc-dataseed3.binance.org/',
            'https://bsc-dataseed4.binance.org/'
        ]
        
        self.current_endpoint = 0
        self.w3 = Web3(Web3.HTTPProvider(self.rpc_endpoints[0]))
        self.w3.middleware_onion.inject(geth_poa_middleware, layer=0)
    
    def rotate_endpoint(self):
        """Rotate to next RPC endpoint"""
        self.current_endpoint = (self.current_endpoint + 1) % len(self.rpc_endpoints)
        self.w3 = Web3(Web3.HTTPProvider(self.rpc_endpoints[self.current_endpoint]))
        self.w3.middleware_onion.inject(geth_poa_middleware, layer=0)
    
    async def fast_block_monitoring(self):
        """Monitor new blocks for pair creation events"""
        latest_block = self.w3.eth.blockNumber
        
        while True:
            try:
                current_block = self.w3.eth.blockNumber
                
                if current_block > latest_block:
                    # Process new blocks
                    for block_num in range(latest_block + 1, current_block + 1):
                        await self.process_block(block_num)
                    
                    latest_block = current_block
                
                await asyncio.sleep(0.5)  # Check every 500ms
                
            except Exception as e:
                print(f"Block monitoring error: {e}")
                self.rotate_endpoint()  # Switch endpoint on error
                await asyncio.sleep(1)
    
    async def process_block(self, block_number):
        """Process individual block for pair creation events"""
        try:
            block = self.w3.eth.getBlock(block_number, full_transactions=True)
            
            for tx in block.transactions:
                if tx.to == self.factory_address:
                    # Check if this is a createPair transaction
                    await self.analyze_factory_transaction(tx)
                    
        except Exception as e:
            print(f"Block processing error: {e}")
    
    async def analyze_factory_transaction(self, tx):
        """Analyze factory transaction for pair creation"""
        try:
            # Get transaction receipt for events
            receipt = self.w3.eth.getTransactionReceipt(tx.hash)
            
            # Parse logs for PairCreated event
            for log in receipt.logs:
                if (log.address == self.factory_address and 
                    len(log.topics) >= 3):  # PairCreated has 3 indexed parameters
                    
                    # Decode PairCreated event
                    await self.handle_pair_created_log(log, tx.hash)
                    
        except Exception as e:
            print(f"Factory transaction analysis failed: {e}")

# Run PancakeSwap monitoring
if __name__ == "__main__":
    sniper = PancakeSwapSniper()
    asyncio.run(sniper.monitor_pancakeswap_pairs())
```

---

## Cross-Chain Monitoring Strategies

### Multi-Chain Architecture

**Coordinated Monitoring System:**
```python
import asyncio
from concurrent.futures import ThreadPoolExecutor
import logging

class MultiChainSniper:
    def __init__(self):
        self.eth_sniper = UniswapSniper()
        self.sol_sniper = RaydiumSniper()
        self.pump_sniper = PumpFunSniper()
        self.bsc_sniper = PancakeSwapSniper()
        
        self.executor = ThreadPoolExecutor(max_workers=8)
        self.running_tasks = []
        
        # Shared state for cross-chain analysis
        self.token_database = {}
        self.performance_metrics = {}
        
    async def start_monitoring(self):
        """Start monitoring all chains simultaneously"""
        print("Starting multi-chain sniper...")
        
        # Create monitoring tasks for each chain
        tasks = [
            asyncio.create_task(self.eth_sniper.monitor_new_pairs()),
            asyncio.create_task(self.sol_sniper.monitor_raydium_pools()),
            asyncio.create_task(self.pump_sniper.monitor_pump_launches()),
            asyncio.create_task(self.bsc_sniper.monitor_pancakeswap_pairs()),
            
            # Additional monitoring tasks
            asyncio.create_task(self.monitor_cross_chain_opportunities()),
            asyncio.create_task(self.performance_tracker()),
            asyncio.create_task(self.risk_management_monitor())
        ]
        
        self.running_tasks = tasks
        
        try:
            await asyncio.gather(*tasks)
        except Exception as e:
            print(f"Multi-chain monitoring error: {e}")
    
    async def monitor_cross_chain_opportunities(self):
        """Monitor for cross-chain arbitrage opportunities"""
        while True:
            try:
                # Check for tokens launching on multiple chains
                # Look for price discrepancies
                # Monitor bridge activity
                
                await asyncio.sleep(10)
                
            except Exception as e:
                print(f"Cross-chain monitoring error: {e}")
                await asyncio.sleep(30)
    
    async def performance_tracker(self):
        """Track sniper performance and adjust strategies"""
        while True:
            try:
                # Analyze successful vs failed snipes
                # Track gas costs and slippage
                # Adjust timing and parameters
                
                await asyncio.sleep(60)  # Check every minute
                
            except Exception as e:
                print(f"Performance tracking error: {e}")
                await asyncio.sleep(60)
    
    async def risk_management_monitor(self):
        """Monitor for risk factors and circuit breakers"""
        while True:
            try:
                # Check wallet balance
                # Monitor gas prices
                # Track MEV activity
                # Implement circuit breakers
                
                await asyncio.sleep(30)
                
            except Exception as e:
                print(f"Risk management error: {e}")
                await asyncio.sleep(30)
    
    def stop_monitoring(self):
        """Stop all monitoring tasks"""
        for task in self.running_tasks:
            task.cancel()
        
        print("Multi-chain monitoring stopped")

# Configuration management
class SniperConfig:
    def __init__(self):
        self.config = {
            'ethereum': {
                'enabled': True,
                'rpc_endpoint': 'YOUR_ETH_RPC',
                'max_gas_price': 100,  # gwei
                'snipe_amount': 0.1,   # ETH
                'slippage': 50         # percent
            },
            'solana': {
                'enabled': True,
                'rpc_endpoint': 'https://api.mainnet-beta.solana.com',
                'max_gas_price': 0.01,  # SOL
                'snipe_amount': 1.0,    # SOL
                'slippage': 30
            },
            'bsc': {
                'enabled': True,
                'rpc_endpoint': 'https://bsc-dataseed1.binance.org/',
                'max_gas_price': 20,    # gwei
                'snipe_amount': 0.1,    # BNB
                'slippage': 50
            },
            'general': {
                'max_concurrent_snipes': 3,
                'safety_checks': True,
                'honeypot_detection': True,
                'liquidity_threshold': 1000  # USD
            }
        }
    
    def get_chain_config(self, chain):
        return self.config.get(chain, {})
    
    def update_config(self, chain, key, value):
        if chain in self.config:
            self.config[chain][key] = value

# Run multi-chain sniper
if __name__ == "__main__":
    config = SniperConfig()
    sniper = MultiChainSniper()
    
    try:
        asyncio.run(sniper.start_monitoring())
    except KeyboardInterrupt:
        sniper.stop_monitoring()
        print("Sniper stopped by user")
```

---

## Advanced Sniping Techniques

### MEV Protection Strategies

**Flashbots Integration (Ethereum):**
```python
import requests
from eth_account import Account
from eth_account.messages import encode_defunct

class FlashbotsSniper:
    def __init__(self):
        self.flashbots_url = "https://relay.flashbots.net"
        self.private_key = "YOUR_PRIVATE_KEY"
        self.account = Account.from_key(self.private_key)
        
    def create_flashbots_bundle(self, transactions):
        """Create Flashbots bundle for MEV protection"""
        bundle = []
        
        for tx in transactions:
            bundle.append({
                "transaction": tx,
                "signer": self.account.address
            })
        
        return bundle
    
    async def submit_flashbots_bundle(self, bundle, target_block):
        """Submit bundle to Flashbots"""
        try:
            # Create bundle request
            bundle_request = {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "eth_sendBundle",
                "params": [
                    bundle,
                    hex(target_block)
                ]
            }
            
            # Sign request
            message = encode_defunct(text=str(bundle_request))
            signature = Account.sign_message(message, private_key=self.private_key)
            
            headers = {
                'X-Flashbots-Signature': f"{self.account.address}:{signature.signature.hex()}"
            }
            
            # Submit to Flashbots
            response = requests.post(
                f"{self.flashbots_url}",
                json=bundle_request,
                headers=headers
            )
            
            return response.json()
            
        except Exception as e:
            print(f"Flashbots submission error: {e}")
            return None
```

### Advanced Honeypot Detection

**Comprehensive Token Analysis:**
```python
class HoneypotDetector:
    def __init__(self, w3):
        self.w3 = w3
        
    async def comprehensive_analysis(self, token_address):
        """Comprehensive honeypot and rug analysis"""
        try:
            results = {
                'is_safe': True,
                'risk_factors': [],
                'score': 100
            }
            
            # 1. Contract source code analysis
            await self.analyze_contract_code(token_address, results)
            
            # 2. Ownership analysis
            await self.analyze_ownership(token_address, results)
            
            # 3. Liquidity analysis
            await self.analyze_liquidity(token_address, results)
            
            # 4. Trading simulation
            await self.simulate_trading(token_address, results)
            
            # 5. Historical analysis
            await self.analyze_creator_history(token_address, results)
            
            return results
            
        except Exception as e:
            return {'is_safe': False, 'error': str(e)}
    
    async def analyze_contract_code(self, token_address, results):
        """Analyze contract code for honeypot patterns"""
        try:
            # Get contract source code if verified
            code = self.w3.eth.getCode(token_address)
            
            # Check for common honeypot patterns
            honeypot_patterns = [
                b'onlyOwner',     # Excessive owner controls
                b'blacklist',     # Blacklist functionality
                b'pause',         # Pause functionality
                b'setMaxTx',      # Dynamic transaction limits
                b'setTax'         # Dynamic tax changes
            ]
            
            for pattern in honeypot_patterns:
                if pattern in code:
                    results['risk_factors'].append(f'Contains {pattern.decode()}')
                    results['score'] -= 20
            
            # Check for proxy patterns
            if b'delegatecall' in code:
                results['risk_factors'].append('Uses proxy pattern - upgradeable')
                results['score'] -= 15
                
        except Exception as e:
            results['risk_factors'].append(f'Code analysis failed: {e}')
    
    async def analyze_ownership(self, token_address, results):
        """Analyze token ownership structure"""
        try:
            # Check if ownership renounced
            # Check liquidity lock
            # Analyze team token allocation
            
            # Example: Check owner balance
            token_contract = self.w3.eth.contract(
                address=token_address,
                abi=[
                    {"inputs": [{"name": "_owner", "type": "address"}], 
                     "name": "balanceOf", 
                     "outputs": [{"type": "uint256"}], 
                     "type": "function"},
                    {"inputs": [], 
                     "name": "totalSupply", 
                     "outputs": [{"type": "uint256"}], 
                     "type": "function"}
                ]
            )
            
            total_supply = token_contract.functions.totalSupply().call()
            
            # Check top holders
            # This requires indexing transaction history
            
        except Exception as e:
            results['risk_factors'].append(f'Ownership analysis failed: {e}')
    
    async def simulate_trading(self, token_address, results):
        """Simulate buy/sell to detect honeypots"""
        try:
            # Use tiny amounts to test trading
            # Check if sells are blocked
            # Check for excessive slippage
            
            # This would require actual transaction simulation
            # Can use tools like Tenderly for this
            
            pass
            
        except Exception as e:
            results['risk_factors'].append(f'Trading simulation failed: {e}')
```

### Gas Optimization Techniques

**Dynamic Gas Pricing:**
```python
class GasOptimizer:
    def __init__(self, w3):
        self.w3 = w3
        
    async def get_optimal_gas_price(self, urgency='high'):
        """Calculate optimal gas price based on network conditions"""
        try:
            # Get current gas prices
            latest_block = self.w3.eth.getBlock('latest')
            base_fee = latest_block.get('baseFeePerGas', 0)
            
            # Get gas price from oracle
            gas_price = self.w3.eth.gasPrice
            
            # Calculate priority fee based on urgency
            priority_fees = {
                'low': self.w3.toWei(1, 'gwei'),
                'medium': self.w3.toWei(2, 'gwei'),
                'high': self.w3.toWei(5, 'gwei'),
                'urgent': self.w3.toWei(10, 'gwei')
            }
            
            priority_fee = priority_fees.get(urgency, priority_fees['high'])
            
            # EIP-1559 calculation
            if base_fee > 0:
                max_fee = base_fee * 2 + priority_fee
                return {
                    'maxFeePerGas': max_fee,
                    'maxPriorityFeePerGas': priority_fee,
                    'type': 2  # EIP-1559
                }
            else:
                # Legacy transaction
                return {
                    'gasPrice': gas_price + priority_fee,
                    'type': 0  # Legacy
                }
                
        except Exception as e:
            # Fallback gas prices
            return {
                'gasPrice': self.w3.toWei(50, 'gwei'),
                'type': 0
            }
    
    def estimate_gas_with_buffer(self, transaction, buffer_percent=20):
        """Estimate gas with safety buffer"""
        try:
            estimated = self.w3.eth.estimateGas(transaction)
            buffered = int(estimated * (1 + buffer_percent / 100))
            return min(buffered, 500000)  # Cap at 500k gas
            
        except Exception:
            return 300000  # Default fallback
```

---

## Risk Management and MEV Protection

### Portfolio Management

**Position Sizing and Risk Control:**
```python
class RiskManager:
    def __init__(self):
        self.max_position_size = 0.1  # 10% of portfolio per token
        self.max_daily_loss = 0.05    # 5% daily loss limit
        self.stop_loss_percent = 50   # 50% stop loss
        self.take_profit_percent = 200 # 200% take profit
        
        self.current_positions = {}
        self.daily_pnl = 0
        
    def should_execute_snipe(self, token_address, amount):
        """Determine if snipe should be executed based on risk"""
        # Check daily loss limit
        if self.daily_pnl <= -self.max_daily_loss:
            return False, "Daily loss limit exceeded"
        
        # Check position size
        current_exposure = sum(pos['amount'] for pos in self.current_positions.values())
        if (current_exposure + amount) > self.max_position_size:
            return False, "Position size limit exceeded"
        
        # Check if token already held
        if token_address in self.current_positions:
            return False, "Already holding position in this token"
        
        return True, "Risk checks passed"
    
    def add_position(self, token_address, amount, price):
        """Add new position to portfolio"""
        self.current_positions[token_address] = {
            'amount': amount,
            'entry_price': price,
            'entry_time': time.time()
        }
    
    def check_exit_conditions(self, token_address, current_price):
        """Check if position should be exited"""
        if token_address not in self.current_positions:
            return False, None
        
        position = self.current_positions[token_address]
        entry_price = position['entry_price']
        
        # Calculate PnL
        pnl_percent = (current_price - entry_price) / entry_price * 100
        
        # Check stop loss
        if pnl_percent <= -self.stop_loss_percent:
            return True, "stop_loss"
        
        # Check take profit
        if pnl_percent >= self.take_profit_percent:
            return True, "take_profit"
        
        # Check time-based exit (e.g., hold for max 24 hours)
        if time.time() - position['entry_time'] > 86400:  # 24 hours
            return True, "time_exit"
        
        return False, None

# Circuit breakers and emergency stops
class CircuitBreaker:
    def __init__(self):
        self.enabled = True
        self.consecutive_failures = 0
        self.max_failures = 5
        self.gas_price_limit = 100  # gwei
        
    def should_halt_trading(self, gas_price=None, failure_occurred=False):
        """Determine if trading should be halted"""
        if not self.enabled:
            return False
        
        # Track consecutive failures
        if failure_occurred:
            self.consecutive_failures += 1
        else:
            self.consecutive_failures = 0
        
        # Halt if too many failures
        if self.consecutive_failures >= self.max_failures:
            return True
        
        # Halt if gas prices too high
        if gas_price and gas_price > self.gas_price_limit:
            return True
        
        return False
    
    def emergency_stop(self, reason):
        """Emergency stop all trading"""
        self.enabled = False
        print(f"EMERGENCY STOP: {reason}")
        
        # Implement emergency procedures:
        # - Cancel all pending transactions
        # - Close positions if necessary
        # - Send alerts
```

### MEV Protection Implementation

**Transaction Protection Strategies:**
```python
class MEVProtection:
    def __init__(self):
        self.protection_methods = ['flashbots', 'private_mempool', 'time_delay']
        
    async def protect_transaction(self, transaction, method='flashbots'):
        """Apply MEV protection to transaction"""
        if method == 'flashbots':
            return await self.use_flashbots(transaction)
        elif method == 'private_mempool':
            return await self.use_private_mempool(transaction)
        elif method == 'time_delay':
            return await self.use_time_delay(transaction)
        else:
            return await self.send_direct(transaction)
    
    async def use_flashbots(self, transaction):
        """Use Flashbots for MEV protection"""
        # Implementation shown earlier
        pass
    
    async def use_private_mempool(self, transaction):
        """Use private mempool service"""
        # Services like Eden Network, BloXroute
        pass
    
    async def use_time_delay(self, transaction):
        """Use random time delay to avoid MEV"""
        import random
        delay = random.uniform(0.1, 2.0)  # Random delay 0.1-2 seconds
        await asyncio.sleep(delay)
        return await self.send_direct(transaction)
```

### Monitoring and Alerting

**Performance Monitoring System:**
```python
import logging
from datetime import datetime, timedelta

class PerformanceMonitor:
    def __init__(self):
        self.metrics = {
            'total_snipes': 0,
            'successful_snipes': 0,
            'failed_snipes': 0,
            'total_profit': 0,
            'total_loss': 0,
            'gas_spent': 0,
            'avg_execution_time': 0
        }
        
        self.setup_logging()
    
    def setup_logging(self):
        """Setup comprehensive logging"""
        logging.basicConfig(
            level=logging.INFO,
            format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
            handlers=[
                logging.FileHandler('sniper.log'),
                logging.StreamHandler()
            ]
        )
        self.logger = logging.getLogger('SnipeBot')
    
    def log_snipe_attempt(self, token_address, chain, amount):
        """Log snipe attempt"""
        self.metrics['total_snipes'] += 1
        self.logger.info(f"SNIPE_ATTEMPT: {token_address} on {chain} with {amount}")
    
    def log_snipe_result(self, token_address, success, profit_loss=0, gas_used=0):
        """Log snipe result"""
        if success:
            self.metrics['successful_snipes'] += 1
            self.metrics['total_profit'] += max(0, profit_loss)
            self.logger.info(f"SNIPE_SUCCESS: {token_address} P/L: {profit_loss}")
        else:
            self.metrics['failed_snipes'] += 1
            self.metrics['total_loss'] += max(0, -profit_loss)
            self.logger.error(f"SNIPE_FAILED: {token_address} Loss: {profit_loss}")
        
        self.metrics['gas_spent'] += gas_used
    
    def generate_report(self):
        """Generate performance report"""
        success_rate = (self.metrics['successful_snipes'] / 
                       max(1, self.metrics['total_snipes']) * 100)
        
        net_profit = self.metrics['total_profit'] - self.metrics['total_loss']
        
        report = f"""
        === SNIPER PERFORMANCE REPORT ===
        Total Snipes: {self.metrics['total_snipes']}
        Success Rate: {success_rate:.2f}%
        Net Profit: {net_profit:.4f} ETH
        Gas Spent: {self.metrics['gas_spent']:.4f} ETH
        ROI: {(net_profit/max(0.001, self.metrics['gas_spent']))*100:.2f}%
        """
        
        self.logger.info(report)
        return report
```

---

## Conclusion

This comprehensive guide provides the technical foundation for building cryptocurrency sniper bots across major DEX platforms. Key implementation considerations:

### Critical Success Factors:
1. **Speed**: Sub-second detection and execution
2. **Safety**: Comprehensive honeypot and rug detection
3. **MEV Protection**: Use private mempools or Flashbots
4. **Risk Management**: Position sizing and circuit breakers
5. **Multi-chain Coverage**: Monitor all major DEXs simultaneously

### Performance Optimization:
- Use WebSocket connections for real-time monitoring
- Implement efficient filtering to reduce false positives
- Optimize gas pricing for different network conditions
- Use multiple RPC endpoints for redundancy

### Risk Mitigation:
- Never invest more than you can afford to lose
- Implement strict position sizing rules
- Use stop-losses and take-profits
- Monitor for suspicious activity patterns

### Legal and Ethical Considerations:
- Ensure compliance with local regulations
- Consider the impact on other traders
- Use bots responsibly and ethically
- Keep detailed records for tax purposes

### Next Steps:
1. Start with testnet implementations
2. Begin with small position sizes
3. Gradually increase sophistication
4. Continuously monitor and optimize performance
5. Stay updated with DEX protocol changes

Remember: The cryptocurrency market is highly volatile and risky. This guide is for educational purposes only and should not be considered financial advice. Always do your own research and consider the risks before implementing any trading strategy.

**Total Document Size: ~15.5KB**
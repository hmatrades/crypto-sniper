"""
Cryptocurrency Sniper Bot Execution Engine
Handles trade execution, position management, and risk assessment for BSC/PancakeSwap
"""

import asyncio
import json
import logging
import time
from datetime import datetime
from decimal import Decimal
from typing import Dict, List, Optional, Tuple, Any
from dataclasses import dataclass, asdict
from pathlib import Path

from web3 import Web3
from web3.middleware import ExtraDataToPOAMiddleware
from eth_account import Account
from eth_typing import ChecksumAddress
from hexbytes import HexBytes

# Setup logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# PancakeSwap V2 Router ABI (essential functions only)
PANCAKESWAP_ROUTER_ABI = [
    {
        "inputs": [
            {"internalType": "uint256", "name": "amountIn", "type": "uint256"},
            {"internalType": "uint256", "name": "amountOutMin", "type": "uint256"},
            {"internalType": "address[]", "name": "path", "type": "address[]"},
            {"internalType": "address", "name": "to", "type": "address"},
            {"internalType": "uint256", "name": "deadline", "type": "uint256"}
        ],
        "name": "swapExactETHForTokens",
        "outputs": [{"internalType": "uint256[]", "name": "amounts", "type": "uint256[]"}],
        "stateMutability": "payable",
        "type": "function"
    },
    {
        "inputs": [
            {"internalType": "uint256", "name": "amountIn", "type": "uint256"},
            {"internalType": "uint256", "name": "amountOutMin", "type": "uint256"},
            {"internalType": "address[]", "name": "path", "type": "address[]"},
            {"internalType": "address", "name": "to", "type": "address"},
            {"internalType": "uint256", "name": "deadline", "type": "uint256"}
        ],
        "name": "swapExactTokensForETH",
        "outputs": [{"internalType": "uint256[]", "name": "amounts", "type": "uint256[]"}],
        "stateMutability": "nonpayable",
        "type": "function"
    },
    {
        "inputs": [
            {"internalType": "uint256", "name": "amountIn", "type": "uint256"},
            {"internalType": "address[]", "name": "path", "type": "address[]"}
        ],
        "name": "getAmountsOut",
        "outputs": [{"internalType": "uint256[]", "name": "amounts", "type": "uint256[]"}],
        "stateMutability": "view",
        "type": "function"
    }
]

# ERC20 ABI (for token operations)
ERC20_ABI = [
    {
        "inputs": [{"internalType": "address", "name": "spender", "type": "address"}, {"internalType": "uint256", "name": "amount", "type": "uint256"}],
        "name": "approve",
        "outputs": [{"internalType": "bool", "name": "", "type": "bool"}],
        "stateMutability": "nonpayable",
        "type": "function"
    },
    {
        "inputs": [{"internalType": "address", "name": "account", "type": "address"}],
        "name": "balanceOf",
        "outputs": [{"internalType": "uint256", "name": "", "type": "uint256"}],
        "stateMutability": "view",
        "type": "function"
    },
    {
        "inputs": [],
        "name": "decimals",
        "outputs": [{"internalType": "uint8", "name": "", "type": "uint8"}],
        "stateMutability": "view",
        "type": "function"
    },
    {
        "inputs": [],
        "name": "symbol",
        "outputs": [{"internalType": "string", "name": "", "type": "string"}],
        "stateMutability": "view",
        "type": "function"
    }
]

# BSC Configuration
BSC_CONFIG = {
    'chain_id': 56,
    'rpc_url': 'https://bsc-dataseed1.binance.org/',
    'wbnb_address': '0xbb4CdB9CBd36B01bD1cBaEBF2De08d9173bc095c',
    'pancakeswap_router': '0x10ED43C718714eb63d5aA57B78B54704E256024E',
    'gas_limit': 500000,
    'max_gas_price': 20 * 10**9,  # 20 Gwei
}

@dataclass
class TradeConfig:
    paper_mode: bool = True
    max_slippage: int = 15
    max_gas_price: int = 20  # Gwei
    gas_buffer: float = 1.3
    default_amount_bnb: float = 0.1
    take_profit_levels: List[float] = None
    stop_loss_pct: float = -30.0
    
    def __post_init__(self):
        if self.take_profit_levels is None:
            self.take_profit_levels = [2.0, 3.0, 5.0]  # 100%, 200%, 400% profit

@dataclass
class Position:
    token_address: str
    pair_address: str
    amount_bnb: float
    amount_tokens: int
    entry_price: float
    entry_time: float
    safety_score: int
    tx_hash: Optional[str] = None
    status: str = 'open'  # open, closed, failed
    
@dataclass
class TradeResult:
    success: bool
    tx_hash: Optional[str] = None
    amount_in: Optional[int] = None
    amount_out: Optional[int] = None
    gas_used: Optional[int] = None
    gas_price: Optional[int] = None
    error: Optional[str] = None
    timestamp: float = None
    
    def __post_init__(self):
        if self.timestamp is None:
            self.timestamp = time.time()

class SniperExecutor:
    """Main execution engine for sniper bot operations"""
    
    def __init__(self, config: TradeConfig):
        self.config = config
        self.w3 = Web3(Web3.HTTPProvider(BSC_CONFIG['rpc_url']))
        self.w3.middleware_onion.inject(ExtraDataToPOAMiddleware, layer=0)
        
        self.router_contract = self.w3.eth.contract(
            address=Web3.to_checksum_address(BSC_CONFIG['pancakeswap_router']),
            abi=PANCAKESWAP_ROUTER_ABI
        )
        
        self.account = None
        self.nonce_cache = {}
        
        # Initialize logging directories
        self.logs_dir = Path('projects/crypto-sniper/logs')
        self.logs_dir.mkdir(parents=True, exist_ok=True)
        
        logger.info(f"SniperExecutor initialized - Paper Mode: {config.paper_mode}")
    
    def set_wallet(self, private_key: str):
        """Set the wallet for executing trades"""
        self.account = Account.from_key(private_key)
        logger.info(f"Wallet set: {self.account.address}")
    
    async def buy_token(
        self, 
        token_address: str, 
        pair_address: str, 
        amount_bnb: float, 
        slippage: int = 15
    ) -> TradeResult:
        """
        Execute a buy order for a token using BNB
        
        Args:
            token_address: Address of the token to buy
            pair_address: PancakeSwap pair address 
            amount_bnb: Amount of BNB to spend
            slippage: Slippage tolerance (default 15%)
            
        Returns:
            TradeResult with execution details
        """
        try:
            if not self.account:
                raise ValueError("No wallet configured. Call set_wallet() first.")
                
            logger.info(f"Buying {amount_bnb} BNB worth of token {token_address}")
            
            # Get current price and calculate minimum tokens out
            current_price = await self.get_price(token_address, pair_address)
            if not current_price:
                return TradeResult(success=False, error="Could not get token price")
                
            amount_in_wei = self.w3.to_wei(amount_bnb, 'ether')
            min_tokens_out = await self._calculate_min_tokens_out(token_address, amount_in_wei, slippage)
            
            if self.config.paper_mode:
                return await self._paper_trade_buy(token_address, amount_bnb, current_price)
                
            # Build transaction
            deadline = int(time.time()) + 300  # 5 minutes
            path = [BSC_CONFIG['wbnb_address'], Web3.to_checksum_address(token_address)]
            
            transaction = self.router_contract.functions.swapExactETHForTokens(
                min_tokens_out,
                path,
                self.account.address,
                deadline
            ).build_transaction({
                'from': self.account.address,
                'value': amount_in_wei,
                'gasPrice': await self._get_optimal_gas_price(),
                'nonce': await self._get_nonce()
            })
            
            # Estimate and set gas
            gas_estimate = await self.estimate_gas(transaction)
            transaction['gas'] = int(gas_estimate * self.config.gas_buffer)
            
            # Sign and send
            signed_txn = self.w3.eth.account.sign_transaction(transaction, self.account.key)
            tx_hash = self.w3.eth.send_raw_transaction(signed_txn.rawTransaction)
            
            logger.info(f"Buy transaction sent: {tx_hash.hex()}")
            
            # Wait for confirmation
            receipt = self.w3.eth.wait_for_transaction_receipt(tx_hash, timeout=60)
            
            result = TradeResult(
                success=receipt.status == 1,
                tx_hash=tx_hash.hex(),
                amount_in=amount_in_wei,
                gas_used=receipt.gasUsed,
                gas_price=transaction['gasPrice']
            )
            
            await self._log_trade('buy', token_address, result)
            return result
            
        except Exception as e:
            logger.error(f"Buy failed: {str(e)}")
            result = TradeResult(success=False, error=str(e))
            await self._log_trade('buy', token_address, result)
            return result
    
    async def sell_token(
        self, 
        token_address: str, 
        amount_tokens: int, 
        slippage: int = 15
    ) -> TradeResult:
        """
        Sell tokens back to BNB
        
        Args:
            token_address: Address of token to sell
            amount_tokens: Amount of tokens to sell (in smallest unit)
            slippage: Slippage tolerance
            
        Returns:
            TradeResult with execution details
        """
        try:
            if not self.account:
                raise ValueError("No wallet configured")
                
            logger.info(f"Selling {amount_tokens} of token {token_address}")
            
            if self.config.paper_mode:
                current_price = await self.get_price(token_address, None)
                return await self._paper_trade_sell(token_address, amount_tokens, current_price)
            
            # Calculate minimum BNB out
            min_bnb_out = await self._calculate_min_bnb_out(token_address, amount_tokens, slippage)
            
            # Build transaction
            deadline = int(time.time()) + 300
            path = [Web3.to_checksum_address(token_address), BSC_CONFIG['wbnb_address']]
            
            transaction = self.router_contract.functions.swapExactTokensForETH(
                amount_tokens,
                min_bnb_out,
                path,
                self.account.address,
                deadline
            ).build_transaction({
                'from': self.account.address,
                'gasPrice': await self._get_optimal_gas_price(),
                'nonce': await self._get_nonce()
            })
            
            gas_estimate = await self.estimate_gas(transaction)
            transaction['gas'] = int(gas_estimate * self.config.gas_buffer)
            
            signed_txn = self.w3.eth.account.sign_transaction(transaction, self.account.key)
            tx_hash = self.w3.eth.send_raw_transaction(signed_txn.rawTransaction)
            
            logger.info(f"Sell transaction sent: {tx_hash.hex()}")
            
            receipt = self.w3.eth.wait_for_transaction_receipt(tx_hash, timeout=60)
            
            result = TradeResult(
                success=receipt.status == 1,
                tx_hash=tx_hash.hex(),
                amount_in=amount_tokens,
                gas_used=receipt.gasUsed,
                gas_price=transaction['gasPrice']
            )
            
            await self._log_trade('sell', token_address, result)
            return result
            
        except Exception as e:
            logger.error(f"Sell failed: {str(e)}")
            result = TradeResult(success=False, error=str(e))
            await self._log_trade('sell', token_address, result)
            return result
    
    async def approve_token(self, token_address: str) -> TradeResult:
        """
        Approve PancakeSwap router to spend tokens (infinite approval)
        
        Args:
            token_address: Token contract address
            
        Returns:
            TradeResult with approval status
        """
        try:
            if not self.account:
                raise ValueError("No wallet configured")
                
            logger.info(f"Approving token {token_address}")
            
            if self.config.paper_mode:
                logger.info("Paper mode: Simulated token approval")
                return TradeResult(success=True, tx_hash="paper_approval")
            
            token_contract = self.w3.eth.contract(
                address=Web3.to_checksum_address(token_address),
                abi=ERC20_ABI
            )
            
            # Max approval (2^256 - 1)
            max_approval = 2**256 - 1
            
            transaction = token_contract.functions.approve(
                BSC_CONFIG['pancakeswap_router'],
                max_approval
            ).build_transaction({
                'from': self.account.address,
                'gasPrice': await self._get_optimal_gas_price(),
                'nonce': await self._get_nonce()
            })
            
            gas_estimate = await self.estimate_gas(transaction)
            transaction['gas'] = int(gas_estimate * self.config.gas_buffer)
            
            signed_txn = self.w3.eth.account.sign_transaction(transaction, self.account.key)
            tx_hash = self.w3.eth.send_raw_transaction(signed_txn.rawTransaction)
            
            logger.info(f"Approval transaction sent: {tx_hash.hex()}")
            
            receipt = self.w3.eth.wait_for_transaction_receipt(tx_hash, timeout=60)
            
            result = TradeResult(
                success=receipt.status == 1,
                tx_hash=tx_hash.hex(),
                gas_used=receipt.gasUsed,
                gas_price=transaction['gasPrice']
            )
            
            await self._log_trade('approve', token_address, result)
            return result
            
        except Exception as e:
            logger.error(f"Approval failed: {str(e)}")
            result = TradeResult(success=False, error=str(e))
            await self._log_trade('approve', token_address, result)
            return result
    
    async def get_price(self, token_address: str, pair_address: Optional[str] = None) -> Optional[float]:
        """
        Get current token price in BNB
        
        Args:
            token_address: Token contract address
            pair_address: Pair address (optional, will use router if not provided)
            
        Returns:
            Price in BNB or None if failed
        """
        try:
            # Use 1 BNB as reference amount
            amount_in = self.w3.to_wei(1, 'ether')
            path = [BSC_CONFIG['wbnb_address'], Web3.to_checksum_address(token_address)]
            
            amounts_out = self.router_contract.functions.getAmountsOut(amount_in, path).call()
            
            if len(amounts_out) >= 2:
                # Price = tokens received for 1 BNB
                tokens_per_bnb = amounts_out[1]
                # Convert to price per token
                price_per_token = 1.0 / (tokens_per_bnb / 10**18)  # Assuming 18 decimals
                return price_per_token
                
            return None
            
        except Exception as e:
            logger.error(f"Price fetch failed: {str(e)}")
            return None
    
    async def estimate_gas(self, transaction: Dict) -> int:
        """
        Estimate gas for a transaction with buffer
        
        Args:
            transaction: Transaction dictionary
            
        Returns:
            Gas estimate with buffer applied
        """
        try:
            base_estimate = self.w3.eth.estimate_gas(transaction)
            buffered_estimate = int(base_estimate * self.config.gas_buffer)
            
            # Cap at reasonable limit
            return min(buffered_estimate, BSC_CONFIG['gas_limit'])
            
        except Exception as e:
            logger.error(f"Gas estimation failed: {str(e)}")
            return BSC_CONFIG['gas_limit']
    
    async def _get_optimal_gas_price(self) -> int:
        """Get optimal gas price with speed premium"""
        try:
            base_gas_price = self.w3.eth.gas_price
            # Add 10-20% for speed
            optimal_price = int(base_gas_price * 1.15)
            
            # Cap at maximum
            max_price_wei = self.config.max_gas_price * 10**9
            return min(optimal_price, max_price_wei)
            
        except Exception:
            return 5 * 10**9  # 5 Gwei fallback
    
    async def _get_nonce(self) -> int:
        """Get next nonce for account with caching"""
        if self.account.address not in self.nonce_cache:
            self.nonce_cache[self.account.address] = self.w3.eth.get_transaction_count(
                self.account.address, 'pending'
            )
        
        nonce = self.nonce_cache[self.account.address]
        self.nonce_cache[self.account.address] += 1
        return nonce
    
    async def _calculate_min_tokens_out(self, token_address: str, amount_in_wei: int, slippage: int) -> int:
        """Calculate minimum tokens out considering slippage"""
        try:
            path = [BSC_CONFIG['wbnb_address'], Web3.to_checksum_address(token_address)]
            amounts_out = self.router_contract.functions.getAmountsOut(amount_in_wei, path).call()
            
            if len(amounts_out) >= 2:
                expected_out = amounts_out[1]
                slippage_multiplier = (100 - slippage) / 100
                return int(expected_out * slippage_multiplier)
            
            return 0
            
        except Exception:
            return 0
    
    async def _calculate_min_bnb_out(self, token_address: str, amount_tokens: int, slippage: int) -> int:
        """Calculate minimum BNB out considering slippage"""
        try:
            path = [Web3.to_checksum_address(token_address), BSC_CONFIG['wbnb_address']]
            amounts_out = self.router_contract.functions.getAmountsOut(amount_tokens, path).call()
            
            if len(amounts_out) >= 2:
                expected_out = amounts_out[1]
                slippage_multiplier = (100 - slippage) / 100
                return int(expected_out * slippage_multiplier)
            
            return 0
            
        except Exception:
            return 0
    
    async def _paper_trade_buy(self, token_address: str, amount_bnb: float, price: float) -> TradeResult:
        """Simulate buy trade in paper mode"""
        simulated_tokens = int((amount_bnb / price) * 10**18)  # Assuming 18 decimals
        
        return TradeResult(
            success=True,
            tx_hash=f"paper_buy_{int(time.time())}",
            amount_in=self.w3.to_wei(amount_bnb, 'ether'),
            amount_out=simulated_tokens
        )
    
    async def _paper_trade_sell(self, token_address: str, amount_tokens: int, price: float) -> TradeResult:
        """Simulate sell trade in paper mode"""
        simulated_bnb = (amount_tokens / 10**18) * price
        
        return TradeResult(
            success=True,
            tx_hash=f"paper_sell_{int(time.time())}",
            amount_in=amount_tokens,
            amount_out=self.w3.to_wei(simulated_bnb, 'ether')
        )
    
    async def _log_trade(self, action: str, token_address: str, result: TradeResult):
        """Log trade to JSONL file"""
        log_entry = {
            'timestamp': result.timestamp,
            'action': action,
            'token': token_address,
            'success': result.success,
            'tx_hash': result.tx_hash,
            'amount_in': result.amount_in,
            'amount_out': result.amount_out,
            'gas_used': result.gas_used,
            'gas_price': result.gas_price,
            'error': result.error,
            'paper_mode': self.config.paper_mode
        }
        
        log_file = self.logs_dir / 'trades.jsonl'
        with open(log_file, 'a') as f:
            f.write(json.dumps(log_entry) + '\n')

class PositionManager:
    """Manages open positions and P&L tracking"""
    
    def __init__(self, executor: SniperExecutor, config: TradeConfig):
        self.executor = executor
        self.config = config
        self.positions: Dict[str, Position] = {}
        self.trades_log = []
        
        # Initialize trades log file
        self.trades_file = Path('projects/crypto-sniper/trades_log.json')
        self._load_trades_log()
    
    def _load_trades_log(self):
        """Load existing trades log"""
        if self.trades_file.exists():
            try:
                with open(self.trades_file, 'r') as f:
                    data = json.load(f)
                    self.trades_log = data.get('trades', [])
                    logger.info(f"Loaded {len(self.trades_log)} historical trades")
            except Exception as e:
                logger.error(f"Error loading trades log: {e}")
                self.trades_log = []
    
    def _save_trades_log(self):
        """Save trades log to file"""
        try:
            data = {
                'updated': datetime.now().isoformat(),
                'paper_mode': self.config.paper_mode,
                'trades': self.trades_log
            }
            with open(self.trades_file, 'w') as f:
                json.dump(data, f, indent=2)
        except Exception as e:
            logger.error(f"Error saving trades log: {e}")
    
    async def open_position(
        self, 
        token_address: str, 
        pair_address: str, 
        amount_bnb: float, 
        safety_score: int
    ) -> Tuple[bool, str]:
        """
        Open a new position
        
        Args:
            token_address: Token contract address
            pair_address: Pair address
            amount_bnb: BNB amount to invest
            safety_score: Risk score (0-100, lower is safer)
            
        Returns:
            (success, position_id or error_message)
        """
        try:
            # Execute buy order
            result = await self.executor.buy_token(token_address, pair_address, amount_bnb)
            
            if not result.success:
                return False, f"Buy failed: {result.error}"
            
            # Get current price
            entry_price = await self.executor.get_price(token_address, pair_address)
            if not entry_price:
                return False, "Could not determine entry price"
            
            # Create position
            position_id = f"{token_address}_{int(time.time())}"
            position = Position(
                token_address=token_address,
                pair_address=pair_address,
                amount_bnb=amount_bnb,
                amount_tokens=result.amount_out or 0,
                entry_price=entry_price,
                entry_time=time.time(),
                safety_score=safety_score,
                tx_hash=result.tx_hash
            )
            
            self.positions[position_id] = position
            
            # Log trade
            self._log_position_trade(position_id, 'open', result)
            
            logger.info(f"Position opened: {position_id} - {amount_bnb} BNB @ {entry_price}")
            return True, position_id
            
        except Exception as e:
            logger.error(f"Failed to open position: {e}")
            return False, str(e)
    
    async def close_position(self, position_id: str, reason: str) -> Tuple[bool, str]:
        """
        Close an existing position
        
        Args:
            position_id: Position identifier
            reason: Reason for closing (take_profit, stop_loss, manual)
            
        Returns:
            (success, message)
        """
        try:
            if position_id not in self.positions:
                return False, "Position not found"
            
            position = self.positions[position_id]
            
            if position.status != 'open':
                return False, f"Position already {position.status}"
            
            # Execute sell
            result = await self.executor.sell_token(
                position.token_address, 
                position.amount_tokens
            )
            
            if not result.success:
                return False, f"Sell failed: {result.error}"
            
            # Update position
            position.status = 'closed'
            
            # Calculate P&L
            pnl = self._calculate_pnl(position, result)
            
            # Log trade
            self._log_position_trade(position_id, 'close', result, reason, pnl)
            
            logger.info(f"Position closed: {position_id} - Reason: {reason} - P&L: {pnl:.4f} BNB")
            return True, f"Position closed with P&L: {pnl:.4f} BNB"
            
        except Exception as e:
            logger.error(f"Failed to close position: {e}")
            return False, str(e)
    
    async def check_positions(self):
        """Monitor all open positions for take-profit/stop-loss triggers"""
        open_positions = [pos_id for pos_id, pos in self.positions.items() if pos.status == 'open']
        
        if not open_positions:
            return
        
        logger.info(f"Checking {len(open_positions)} open positions")
        
        for position_id in open_positions:
            try:
                await self._check_single_position(position_id)
            except Exception as e:
                logger.error(f"Error checking position {position_id}: {e}")
    
    async def _check_single_position(self, position_id: str):
        """Check a single position for exit triggers"""
        position = self.positions[position_id]
        
        # Get current price
        current_price = await self.executor.get_price(position.token_address, position.pair_address)
        if not current_price:
            return
        
        # Calculate current P&L percentage
        price_change_pct = ((current_price - position.entry_price) / position.entry_price) * 100
        
        # Check stop loss
        if price_change_pct <= self.config.stop_loss_pct:
            await self.close_position(position_id, f"stop_loss_{price_change_pct:.1f}%")
            return
        
        # Check take profit levels
        for level in self.config.take_profit_levels:
            profit_pct = (level - 1) * 100  # Convert multiplier to percentage
            if price_change_pct >= profit_pct:
                await self.close_position(position_id, f"take_profit_{profit_pct:.0f}%")
                return
    
    def _calculate_pnl(self, position: Position, sell_result: TradeResult) -> float:
        """Calculate P&L in BNB"""
        if not sell_result.amount_out:
            return 0.0
        
        bnb_received = sell_result.amount_out / 10**18  # Convert wei to BNB
        return bnb_received - position.amount_bnb
    
    def _log_position_trade(
        self, 
        position_id: str, 
        action: str, 
        result: TradeResult, 
        reason: str = None, 
        pnl: float = None
    ):
        """Log position trade to trades log"""
        position = self.positions[position_id]
        
        trade_entry = {
            'timestamp': result.timestamp,
            'position_id': position_id,
            'token': position.token_address,
            'action': action,
            'success': result.success,
            'tx_hash': result.tx_hash,
            'amount_bnb': position.amount_bnb,
            'amount_tokens': position.amount_tokens,
            'entry_price': position.entry_price,
            'safety_score': position.safety_score,
            'reason': reason,
            'pnl': pnl,
            'gas_used': result.gas_used,
            'gas_price': result.gas_price,
            'error': result.error,
            'paper_mode': self.config.paper_mode
        }
        
        self.trades_log.append(trade_entry)
        self._save_trades_log()
    
    def get_portfolio_summary(self) -> Dict:
        """Get current portfolio summary"""
        open_positions = [pos for pos in self.positions.values() if pos.status == 'open']
        closed_positions = [pos for pos in self.positions.values() if pos.status == 'closed']
        
        total_invested = sum(pos.amount_bnb for pos in self.positions.values())
        realized_pnl = sum(trade.get('pnl', 0) for trade in self.trades_log if trade['action'] == 'close')
        
        return {
            'total_positions': len(self.positions),
            'open_positions': len(open_positions),
            'closed_positions': len(closed_positions),
            'total_invested_bnb': total_invested,
            'realized_pnl_bnb': realized_pnl,
            'success_rate': len([p for p in closed_positions if any(t['pnl'] > 0 for t in self.trades_log if t['position_id'].startswith(p.token_address))]) / max(len(closed_positions), 1) * 100
        }

# Example usage and testing
if __name__ == "__main__":
    async def test_executor():
        """Test the executor in paper mode"""
        config = TradeConfig(paper_mode=True)
        executor = SniperExecutor(config)
        position_manager = PositionManager(executor, config)
        
        # Example token address (USDT on BSC)
        token_address = "0x55d398326f99059ff775485246999027b3197955"
        pair_address = "0x16b9a82891338f9ba80e2d6970fdda79d1eb0dae"  # USDT-WBNB pair
        
        logger.info("Testing paper trading...")
        
        # Test price fetch
        price = await executor.get_price(token_address, pair_address)
        logger.info(f"Current price: {price}")
        
        # Test opening position
        success, result = await position_manager.open_position(
            token_address, 
            pair_address, 
            0.1,  # 0.1 BNB
            25    # Safety score
        )
        
        if success:
            logger.info(f"Position opened: {result}")
            
            # Check positions
            await position_manager.check_positions()
            
            # Get portfolio summary
            summary = position_manager.get_portfolio_summary()
            logger.info(f"Portfolio summary: {summary}")
        else:
            logger.error(f"Failed to open position: {result}")
    
    # Run test
    asyncio.run(test_executor())
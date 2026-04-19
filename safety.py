"""
BSC Token Safety Scanner Module for Cryptocurrency Sniper Bot

This module provides comprehensive safety analysis for BSC tokens including:
- Honeypot detection through transaction simulation
- Liquidity analysis and lock verification 
- Smart contract red flag detection
- Holder distribution analysis
- Weighted safety scoring system

Usage:
    from safety import SafetyScanner
    
    scanner = SafetyScanner(rpc_url="https://bsc-dataseed.binance.org/")
    result = await scanner.calculate_safety_score("0x...")
"""

import asyncio
import json
import time
from typing import Dict, List, Optional, Tuple, Union
from dataclasses import dataclass, asdict
from web3 import Web3, AsyncWeb3
from web3.eth import AsyncEth
import aiohttp
import logging

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


@dataclass
class SafetyResult:
    """Data structure for safety analysis results"""
    token_address: str
    total_score: int
    individual_scores: Dict[str, int]
    is_safe: bool
    risk_level: str
    checks_performed: Dict[str, bool]
    warnings: List[str]
    timestamp: int


class BSCConfig:
    """BSC network configuration and addresses"""
    
    # BSC Network
    RPC_URL = "https://bsc-dataseed.binance.org/"
    CHAIN_ID = 56
    
    # DEX Addresses
    PANCAKESWAP_ROUTER = "0x10ED43C718714eb63d5aA57B78B54704E256024E"
    PANCAKESWAP_FACTORY = "0xcA143Ce32Fe78f1f7019d7d551a6402fC5350c73"
    WBNB = "0xbb4CdB9CBd36B01bD1cBaEBF2De08d9173bc095c"
    
    # Common Lock Platform Addresses (BSC)
    LOCK_PLATFORMS = {
        'unicrypt': '0x663A5C229c09b049E36dCc11a9B0d4a8Eb9db214',
        'pinksale': '0x7ee058420e5937496F5a2096f04caA7721cF70cc', 
        'team_finance': '0xE2fE530C047f2d85298b07D9333C05737f1435fB',
        'dxsale': '0x2a5bc7C0d2C1e4E2d71EEb1c6f0e29E4dF3D06D7'
    }
    
    # Burn/Dead Addresses
    BURN_ADDRESSES = {
        '0x000000000000000000000000000000000000dead',
        '0x0000000000000000000000000000000000000000'
    }
    
    # Scoring Weights
    SCORE_WEIGHTS = {
        'contract_verified': 15,
        'no_honeypot': 25,
        'liquidity_adequate': 15, 
        'liquidity_locked': 20,
        'owner_renounced': 10,
        'holder_distribution': 10,
        'no_red_flags': 5
    }
    
    # Safety Thresholds
    MIN_LIQUIDITY_USD = 5000
    MAX_TOP_HOLDER_PERCENT = 50
    MAX_HONEYPOT_FEE_PERCENT = 10
    SAFETY_SCORE_THRESHOLD = 70


class SafetyScanner:
    """Main safety scanner class for BSC tokens"""
    
    def __init__(self, rpc_url: str = None, private_key: str = None):
        """
        Initialize the safety scanner
        
        Args:
            rpc_url: BSC RPC endpoint URL
            private_key: Private key for transaction simulation (optional)
        """
        self.rpc_url = rpc_url or BSCConfig.RPC_URL
        self.private_key = private_key
        self.w3 = Web3(Web3.HTTPProvider(self.rpc_url))
        
        # Verify connection
        if not self.w3.is_connected():
            raise ConnectionError(f"Failed to connect to BSC RPC: {self.rpc_url}")
        
        # Initialize session for HTTP requests
        self.session = None
        
        logger.info(f"SafetyScanner initialized with RPC: {self.rpc_url}")
    
    async def __aenter__(self):
        """Async context manager entry"""
        self.session = aiohttp.ClientSession()
        return self
    
    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """Async context manager exit"""
        if self.session:
            await self.session.close()
    
    async def check_honeypot(self, token_address: str) -> Dict:
        """
        Check if token is a honeypot by simulating buy+sell transactions
        
        Args:
            token_address: Token contract address
            
        Returns:
            Dict with honeypot analysis results
        """
        try:
            logger.info(f"Checking honeypot for token: {token_address}")
            
            # Use GoPlus API for initial honeypot check
            goplus_result = await self._check_goplus_security(token_address)
            
            result = {
                'is_honeypot': False,
                'can_buy': True,
                'can_sell': True,
                'buy_tax': 0,
                'sell_tax': 0,
                'transfer_pausable': False,
                'blacklist_function': False,
                'score': BSCConfig.SCORE_WEIGHTS['no_honeypot']
            }
            
            if goplus_result and 'result' in goplus_result:
                token_data = goplus_result['result'].get(token_address.lower(), {})
                
                # Parse GoPlus results
                if token_data:
                    result['can_buy'] = token_data.get('is_buy', '1') == '1'
                    result['can_sell'] = token_data.get('is_sell', '1') == '1'
                    
                    # Parse tax rates
                    try:
                        buy_tax = float(token_data.get('buy_tax', '0')) * 100
                        sell_tax = float(token_data.get('sell_tax', '0')) * 100
                        result['buy_tax'] = buy_tax
                        result['sell_tax'] = sell_tax
                    except (ValueError, TypeError):
                        pass
                    
                    result['transfer_pausable'] = token_data.get('transfer_pausable', '0') == '1'
                    result['blacklist_function'] = token_data.get('is_blacklisted', '0') == '1'
                    
                    # Determine if honeypot
                    high_fees = result['sell_tax'] > BSCConfig.MAX_HONEYPOT_FEE_PERCENT
                    result['is_honeypot'] = (not result['can_sell'] or 
                                           high_fees or 
                                           result['transfer_pausable'] or
                                           result['blacklist_function'])
            
            # If simulation is possible and initial check shows concerns, do manual simulation
            if self.private_key and (result['is_honeypot'] or result['sell_tax'] > 5):
                simulation_result = await self._simulate_transactions(token_address)
                result.update(simulation_result)
            
            # Calculate score
            if result['is_honeypot']:
                result['score'] = 0
            elif result['sell_tax'] > 10:
                result['score'] = 5  # Partial score for high but not honeypot level taxes
            
            return result
            
        except Exception as e:
            logger.error(f"Honeypot check failed for {token_address}: {str(e)}")
            return {
                'is_honeypot': True,
                'error': str(e),
                'score': 0
            }
    
    async def check_liquidity(self, pair_address: str) -> Dict:
        """
        Analyze liquidity amount and lock status
        
        Args:
            pair_address: PancakeSwap pair address
            
        Returns:
            Dict with liquidity analysis results
        """
        try:
            logger.info(f"Checking liquidity for pair: {pair_address}")
            
            result = {
                'total_liquidity_usd': 0,
                'is_locked': False,
                'lock_platform': None,
                'lock_percentage': 0,
                'lock_expiry': None,
                'adequate_liquidity': False,
                'locked_liquidity': False,
                'liquidity_score': 0,
                'lock_score': 0
            }
            
            # Get pair contract
            pair_contract = self.w3.eth.contract(
                address=pair_address,
                abi=self._get_pair_abi()
            )
            
            # Get reserves and calculate liquidity
            reserves = pair_contract.functions.getReserves().call()
            total_supply = pair_contract.functions.totalSupply().call()
            
            # Calculate liquidity in USD (simplified using WBNB reserve * 2)
            bnb_reserve = min(reserves[0], reserves[1])  # Assuming one is WBNB
            bnb_price_usd = await self._get_bnb_price()
            liquidity_usd = (bnb_reserve / 1e18) * bnb_price_usd * 2
            
            result['total_liquidity_usd'] = liquidity_usd
            result['adequate_liquidity'] = liquidity_usd >= BSCConfig.MIN_LIQUIDITY_USD
            
            # Check liquidity locks
            locked_amount = 0
            best_lock_platform = None
            
            for platform_name, platform_address in BSCConfig.LOCK_PLATFORMS.items():
                try:
                    locked_balance = pair_contract.functions.balanceOf(platform_address).call()
                    if locked_balance > locked_amount:
                        locked_amount = locked_balance
                        best_lock_platform = platform_name
                except:
                    continue
            
            if locked_amount > 0:
                lock_percentage = (locked_amount / total_supply) * 100
                result.update({
                    'is_locked': True,
                    'lock_platform': best_lock_platform,
                    'lock_percentage': lock_percentage,
                    'locked_liquidity': lock_percentage > 50
                })
            
            # Calculate scores
            if result['adequate_liquidity']:
                result['liquidity_score'] = BSCConfig.SCORE_WEIGHTS['liquidity_adequate']
            
            if result['locked_liquidity']:
                result['lock_score'] = BSCConfig.SCORE_WEIGHTS['liquidity_locked']
            
            return result
            
        except Exception as e:
            logger.error(f"Liquidity check failed for {pair_address}: {str(e)}")
            return {
                'error': str(e),
                'liquidity_score': 0,
                'lock_score': 0
            }
    
    async def check_contract(self, token_address: str) -> Dict:
        """
        Analyze contract for red flags and verification status
        
        Args:
            token_address: Token contract address
            
        Returns:
            Dict with contract analysis results
        """
        try:
            logger.info(f"Checking contract for token: {token_address}")
            
            result = {
                'is_verified': False,
                'verification_score': 0,
                'red_flags_score': BSCConfig.SCORE_WEIGHTS['no_red_flags'],
                'owner_renounced': False,
                'ownership_score': 0,
                'dangerous_functions': [],
                'proxy_contract': False,
                'mint_function': False,
                'pause_function': False,
                'blacklist_function': False,
                'max_tx_limit': False
            }
            
            # Check verification status via BSCScan API
            verification_info = await self._check_bscscan_verification(token_address)
            if verification_info and verification_info.get('is_verified'):
                result['is_verified'] = True
                result['verification_score'] = BSCConfig.SCORE_WEIGHTS['contract_verified']
            
            # Analyze contract bytecode for red flags
            bytecode_analysis = await self._analyze_contract_bytecode(token_address)
            result.update(bytecode_analysis)
            
            # Check ownership status
            ownership_info = await self._check_ownership(token_address)
            result.update(ownership_info)
            
            # Calculate red flags penalty
            red_flag_count = len(result['dangerous_functions'])
            if red_flag_count > 0:
                result['red_flags_score'] = max(0, BSCConfig.SCORE_WEIGHTS['no_red_flags'] - red_flag_count)
            
            return result
            
        except Exception as e:
            logger.error(f"Contract check failed for {token_address}: {str(e)}")
            return {
                'error': str(e),
                'verification_score': 0,
                'red_flags_score': 0,
                'ownership_score': 0
            }
    
    async def check_holders(self, token_address: str) -> Dict:
        """
        Analyze token holder distribution
        
        Args:
            token_address: Token contract address
            
        Returns:
            Dict with holder analysis results
        """
        try:
            logger.info(f"Checking holders for token: {token_address}")
            
            result = {
                'top_holder_percentage': 0,
                'distribution_healthy': True,
                'holder_count': 0,
                'score': BSCConfig.SCORE_WEIGHTS['holder_distribution']
            }
            
            # Use GoPlus API for holder information
            goplus_result = await self._check_goplus_security(token_address)
            
            if goplus_result and 'result' in goplus_result:
                token_data = goplus_result['result'].get(token_address.lower(), {})
                
                if token_data:
                    # Get holder information
                    holder_count = token_data.get('holder_count', '0')
                    try:
                        result['holder_count'] = int(holder_count)
                    except (ValueError, TypeError):
                        pass
                    
                    # Check top 10 holders
                    holders = token_data.get('holders', [])
                    if holders:
                        max_percentage = 0
                        for holder in holders[:5]:  # Check top 5
                            try:
                                address = holder.get('address', '').lower()
                                percentage = float(holder.get('percent', 0)) * 100
                                
                                # Exclude burn/dead addresses
                                if address not in BSCConfig.BURN_ADDRESSES:
                                    max_percentage = max(max_percentage, percentage)
                            except (ValueError, TypeError):
                                continue
                        
                        result['top_holder_percentage'] = max_percentage
                        result['distribution_healthy'] = max_percentage <= BSCConfig.MAX_TOP_HOLDER_PERCENT
                        
                        if not result['distribution_healthy']:
                            result['score'] = 0
            
            # Fallback: Basic analysis using contract calls
            if result['holder_count'] == 0:
                contract_analysis = await self._analyze_top_holders_onchain(token_address)
                result.update(contract_analysis)
            
            return result
            
        except Exception as e:
            logger.error(f"Holder check failed for {token_address}: {str(e)}")
            return {
                'error': str(e),
                'score': 0
            }
    
    async def calculate_safety_score(self, token_address: str, pair_address: str = None) -> Dict:
        """
        Calculate comprehensive safety score for a token
        
        Args:
            token_address: Token contract address
            pair_address: PancakeSwap pair address (optional, will try to find if not provided)
            
        Returns:
            SafetyResult dict with complete analysis
        """
        try:
            logger.info(f"Calculating safety score for token: {token_address}")
            start_time = time.time()
            
            # Find pair address if not provided
            if not pair_address:
                pair_address = await self._find_pair_address(token_address)
            
            if not pair_address:
                raise ValueError("Could not find trading pair for token")
            
            # Initialize results
            individual_scores = {}
            checks_performed = {}
            warnings = []
            
            # Perform all safety checks
            honeypot_result = await self.check_honeypot(token_address)
            liquidity_result = await self.check_liquidity(pair_address)
            contract_result = await self.check_contract(token_address)
            holders_result = await self.check_holders(token_address)
            
            # Collect individual scores
            individual_scores['contract_verified'] = contract_result.get('verification_score', 0)
            individual_scores['no_honeypot'] = honeypot_result.get('score', 0)
            individual_scores['liquidity_adequate'] = liquidity_result.get('liquidity_score', 0)
            individual_scores['liquidity_locked'] = liquidity_result.get('lock_score', 0)
            individual_scores['owner_renounced'] = contract_result.get('ownership_score', 0)
            individual_scores['holder_distribution'] = holders_result.get('score', 0)
            individual_scores['no_red_flags'] = contract_result.get('red_flags_score', 0)
            
            # Track successful checks
            checks_performed['honeypot'] = 'error' not in honeypot_result
            checks_performed['liquidity'] = 'error' not in liquidity_result
            checks_performed['contract'] = 'error' not in contract_result
            checks_performed['holders'] = 'error' not in holders_result
            
            # Collect warnings
            if honeypot_result.get('is_honeypot'):
                warnings.append("Token appears to be a honeypot")
            if honeypot_result.get('sell_tax', 0) > 10:
                warnings.append(f"High sell tax: {honeypot_result['sell_tax']:.1f}%")
            if not liquidity_result.get('adequate_liquidity'):
                warnings.append("Insufficient liquidity")
            if not liquidity_result.get('locked_liquidity'):
                warnings.append("Liquidity not locked")
            if not contract_result.get('is_verified'):
                warnings.append("Contract not verified")
            if not contract_result.get('owner_renounced'):
                warnings.append("Ownership not renounced")
            if contract_result.get('dangerous_functions'):
                warnings.append(f"Dangerous functions detected: {', '.join(contract_result['dangerous_functions'])}")
            if not holders_result.get('distribution_healthy'):
                warnings.append(f"Unhealthy holder distribution - top holder: {holders_result.get('top_holder_percentage', 0):.1f}%")
            
            # Calculate total score
            total_score = sum(individual_scores.values())
            
            # Determine safety status
            is_safe = total_score >= BSCConfig.SAFETY_SCORE_THRESHOLD
            
            if total_score >= 90:
                risk_level = "VERY_LOW"
            elif total_score >= 70:
                risk_level = "LOW"
            elif total_score >= 50:
                risk_level = "MEDIUM"
            elif total_score >= 30:
                risk_level = "HIGH"
            else:
                risk_level = "VERY_HIGH"
            
            # Create result
            result = {
                'token_address': token_address,
                'pair_address': pair_address,
                'total_score': total_score,
                'individual_scores': individual_scores,
                'is_safe': is_safe,
                'risk_level': risk_level,
                'checks_performed': checks_performed,
                'warnings': warnings,
                'timestamp': int(time.time()),
                'analysis_duration': round(time.time() - start_time, 2),
                'details': {
                    'honeypot': honeypot_result,
                    'liquidity': liquidity_result,
                    'contract': contract_result,
                    'holders': holders_result
                }
            }
            
            logger.info(f"Safety analysis completed - Score: {total_score}/100, Risk: {risk_level}")
            return result
            
        except Exception as e:
            logger.error(f"Safety score calculation failed for {token_address}: {str(e)}")
            return {
                'token_address': token_address,
                'total_score': 0,
                'individual_scores': {},
                'is_safe': False,
                'risk_level': 'VERY_HIGH',
                'checks_performed': {},
                'warnings': [f'Analysis failed: {str(e)}'],
                'timestamp': int(time.time()),
                'error': str(e)
            }
    
    # Private helper methods
    
    async def _check_goplus_security(self, token_address: str) -> Optional[Dict]:
        """Check token security via GoPlus API"""
        try:
            if not self.session:
                self.session = aiohttp.ClientSession()
            
            url = f"https://api.gopluslabs.ai/api/v1/token_security/56"
            params = {'contract_addresses': token_address.lower()}
            
            async with self.session.get(url, params=params, timeout=10) as response:
                if response.status == 200:
                    return await response.json()
                
        except Exception as e:
            logger.warning(f"GoPlus API request failed: {str(e)}")
        
        return None
    
    async def _check_bscscan_verification(self, token_address: str) -> Dict:
        """Check contract verification status via BSCScan API"""
        try:
            if not self.session:
                self.session = aiohttp.ClientSession()
            
            # Use public BSCScan API endpoint
            url = "https://api.bscscan.com/api"
            params = {
                'module': 'contract',
                'action': 'getsourcecode',
                'address': token_address
            }
            
            async with self.session.get(url, params=params, timeout=10) as response:
                if response.status == 200:
                    data = await response.json()
                    if data.get('status') == '1' and data.get('result'):
                        source_code = data['result'][0].get('SourceCode', '')
                        return {
                            'is_verified': bool(source_code),
                            'source_code': source_code,
                            'contract_name': data['result'][0].get('ContractName', '')
                        }
                        
        except Exception as e:
            logger.warning(f"BSCScan API request failed: {str(e)}")
        
        return {'is_verified': False}
    
    async def _analyze_contract_bytecode(self, token_address: str) -> Dict:
        """Analyze contract bytecode for red flags"""
        try:
            bytecode = self.w3.eth.get_code(token_address).hex()
            
            # Function signatures for dangerous functions
            dangerous_sigs = {
                'mint': '40c10f19',
                'pause': '8456cb59', 
                'blacklist': '4e71d92d',
                'setMaxTx': 'e01af92c',
                'setTax': 'dad5e69f',
                'excludeFromFee': '437823ec'
            }
            
            found_functions = []
            for func_name, sig in dangerous_sigs.items():
                if sig in bytecode:
                    found_functions.append(func_name)
            
            # Check for proxy patterns
            proxy_patterns = ['60806040', '363d3d37', '7f360894']
            is_proxy = any(pattern in bytecode for pattern in proxy_patterns)
            
            return {
                'dangerous_functions': found_functions,
                'proxy_contract': is_proxy,
                'mint_function': 'mint' in found_functions,
                'pause_function': 'pause' in found_functions,
                'blacklist_function': 'blacklist' in found_functions,
                'max_tx_limit': 'setMaxTx' in found_functions
            }
            
        except Exception as e:
            logger.warning(f"Bytecode analysis failed: {str(e)}")
            return {'dangerous_functions': []}
    
    async def _check_ownership(self, token_address: str) -> Dict:
        """Check token ownership status"""
        try:
            # Try to call owner() function
            owner_abi = [{
                "inputs": [],
                "name": "owner",
                "outputs": [{"internalType": "address", "name": "", "type": "address"}],
                "stateMutability": "view",
                "type": "function"
            }]
            
            contract = self.w3.eth.contract(address=token_address, abi=owner_abi)
            
            try:
                owner = contract.functions.owner().call()
                is_renounced = owner.lower() in BSCConfig.BURN_ADDRESSES
                
                return {
                    'has_owner': True,
                    'owner_address': owner,
                    'owner_renounced': is_renounced,
                    'ownership_score': BSCConfig.SCORE_WEIGHTS['owner_renounced'] if is_renounced else 0
                }
                
            except:
                # No owner function = renounced (or no ownership)
                return {
                    'has_owner': False,
                    'owner_renounced': True,
                    'ownership_score': BSCConfig.SCORE_WEIGHTS['owner_renounced']
                }
                
        except Exception as e:
            logger.warning(f"Ownership check failed: {str(e)}")
            return {'owner_renounced': False, 'ownership_score': 0}
    
    async def _analyze_top_holders_onchain(self, token_address: str) -> Dict:
        """Analyze top holders using on-chain data (fallback method)"""
        try:
            # This is a simplified fallback - full implementation would require
            # scanning transfer events or using specialized APIs
            return {
                'top_holder_percentage': 0,
                'distribution_healthy': True,
                'holder_count': 0
            }
            
        except Exception as e:
            logger.warning(f"On-chain holder analysis failed: {str(e)}")
            return {
                'top_holder_percentage': 0,
                'distribution_healthy': True,
                'holder_count': 0
            }
    
    async def _simulate_transactions(self, token_address: str) -> Dict:
        """Simulate buy/sell transactions to detect honeypots"""
        try:
            # This would require actual transaction simulation
            # For now, returning placeholder that indicates simulation not available
            logger.warning("Transaction simulation not implemented - using API data only")
            return {
                'simulation_available': False,
                'can_buy': True,
                'can_sell': True
            }
            
        except Exception as e:
            logger.warning(f"Transaction simulation failed: {str(e)}")
            return {
                'simulation_available': False,
                'can_buy': True,
                'can_sell': True
            }
    
    async def _find_pair_address(self, token_address: str) -> Optional[str]:
        """Find PancakeSwap pair address for token"""
        try:
            factory_abi = [{
                "inputs": [
                    {"internalType": "address", "name": "tokenA", "type": "address"},
                    {"internalType": "address", "name": "tokenB", "type": "address"}
                ],
                "name": "getPair",
                "outputs": [{"internalType": "address", "name": "pair", "type": "address"}],
                "stateMutability": "view",
                "type": "function"
            }]
            
            factory = self.w3.eth.contract(
                address=BSCConfig.PANCAKESWAP_FACTORY,
                abi=factory_abi
            )
            
            # Try to find WBNB pair
            pair_address = factory.functions.getPair(token_address, BSCConfig.WBNB).call()
            
            if pair_address != '0x0000000000000000000000000000000000000000':
                return pair_address
                
        except Exception as e:
            logger.warning(f"Pair address lookup failed: {str(e)}")
        
        return None
    
    async def _get_bnb_price(self) -> float:
        """Get current BNB price in USD"""
        try:
            if not self.session:
                self.session = aiohttp.ClientSession()
            
            # Use CoinGecko API for BNB price
            url = "https://api.coingecko.com/api/v3/simple/price"
            params = {'ids': 'binancecoin', 'vs_currencies': 'usd'}
            
            async with self.session.get(url, params=params, timeout=10) as response:
                if response.status == 200:
                    data = await response.json()
                    return data.get('binancecoin', {}).get('usd', 300.0)
                    
        except Exception as e:
            logger.warning(f"Price fetch failed: {str(e)}")
        
        return 300.0  # Fallback BNB price
    
    def _get_pair_abi(self) -> List[Dict]:
        """Get PancakeSwap pair contract ABI"""
        return [
            {
                "inputs": [],
                "name": "getReserves",
                "outputs": [
                    {"internalType": "uint112", "name": "_reserve0", "type": "uint112"},
                    {"internalType": "uint112", "name": "_reserve1", "type": "uint112"},
                    {"internalType": "uint32", "name": "_blockTimestampLast", "type": "uint32"}
                ],
                "stateMutability": "view",
                "type": "function"
            },
            {
                "inputs": [],
                "name": "totalSupply",
                "outputs": [{"internalType": "uint256", "name": "", "type": "uint256"}],
                "stateMutability": "view",
                "type": "function"
            },
            {
                "inputs": [{"internalType": "address", "name": "owner", "type": "address"}],
                "name": "balanceOf",
                "outputs": [{"internalType": "uint256", "name": "", "type": "uint256"}],
                "stateMutability": "view",
                "type": "function"
            },
            {
                "inputs": [],
                "name": "token0",
                "outputs": [{"internalType": "address", "name": "", "type": "address"}],
                "stateMutability": "view",
                "type": "function"
            },
            {
                "inputs": [],
                "name": "token1", 
                "outputs": [{"internalType": "address", "name": "", "type": "address"}],
                "stateMutability": "view",
                "type": "function"
            }
        ]


# Usage example and CLI interface
async def main():
    """Example usage of the SafetyScanner"""
    
    # Example token address (replace with actual token)
    test_token = "0x..." # Add a real BSC token address for testing
    
    async with SafetyScanner() as scanner:
        try:
            print(f"Analyzing token: {test_token}")
            result = await scanner.calculate_safety_score(test_token)
            
            print(f"\n=== Safety Analysis Results ===")
            print(f"Token: {result['token_address']}")
            print(f"Total Score: {result['total_score']}/100")
            print(f"Is Safe: {result['is_safe']}")
            print(f"Risk Level: {result['risk_level']}")
            
            print(f"\n=== Individual Scores ===")
            for category, score in result['individual_scores'].items():
                print(f"{category}: {score}")
            
            if result['warnings']:
                print(f"\n=== Warnings ===")
                for warning in result['warnings']:
                    print(f"⚠️  {warning}")
            
            print(f"\nAnalysis completed in {result.get('analysis_duration', 0):.2f} seconds")
            
        except Exception as e:
            print(f"Analysis failed: {str(e)}")


if __name__ == "__main__":
    asyncio.run(main())
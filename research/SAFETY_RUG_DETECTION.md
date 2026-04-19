# Cryptocurrency Safety & Rug Detection Guide

## Table of Contents
1. [Honeypot Detection](#honeypot-detection)
2. [Liquidity Analysis](#liquidity-analysis)
3. [Contract Analysis](#contract-analysis)
4. [Rug Pull Patterns](#rug-pull-patterns)
5. [Safety Scoring System](#safety-scoring-system)
6. [Tools & APIs](#tools--apis)
7. [Implementation Examples](#implementation-examples)

---

## 1. Honeypot Detection

Honeypot tokens are designed to allow buying but prevent selling through various mechanisms. Here's how to detect them:

### 1.1 Common Honeypot Mechanisms

#### Transfer Restrictions
- **Blacklist functionality**: Owner can blacklist addresses
- **Whitelist only**: Only whitelisted addresses can trade
- **Maximum transaction limits**: Artificially low sell limits
- **Time-based restrictions**: Cooldown periods between transactions
- **Hidden fees**: Excessive taxes that make selling unprofitable

#### Detection Methods

```python
import web3
from web3 import Web3
import requests
import json
from typing import Dict, List, Optional, Tuple

class HoneypotDetector:
    def __init__(self, rpc_url: str, private_key: str):
        self.w3 = Web3(Web3.HTTPProvider(rpc_url))
        self.account = self.w3.eth.account.from_key(private_key)
        
    def simulate_buy_sell(self, token_address: str, router_address: str, 
                         weth_address: str, test_amount: int = 1000000000000000) -> Dict:
        """
        Simulate buy and sell transactions to detect honeypots
        Returns dict with buy_success, sell_success, and error details
        """
        try:
            # Load router ABI (Uniswap V2 Router)
            router_abi = self._get_router_abi()
            router = self.w3.eth.contract(address=router_address, abi=router_abi)
            
            # Simulate buy transaction
            buy_result = self._simulate_buy(router, token_address, weth_address, test_amount)
            
            if not buy_result['success']:
                return {
                    'is_honeypot': True,
                    'reason': 'Cannot buy token',
                    'buy_success': False,
                    'sell_success': False,
                    'error': buy_result['error']
                }
            
            # Calculate expected token amount from buy
            expected_tokens = buy_result['tokens_out']
            
            # Simulate sell transaction
            sell_result = self._simulate_sell(router, token_address, weth_address, expected_tokens)
            
            return {
                'is_honeypot': not sell_result['success'],
                'reason': sell_result['error'] if not sell_result['success'] else None,
                'buy_success': buy_result['success'],
                'sell_success': sell_result['success'],
                'buy_gas': buy_result['gas'],
                'sell_gas': sell_result['gas'],
                'sell_tax': sell_result.get('tax_percentage', 0)
            }
            
        except Exception as e:
            return {
                'is_honeypot': True,
                'reason': f'Simulation failed: {str(e)}',
                'buy_success': False,
                'sell_success': False,
                'error': str(e)
            }
    
    def _simulate_buy(self, router, token_address: str, weth_address: str, 
                     eth_amount: int) -> Dict:
        """Simulate buying tokens with ETH"""
        try:
            # Get amounts out for buy
            amounts_out = router.functions.getAmountsOut(
                eth_amount, 
                [weth_address, token_address]
            ).call()
            
            # Simulate the swap
            swap_data = router.functions.swapExactETHForTokens(
                amounts_out[1] * 95 // 100,  # 5% slippage
                [weth_address, token_address],
                self.account.address,
                int(self.w3.eth.get_block('latest')['timestamp']) + 300
            ).build_transaction({
                'from': self.account.address,
                'value': eth_amount,
                'gas': 300000,
                'gasPrice': self.w3.eth.gas_price
            })
            
            # Estimate gas
            gas_estimate = self.w3.eth.estimate_gas(swap_data)
            
            return {
                'success': True,
                'tokens_out': amounts_out[1],
                'gas': gas_estimate,
                'error': None
            }
            
        except Exception as e:
            return {
                'success': False,
                'tokens_out': 0,
                'gas': 0,
                'error': str(e)
            }
    
    def _simulate_sell(self, router, token_address: str, weth_address: str, 
                      token_amount: int) -> Dict:
        """Simulate selling tokens for ETH"""
        try:
            # Get amounts out for sell
            amounts_out = router.functions.getAmountsOut(
                token_amount,
                [token_address, weth_address]
            ).call()
            
            eth_out = amounts_out[1]
            
            # Simulate the swap
            swap_data = router.functions.swapExactTokensForETH(
                token_amount,
                eth_out * 95 // 100,  # 5% slippage
                [token_address, weth_address],
                self.account.address,
                int(self.w3.eth.get_block('latest')['timestamp']) + 300
            ).build_transaction({
                'from': self.account.address,
                'gas': 300000,
                'gasPrice': self.w3.eth.gas_price
            })
            
            # Estimate gas
            gas_estimate = self.w3.eth.estimate_gas(swap_data)
            
            # Calculate tax percentage (simplified)
            expected_eth = token_amount  # This should be calculated properly
            actual_eth = eth_out
            tax_percentage = max(0, (expected_eth - actual_eth) / expected_eth * 100)
            
            return {
                'success': True,
                'eth_out': eth_out,
                'gas': gas_estimate,
                'tax_percentage': tax_percentage,
                'error': None
            }
            
        except Exception as e:
            return {
                'success': False,
                'eth_out': 0,
                'gas': 0,
                'tax_percentage': 0,
                'error': str(e)
            }
    
    def check_transfer_restrictions(self, token_address: str) -> Dict:
        """Check for common transfer restrictions in token contract"""
        try:
            # Load token contract
            token_abi = self._get_erc20_abi()
            token = self.w3.eth.contract(address=token_address, abi=token_abi)
            
            restrictions = {
                'has_blacklist': False,
                'has_whitelist': False,
                'has_max_tx': False,
                'has_cooldown': False,
                'has_pause': False,
                'owner_functions': []
            }
            
            # Check contract bytecode for common restriction patterns
            bytecode = self.w3.eth.get_code(token_address).hex()
            
            # Common function signatures for restrictions
            blacklist_sigs = ['4e71d92d']  # blacklist(address)
            whitelist_sigs = ['10154bad']  # whitelist(address)
            max_tx_sigs = ['70a08231']     # maxTxAmount
            pause_sigs = ['8456cb59']      # pause()
            
            if any(sig in bytecode for sig in blacklist_sigs):
                restrictions['has_blacklist'] = True
            
            if any(sig in bytecode for sig in whitelist_sigs):
                restrictions['has_whitelist'] = True
            
            if any(sig in bytecode for sig in pause_sigs):
                restrictions['has_pause'] = True
            
            return restrictions
            
        except Exception as e:
            return {'error': str(e)}
    
    def _get_router_abi(self) -> List:
        """Returns Uniswap V2 Router ABI"""
        return [
            {
                "inputs": [
                    {"internalType": "uint256", "name": "amountIn", "type": "uint256"},
                    {"internalType": "address[]", "name": "path", "type": "address[]"}
                ],
                "name": "getAmountsOut",
                "outputs": [
                    {"internalType": "uint256[]", "name": "amounts", "type": "uint256[]"}
                ],
                "stateMutability": "view",
                "type": "function"
            },
            # Add more ABI entries as needed
        ]
    
    def _get_erc20_abi(self) -> List:
        """Returns basic ERC20 ABI"""
        return [
            {
                "constant": True,
                "inputs": [{"name": "_owner", "type": "address"}],
                "name": "balanceOf",
                "outputs": [{"name": "balance", "type": "uint256"}],
                "type": "function"
            },
            # Add more ABI entries as needed
        ]
```

### 1.2 Advanced Honeypot Detection

```python
class AdvancedHoneypotDetector:
    def __init__(self, rpc_url: str):
        self.w3 = Web3(Web3.HTTPProvider(rpc_url))
    
    def detect_hidden_modifiers(self, token_address: str) -> Dict:
        """Detect hidden modifiers that could prevent selling"""
        try:
            bytecode = self.w3.eth.get_code(token_address).hex()
            
            # Common hidden modifier patterns
            patterns = {
                'only_owner': '8da5cb5b',           # owner()
                'when_not_paused': '5c975abb',      # paused()
                'only_whitelisted': '3af32abf',     # whitelisted()
                'anti_bot': 'dd62ed3e',             # isBot()
                'max_sell_check': '70a08231',       # balanceOf for max sell calc
                'time_lock': '42966c68',            # timelock
                'launch_block': '48cd4cb1'          # launchBlock
            }
            
            detected_patterns = {}
            for name, pattern in patterns.items():
                detected_patterns[name] = pattern in bytecode
            
            # Calculate risk score based on detected patterns
            risk_score = sum(detected_patterns.values()) * 15  # Max 105
            
            return {
                'detected_patterns': detected_patterns,
                'risk_score': min(risk_score, 100),
                'is_high_risk': risk_score > 60
            }
            
        except Exception as e:
            return {'error': str(e)}
    
    def check_function_existence(self, token_address: str) -> Dict:
        """Check for existence of dangerous functions"""
        dangerous_functions = {
            # Function signatures for risky functions
            'setMaxTxAmount': 'ba8deb9b',
            'setMaxWalletSize': '75f0a874',
            'setBuyTax': 'dad5e69f',
            'setSellTax': 'bbc0c742',
            'enableTrading': '293230b8',
            'blacklistAddress': 'e55096b0',
            'pause': '8456cb59',
            'mint': '40c10f19',
            'burn': '42966c68',
            'renounceOwnership': '715018a6'
        }
        
        try:
            bytecode = self.w3.eth.get_code(token_address).hex()
            
            found_functions = {}
            for func_name, sig in dangerous_functions.items():
                found_functions[func_name] = sig in bytecode
            
            return {
                'dangerous_functions': found_functions,
                'function_count': sum(found_functions.values()),
                'risk_level': 'HIGH' if sum(found_functions.values()) > 5 else 'MEDIUM' if sum(found_functions.values()) > 2 else 'LOW'
            }
            
        except Exception as e:
            return {'error': str(e)}
```

---

## 2. Liquidity Analysis

Liquidity analysis is crucial for determining if a token can be traded safely and if the liquidity is locked to prevent rug pulls.

### 2.1 Liquidity Lock Verification

```python
class LiquidityAnalyzer:
    def __init__(self, rpc_url: str):
        self.w3 = Web3(Web3.HTTPProvider(rpc_url))
        
        # Lock platform addresses (Ethereum mainnet)
        self.lock_platforms = {
            'unicrypt': '0x663A5C229c09b049E36dCc11a9B0d4a8Eb9db214',
            'team_finance': '0xE2fE530C047f2d85298b07D9333C05737f1435fB',
            'pinksale': '0x407993575c91ce7643a4d4cCACc9A98c36eE1BBE',
            'dxsale': '0x2a5bc7C0d2C1e4E2d71EEb1c6f0e29E4dF3D06D7',
            'trustswap': '0xe2C1F4adf99cF062Bd8e9fABC0A56F5d8b74fB8B'
        }
    
    def analyze_liquidity_lock(self, pair_address: str, token_address: str) -> Dict:
        """Analyze liquidity lock status across multiple platforms"""
        results = {
            'is_locked': False,
            'lock_platform': None,
            'lock_amount': 0,
            'lock_expiry': None,
            'lock_percentage': 0,
            'total_liquidity': 0
        }
        
        try:
            # Get pair contract
            pair_abi = self._get_pair_abi()
            pair = self.w3.eth.contract(address=pair_address, abi=pair_abi)
            
            # Get total liquidity tokens
            total_supply = pair.functions.totalSupply().call()
            
            # Check each lock platform
            for platform_name, platform_address in self.lock_platforms.items():
                locked_balance = pair.functions.balanceOf(platform_address).call()
                
                if locked_balance > 0:
                    lock_percentage = (locked_balance / total_supply) * 100
                    
                    if lock_percentage > results['lock_percentage']:
                        results.update({
                            'is_locked': True,
                            'lock_platform': platform_name,
                            'lock_amount': locked_balance,
                            'lock_percentage': lock_percentage
                        })
                        
                        # Try to get lock expiry (platform specific)
                        expiry = self._get_lock_expiry(platform_address, pair_address)
                        if expiry:
                            results['lock_expiry'] = expiry
            
            results['total_liquidity'] = total_supply
            return results
            
        except Exception as e:
            return {'error': str(e)}
    
    def _get_lock_expiry(self, lock_address: str, pair_address: str) -> Optional[int]:
        """Get lock expiry timestamp (simplified)"""
        try:
            # This would need to be implemented for each lock platform
            # Each platform has different contract structures
            
            # Unicrypt example
            if lock_address.lower() == self.lock_platforms['unicrypt'].lower():
                return self._get_unicrypt_expiry(pair_address)
            
            return None
            
        except Exception:
            return None
    
    def _get_unicrypt_expiry(self, pair_address: str) -> Optional[int]:
        """Get Unicrypt lock expiry"""
        # Simplified - would need actual Unicrypt contract ABI
        return None
    
    def calculate_liquidity_health(self, pair_address: str, token_address: str) -> Dict:
        """Calculate overall liquidity health score"""
        try:
            pair_abi = self._get_pair_abi()
            pair = self.w3.eth.contract(address=pair_address, abi=pair_abi)
            
            # Get reserves
            reserves = pair.functions.getReserves().call()
            token0 = pair.functions.token0().call()
            token1 = pair.functions.token1().call()
            
            # Determine which is our token and which is ETH/WETH
            weth_address = '0xC02aaA39b223FE8D0A0e5C4F27eAD9083C756Cc2'  # Mainnet WETH
            
            if token0.lower() == token_address.lower():
                token_reserve = reserves[0]
                eth_reserve = reserves[1]
            else:
                token_reserve = reserves[1]
                eth_reserve = reserves[0]
            
            # Calculate metrics
            liquidity_usd = eth_reserve * 2 * self._get_eth_price()  # Approximate
            
            # Health score calculation
            health_score = 0
            
            # Liquidity amount (40 points max)
            if liquidity_usd > 100000:      # >$100k
                health_score += 40
            elif liquidity_usd > 50000:     # >$50k
                health_score += 30
            elif liquidity_usd > 10000:     # >$10k
                health_score += 20
            elif liquidity_usd > 1000:      # >$1k
                health_score += 10
            
            # Lock status (60 points max)
            lock_info = self.analyze_liquidity_lock(pair_address, token_address)
            if lock_info.get('is_locked'):
                if lock_info['lock_percentage'] > 95:
                    health_score += 60
                elif lock_info['lock_percentage'] > 80:
                    health_score += 45
                elif lock_info['lock_percentage'] > 50:
                    health_score += 30
                else:
                    health_score += 15
            
            return {
                'health_score': health_score,
                'liquidity_usd': liquidity_usd,
                'token_reserve': token_reserve,
                'eth_reserve': eth_reserve,
                'lock_info': lock_info
            }
            
        except Exception as e:
            return {'error': str(e)}
    
    def _get_eth_price(self) -> float:
        """Get current ETH price in USD (simplified)"""
        # In production, use a price oracle or API
        return 3000.0  # Placeholder
    
    def _get_pair_abi(self) -> List:
        """Returns Uniswap V2 Pair ABI"""
        return [
            {
                "constant": True,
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
                "constant": True,
                "inputs": [],
                "name": "totalSupply",
                "outputs": [{"internalType": "uint256", "name": "", "type": "uint256"}],
                "stateMutability": "view",
                "type": "function"
            },
            {
                "constant": True,
                "inputs": [{"internalType": "address", "name": "owner", "type": "address"}],
                "name": "balanceOf",
                "outputs": [{"internalType": "uint256", "name": "", "type": "uint256"}],
                "stateMutability": "view",
                "type": "function"
            },
            {
                "constant": True,
                "inputs": [],
                "name": "token0",
                "outputs": [{"internalType": "address", "name": "", "type": "address"}],
                "stateMutability": "view",
                "type": "function"
            },
            {
                "constant": True,
                "inputs": [],
                "name": "token1",
                "outputs": [{"internalType": "address", "name": "", "type": "address"}],
                "stateMutability": "view",
                "type": "function"
            }
        ]
```

### 2.2 Minimum Safe Liquidity Thresholds

```python
class LiquidityThresholds:
    @staticmethod
    def get_minimum_thresholds() -> Dict:
        """Define minimum safe liquidity thresholds by market cap"""
        return {
            'micro_cap': {      # <$100k mcap
                'min_liquidity_usd': 5000,
                'min_lock_percentage': 80,
                'min_lock_duration_days': 30
            },
            'small_cap': {      # $100k - $1M mcap
                'min_liquidity_usd': 25000,
                'min_lock_percentage': 90,
                'min_lock_duration_days': 90
            },
            'mid_cap': {        # $1M - $10M mcap
                'min_liquidity_usd': 100000,
                'min_lock_percentage': 95,
                'min_lock_duration_days': 180
            },
            'large_cap': {      # >$10M mcap
                'min_liquidity_usd': 500000,
                'min_lock_percentage': 95,
                'min_lock_duration_days': 365
            }
        }
    
    @staticmethod
    def assess_liquidity_safety(market_cap_usd: float, liquidity_usd: float, 
                               lock_percentage: float, lock_duration_days: int) -> Dict:
        """Assess if liquidity meets safety requirements"""
        thresholds = LiquidityThresholds.get_minimum_thresholds()
        
        # Determine market cap category
        if market_cap_usd < 100000:
            category = 'micro_cap'
        elif market_cap_usd < 1000000:
            category = 'small_cap'
        elif market_cap_usd < 10000000:
            category = 'mid_cap'
        else:
            category = 'large_cap'
        
        threshold = thresholds[category]
        
        # Check each requirement
        liquidity_ok = liquidity_usd >= threshold['min_liquidity_usd']
        lock_percentage_ok = lock_percentage >= threshold['min_lock_percentage']
        lock_duration_ok = lock_duration_days >= threshold['min_lock_duration_days']
        
        # Calculate safety score
        safety_score = 0
        if liquidity_ok:
            safety_score += 40
        if lock_percentage_ok:
            safety_score += 40
        if lock_duration_ok:
            safety_score += 20
        
        return {
            'category': category,
            'is_safe': all([liquidity_ok, lock_percentage_ok, lock_duration_ok]),
            'safety_score': safety_score,
            'requirements_met': {
                'liquidity': liquidity_ok,
                'lock_percentage': lock_percentage_ok,
                'lock_duration': lock_duration_ok
            },
            'thresholds': threshold
        }
```

---

## 3. Contract Analysis

Smart contract analysis helps identify potential red flags and malicious functions that could lead to rug pulls.

### 3.1 Red Flag Detection

```python
class ContractAnalyzer:
    def __init__(self, rpc_url: str, etherscan_api_key: str = None):
        self.w3 = Web3(Web3.HTTPProvider(rpc_url))
        self.etherscan_api = etherscan_api_key
        
    def analyze_contract_red_flags(self, token_address: str) -> Dict:
        """Comprehensive contract analysis for red flags"""
        results = {
            'verification_status': False,
            'proxy_pattern': False,
            'owner_functions': [],
            'mint_functions': [],
            'tax_functions': [],
            'blacklist_functions': [],
            'pause_functions': [],
            'hidden_fees': False,
            'risk_score': 0,
            'source_code': None
        }
        
        try:
            # Check verification status
            verification = self._check_verification(token_address)
            results['verification_status'] = verification['is_verified']
            results['source_code'] = verification.get('source_code')
            
            # Get contract bytecode
            bytecode = self.w3.eth.get_code(token_address).hex()
            
            # Analyze bytecode patterns
            bytecode_analysis = self._analyze_bytecode_patterns(bytecode)
            results.update(bytecode_analysis)
            
            # If verified, analyze source code
            if results['verification_status'] and results['source_code']:
                source_analysis = self._analyze_source_code(results['source_code'])
                results.update(source_analysis)
            
            # Calculate risk score
            results['risk_score'] = self._calculate_risk_score(results)
            
            return results
            
        except Exception as e:
            results['error'] = str(e)
            return results
    
    def _check_verification(self, token_address: str) -> Dict:
        """Check if contract is verified on Etherscan"""
        if not self.etherscan_api:
            return {'is_verified': False, 'source_code': None}
        
        try:
            url = f"https://api.etherscan.io/api"
            params = {
                'module': 'contract',
                'action': 'getsourcecode',
                'address': token_address,
                'apikey': self.etherscan_api
            }
            
            response = requests.get(url, params=params)
            data = response.json()
            
            if data['status'] == '1' and data['result'][0]['SourceCode']:
                return {
                    'is_verified': True,
                    'source_code': data['result'][0]['SourceCode'],
                    'contract_name': data['result'][0]['ContractName'],
                    'compiler_version': data['result'][0]['CompilerVersion']
                }
            
            return {'is_verified': False, 'source_code': None}
            
        except Exception as e:
            return {'is_verified': False, 'source_code': None, 'error': str(e)}
    
    def _analyze_bytecode_patterns(self, bytecode: str) -> Dict:
        """Analyze bytecode for suspicious patterns"""
        patterns = {
            # Owner functions
            'owner_functions': {
                'owner()': '8da5cb5b',
                'transferOwnership(address)': 'f2fde38b',
                'renounceOwnership()': '715018a6',
                'onlyOwner': '8da5cb5b'
            },
            
            # Mint/Burn functions
            'mint_functions': {
                'mint(address,uint256)': '40c10f19',
                'burn(uint256)': '42966c68',
                'burnFrom(address,uint256)': '79cc6790'
            },
            
            # Tax/Fee functions
            'tax_functions': {
                'setTaxes(uint256,uint256)': 'a2ee5b23',
                'setBuyTax(uint256)': 'dad5e69f',
                'setSellTax(uint256)': 'bbc0c742',
                'setMarketingFee(uint256)': '3da3bb79'
            },
            
            # Blacklist functions
            'blacklist_functions': {
                'blacklist(address)': '4e71d92d',
                'addToBlacklist(address)': 'e55096b0',
                'removeFromBlacklist(address)': 'eb8dcd4e'
            },
            
            # Pause functions
            'pause_functions': {
                'pause()': '8456cb59',
                'unpause()': '3f4ba83a',
                'paused()': '5c975abb'
            }
        }
        
        results = {}
        for category, functions in patterns.items():
            found_functions = []
            for func_name, sig in functions.items():
                if sig in bytecode:
                    found_functions.append(func_name)
            results[category] = found_functions
        
        # Check for proxy patterns
        results['proxy_pattern'] = self._detect_proxy_pattern(bytecode)
        
        return results
    
    def _detect_proxy_pattern(self, bytecode: str) -> bool:
        """Detect proxy contract patterns"""
        # Common proxy patterns (simplified)
        proxy_signatures = [
            '60806040',  # Constructor pattern
            '7f360894',  # EIP-1967 storage slot
            '7fb53127',  # Beacon proxy
            '363d3d37'   # Minimal proxy
        ]
        
        return any(sig in bytecode for sig in proxy_signatures)
    
    def _analyze_source_code(self, source_code: str) -> Dict:
        """Analyze source code for additional red flags"""
        results = {
            'uses_safeMath': 'SafeMath' in source_code,
            'has_reentrancy_guard': 'nonReentrant' in source_code or 'ReentrancyGuard' in source_code,
            'has_access_control': 'AccessControl' in source_code or 'Ownable' in source_code,
            'suspicious_functions': [],
            'hidden_fees': False
        }
        
        # Check for suspicious function patterns
        suspicious_patterns = [
            'selfdestruct(',
            'suicide(',
            'delegatecall(',
            'assembly {',
            'swapTokensForEth(',
            'addLiquidityETH(',
            'removeLiquidityETH(',
            'block.timestamp',
            'block.number',
            '_transfer(',
            '_beforeTokenTransfer('
        ]
        
        for pattern in suspicious_patterns:
            if pattern in source_code:
                results['suspicious_functions'].append(pattern)
        
        # Check for hidden fees
        fee_patterns = [
            'marketingFee',
            'liquidityFee',
            'devFee',
            'buyFee',
            'sellFee',
            'reflectionFee'
        ]
        
        results['hidden_fees'] = any(pattern in source_code for pattern in fee_patterns)
        
        return results
    
    def _calculate_risk_score(self, analysis_results: Dict) -> int:
        """Calculate overall risk score (0-100, higher is more risky)"""
        risk_score = 0
        
        # Verification status (negative risk)
        if not analysis_results['verification_status']:
            risk_score += 30
        
        # Proxy pattern
        if analysis_results['proxy_pattern']:
            risk_score += 20
        
        # Function-based risks
        risk_score += len(analysis_results.get('owner_functions', [])) * 5
        risk_score += len(analysis_results.get('mint_functions', [])) * 10
        risk_score += len(analysis_results.get('tax_functions', [])) * 8
        risk_score += len(analysis_results.get('blacklist_functions', [])) * 15
        risk_score += len(analysis_results.get('pause_functions', [])) * 10
        
        # Hidden fees
        if analysis_results.get('hidden_fees'):
            risk_score += 15
        
        return min(risk_score, 100)
```

### 3.2 Automated Contract Scanning

```python
class AutomatedContractScanner:
    def __init__(self, rpc_url: str, etherscan_api_key: str):
        self.analyzer = ContractAnalyzer(rpc_url, etherscan_api_key)
        self.w3 = Web3(Web3.HTTPProvider(rpc_url))
    
    def comprehensive_scan(self, token_address: str) -> Dict:
        """Perform comprehensive automated contract scan"""
        results = {
            'token_address': token_address,
            'scan_timestamp': int(time.time()),
            'contract_analysis': {},
            'ownership_analysis': {},
            'function_analysis': {},
            'security_score': 0,
            'recommendation': ''
        }
        
        try:
            # Basic contract analysis
            results['contract_analysis'] = self.analyzer.analyze_contract_red_flags(token_address)
            
            # Ownership analysis
            results['ownership_analysis'] = self._analyze_ownership(token_address)
            
            # Function analysis
            results['function_analysis'] = self._analyze_dangerous_functions(token_address)
            
            # Calculate security score
            results['security_score'] = self._calculate_security_score(results)
            
            # Generate recommendation
            results['recommendation'] = self._generate_recommendation(results)
            
            return results
            
        except Exception as e:
            results['error'] = str(e)
            return results
    
    def _analyze_ownership(self, token_address: str) -> Dict:
        """Analyze token ownership structure"""
        try:
            # Try to get owner
            token_abi = [
                {
                    "inputs": [],
                    "name": "owner",
                    "outputs": [{"internalType": "address", "name": "", "type": "address"}],
                    "stateMutability": "view",
                    "type": "function"
                }
            ]
            
            token = self.w3.eth.contract(address=token_address, abi=token_abi)
            
            try:
                owner = token.functions.owner().call()
                is_renounced = owner == '0x0000000000000000000000000000000000000000'
                
                return {
                    'has_owner': True,
                    'owner_address': owner,
                    'is_renounced': is_renounced,
                    'risk_level': 'LOW' if is_renounced else 'HIGH'
                }
                
            except Exception:
                return {
                    'has_owner': False,
                    'owner_address': None,
                    'is_renounced': True,  # No owner function = renounced
                    'risk_level': 'LOW'
                }
                
        except Exception as e:
            return {'error': str(e)}
    
    def _analyze_dangerous_functions(self, token_address: str) -> Dict:
        """Analyze presence of dangerous functions"""
        dangerous_functions = {
            'critical': [
                'mint', 'burn', 'pause', 'blacklist',
                'setMaxTxAmount', 'setMaxWalletSize'
            ],
            'high_risk': [
                'setBuyTax', 'setSellTax', 'setMarketingFee',
                'excludeFromFee', 'includeInFee'
            ],
            'medium_risk': [
                'setSwapTokensAtAmount', 'setSwapAndLiquifyEnabled',
                'manualSwap', 'manualSend'
            ]
        }
        
        try:
            bytecode = self.w3.eth.get_code(token_address).hex()
            
            results = {
                'critical_functions': [],
                'high_risk_functions': [],
                'medium_risk_functions': [],
                'total_dangerous': 0
            }
            
            # Function signature mapping (simplified)
            function_sigs = {
                'mint': '40c10f19',
                'burn': '42966c68',
                'pause': '8456cb59',
                'blacklist': '4e71d92d',
                'setBuyTax': 'dad5e69f',
                'setSellTax': 'bbc0c742'
                # Add more as needed
            }
            
            for risk_level, functions in dangerous_functions.items():
                found = []
                for func in functions:
                    if func in function_sigs and function_sigs[func] in bytecode:
                        found.append(func)
                
                results[f'{risk_level}_functions'] = found
            
            total = (len(results['critical_functions']) + 
                    len(results['high_risk_functions']) + 
                    len(results['medium_risk_functions']))
            
            results['total_dangerous'] = total
            
            return results
            
        except Exception as e:
            return {'error': str(e)}
    
    def _calculate_security_score(self, scan_results: Dict) -> int:
        """Calculate overall security score (0-100, higher is safer)"""
        score = 100  # Start with perfect score
        
        contract_analysis = scan_results.get('contract_analysis', {})
        ownership_analysis = scan_results.get('ownership_analysis', {})
        function_analysis = scan_results.get('function_analysis', {})
        
        # Verification penalty
        if not contract_analysis.get('verification_status', False):
            score -= 25
        
        # Proxy penalty
        if contract_analysis.get('proxy_pattern', False):
            score -= 15
        
        # Ownership penalty
        if not ownership_analysis.get('is_renounced', True):
            score -= 20
        
        # Function penalties
        score -= len(function_analysis.get('critical_functions', [])) * 15
        score -= len(function_analysis.get('high_risk_functions', [])) * 8
        score -= len(function_analysis.get('medium_risk_functions', [])) * 3
        
        # Contract risk score penalty
        score -= contract_analysis.get('risk_score', 0) // 2
        
        return max(score, 0)
    
    def _generate_recommendation(self, scan_results: Dict) -> str:
        """Generate trading recommendation based on scan results"""
        score = scan_results['security_score']
        
        if score >= 80:
            return "SAFE - Low risk, suitable for trading"
        elif score >= 60:
            return "CAUTION - Medium risk, trade with small amounts"
        elif score >= 40:
            return "HIGH RISK - Multiple red flags detected"
        else:
            return "DANGER - Do not trade, high likelihood of scam"
```

---

## 4. Rug Pull Patterns

Understanding common rug pull patterns helps in early detection and prevention.

### 4.1 Common Rug Pull Types

```python
class RugPullDetector:
    def __init__(self, rpc_url: str):
        self.w3 = Web3(Web3.HTTPProvider(rpc_url))
        self.known_patterns = {
            'liquidity_removal': {
                'description': 'Sudden removal of liquidity from DEX',
                'indicators': ['large_liquidity_decrease', 'owner_liquidity_withdrawal'],
                'detection_window': 300  # 5 minutes
            },
            'mint_exploit': {
                'description': 'Minting large amounts of tokens to dump',
                'indicators': ['sudden_supply_increase', 'large_sell_orders'],
                'detection_window': 600  # 10 minutes
            },
            'honeypot_evolution': {
                'description': 'Disabling sell function after initial trading',
                'indicators': ['sell_function_disabled', 'trading_halt'],
                'detection_window': 900  # 15 minutes
            },
            'slow_rug': {
                'description': 'Gradual liquidity removal over time',
                'indicators': ['consistent_liquidity_decrease', 'dev_wallet_dumps'],
                'detection_window': 86400  # 24 hours
            }
        }
    
    def detect_rug_patterns(self, token_address: str, pair_address: str, 
                           monitoring_duration: int = 3600) -> Dict:
        """Monitor token for rug pull patterns"""
        results = {
            'monitoring_start': int(time.time()),
            'token_address': token_address,
            'pair_address': pair_address,
            'detected_patterns': [],
            'risk_alerts': [],
            'liquidity_history': [],
            'supply_history': [],
            'is_rug_detected': False
        }
        
        try:
            # Get initial state
            initial_state = self._get_token_state(token_address, pair_address)
            results['initial_state'] = initial_state
            
            # Monitor for patterns
            monitoring_results = self._monitor_for_patterns(
                token_address, pair_address, monitoring_duration
            )
            results.update(monitoring_results)
            
            return results
            
        except Exception as e:
            results['error'] = str(e)
            return results
    
    def _get_token_state(self, token_address: str, pair_address: str) -> Dict:
        """Get current token and liquidity state"""
        try:
            # Token contract
            token_abi = [
                {
                    "inputs": [],
                    "name": "totalSupply",
                    "outputs": [{"internalType": "uint256", "name": "", "type": "uint256"}],
                    "stateMutability": "view",
                    "type": "function"
                }
            ]
            token = self.w3.eth.contract(address=token_address, abi=token_abi)
            
            # Pair contract
            pair_abi = [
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
                }
            ]
            pair = self.w3.eth.contract(address=pair_address, abi=pair_abi)
            
            # Get data
            total_supply = token.functions.totalSupply().call()
            reserves = pair.functions.getReserves().call()
            
            return {
                'timestamp': int(time.time()),
                'block_number': self.w3.eth.block_number,
                'total_supply': total_supply,
                'reserve0': reserves[0],
                'reserve1': reserves[1],
                'liquidity_product': reserves[0] * reserves[1]
            }
            
        except Exception as e:
            return {'error': str(e)}
    
    def _monitor_for_patterns(self, token_address: str, pair_address: str, 
                             duration: int) -> Dict:
        """Monitor for specific rug pull patterns"""
        results = {
            'detected_patterns': [],
            'risk_alerts': [],
            'liquidity_history': [],
            'supply_history': []
        }
        
        start_time = time.time()
        initial_state = self._get_token_state(token_address, pair_address)
        
        # Monitoring loop (simplified for example)
        check_interval = 30  # Check every 30 seconds
        
        while time.time() - start_time < duration:
            current_state = self._get_token_state(token_address, pair_address)
            
            if 'error' not in current_state:
                results['liquidity_history'].append({
                    'timestamp': current_state['timestamp'],
                    'liquidity_product': current_state['liquidity_product']
                })
                
                results['supply_history'].append({
                    'timestamp': current_state['timestamp'],
                    'total_supply': current_state['total_supply']
                })
                
                # Check for patterns
                pattern_checks = self._check_patterns(initial_state, current_state, results)
                
                if pattern_checks['alerts']:
                    results['risk_alerts'].extend(pattern_checks['alerts'])
                
                if pattern_checks['patterns']:
                    results['detected_patterns'].extend(pattern_checks['patterns'])
            
            time.sleep(check_interval)
        
        results['is_rug_detected'] = len(results['detected_patterns']) > 0
        return results
    
    def _check_patterns(self, initial_state: Dict, current_state: Dict, 
                       history: Dict) -> Dict:
        """Check current state against known rug patterns"""
        alerts = []
        patterns = []
        
        # Liquidity removal check
        if len(history['liquidity_history']) > 1:
            liquidity_change = (
                (current_state['liquidity_product'] - initial_state['liquidity_product']) /
                initial_state['liquidity_product']
            ) * 100
            
            if liquidity_change < -50:  # 50% liquidity decrease
                patterns.append('liquidity_removal')
                alerts.append({
                    'type': 'CRITICAL',
                    'message': f'Liquidity decreased by {abs(liquidity_change):.1f}%',
                    'timestamp': current_state['timestamp']
                })
            elif liquidity_change < -20:  # 20% liquidity decrease
                alerts.append({
                    'type': 'WARNING',
                    'message': f'Liquidity decreased by {abs(liquidity_change):.1f}%',
                    'timestamp': current_state['timestamp']
                })
        
        # Supply increase check (mint exploit)
        if current_state['total_supply'] > initial_state['total_supply'] * 1.1:  # 10% increase
            supply_change = (
                (current_state['total_supply'] - initial_state['total_supply']) /
                initial_state['total_supply']
            ) * 100
            
            patterns.append('mint_exploit')
            alerts.append({
                'type': 'CRITICAL',
                'message': f'Token supply increased by {supply_change:.1f}%',
                'timestamp': current_state['timestamp']
            })
        
        return {'alerts': alerts, 'patterns': patterns}
    
    def detect_slow_rug(self, token_address: str, pair_address: str, 
                       hours_to_monitor: int = 24) -> Dict:
        """Detect slow rug pulls over extended periods"""
        results = {
            'monitoring_period_hours': hours_to_monitor,
            'liquidity_trend': [],
            'volume_trend': [],
            'holder_trend': [],
            'is_slow_rug': False,
            'confidence_score': 0
        }
        
        # This would require historical data collection
        # For demonstration, showing structure
        
        try:
            # Collect data points over time
            data_points = []
            for hour in range(hours_to_monitor):
                # In practice, you'd collect this data periodically
                state = self._get_token_state(token_address, pair_address)
                if 'error' not in state:
                    data_points.append({
                        'hour': hour,
                        'liquidity': state['liquidity_product'],
                        'timestamp': state['timestamp']
                    })
            
            # Analyze trends
            if len(data_points) >= 6:  # Need minimum data
                liquidity_trend = self._calculate_trend([dp['liquidity'] for dp in data_points])
                results['liquidity_trend'] = liquidity_trend
                
                # Slow rug indicators
                consistent_decrease = liquidity_trend['slope'] < -0.05
                significant_decrease = (data_points[-1]['liquidity'] / data_points[0]['liquidity']) < 0.7
                
                if consistent_decrease and significant_decrease:
                    results['is_slow_rug'] = True
                    results['confidence_score'] = 85
                elif consistent_decrease or significant_decrease:
                    results['is_slow_rug'] = True
                    results['confidence_score'] = 65
            
            return results
            
        except Exception as e:
            results['error'] = str(e)
            return results
    
    def _calculate_trend(self, values: List[float]) -> Dict:
        """Calculate trend (slope) of values over time"""
        if len(values) < 2:
            return {'slope': 0, 'r_squared': 0}
        
        x = list(range(len(values)))
        y = values
        
        # Simple linear regression
        n = len(x)
        sum_x = sum(x)
        sum_y = sum(y)
        sum_xy = sum(x[i] * y[i] for i in range(n))
        sum_xx = sum(x[i] * x[i] for i in range(n))
        
        slope = (n * sum_xy - sum_x * sum_y) / (n * sum_xx - sum_x * sum_x)
        
        return {'slope': slope, 'direction': 'down' if slope < 0 else 'up'}
```

### 4.2 Real-time Monitoring

```python
class RealTimeRugMonitor:
    def __init__(self, rpc_url: str, websocket_url: str = None):
        self.w3 = Web3(Web3.HTTPProvider(rpc_url))
        self.ws_url = websocket_url
        self.monitored_tokens = {}
        self.alert_callbacks = []
        
    def add_token_monitoring(self, token_address: str, pair_address: str, 
                           alert_thresholds: Dict = None) -> None:
        """Add token to real-time monitoring"""
        if alert_thresholds is None:
            alert_thresholds = {
                'liquidity_decrease_percent': 20,
                'supply_increase_percent': 10,
                'volume_spike_multiplier': 10
            }
        
        self.monitored_tokens[token_address] = {
            'pair_address': pair_address,
            'thresholds': alert_thresholds,
            'baseline': self._get_token_state(token_address, pair_address),
            'last_check': time.time()
        }
    
    def start_monitoring(self, check_interval: int = 30) -> None:
        """Start real-time monitoring loop"""
        while True:
            for token_address in list(self.monitored_tokens.keys()):
                try:
                    self._check_token(token_address)
                except Exception as e:
                    self._trigger_alert({
                        'type': 'ERROR',
                        'token': token_address,
                        'message': f'Monitoring error: {str(e)}',
                        'timestamp': int(time.time())
                    })
            
            time.sleep(check_interval)
    
    def _check_token(self, token_address: str) -> None:
        """Check single token for rug pull indicators"""
        token_data = self.monitored_tokens[token_address]
        current_state = self._get_token_state(token_address, token_data['pair_address'])
        
        if 'error' in current_state:
            return
        
        baseline = token_data['baseline']
        thresholds = token_data['thresholds']
        
        # Check liquidity decrease
        liquidity_change = (
            (current_state['liquidity_product'] - baseline['liquidity_product']) /
            baseline['liquidity_product']
        ) * 100
        
        if liquidity_change < -thresholds['liquidity_decrease_percent']:
            self._trigger_alert({
                'type': 'LIQUIDITY_RUG',
                'severity': 'CRITICAL' if liquidity_change < -50 else 'HIGH',
                'token': token_address,
                'message': f'Liquidity decreased by {abs(liquidity_change):.1f}%',
                'current_liquidity': current_state['liquidity_product'],
                'baseline_liquidity': baseline['liquidity_product'],
                'timestamp': int(time.time())
            })
        
        # Check supply increase (mint exploit)
        supply_change = (
            (current_state['total_supply'] - baseline['total_supply']) /
            baseline['total_supply']
        ) * 100
        
        if supply_change > thresholds['supply_increase_percent']:
            self._trigger_alert({
                'type': 'MINT_EXPLOIT',
                'severity': 'CRITICAL',
                'token': token_address,
                'message': f'Token supply increased by {supply_change:.1f}%',
                'current_supply': current_state['total_supply'],
                'baseline_supply': baseline['total_supply'],
                'timestamp': int(time.time())
            })
        
        # Update last check time
        token_data['last_check'] = time.time()
    
    def _get_token_state(self, token_address: str, pair_address: str) -> Dict:
        """Get current token state (reused from previous class)"""
        # Implementation same as in RugPullDetector
        pass
    
    def add_alert_callback(self, callback_func) -> None:
        """Add callback function for alerts"""
        self.alert_callbacks.append(callback_func)
    
    def _trigger_alert(self, alert: Dict) -> None:
        """Trigger all registered alert callbacks"""
        for callback in self.alert_callbacks:
            try:
                callback(alert)
            except Exception as e:
                print(f"Alert callback error: {e}")
```

---

## 5. Safety Scoring System

A comprehensive scoring system to rate token safety from 0-100.

### 5.1 Safety Score Calculator

```python
class SafetyScorer:
    def __init__(self):
        self.weights = {
            'contract_verification': 15,
            'liquidity_lock': 25,
            'owner_renouncement': 20,
            'holder_distribution': 15,
            'social_presence': 10,
            'trading_history': 10,
            'audit_status': 5
        }
    
    def calculate_safety_score(self, token_data: Dict) -> Dict:
        """Calculate comprehensive safety score (0-100)"""
        scores = {}
        total_weighted_score = 0
        
        # Contract Verification (0-15 points)
        scores['contract_verification'] = self._score_contract_verification(
            token_data.get('contract_analysis', {})
        )
        
        # Liquidity Lock (0-25 points)
        scores['liquidity_lock'] = self._score_liquidity_lock(
            token_data.get('liquidity_analysis', {})
        )
        
        # Owner Renouncement (0-20 points)
        scores['owner_renouncement'] = self._score_owner_renouncement(
            token_data.get('ownership_analysis', {})
        )
        
        # Holder Distribution (0-15 points)
        scores['holder_distribution'] = self._score_holder_distribution(
            token_data.get('holder_analysis', {})
        )
        
        # Social Presence (0-10 points)
        scores['social_presence'] = self._score_social_presence(
            token_data.get('social_analysis', {})
        )
        
        # Trading History (0-10 points)
        scores['trading_history'] = self._score_trading_history(
            token_data.get('trading_analysis', {})
        )
        
        # Audit Status (0-5 points)
        scores['audit_status'] = self._score_audit_status(
            token_data.get('audit_analysis', {})
        )
        
        # Calculate weighted total
        for category, score in scores.items():
            total_weighted_score += score
        
        # Determine risk level
        risk_level = self._determine_risk_level(total_weighted_score)
        
        return {
            'total_score': total_weighted_score,
            'category_scores': scores,
            'risk_level': risk_level,
            'recommendation': self._get_recommendation(total_weighted_score),
            'score_breakdown': self._get_score_breakdown(scores)
        }
    
    def _score_contract_verification(self, contract_data: Dict) -> float:
        """Score contract verification status"""
        max_points = self.weights['contract_verification']
        
        if contract_data.get('verification_status', False):
            score = max_points * 0.7  # Base score for verification
            
            # Bonus for clean contract
            if contract_data.get('risk_score', 100) < 30:
                score += max_points * 0.3
            elif contract_data.get('risk_score', 100) < 50:
                score += max_points * 0.2
            elif contract_data.get('risk_score', 100) < 70:
                score += max_points * 0.1
            
            return score
        else:
            return 0  # No points for unverified contracts
    
    def _score_liquidity_lock(self, liquidity_data: Dict) -> float:
        """Score liquidity lock status"""
        max_points = self.weights['liquidity_lock']
        
        if not liquidity_data.get('is_locked', False):
            return 0
        
        lock_percentage = liquidity_data.get('lock_percentage', 0)
        lock_duration_days = liquidity_data.get('lock_duration_days', 0)
        
        # Base score for lock percentage
        if lock_percentage >= 95:
            score = max_points * 0.6
        elif lock_percentage >= 90:
            score = max_points * 0.5
        elif lock_percentage >= 80:
            score = max_points * 0.4
        elif lock_percentage >= 50:
            score = max_points * 0.2
        else:
            score = max_points * 0.1
        
        # Bonus for lock duration
        if lock_duration_days >= 365:
            score += max_points * 0.4
        elif lock_duration_days >= 180:
            score += max_points * 0.3
        elif lock_duration_days >= 90:
            score += max_points * 0.2
        elif lock_duration_days >= 30:
            score += max_points * 0.1
        
        return min(score, max_points)
    
    def _score_owner_renouncement(self, ownership_data: Dict) -> float:
        """Score ownership renouncement"""
        max_points = self.weights['owner_renouncement']
        
        if ownership_data.get('is_renounced', False):
            return max_points
        elif not ownership_data.get('has_owner', True):
            return max_points  # No owner = renounced
        else:
            # Check for dangerous owner functions
            dangerous_count = len(ownership_data.get('dangerous_functions', []))
            if dangerous_count == 0:
                return max_points * 0.3  # Some points if no dangerous functions
            else:
                return max(0, max_points * 0.1 - dangerous_count * 2)
    
    def _score_holder_distribution(self, holder_data: Dict) -> float:
        """Score holder distribution health"""
        max_points = self.weights['holder_distribution']
        
        if not holder_data:
            return max_points * 0.3  # Default score if no data
        
        holder_count = holder_data.get('total_holders', 0)
        top_10_percentage = holder_data.get('top_10_percentage', 100)
        dev_percentage = holder_data.get('dev_wallet_percentage', 0)
        
        score = 0
        
        # Holder count
        if holder_count >= 1000:
            score += max_points * 0.4
        elif holder_count >= 500:
            score += max_points * 0.3
        elif holder_count >= 100:
            score += max_points * 0.2
        elif holder_count >= 50:
            score += max_points * 0.1
        
        # Top 10 holders concentration
        if top_10_percentage <= 30:
            score += max_points * 0.4
        elif top_10_percentage <= 50:
            score += max_points * 0.3
        elif top_10_percentage <= 70:
            score += max_points * 0.2
        elif top_10_percentage <= 85:
            score += max_points * 0.1
        
        # Dev wallet penalty
        if dev_percentage > 10:
            score -= max_points * 0.3
        elif dev_percentage > 5:
            score -= max_points * 0.1
        
        return max(0, score)
    
    def _score_social_presence(self, social_data: Dict) -> float:
        """Score social media presence"""
        max_points = self.weights['social_presence']
        
        if not social_data:
            return 0
        
        score = 0
        
        # Website
        if social_data.get('has_website', False):
            score += max_points * 0.3
        
        # Telegram
        telegram_members = social_data.get('telegram_members', 0)
        if telegram_members >= 10000:
            score += max_points * 0.3
        elif telegram_members >= 5000:
            score += max_points * 0.2
        elif telegram_members >= 1000:
            score += max_points * 0.1
        
        # Twitter
        twitter_followers = social_data.get('twitter_followers', 0)
        if twitter_followers >= 50000:
            score += max_points * 0.2
        elif twitter_followers >= 10000:
            score += max_points * 0.15
        elif twitter_followers >= 1000:
            score += max_points * 0.1
        
        # Discord
        if social_data.get('has_discord', False):
            score += max_points * 0.2
        
        return score
    
    def _score_trading_history(self, trading_data: Dict) -> float:
        """Score trading history and volume"""
        max_points = self.weights['trading_history']
        
        if not trading_data:
            return max_points * 0.3  # Default score
        
        age_days = trading_data.get('age_days', 0)
        volume_24h_usd = trading_data.get('volume_24h_usd', 0)
        transaction_count = trading_data.get('transaction_count', 0)
        
        score = 0
        
        # Age bonus
        if age_days >= 30:
            score += max_points * 0.4
        elif age_days >= 7:
            score += max_points * 0.3
        elif age_days >= 3:
            score += max_points * 0.2
        elif age_days >= 1:
            score += max_points * 0.1
        
        # Volume
        if volume_24h_usd >= 100000:
            score += max_points * 0.3
        elif volume_24h_usd >= 50000:
            score += max_points * 0.2
        elif volume_24h_usd >= 10000:
            score += max_points * 0.15
        elif volume_24h_usd >= 1000:
            score += max_points * 0.1
        
        # Transaction count
        if transaction_count >= 1000:
            score += max_points * 0.3
        elif transaction_count >= 500:
            score += max_points * 0.2
        elif transaction_count >= 100:
            score += max_points * 0.1
        
        return score
    
    def _score_audit_status(self, audit_data: Dict) -> float:
        """Score audit status"""
        max_points = self.weights['audit_status']
        
        if not audit_data:
            return 0
        
        if audit_data.get('has_audit', False):
            audit_score = audit_data.get('audit_score', 0)
            if audit_score >= 90:
                return max_points
            elif audit_score >= 80:
                return max_points * 0.8
            elif audit_score >= 70:
                return max_points * 0.6
            else:
                return max_points * 0.4
        
        return 0
    
    def _determine_risk_level(self, score: float) -> str:
        """Determine risk level based on score"""
        if score >= 80:
            return 'VERY_LOW'
        elif score >= 65:
            return 'LOW'
        elif score >= 50:
            return 'MEDIUM'
        elif score >= 35:
            return 'HIGH'
        else:
            return 'VERY_HIGH'
    
    def _get_recommendation(self, score: float) -> str:
        """Get trading recommendation"""
        if score >= 80:
            return "SAFE TO TRADE - Excellent safety profile"
        elif score >= 65:
            return "PROCEED WITH CAUTION - Good safety profile with minor risks"
        elif score >= 50:
            return "HIGH CAUTION - Medium risk, trade small amounts only"
        elif score >= 35:
            return "NOT RECOMMENDED - High risk of loss"
        else:
            return "AVOID - Very high risk, likely scam"
    
    def _get_score_breakdown(self, scores: Dict) -> List[Dict]:
        """Get detailed score breakdown"""
        breakdown = []
        for category, score in scores.items():
            max_score = self.weights[category]
            percentage = (score / max_score) * 100 if max_score > 0 else 0
            
            breakdown.append({
                'category': category.replace('_', ' ').title(),
                'score': round(score, 1),
                'max_score': max_score,
                'percentage': round(percentage, 1),
                'status': 'GOOD' if percentage >= 70 else 'FAIR' if percentage >= 40 else 'POOR'
            })
        
        return breakdown
```

---

## 6. Tools & APIs

Integration with popular token analysis platforms.

### 6.1 API Integrations

```python
import requests
import json
from typing import Dict, Optional

class TokenAnalysisAPIs:
    def __init__(self):
        self.api_keys = {}
        self.base_urls = {
            'goplus': 'https://api.gopluslabs.io/api/v1',
            'tokensniffer': 'https://tokensniffer.com/api/v2',
            'rugdoc': 'https://rugdoc.io/api',
            'dexscreener': 'https://api.dexscreener.com',
            'bubblemaps': 'https://api.bubblemaps.io/v1'
        }
    
    def set_api_key(self, service: str, api_key: str) -> None:
        """Set API key for specific service"""
        self.api_keys[service] = api_key
    
    # GoPlus Security API
    def goplus_token_security(self, token_address: str, chain_id: str = "1") -> Dict:
        """Get token security info from GoPlus"""
        try:
            url = f"{self.base_urls['goplus']}/token_security/{chain_id}"
            params = {'contract_addresses': token_address}
            
            response = requests.get(url, params=params, timeout=10)
            response.raise_for_status()
            
            data = response.json()
            if 'result' in data and token_address.lower() in data['result']:
                token_info = data['result'][token_address.lower()]
                
                return {
                    'is_honeypot': token_info.get('is_honeypot', '1') == '1',
                    'is_blacklisted': token_info.get('is_blacklisted', '1') == '1',
                    'is_whitelisted': token_info.get('is_whitelisted', '0') == '1',
                    'is_proxy': token_info.get('is_proxy', '1') == '1',
                    'is_mintable': token_info.get('is_mintable', '1') == '1',
                    'can_take_back_ownership': token_info.get('can_take_back_ownership', '1') == '1',
                    'owner_change_balance': token_info.get('owner_change_balance', '1') == '1',
                    'hidden_owner': token_info.get('hidden_owner', '1') == '1',
                    'selfdestruct': token_info.get('selfdestruct', '1') == '1',
                    'buy_tax': float(token_info.get('buy_tax', '0')),
                    'sell_tax': float(token_info.get('sell_tax', '0')),
                    'slippage_modifiable': token_info.get('slippage_modifiable', '1') == '1',
                    'personal_slippage_modifiable': token_info.get('personal_slippage_modifiable', '1') == '1',
                    'trading_cooldown': token_info.get('trading_cooldown', '1') == '1',
                    'trust_list': token_info.get('trust_list', '0') == '1'
                }
            
            return {'error': 'Token not found in GoPlus response'}
            
        except Exception as e:
            return {'error': str(e)}
    
    # TokenSniffer API
    def tokensniffer_scan(self, token_address: str) -> Dict:
        """Get token scan from TokenSniffer"""
        try:
            url = f"{self.base_urls['tokensniffer']}/tokens/{token_address}/scan"
            headers = {}
            
            if 'tokensniffer' in self.api_keys:
                headers['Authorization'] = f"Bearer {self.api_keys['tokensniffer']}"
            
            response = requests.get(url, headers=headers, timeout=10)
            response.raise_for_status()
            
            data = response.json()
            
            return {
                'score': data.get('score', 0),
                'risk_level': data.get('risk_level', 'UNKNOWN'),
                'is_scam': data.get('is_scam', False),
                'honeypot_result': data.get('honeypot_result', {}),
                'contract_functions': data.get('contract_functions', []),
                'ownership': data.get('ownership', {}),
                'liquidity': data.get('liquidity', {}),
                'last_updated': data.get('last_updated')
            }
            
        except Exception as e:
            return {'error': str(e)}
    
    # DexScreener API
    def dexscreener_token_info(self, token_address: str) -> Dict:
        """Get token info from DexScreener"""
        try:
            url = f"{self.base_urls['dexscreener']}/latest/dex/tokens/{token_address}"
            
            response = requests.get(url, timeout=10)
            response.raise_for_status()
            
            data = response.json()
            
            if 'pairs' in data and data['pairs']:
                pair = data['pairs'][0]  # Get first pair
                
                return {
                    'pair_address': pair.get('pairAddress'),
                    'dex_id': pair.get('dexId'),
                    'price_usd': float(pair.get('priceUsd', 0)),
                    'volume_24h': float(pair.get('volume', {}).get('h24', 0)),
                    'volume_6h': float(pair.get('volume', {}).get('h6', 0)),
                    'volume_1h': float(pair.get('volume', {}).get('h1', 0)),
                    'price_change_24h': float(pair.get('priceChange', {}).get('h24', 0)),
                    'price_change_6h': float(pair.get('priceChange', {}).get('h6', 0)),
                    'price_change_1h': float(pair.get('priceChange', {}).get('h1', 0)),
                    'liquidity_usd': float(pair.get('liquidity', {}).get('usd', 0)),
                    'fdv': float(pair.get('fdv', 0)),
                    'market_cap': float(pair.get('marketCap', 0)),
                    'txns_24h_buys': pair.get('txns', {}).get('h24', {}).get('buys', 0),
                    'txns_24h_sells': pair.get('txns', {}).get('h24', {}).get('sells', 0)
                }
            
            return {'error': 'No pairs found for token'}
            
        except Exception as e:
            return {'error': str(e)}
    
    # BubbleMaps API
    def bubblemaps_holders(self, token_address: str) -> Dict:
        """Get holder distribution from BubbleMaps"""
        try:
            url = f"{self.base_urls['bubblemaps']}/tokens/ethereum/{token_address}/holders"
            headers = {}
            
            if 'bubblemaps' in self.api_keys:
                headers['Authorization'] = f"Bearer {self.api_keys['bubblemaps']}"
            
            response = requests.get(url, headers=headers, timeout=10)
            response.raise_for_status()
            
            data = response.json()
            
            return {
                'total_holders': data.get('total_holders', 0),
                'top_10_percentage': data.get('top_10_percentage', 0),
                'top_50_percentage': data.get('top_50_percentage', 0),
                'top_100_percentage': data.get('top_100_percentage', 0),
                'concentration_score': data.get('concentration_score', 0),
                'holders_growth_24h': data.get('holders_growth_24h', 0),
                'whale_wallets': data.get('whale_wallets', []),
                'suspicious_wallets': data.get('suspicious_wallets', [])
            }
            
        except Exception as e:
            return {'error': str(e)}
    
    # Comprehensive Analysis
    def comprehensive_analysis(self, token_address: str) -> Dict:
        """Get comprehensive analysis from all APIs"""
        results = {
            'token_address': token_address,
            'analysis_timestamp': int(time.time()),
            'goplus_security': {},
            'tokensniffer_scan': {},
            'dexscreener_info': {},
            'bubblemaps_holders': {},
            'combined_score': 0,
            'risk_flags': []
        }
        
        # GoPlus analysis
        goplus_result = self.goplus_token_security(token_address)
        results['goplus_security'] = goplus_result
        
        if 'error' not in goplus_result:
            if goplus_result.get('is_honeypot', False):
                results['risk_flags'].append('HONEYPOT_DETECTED')
            if goplus_result.get('is_blacklisted', False):
                results['risk_flags'].append('BLACKLISTED')
            if goplus_result.get('buy_tax', 0) > 10:
                results['risk_flags'].append('HIGH_BUY_TAX')
            if goplus_result.get('sell_tax', 0) > 10:
                results['risk_flags'].append('HIGH_SELL_TAX')
        
        # TokenSniffer analysis
        tokensniffer_result = self.tokensniffer_scan(token_address)
        results['tokensniffer_scan'] = tokensniffer_result
        
        if 'error' not in tokensniffer_result:
            if tokensniffer_result.get('is_scam', False):
                results['risk_flags'].append('SCAM_DETECTED')
            if tokensniffer_result.get('score', 100) < 50:
                results['risk_flags'].append('LOW_TOKENSNIFFER_SCORE')
        
        # DexScreener analysis
        dexscreener_result = self.dexscreener_token_info(token_address)
        results['dexscreener_info'] = dexscreener_result
        
        if 'error' not in dexscreener_result:
            if dexscreener_result.get('liquidity_usd', 0) < 10000:
                results['risk_flags'].append('LOW_LIQUIDITY')
            if dexscreener_result.get('volume_24h', 0) < 1000:
                results['risk_flags'].append('LOW_VOLUME')
        
        # BubbleMaps analysis
        bubblemaps_result = self.bubblemaps_holders(token_address)
        results['bubblemaps_holders'] = bubblemaps_result
        
        if 'error' not in bubblemaps_result:
            if bubblemaps_result.get('top_10_percentage', 0) > 80:
                results['risk_flags'].append('HIGH_CONCENTRATION')
            if bubblemaps_result.get('total_holders', 0) < 100:
                results['risk_flags'].append('LOW_HOLDER_COUNT')
        
        # Calculate combined score
        results['combined_score'] = self._calculate_combined_score(results)
        
        return results
    
    def _calculate_combined_score(self, results: Dict) -> int:
        """Calculate combined safety score from all APIs"""
        score = 100
        
        # GoPlus penalties
        goplus = results.get('goplus_security', {})
        if 'error' not in goplus:
            if goplus.get('is_honeypot', False):
                score -= 50
            if goplus.get('is_blacklisted', False):
                score -= 30
            if goplus.get('is_proxy', False):
                score -= 10
            if goplus.get('is_mintable', False):
                score -= 15
            score -= goplus.get('buy_tax', 0) * 2
            score -= goplus.get('sell_tax', 0) * 2
        
        # TokenSniffer penalties
        tokensniffer = results.get('tokensniffer_scan', {})
        if 'error' not in tokensniffer:
            if tokensniffer.get('is_scam', False):
                score -= 40
            tokensniffer_score = tokensniffer.get('score', 100)
            score = (score + tokensniffer_score) / 2
        
        # Risk flags penalty
        risk_flags = results.get('risk_flags', [])
        score -= len(risk_flags) * 5
        
        return max(0, int(score))
```

---

## 7. Implementation Examples

Complete implementation examples for automated safety checks.

### 7.1 Complete Safety Check Pipeline

```python
import asyncio
import logging
from datetime import datetime
from typing import Dict, List

class CryptoSafetyPipeline:
    def __init__(self, rpc_url: str, etherscan_api_key: str):
        self.honeypot_detector = HoneypotDetector(rpc_url, "PRIVATE_KEY_PLACEHOLDER")
        self.liquidity_analyzer = LiquidityAnalyzer(rpc_url)
        self.contract_analyzer = ContractAnalyzer(rpc_url, etherscan_api_key)
        self.rug_detector = RugPullDetector(rpc_url)
        self.safety_scorer = SafetyScorer()
        self.api_integrator = TokenAnalysisAPIs()
        
        # Configure logging
        logging.basicConfig(
            level=logging.INFO,
            format='%(asctime)s - %(levelname)s - %(message)s'
        )
        self.logger = logging.getLogger(__name__)
    
    def full_safety_check(self, token_address: str, pair_address: str = None) -> Dict:
        """Perform comprehensive safety check"""
        self.logger.info(f"Starting full safety check for token: {token_address}")
        
        results = {
            'token_address': token_address,
            'pair_address': pair_address,
            'check_timestamp': datetime.now().isoformat(),
            'honeypot_analysis': {},
            'liquidity_analysis': {},
            'contract_analysis': {},
            'api_analysis': {},
            'safety_score': 0,
            'final_recommendation': '',
            'risk_flags': [],
            'execution_time_seconds': 0
        }
        
        start_time = time.time()
        
        try:
            # Step 1: Honeypot Detection
            self.logger.info("Performing honeypot detection...")
            if pair_address:
                honeypot_result = self.honeypot_detector.simulate_buy_sell(
                    token_address, 
                    "0x7a250d5630B4cF539739dF2C5dAcb4c659F2488D",  # Uniswap V2 Router
                    "0xC02aaA39b223FE8D0A0e5C4F27eAD9083C756Cc2"   # WETH
                )
                results['honeypot_analysis'] = honeypot_result
                
                if honeypot_result.get('is_honeypot', False):
                    results['risk_flags'].append('HONEYPOT_DETECTED')
            
            # Step 2: Contract Analysis
            self.logger.info("Analyzing contract...")
            contract_result = self.contract_analyzer.analyze_contract_red_flags(token_address)
            results['contract_analysis'] = contract_result
            
            if contract_result.get('risk_score', 0) > 70:
                results['risk_flags'].append('HIGH_CONTRACT_RISK')
            
            # Step 3: Liquidity Analysis
            if pair_address:
                self.logger.info("Analyzing liquidity...")
                liquidity_result = self.liquidity_analyzer.analyze_liquidity_lock(
                    pair_address, token_address
                )
                results['liquidity_analysis'] = liquidity_result
                
                if not liquidity_result.get('is_locked', False):
                    results['risk_flags'].append('UNLOCKED_LIQUIDITY')
                elif liquidity_result.get('lock_percentage', 0) < 80:
                    results['risk_flags'].append('INSUFFICIENT_LIQUIDITY_LOCK')
            
            # Step 4: API Analysis
            self.logger.info("Performing API analysis...")
            api_result = self.api_integrator.comprehensive_analysis(token_address)
            results['api_analysis'] = api_result
            results['risk_flags'].extend(api_result.get('risk_flags', []))
            
            # Step 5: Safety Scoring
            self.logger.info("Calculating safety score...")
            safety_result = self.safety_scorer.calculate_safety_score({
                'contract_analysis': contract_result,
                'liquidity_analysis': results['liquidity_analysis'],
                'ownership_analysis': contract_result,  # Simplified
                'social_analysis': {},  # Would need additional API calls
                'trading_analysis': api_result.get('dexscreener_info', {}),
                'audit_analysis': {}
            })
            
            results['safety_score'] = safety_result['total_score']
            results['final_recommendation'] = safety_result['recommendation']
            
            # Execution time
            results['execution_time_seconds'] = round(time.time() - start_time, 2)
            
            self.logger.info(f"Safety check completed. Score: {results['safety_score']}/100")
            return results
            
        except Exception as e:
            self.logger.error(f"Error during safety check: {str(e)}")
            results['error'] = str(e)
            results['execution_time_seconds'] = round(time.time() - start_time, 2)
            return results
    
    def quick_safety_check(self, token_address: str) -> Dict:
        """Perform quick safety check using APIs only"""
        self.logger.info(f"Starting quick safety check for token: {token_address}")
        
        try:
            # API analysis only
            api_result = self.api_integrator.comprehensive_analysis(token_address)
            
            # Quick scoring based on API results
            quick_score = api_result.get('combined_score', 0)
            
            if quick_score >= 80:
                recommendation = "LIKELY SAFE - Quick analysis shows low risk"
            elif quick_score >= 60:
                recommendation = "PROCEED WITH CAUTION - Medium risk detected"
            elif quick_score >= 40:
                recommendation = "HIGH RISK - Multiple red flags"
            else:
                recommendation = "AVOID - Very high risk"
            
            return {
                'token_address': token_address,
                'quick_score': quick_score,
                'recommendation': recommendation,
                'risk_flags': api_result.get('risk_flags', []),
                'api_data': api_result
            }
            
        except Exception as e:
            self.logger.error(f"Error during quick safety check: {str(e)}")
            return {'error': str(e)}
    
    def monitor_token_safety(self, token_address: str, pair_address: str, 
                           duration_hours: int = 24) -> Dict:
        """Monitor token safety over time"""
        self.logger.info(f"Starting safety monitoring for {duration_hours} hours")
        
        monitor = RealTimeRugMonitor(
            rpc_url="YOUR_RPC_URL", 
            websocket_url="YOUR_WSS_URL"
        )
        
        # Set up monitoring
        monitor.add_token_monitoring(token_address, pair_address, {
            'liquidity_decrease_percent': 15,
            'supply_increase_percent': 5,
            'volume_spike_multiplier': 20
        })
        
        alerts = []
        
        def alert_handler(alert):
            alerts.append(alert)
            self.logger.warning(f"Safety alert: {alert}")
        
        monitor.add_alert_callback(alert_handler)
        
        # Monitor for specified duration
        # In practice, this would run in a separate thread/process
        return {
            'monitoring_duration_hours': duration_hours,
            'alerts_detected': len(alerts),
            'alerts': alerts
        }
```

### 7.2 Integration with Trading Bot

```python
class SafeTradingBot:
    def __init__(self, rpc_url: str, etherscan_api_key: str, private_key: str):
        self.safety_pipeline = CryptoSafetyPipeline(rpc_url, etherscan_api_key)
        self.w3 = Web3(Web3.HTTPProvider(rpc_url))
        self.account = self.w3.eth.account.from_key(private_key)
        
        # Safety thresholds
        self.min_safety_score = 70
        self.max_risk_flags = 2
        self.min_liquidity_usd = 50000
        
    def safe_buy_token(self, token_address: str, eth_amount: float) -> Dict:
        """Safely buy token with comprehensive safety checks"""
        try:
            # Get pair address
            pair_address = self._get_pair_address(token_address)
            if not pair_address:
                return {'success': False, 'reason': 'No trading pair found'}
            
            # Perform safety check
            safety_result = self.safety_pipeline.full_safety_check(
                token_address, pair_address
            )
            
            # Evaluate safety
            if not self._is_safe_to_trade(safety_result):
                return {
                    'success': False, 
                    'reason': 'Failed safety check',
                    'safety_result': safety_result
                }
            
            # Execute trade
            trade_result = self._execute_buy(token_address, eth_amount)
            
            # Set up monitoring
            if trade_result.get('success'):
                self._setup_post_trade_monitoring(token_address, pair_address)
            
            return {
                'success': trade_result.get('success', False),
                'transaction_hash': trade_result.get('tx_hash'),
                'safety_score': safety_result.get('safety_score'),
                'tokens_received': trade_result.get('tokens_received')
            }
            
        except Exception as e:
            return {'success': False, 'reason': str(e)}
    
    def _is_safe_to_trade(self, safety_result: Dict) -> bool:
        """Determine if token is safe to trade"""
        # Check safety score
        safety_score = safety_result.get('safety_score', 0)
        if safety_score < self.min_safety_score:
            return False
        
        # Check risk flags
        risk_flags = safety_result.get('risk_flags', [])
        if len(risk_flags) > self.max_risk_flags:
            return False
        
        # Check for critical flags
        critical_flags = [
            'HONEYPOT_DETECTED', 'SCAM_DETECTED', 'HIGH_CONTRACT_RISK'
        ]
        if any(flag in risk_flags for flag in critical_flags):
            return False
        
        # Check liquidity
        liquidity_analysis = safety_result.get('liquidity_analysis', {})
        if not liquidity_analysis.get('is_locked', False):
            return False
        
        return True
    
    def _get_pair_address(self, token_address: str) -> Optional[str]:
        """Get Uniswap pair address for token"""
        # Implementation depends on DEX
        # This is a simplified example
        try:
            factory_address = "0x5C69bEe701ef814a2B6a3EDD4B1652CB9cc5aA6f"  # Uniswap V2
            weth_address = "0xC02aaA39b223FE8D0A0e5C4F27eAD9083C756Cc2"
            
            factory_abi = [
                {
                    "inputs": [
                        {"internalType": "address", "name": "tokenA", "type": "address"},
                        {"internalType": "address", "name": "tokenB", "type": "address"}
                    ],
                    "name": "getPair",
                    "outputs": [{"internalType": "address", "name": "pair", "type": "address"}],
                    "stateMutability": "view",
                    "type": "function"
                }
            ]
            
            factory = self.w3.eth.contract(address=factory_address, abi=factory_abi)
            pair_address = factory.functions.getPair(token_address, weth_address).call()
            
            return pair_address if pair_address != "0x0000000000000000000000000000000000000000" else None
            
        except Exception:
            return None
    
    def _execute_buy(self, token_address: str, eth_amount: float) -> Dict:
        """Execute token purchase"""
        # Implementation would include actual DEX interaction
        # This is a placeholder
        return {
            'success': True,
            'tx_hash': '0x123...',
            'tokens_received': 1000000
        }
    
    def _setup_post_trade_monitoring(self, token_address: str, pair_address: str) -> None:
        """Setup monitoring after successful trade"""
        # Set up real-time monitoring for rug detection
        pass

# Usage Example
def main():
    # Initialize
    safety_pipeline = CryptoSafetyPipeline(
        rpc_url="YOUR_RPC_URL",
        etherscan_api_key="YOUR_API_KEY"
    )
    
    # Example token check
    token_address = "0x1234567890abcdef1234567890abcdef12345678"
    pair_address = "0xabcdef1234567890abcdef1234567890abcdef12"
    
    # Perform comprehensive check
    result = safety_pipeline.full_safety_check(token_address, pair_address)
    
    print(f"Token: {token_address}")
    print(f"Safety Score: {result['safety_score']}/100")
    print(f"Recommendation: {result['final_recommendation']}")
    print(f"Risk Flags: {', '.join(result['risk_flags']) if result['risk_flags'] else 'None'}")
    
    # Quick check for faster screening
    quick_result = safety_pipeline.quick_safety_check(token_address)
    print(f"Quick Score: {quick_result['quick_score']}/100")

if __name__ == "__main__":
    main()
```

---

## Conclusion

This comprehensive guide provides the essential tools and knowledge needed to implement robust safety and rug detection systems for cryptocurrency trading bots. The combination of honeypot detection, liquidity analysis, contract analysis, rug pull pattern recognition, and safety scoring creates a multi-layered defense against malicious tokens.

### Key Recommendations:

1. **Never skip safety checks** - Even for seemingly legitimate tokens
2. **Use multiple data sources** - Don't rely on a single API or metric
3. **Monitor continuously** - Rug pulls can happen at any time
4. **Set strict thresholds** - Better safe than sorry
5. **Keep systems updated** - Scammers constantly evolve their techniques

The provided Python implementations offer a solid foundation that can be extended and customized based on specific trading strategies and risk tolerance levels.
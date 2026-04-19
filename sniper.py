#!/usr/bin/env python3
"""
Cryptocurrency Launch Sniper Bot - Main Orchestrator
Targets BSC/PancakeSwap new token launches with safety scoring.
"""

import asyncio
import argparse
import logging
import signal
import sys
import yaml
import json
from datetime import datetime
from pathlib import Path
from typing import Dict, Any
from colorama import Fore, Style, init

# Initialize colorama for cross-platform colored output
init(autoreset=True)

# Import our modules (will be created by other subagents)
try:
    from monitor import MonitorService
    from safety import SafetyScanner  
    from executor import SniperExecutor as Executor
except ImportError as e:
    print(f"{Fore.RED}Error importing modules: {e}")
    print(f"{Fore.YELLOW}Make sure monitor.py, safety.py, and executor.py exist in the same directory.")
    sys.exit(1)


class CryptoSniper:
    """Main orchestrator for the cryptocurrency sniper bot."""
    
    def __init__(self, config_path: str = "config.yaml"):
        self.config = self._load_config(config_path)
        self.running = False
        self._setup_logging()
        
        # Initialize services
        self.monitor = MonitorService(self.config)
        rpc_url = self.config.get('bsc', {}).get('rpc_endpoints', ['https://bsc-dataseed.binance.org'])[0]
        self.safety_scanner = SafetyScanner(rpc_url=rpc_url)
        self.executor = Executor(self.config)
        
        # Position monitoring task
        self.position_monitor_task = None
        
        self.logger = logging.getLogger(__name__)
        
    def _load_config(self, config_path: str) -> Dict[str, Any]:
        """Load configuration from YAML file."""
        try:
            with open(config_path, 'r') as f:
                config = yaml.safe_load(f)
            
            # Ensure logs directory exists
            logs_dir = Path(config['logging']['trade_log']).parent
            logs_dir.mkdir(exist_ok=True)
            
            return config
        except Exception as e:
            print(f"{Fore.RED}Error loading config: {e}")
            sys.exit(1)
    
    def _setup_logging(self):
        """Configure logging based on config."""
        log_level = getattr(logging, self.config['logging']['level'])
        
        # Create formatters
        detailed_formatter = logging.Formatter(
            '%(asctime)s - %(name)s - %(levelname)s - %(message)s'
        )
        
        # Console handler with colors
        console_handler = logging.StreamHandler()
        console_handler.setLevel(log_level)
        console_handler.setFormatter(detailed_formatter)
        
        # File handler for events
        event_log_path = self.config['logging']['event_log']
        file_handler = logging.FileHandler(event_log_path)
        file_handler.setLevel(log_level)
        file_handler.setFormatter(detailed_formatter)
        
        # Configure root logger
        root_logger = logging.getLogger()
        root_logger.setLevel(log_level)
        root_logger.addHandler(console_handler)
        root_logger.addHandler(file_handler)
    
    def _log_trade(self, trade_data: Dict[str, Any]):
        """Log trade to JSONL file."""
        trade_log_path = self.config['logging']['trade_log']
        with open(trade_log_path, 'a') as f:
            json.dump(trade_data, f)
            f.write('\n')
    
    async def _monitor_positions(self):
        """Background task to monitor open positions for TP/SL."""
        while self.running:
            try:
                await self.executor.check_positions()
                await asyncio.sleep(10)  # Check every 10 seconds
            except Exception as e:
                self.logger.error(f"Error monitoring positions: {e}")
                await asyncio.sleep(10)
    
    async def _process_token_event(self, token_event: Dict[str, Any]):
        """Process a new token detection event through the pipeline."""
        token_address = token_event['token_address']
        
        self.logger.info(f"{Fore.CYAN}New token detected: {token_address}")
        
        try:
            # Step 1: Safety scanning
            self.logger.info(f"{Fore.YELLOW}Running safety scan...")
            safety_result = await self.safety_scanner.calculate_safety_score(token_address)
            
            if not safety_result['passed']:
                self.logger.warning(
                    f"{Fore.RED}Token failed safety check. "
                    f"Score: {safety_result['total_score']}/{self.config['trading']['min_safety_score']}"
                )
                return
            
            self.logger.info(
                f"{Fore.GREEN}Safety check passed! "
                f"Score: {safety_result['total_score']}/{self.config['trading']['min_safety_score']}"
            )
            
            # Step 2: Check if we should buy (position limits, etc.)
            current_positions = len(self.executor.positions)
            max_positions = self.config['trading']['max_positions']
            
            if current_positions >= max_positions:
                self.logger.warning(
                    f"{Fore.YELLOW}Max positions reached ({current_positions}/{max_positions}). Skipping."
                )
                return
            
            # Step 3: Execute buy order
            self.logger.info(f"{Fore.GREEN}Executing buy order...")
            buy_result = await self.executor.buy_token(
                token_address=token_address,
                amount_bnb=self.config['trading']['max_position_bnb']
            )
            
            if buy_result['success']:
                self.logger.info(f"{Fore.GREEN}✅ Buy order successful!")
                
                # Log trade
                trade_data = {
                    'timestamp': datetime.utcnow().isoformat(),
                    'action': 'buy',
                    'token_address': token_address,
                    'amount_bnb': self.config['trading']['max_position_bnb'],
                    'safety_score': safety_result['total_score'],
                    'tx_hash': buy_result.get('tx_hash'),
                    'paper_mode': self.config['paper_mode']
                }
                self._log_trade(trade_data)
            else:
                self.logger.error(f"{Fore.RED}❌ Buy order failed: {buy_result.get('error')}")
                
        except Exception as e:
            self.logger.error(f"{Fore.RED}Error processing token {token_address}: {e}")
    
    async def run(self):
        """Main execution loop."""
        self.logger.info(f"{Fore.GREEN}🚀 Crypto Sniper Bot Starting...")
        self.logger.info(f"{Fore.CYAN}Paper Mode: {'ON' if self.config['paper_mode'] else 'OFF'}")
        self.logger.info(f"{Fore.CYAN}Chain: {self.config['chain'].upper()}")
        self.logger.info(f"{Fore.CYAN}Max Position: {self.config['trading']['max_position_bnb']} BNB")
        
        if not self.config['paper_mode'] and not self.config['wallet']['private_key']:
            self.logger.error(f"{Fore.RED}❌ No private key configured for live trading!")
            return
        
        self.running = True
        
        try:
            # Start position monitoring task
            self.position_monitor_task = asyncio.create_task(self._monitor_positions())
            
            # Main monitoring loop
            async for token_event in self.monitor.monitor_new_tokens():
                if not self.running:
                    break
                    
                # Process token in background to avoid blocking monitor
                asyncio.create_task(self._process_token_event(token_event))
                
        except KeyboardInterrupt:
            self.logger.info(f"{Fore.YELLOW}Received shutdown signal...")
        except Exception as e:
            self.logger.error(f"{Fore.RED}Fatal error: {e}")
        finally:
            await self._shutdown()
    
    async def _shutdown(self):
        """Graceful shutdown."""
        self.logger.info(f"{Fore.YELLOW}Shutting down...")
        self.running = False
        
        if self.position_monitor_task:
            self.position_monitor_task.cancel()
            try:
                await self.position_monitor_task
            except asyncio.CancelledError:
                pass
        
        # Close connections
        if hasattr(self.monitor, 'close'):
            await self.monitor.close()
        
        self.logger.info(f"{Fore.GREEN}Shutdown complete. Goodbye! 👋")
    
    def print_status(self):
        """Print current bot status and positions."""
        print(f"\n{Fore.CYAN}🤖 Crypto Sniper Bot Status")
        print(f"{Fore.CYAN}{'=' * 40}")
        print(f"Paper Mode: {Fore.GREEN if self.config['paper_mode'] else Fore.RED}{'ON' if self.config['paper_mode'] else 'OFF'}")
        print(f"Chain: {self.config['chain'].upper()}")
        print(f"Max Positions: {self.config['trading']['max_positions']}")
        print(f"Max Position Size: {self.config['trading']['max_position_bnb']} BNB")
        print(f"Min Safety Score: {self.config['trading']['min_safety_score']}")
        
        if hasattr(self.executor, 'positions'):
            positions = self.executor.positions
            print(f"\n{Fore.YELLOW}Open Positions: {len(positions)}")
            
            if positions:
                print(f"{'Token':<42} {'Amount':<12} {'P&L':<12} {'Age'}")
                print("-" * 80)
                for addr, pos in positions.items():
                    print(f"{addr:<42} {pos.get('amount_bnb', 0):<12.4f} {pos.get('unrealized_pnl', 0):>+8.2f}% {pos.get('age', '?')}")
            else:
                print(f"{Fore.CYAN}No open positions.")
        else:
            print(f"{Fore.YELLOW}Position data not available.")
    
    def print_history(self, limit: int = 20):
        """Print recent trade history."""
        trade_log_path = self.config['logging']['trade_log']
        
        print(f"\n{Fore.CYAN}📊 Recent Trade History (Last {limit})")
        print(f"{Fore.CYAN}{'=' * 60}")
        
        try:
            with open(trade_log_path, 'r') as f:
                lines = f.readlines()
                
            recent_trades = lines[-limit:] if len(lines) > limit else lines
            
            if not recent_trades:
                print(f"{Fore.YELLOW}No trades found.")
                return
            
            print(f"{'Time':<20} {'Action':<6} {'Token':<42} {'Amount':<12} {'Status'}")
            print("-" * 90)
            
            for line in recent_trades:
                try:
                    trade = json.loads(line.strip())
                    time_str = trade['timestamp'][:19].replace('T', ' ')
                    action = trade['action'].upper()
                    token = trade['token_address']
                    amount = f"{trade.get('amount_bnb', 0):.4f} BNB"
                    status = "PAPER" if trade.get('paper_mode') else "LIVE"
                    
                    print(f"{time_str:<20} {action:<6} {token:<42} {amount:<12} {status}")
                except json.JSONDecodeError:
                    continue
                    
        except FileNotFoundError:
            print(f"{Fore.YELLOW}No trade history found.")
        except Exception as e:
            print(f"{Fore.RED}Error reading trade history: {e}")


def main():
    """CLI entry point."""
    parser = argparse.ArgumentParser(description="Cryptocurrency Launch Sniper Bot")
    parser.add_argument('--config', default='config.yaml', help='Config file path')
    parser.add_argument('--status', action='store_true', help='Show current status and positions')
    parser.add_argument('--history', action='store_true', help='Show recent trade history')
    parser.add_argument('--limit', type=int, default=20, help='Number of history entries to show')
    
    args = parser.parse_args()
    
    sniper = CryptoSniper(args.config)
    
    if args.status:
        sniper.print_status()
    elif args.history:
        sniper.print_history(args.limit)
    else:
        # Set up signal handlers for graceful shutdown
        def signal_handler(sig, frame):
            print(f"\n{Fore.YELLOW}Received shutdown signal...")
            asyncio.create_task(sniper._shutdown())
        
        signal.signal(signal.SIGINT, signal_handler)
        signal.signal(signal.SIGTERM, signal_handler)
        
        # Run the bot
        asyncio.run(sniper.run())


if __name__ == "__main__":
    main()
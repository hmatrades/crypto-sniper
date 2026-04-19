"""
Structured logger for crypto sniper bot
"""
import logging
import json
from datetime import datetime, timezone
from typing import Dict, Any, Optional
import sys


class StructuredFormatter(logging.Formatter):
    """Custom formatter to output structured logs as JSON"""
    
    def format(self, record: logging.LogRecord) -> str:
        # Create base log structure
        log_data = {
            'timestamp': datetime.fromtimestamp(record.created, timezone.utc).isoformat(),
            'level': record.levelname,
            'logger': record.name,
            'message': record.getMessage(),
            'module': record.module,
            'function': record.funcName,
            'line': record.lineno
        }
        
        # Add exception info if present
        if record.exc_info:
            log_data['exception'] = self.formatException(record.exc_info)
        
        # Add any extra fields from the log record
        for key, value in record.__dict__.items():
            if key not in ['name', 'msg', 'args', 'levelname', 'levelno', 'pathname', 
                          'filename', 'module', 'exc_info', 'exc_text', 'stack_info', 
                          'lineno', 'funcName', 'created', 'msecs', 'relativeCreated',
                          'thread', 'threadName', 'processName', 'process', 'message']:
                log_data[key] = value
        
        return json.dumps(log_data)


def get_logger(name: str, level: str = 'INFO') -> logging.Logger:
    """
    Create a structured logger instance
    
    Args:
        name: Logger name (usually __name__)
        level: Log level (DEBUG, INFO, WARNING, ERROR, CRITICAL)
    
    Returns:
        Configured logger instance
    """
    logger = logging.getLogger(name)
    
    # Don't configure if already configured
    if logger.handlers:
        return logger
    
    logger.setLevel(getattr(logging, level.upper()))
    
    # Console handler with structured formatting
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(getattr(logging, level.upper()))
    console_handler.setFormatter(StructuredFormatter())
    
    logger.addHandler(console_handler)
    
    # Prevent propagation to root logger
    logger.propagate = False
    
    return logger


def log_token_event(logger: logging.Logger, event_type: str, token_data: Dict[str, Any]) -> None:
    """
    Log token-related events with structured data
    
    Args:
        logger: Logger instance
        event_type: Type of event (new_pair, token_analysis, snipe_attempt, etc.)
        token_data: Dictionary containing token information
    """
    logger.info(
        f"Token event: {event_type}",
        extra={
            'event_type': event_type,
            'token_address': token_data.get('address'),
            'token_symbol': token_data.get('symbol'),
            'token_name': token_data.get('name'),
            'pair_address': token_data.get('pair_address'),
            'liquidity_amount': token_data.get('liquidity_amount'),
            'creator_address': token_data.get('creator_address'),
            'block_number': token_data.get('block_number'),
            'transaction_hash': token_data.get('transaction_hash')
        }
    )


def log_rpc_event(logger: logging.Logger, rpc_url: str, event_type: str, 
                  response_time: Optional[float] = None, error: Optional[str] = None) -> None:
    """
    Log RPC-related events for monitoring failover
    
    Args:
        logger: Logger instance
        rpc_url: RPC endpoint URL
        event_type: Type of event (connection, request, error, failover)
        response_time: Response time in seconds
        error: Error message if any
    """
    extra_data = {
        'event_type': event_type,
        'rpc_url': rpc_url
    }
    
    if response_time is not None:
        extra_data['response_time'] = response_time
    
    if error:
        extra_data['error'] = error
        logger.error(f"RPC event: {event_type} - {error}", extra=extra_data)
    else:
        logger.info(f"RPC event: {event_type}", extra=extra_data)
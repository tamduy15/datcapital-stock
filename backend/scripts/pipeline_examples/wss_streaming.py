#!/usr/bin/env python
"""
Enhanced example of vnstock_pipeline.stream package with session management.

This script demonstrates how to use the vnstock_pipeline.stream package
to stream and process market data with automatic session handling
to address data freezing during lunch breaks.

Features:
- Customizable data storage location
- Selective data type processing
- Automatic session management
"""

import asyncio
import logging
import sys
import signal
from pathlib import Path

from vnstock_pipeline.stream import (
    WSSClient, ConsoleProcessor, CSVProcessor, DuckDBProcessor
)
from vnstock_pipeline.stream.processors import (
    FilteredProcessor, ForwardingProcessor
)
from vnstock_pipeline.stream.utils.session_manager import SessionManager
from vnstock_pipeline.stream.utils.market_hours import trading_hours

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler('market_data.log')
    ]
)
logger = logging.getLogger("vnstock_pipeline.stream_example")

# Global variables for signal handling
client = None
shutdown_event = None

async def main(
    data_path="data",
    data_types=None,
    forward_url=None,
    forward_type="webhook"
):
    """Main function to run the market data streaming example.
    
    Args:
        data_path (str): Path where data will be stored
        data_types (list): List of data types to process
            (e.g., ["stockps", "index"]). If None, all will be processed.
        forward_url (str): URL for forwarding data
            (e.g., http://localhost:8000/webhook). If provided,
            enables real-time forwarding to external system.
        forward_type (str): Type of forwarding
            ("webhook", "socket", "callback")
    """
    global client, shutdown_event
    
    # Create data directories if they don't exist
    Path(data_path).mkdir(exist_ok=True)
    
    # Set up AsyncIO event for graceful shutdown
    shutdown_event = asyncio.Event()
    
    # Check current market status
    market_status = trading_hours(market="HOSE", enable_log=True)
    logger.info(f"Current market status: {market_status}")
    
    # Create VPS client with session management enabled
    client = WSSClient(
        enable_session_manager=True,  # Enable automatic session management
        market="HOSE",                # Set market for trading hours
        session_check_interval=60     # Check market status every 60 seconds
    )
    
    # Subscribe to symbols
    # NOTE: 'board' events come from HOSE (equities) subscriptions
    #       'boardps' events come from STO (derivatives) subscriptions

    from vnstock import Listing

    # HOSE symbols (equities) - receives 'board' events with order book depth
    symbols_vn100 = Listing().symbols_by_group('VN100').to_list()
    
    # STO symbols (derivatives) - receives 'boardps' events
    symbol_future = Listing().symbols_by_group('FU_INDEX').to_list()

    symbols_hose = symbols_vn100
    symbols_sto = symbol_future
    
    # # HOSE symbols (equities) - receives 'board' events with order book depth
    # symbols_hose = [
    #     "VNM", "VCB", "ACB", "MSB", "MBB", "CTG", "BVH",
    #     "FPT", "GAS", "HDB", "HPG", "SAB", "SBT", "TCB"
    # ]
    
    # # STO symbols (derivatives) - receives 'boardps' events
    # symbols_sto = [
    #     "VN30F2504", "VN30F2505", "VN30F2506", "VN30F2509",
    #     "GB05F2506", "GB05F2509", "GB05F2512", "GB10F2506",
    #     "GB10F2509", "GB10F2512"
    # ]
    
    # Subscribe to HOSE first (for 'board' events)
    client.subscribe_symbols(symbols_hose)
    
    # Then subscribe to STO (for 'boardps' events)
    client.subscribe_symbols(symbols_sto)
    
    # Add processors based on data_types filter
    client.add_processor(ConsoleProcessor())
    
    if data_types:
        # Add filtered processors
        logger.info(
            f"Only processing data types: {', '.join(data_types)}"
        )
        placeholder = "{event_type}"
        csv_template = (
            f"{data_path}/market_data_{placeholder}_%Y-%m-%d.csv"
        )
        client.add_processor(
            FilteredProcessor(
                CSVProcessor(csv_template),
                data_types
            )
        )
        client.add_processor(
            FilteredProcessor(
                DuckDBProcessor(f"{data_path}/market_data.db"),
                data_types
            )
        )
        
        # Add forwarding processor if URL provided
        if forward_url:
            logger.info(
                f"Adding forwarding processor: {forward_type} -> "
                f"{forward_url}"
            )
            client.add_processor(
                FilteredProcessor(
                    ForwardingProcessor(forward_url, forward_type),
                    data_types
                )
            )
    else:
        # Add standard processors for all data types
        logger.info("Processing all data types")
        placeholder = "{event_type}"
        csv_template = (
            f"{data_path}/market_data_{placeholder}_%Y-%m-%d.csv"
        )
        client.add_processor(CSVProcessor(csv_template))
        client.add_processor(DuckDBProcessor(f"{data_path}/market_data.db"))
        
        # Add forwarding processor if URL provided
        if forward_url:
            logger.info(
                f"Adding forwarding processor: {forward_type} -> "
                f"{forward_url}"
            )
            client.add_processor(
                ForwardingProcessor(forward_url, forward_type)
            )
    
    # Set up signal handlers for graceful shutdown
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, lambda: asyncio.create_task(shutdown()))
        except NotImplementedError:
            # Windows doesn't support this, use a different approach
            if sys.platform == 'win32':
                logger.info("Running on Windows, using alternative signal handling")
                # In Windows, we'll rely on KeyboardInterrupt for Ctrl+C
                pass
    
    # Connect and start processing with session management
    try:
        logger.info("Starting VPS WebSocket client with session management...")
        await client.connect()
        
        # If session manager is enabled, start its monitoring loop
        # This will block and manage connections throughout the trading day
        if client.enable_session_manager and client.session_manager:
            logger.info("Starting session manager monitoring...")
            # This will block until shutdown
            await client.start_session_monitoring()
        else:
            # If no session manager, just wait for the connection to close
            logger.info("Running without session manager...")
            await client.wait_until_disconnected()
        
        # Wait for shutdown signal if still running
        if not shutdown_event.is_set():
            await shutdown_event.wait()
            
    except KeyboardInterrupt:
        logger.info("Program interrupted by user")
    except Exception as e:
        logger.error(f"Unexpected error: {e}", exc_info=True)
    finally:
        logger.info("Cleaning up resources...")
        await cleanup()
        logger.info("Program finished")

async def shutdown():
    """Handle graceful shutdown."""
    logger.info("Shutting down...")
    if shutdown_event:
        shutdown_event.set()

async def cleanup():
    """Clean up resources."""
    if client:
        await client.disconnect()
        logger.info("Client disconnected")

def print_market_schedule():
    """Print the market schedule for reference."""
    print("\nVietnam Market Schedule (HOSE):")
    print("  Pre-market:     Before 9:00 AM")
    print("  ATO:            9:00 AM - 9:15 AM")
    print("  Continuous:     9:15 AM - 11:30 AM")
    print("  Lunch Break:    11:30 AM - 1:00 PM")
    print("  Continuous:     1:00 PM - 2:30 PM")
    print("  ATC:            2:30 PM - 2:45 PM")
    print("  Post-close:     2:45 PM - 3:00 PM")
    print("  Post-market:    After 3:00 PM\n")
    print("Lunch break reconnection will be handled automatically.")
    print("Press Ctrl+C to exit.\n")

if __name__ == "__main__":
    import argparse
    
    parser = argparse.ArgumentParser(
        description="Stream market data with customization options"
    )
    parser.add_argument(
        "--data-path",
        default="data",
        help="Path to store data files"
    )
    parser.add_argument(
        "--data-types",
        nargs="+",
        help="Data types to process (e.g., stockps index)"
    )
    parser.add_argument(
        "--forward-url",
        default=None,
        help="URL for real-time data forwarding "
             "(e.g., http://localhost:8000/webhook)"
    )
    parser.add_argument(
        "--forward-type",
        default="webhook",
        choices=["webhook", "socket", "callback"],
        help="Type of forwarding: webhook, socket, or callback"
    )
    
    args = parser.parse_args()
    
    print_market_schedule()
    print(f"Data will be stored in: {args.data_path}")
    if args.data_types:
        print(f"Only processing data types: {', '.join(args.data_types)}")
    else:
        print("Processing all data types")
    if args.forward_url:
        print(
            f"Real-time forwarding enabled: {args.forward_type} -> "
            f"{args.forward_url}"
        )
    print()
    
    try:
        asyncio.run(main(
            data_path=args.data_path,
            data_types=args.data_types,
            forward_url=args.forward_url,
            forward_type=args.forward_type
        ))
    except KeyboardInterrupt:
        print("\nProgram terminated by user")
    except Exception as e:
        print(f"Fatal error: {e}")
        import traceback
        traceback.print_exc()

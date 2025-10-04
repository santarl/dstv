# src/dstv/__main__.py
import argparse
import sys

from . import config
from . import rd_client
from . import interactive_main # Updated import
from .config import ConfigError

def main():
    """Entry point for the dstv CLI application."""
    parser = argparse.ArgumentParser(
        description="DSTV (Debrid Stuff Terminal Viewer) - A CLI application for interacting with debrid services."
    )

    parser.add_argument(
        "-i", "--interactive",
        action="store_true",
        help="Launch the interactive UI menu."
    )
    
    parser.add_argument(
        "-v", "--verbose",
        action="store_true",
        help="Print verbose output, including raw API requests and responses (using 'jq' if available)."
    )

    args = parser.parse_args()

    rd_client.set_verbose_mode(args.verbose)

    print("Welcome to DSTV (Debrid Stuff Terminal Viewer)!")
    config_path = config.get_config_path()
    print(f"Looking for config at: {config_path}")

    should_launch_interactive_ui = args.interactive or (len(sys.argv) == 1)

    if should_launch_interactive_ui:
        if interactive_main.ensure_api_key_configured(): # Call from interactive_main
            interactive_main.interactive_main_menu() # Call from interactive_main
        else:
            print("Exiting due to unconfigured API key.")
    else:
        print("\nNon-interactive mode. No commands specified yet for this mode.", file=sys.stderr)
        print("Use 'dstv --interactive' or 'dstv -i' to launch the UI.", file=sys.stderr)
        print("For help, use 'dstv --help'.", file=sys.stderr)
        sys.exit(1)

if __name__ == "__main__":
    main()
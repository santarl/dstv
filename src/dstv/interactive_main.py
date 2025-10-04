# src/dstv/interactive_main.py
import questionary
import sys
from typing import List, Dict, Any, Optional

from . import config
from . import config_ui
from . import link_resolver
from . import history_ui
from . import cli_utils
from . import theme # New import for CUSTOM_STYLE
from .config import ConfigError


def interactive_main_menu():
    """Displays the main interactive menu."""
    while True:
        print(cli_utils.colorize_text("\n--- DSTV Main Menu ---", color='yellow', style='bold'))
        choice = questionary.select(
            "What would you like to do?",
            choices=[
                {"name": "Search/Add Link", "value": "search"},
                {"name": "History", "value": "history"},
                {"name": "Configuration", "value": "config"},
                {"name": "Exit DSTV", "value": "exit"}
            ],
            style=theme.CUSTOM_STYLE # Use theme.CUSTOM_STYLE
        ).ask()

        if choice == "search":
            link_resolver.handle_search()
        elif choice == "history":
            history_ui.handle_history_menu()
        elif choice == "config":
            config_ui.handle_config_menu()
        elif choice == "exit" or choice is None:
            print(cli_utils.colorize_text("Exiting DSTV. Goodbye!", color='yellow'))
            break
        else:
            print(cli_utils.colorize_text("Invalid choice, please try again.", color='red', style='bright'))


def ensure_api_key_configured():
    """
    Ensures the API key is configured, interactively prompting if needed.
    Returns True if API key is available, False otherwise.
    """
    try:
        api_key_status = config.get_rd_api_key()
        print(cli_utils.colorize_text("Debrid service API key loaded. (masked for display)", color='green'))
        return True
    except ConfigError as e:
        if "API key is not configured or is a placeholder" in str(e):
            print(cli_utils.colorize_text(f"\n{e}", color='yellow'), file=sys.stderr)
            print(cli_utils.colorize_text(f"To set it automatically, please enter your API key now.", color='blue'), file=sys.stderr)
            print(cli_utils.colorize_text(f"(You can get it from https://real-debrid.com/apitoken)", color='blue'), file=sys.stderr)

            try:
                new_api_key = questionary.password(
                    "Enter Debrid Service API Key: ",
                    style=theme.CUSTOM_STYLE # Use theme.CUSTOM_STYLE
                ).ask()
                if not new_api_key:
                    print(cli_utils.colorize_text("API key cannot be empty. Exiting.", color='red', style='bright'))
                    return False

                config.save_rd_api_key(new_api_key)
                print(cli_utils.colorize_text("API key successfully saved and loaded.", color='green'))
                return True
            except Exception as save_e:
                print(cli_utils.colorize_text(f"Failed to save API key: {save_e}. Please set it manually in {config.get_config_path()}", color='red', style='bright'), file=sys.stderr)
                return False
        else:
            print(cli_utils.colorize_text(f"\nConfiguration error: {e}", color='red', style='bright'), file=sys.stderr)
            return False
    except Exception as e:
        print(cli_utils.colorize_text(f"\nAn unexpected error occurred during API key setup: {e}", color='red', style='bright'), file=sys.stderr)
        return False
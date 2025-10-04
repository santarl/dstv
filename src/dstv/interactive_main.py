# src/dstv/interactive_main.py
import questionary
import sys
from typing import List, Dict, Any, Optional

from . import config
from . import config_ui
from . import link_resolver
from . import history_ui # New import
from .config import ConfigError


def interactive_main_menu():
    """Displays the main interactive menu."""
    while True:
        print("\n--- DSTV Main Menu ---")
        choice = questionary.select(
            "What would you like to do?",
            choices=[
                {"name": "Search/Add Link", "value": "search"},
                {"name": "History", "value": "history"}, # New History option
                {"name": "Configuration", "value": "config"},
                {"name": "Exit DSTV", "value": "exit"}
            ],
        ).ask()

        if choice == "search":
            link_resolver.handle_search()
        elif choice == "history": # Handle new history choice
            history_ui.handle_history_menu()
        elif choice == "config":
            config_ui.handle_config_menu()
        elif choice == "exit" or choice is None:
            print("Exiting DSTV. Goodbye!")
            break
        else:
            print("Invalid choice, please try again.")


def ensure_api_key_configured():
    """
    Ensures the API key is configured, interactively prompting if needed.
    Returns True if API key is available, False otherwise.
    """
    try:
        api_key_status = config.get_rd_api_key()
        print("Debrid service API key loaded. (masked for display)")
        return True
    except ConfigError as e:
        if "API key is not configured or is a placeholder" in str(e):
            print(f"\n{e}")
            print(f"To set it automatically, please enter your API key now.")
            print(f"(You can get it from https://real-debrid.com/apitoken)")

            try:
                new_api_key = questionary.password("Enter Debrid Service API Key: ").ask()
                if not new_api_key:
                    print("API key cannot be empty. Exiting.")
                    return False

                config.save_rd_api_key(new_api_key)
                print("API key successfully saved and loaded.")
                return True
            except Exception as save_e:
                print(f"Failed to save API key: {save_e}. Please set it manually in {config.get_config_path()}")
                return False
        else:
            print(f"\nConfiguration error: {e}")
            return False
    except Exception as e:
        print(f"\nAn unexpected error occurred during API key setup: {e}")
        return False
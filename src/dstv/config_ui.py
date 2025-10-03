# src/dstv/config_ui.py
import questionary
import sys
from typing import List, Dict, Any

from . import config
from .config import ConfigError

def handle_config_menu():
    """Interactive menu for viewing and modifying configuration settings."""
    while True:
        print("\n--- Configuration Menu ---")
        configurable_items = config.get_configurable_items()
        
        # Prepare choices for the config menu
        config_choices = []
        for item in configurable_items:
            display_value = item['current']
            if item['type'] == 'password':
                display_value = '(set)' if item['current'] and item['current'] != 'YOUR_RD_API_KEY_HERE' else '(not set)'
            config_choices.append(
                {"name": f"{item['description']}: {display_value}", "value": item}
            )
        config_choices.append({"name": "Back to Main Menu", "value": "back"})

        choice = questionary.select(
            "Select a setting to modify:",
            choices=config_choices
        ).ask()

        if choice == "back" or choice is None:
            return # Exit config menu
        
        # User selected a configurable item
        selected_item = choice
        print(f"\nModifying: {selected_item['description']}")
        current_value = selected_item['current']
        
        new_value = None
        if selected_item['type'] == 'text':
            new_value = questionary.text(
                f"Enter new value for {selected_item['description']}:",
                default=str(current_value) if current_value else ""
            ).ask()
        elif selected_item['type'] == 'select':
            new_value = questionary.select(
                f"Select new value for {selected_item['description']}:",
                choices=selected_item['options'],
                default=str(current_value) if current_value else selected_item['options'][0]
            ).ask()
        elif selected_item['type'] == 'password':
            # For password, don't show current value directly, just prompt for new one
            new_value = questionary.password(
                f"Enter new {selected_item['description']} (leave empty to keep current):"
            ).ask()
            
            # If user enters empty string or cancels for password, treat as "keep current"
            if not new_value:
                print("No new API key entered. Keeping current key.")
                # In this case, we don't save anything, just re-loop the menu
                continue 
            
        if new_value is not None: # Check if a value was provided/selected
            try:
                # Special handling for API key to ensure placeholder is used if intentionally cleared/left empty
                if selected_item['section'] == "rd" and selected_item['key'] == "api_key":
                    if not new_value: # If it's an empty string, set placeholder
                        config.save_config_value(selected_item['section'], selected_item['key'], "YOUR_RD_API_KEY_HERE")
                    else:
                        config.save_config_value(selected_item['section'], selected_item['key'], new_value)
                else:
                    config.save_config_value(selected_item['section'], selected_item['key'], new_value)
                print("Setting updated successfully.")
            except ConfigError as e:
                print(f"Failed to save setting: {e}", file=sys.stderr)
            except Exception as e:
                print(f"An unexpected error occurred while saving setting: {e}", file=sys.stderr)
        # Loop continues to show the config menu again
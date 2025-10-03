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
            elif item['type'] == 'confirm':
                display_value = "Enabled" if item['current'] else "Disabled"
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
                default=str(current_value) if current_value is not None else ""
            ).ask()
        elif selected_item['type'] == 'select':
            new_value = questionary.select(
                f"Select new value for {selected_item['description']}:",
                choices=selected_item['options'],
                default=str(current_value) if current_value is not None else (selected_item['options'][0] if selected_item['options'] else "")
            ).ask()
        elif selected_item['type'] == 'password':
            new_value = questionary.password(
                f"Enter new {selected_item['description']} (leave empty to keep current):"
            ).ask()
            
            if not new_value: # User entered empty string or cancelled
                print("No new API key entered. Keeping current key.")
                continue # Re-loop the config menu without changing the key
        elif selected_item['type'] == 'confirm': # Handle boolean confirm type
            new_value = questionary.confirm(
                f"Set {selected_item['description']} to 'Yes' (enabled)?",
                default=bool(current_value)
            ).ask()
            # questionary.confirm returns True/False or None if cancelled
            if new_value is None: # User cancelled confirm dialog
                continue # Re-loop config menu
            
        if new_value is not None: # Check if a value was provided/selected (excluding cancelled confirm)
            try:
                # Special handling for API key to ensure placeholder is used if intentionally cleared
                if selected_item['section'] == "rd" and selected_item['key'] == "api_key":
                    # If new_value is empty string (e.g. from text input), save placeholder
                    save_value = new_value if new_value else "YOUR_RD_API_KEY_HERE"
                    config.save_config_value(selected_item['section'], selected_item['key'], save_value)
                else:
                    config.save_config_value(selected_item['section'], selected_item['key'], new_value)
                print("Setting updated successfully.")
            except ConfigError as e:
                print(f"Failed to save setting: {e}", file=sys.stderr)
            except Exception as e:
                print(f"An unexpected error occurred while saving setting: {e}", file=sys.stderr)
        # Loop continues to show the config menu again
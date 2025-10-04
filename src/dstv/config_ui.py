# src/dstv/config_ui.py
import questionary
import sys
from typing import List, Dict, Any

from . import config
from .config import ConfigError
from . import history_db
from . import stremio_api
from . import imdb_api
from . import cli_utils # Keep cli_utils for colorize_text
from . import theme # New import for CUSTOM_STYLE


def handle_config_menu():
    """Interactive menu for viewing and modifying configuration settings."""
    while True:
        print(cli_utils.colorize_text("\n--- Configuration Menu ---", color='yellow', style='bold'))
        configurable_items = config.get_configurable_items()
        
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
        
        config_choices.append(questionary.Separator())
        config_choices.append({"name": "Clear All History Entries", "value": "clear_history_action"})
        config_choices.append({"name": "Clear Stremio API Cache", "value": "clear_stremio_cache_action"})
        config_choices.append({"name": "Clear IMDB Search Cache", "value": "clear_imdb_search_cache_action"})
        config_choices.append({"name": "Clear IMDB Seasons Cache", "value": "clear_imdb_seasons_cache_action"})
        config_choices.append({"name": "Clear IMDB Episodes Cache", "value": "clear_imdb_episodes_cache_action"})
        config_choices.append({"name": "Back to Main Menu", "value": "back"})

        choice = questionary.select(
            "Select a setting to modify:",
            choices=config_choices,
            style=theme.CUSTOM_STYLE # Use theme.CUSTOM_STYLE
        ).ask()

        if choice == "back" or choice is None:
            return
        
        if choice == "clear_history_action":
            if questionary.confirm("Are you sure you want to clear ALL history entries? This cannot be undone.", style=theme.CUSTOM_STYLE).ask():
                history_db.history_db.clear_history()
                print(cli_utils.colorize_text("All history entries cleared.", color='green'))
            continue
        
        if choice == "clear_stremio_cache_action":
            if questionary.confirm("Are you sure you want to clear the Stremio API cache?", style=theme.CUSTOM_STYLE).ask():
                stremio_api.stremio_cache.clear()
            continue

        if choice == "clear_imdb_search_cache_action":
            if questionary.confirm("Are you sure you want to clear the IMDB API search cache?", style=theme.CUSTOM_STYLE).ask():
                imdb_api.imdb_search_cache.clear()
            continue
        
        if choice == "clear_imdb_seasons_cache_action":
            if questionary.confirm("Are you sure you want to clear the IMDB API seasons cache?", style=theme.CUSTOM_STYLE).ask():
                imdb_api.imdb_seasons_cache.clear_all()
            continue

        if choice == "clear_imdb_episodes_cache_action":
            if questionary.confirm("Are you sure you want to clear the IMDB API episodes cache?", style=theme.CUSTOM_STYLE).ask():
                imdb_api.imdb_episodes_cache.clear_all()
            continue

        selected_item = choice
        print(cli_utils.colorize_text(f"\nModifying: {selected_item['description']}", color='blue'))
        current_value = selected_item['current']
        
        new_value_raw = None
        if selected_item['type'] == 'text':
            new_value_raw = questionary.text(
                f"Enter new value for {selected_item['description']}:",
                default=str(current_value) if current_value is not None else "",
                style=theme.CUSTOM_STYLE
            ).ask()
        elif selected_item['type'] == 'select':
            new_value_raw = questionary.select(
                f"Select new value for {selected_item['description']}:",
                choices=selected_item['options'],
                default=str(current_value) if current_value is not None else (selected_item['options'][0] if selected_item['options'] else ""),
                style=theme.CUSTOM_STYLE
            ).ask()
        elif selected_item['type'] == 'password':
            new_value_raw = questionary.password(
                f"Enter new {selected_item['description']} (leave empty to keep current):",
                style=theme.CUSTOM_STYLE
            ).ask()
            
            if not new_value_raw:
                print(cli_utils.colorize_text("No new API key entered. Keeping current key.", color='yellow'))
                continue 
        elif selected_item['type'] == 'confirm':
            new_value_raw = questionary.confirm(
                f"Set {selected_item['description']} to 'Yes' (enabled)?",
                default=bool(current_value),
                style=theme.CUSTOM_STYLE
            ).ask()
            if new_value_raw is None:
                continue 
            
        if new_value_raw is not None:
            try:
                new_value: Any
                if selected_item.get('value_type') == 'int':
                    try:
                        new_value = int(new_value_raw)
                        if new_value < 1 and selected_item['key'] in ['results_per_page', 'stremio_cache_ttl_seconds', 'imdb_search_cache_ttl_seconds', 'imdb_seasons_cache_ttl_seconds', 'imdb_episodes_cache_ttl_seconds', 'stremio_cached_filter_delay_seconds']:
                            print(cli_utils.colorize_text("Value must be a positive integer. Not saving.", color='red', style='bright'), file=sys.stderr)
                            continue
                        if new_value < 0:
                            print(cli_utils.colorize_text("Value must be a non-negative integer. Not saving.", color='red', style='bright'), file=sys.stderr)
                            continue
                    except ValueError:
                        print(cli_utils.colorize_text("Invalid input. Please enter an integer value. Not saving.", color='red', style='bright'), file=sys.stderr)
                        continue
                elif selected_item.get('value_type') == 'float':
                    try:
                        new_value = float(new_value_raw)
                        if new_value < 0:
                            print(cli_utils.colorize_text("Value must be a non-negative number. Not saving.", color='red', style='bright'), file=sys.stderr)
                            continue
                    except ValueError:
                        print(cli_utils.colorize_text("Invalid input. Please enter a number. Not saving.", color='red', style='bright'), file=sys.stderr)
                        continue
                else:
                    new_value = new_value_raw

                if selected_item['section'] == "rd" and selected_item['key'] == "api_key":
                    save_value = new_value if new_value else "YOUR_RD_API_KEY_HERE"
                    config.save_config_value(selected_item['section'], selected_item['key'], save_value)
                else:
                    config.save_config_value(selected_item['section'], selected_item['key'], new_value)
                print(cli_utils.colorize_text("Setting updated successfully.", color='green'))
            except ConfigError as e:
                print(cli_utils.colorize_text(f"Failed to save setting: {e}", color='red', style='bright'), file=sys.stderr)
            except Exception as e:
                print(cli_utils.colorize_text(f"An unexpected error occurred while saving setting: {e}", color='red', style='bright'), file=sys.stderr)
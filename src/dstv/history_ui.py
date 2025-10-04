# src/dstv/history_ui.py
import questionary
import datetime
import re
import sys
from typing import List

from . import history_db
from . import link_actions_ui
from . import link_resolver
from . import cli_utils

def handle_history_menu():
    """Interactive menu for viewing and managing history entries."""
    while True:
        print("\n--- History ---")
        entries = history_db.history_db.get_all_entries()

        if not entries:
            print("No history entries found.")
            choice = questionary.select(
                "What would you like to do?",
                choices=[
                    {"name": "Back", "value": "back"}
                ]
            ).ask()
            if choice == "back" or choice is None:
                return
            continue

        history_choices = []
        for i, entry in enumerate(entries):
            timestamp_str = datetime.datetime.fromtimestamp(entry.timestamp).strftime("%Y-%m-%d %H:%M:%S")
            display_name = f"[{timestamp_str}] ({entry.entry_type.upper()}) {entry.content[:70]}{'...' if len(entry.content) > 70 else ''}"
            history_choices.append({"name": display_name, "value": i})
        
        history_choices.append(questionary.Separator())
        history_choices.append({"name": "Clear all history", "value": "clear_all"})
        history_choices.append({"name": "Back to Main Menu", "value": "back"})

        choice = questionary.select(
            "Select a history entry to view/re-resolve, or an action:",
            choices=history_choices
        ).ask()

        if choice == "back" or choice is None:
            return
        
        if choice == "clear_all":
            if questionary.confirm("Are you sure you want to clear ALL history entries? This cannot be undone.").ask():
                history_db.history_db.clear_history()
                print("All history entries cleared.")
            continue

        selected_entry_index = choice
        if 0 <= selected_entry_index < len(entries):
            entry = entries[selected_entry_index]
            _handle_selected_history_entry(entry, selected_entry_index)
        else:
            print("Invalid selection.")

def _handle_selected_history_entry(entry: history_db.HistoryEntry, index: int):
    """Menu to interact with a single history entry."""
    while True:
        print(f"\n--- History Entry Details (Selected {index+1} of {len(history_db.history_db.get_all_entries())}) ---")
        print(f"Type: {entry.entry_type.upper()}")
        print(f"Original Content: {entry.content}")
        timestamp_str = datetime.datetime.fromtimestamp(entry.timestamp).strftime("%Y-%m-%d %H:%M:%S")
        print(f"Recorded: {timestamp_str}")
        print(f"Resolved Link Count: {len(entry.resolved_links)}")

        entry_actions = [
            {"name": "View Resolved Links", "value": "view_resolved"},
            {"name": "Re-resolve (re-process this entry)", "value": "re_resolve"},
            {"name": "Perform actions on resolved links", "value": "actions"},
            {"name": "Delete this entry", "value": "delete"},
            {"name": "Back to History List", "value": "back"}
        ]

        action_choice = questionary.select(
            "What would you like to do with this entry?",
            choices=entry_actions
        ).ask()

        if action_choice == "back" or action_choice is None:
            return
        
        if action_choice == "view_resolved":
            if entry.resolved_links:
                print("\n--- Resolved Links ---")
                for i, link in enumerate(entry.resolved_links):
                    print(f"  {i+1}. {cli_utils._get_filename_from_url(link)} ({link})")
                print("--------------------")
            else:
                print("No resolved links available for this entry.")
            
        elif action_choice == "re_resolve":
            print(f"Re-resolving: {entry.content}")
            if entry.entry_type == "magnet":
                link_resolver.handle_magnet_link(entry.content)
            elif entry.entry_type == "url":
                link_resolver.handle_url_link(entry.content)
            elif entry.entry_type == "stremio":
                # For Stremio, content is "Stremio: ttXXXX -> title". We need the ttXXXX part.
                imdb_match = re.search(r"Stremio: (tt\d{7,8}(?::\d+)?(?::\d+)?)", entry.content)
                if imdb_match:
                    original_imdb_id_for_search = imdb_match.group(1)
                    # Re-call handle_stremio_search with original IMDB ID to restart full flow
                    link_resolver.handle_stremio_search(original_imdb_id_for_search)
                else:
                    print(f"Could not extract IMDB ID from Stremio history entry: {entry.content}", file=sys.stderr)
            elif entry.entry_type == "search_term":
                # For search_term, content is "IMDB API Search: query -> title". We need the query part.
                query_match = re.search(r"IMDB API Search: (.*?) ->", entry.content)
                if query_match:
                    original_query = query_match.group(1).strip()
                    # Re-call handle_imdb_title_search with original query to restart full flow
                    link_resolver.handle_imdb_title_search(original_query)
                else:
                    print(f"Could not extract search query from IMDB API history entry: {entry.content}", file=sys.stderr)
            
            print("Re-resolution attempt complete. Check output above.")
            return
        elif action_choice == "actions":
            if entry.resolved_links:
                link_actions_ui.show_link_actions_menu(entry.resolved_links)
            else:
                print("No resolved links available for this entry to perform actions on.")
        elif action_choice == "delete":
            if questionary.confirm("Are you sure you want to delete this history entry?").ask():
                history_db.history_db.delete_entry(index)
                print("Entry deleted.")
                return
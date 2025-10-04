# src/dstv/history_db.py
import os
import json
import time
import sys
from pathlib import Path
from typing import List, Dict, Any

from . import config # To get history file path and limit


class HistoryEntry:
    def __init__(self, entry_type: str, content: str, timestamp: float, resolved_links: List[str]):
        self.entry_type = entry_type # "url" or "magnet"
        self.content = content     # The original URL or magnet link
        self.timestamp = timestamp
        self.resolved_links = resolved_links # List of final direct download links

    def to_dict(self):
        return {
            "entry_type": self.entry_type,
            "content": self.content,
            "timestamp": self.timestamp,
            "resolved_links": self.resolved_links
        }

    @staticmethod
    def from_dict(data: Dict[str, Any]):
        return HistoryEntry(
            data["entry_type"],
            data["content"],
            data["timestamp"],
            data["resolved_links"]
        )

    def __repr__(self):
        return (f"HistoryEntry(type='{self.entry_type}', content='{self.content[:50]}...', "
                f"timestamp={self.timestamp}, resolved_links_count={len(self.resolved_links)})")


class HistoryDB:
    def __init__(self):
        self.history_file = config.get_history_file_path()
        self._load_history()

    def _load_history(self):
        self.entries: List[HistoryEntry] = []
        if self.history_file.exists():
            try:
                with open(self.history_file, "r", encoding="utf-8") as f:
                    for line in f:
                        data = json.loads(line)
                        self.entries.append(HistoryEntry.from_dict(data))
            except json.JSONDecodeError as e:
                print(f"Error reading history file {self.history_file}: {e}. History might be corrupted.", file=sys.stderr)
                self.entries = [] # Clear corrupted history
            except Exception as e:
                print(f"An unexpected error occurred loading history: {e}", file=sys.stderr)
                self.entries = []
        self.entries.sort(key=lambda x: x.timestamp) # Ensure chronological order if not already


    def _save_history(self):
        try:
            self.history_file.parent.mkdir(parents=True, exist_ok=True) # Ensure dir exists
            temp_file = self.history_file.with_suffix(".jsonl.tmp")
            
            # Apply history limit before saving
            history_limit = config.get_history_limit()
            if len(self.entries) > history_limit:
                # Keep only the most recent entries
                self.entries = sorted(self.entries, key=lambda x: x.timestamp, reverse=True)[:history_limit]
                self.entries.reverse() # Re-sort to oldest first for file write order

            with open(temp_file, "w", encoding="utf-8") as f:
                for entry in self.entries:
                    f.write(json.dumps(entry.to_dict()) + "\n")
            
            os.replace(temp_file, self.history_file) # Atomic replace
        except Exception as e:
            print(f"Error saving history file {self.history_file}: {e}", file=sys.stderr)


    def add_entry(self, entry_type: str, content: str, resolved_links: List[str]):
        # Check for duplicate entry content within a short time frame to prevent spamming history
        # if user repeatedly enters the same link/magnet.
        if self.entries and self.entries[-1].content == content and (time.time() - self.entries[-1].timestamp < 60):
            self.entries[-1].resolved_links = resolved_links # Update resolved links if it's a recent duplicate
            self.entries[-1].timestamp = time.time() # Update timestamp
            self._save_history()
            return

        new_entry = HistoryEntry(entry_type, content, time.time(), resolved_links)
        self.entries.append(new_entry)
        self._save_history()

    def get_all_entries(self) -> List[HistoryEntry]:
        return sorted(self.entries, key=lambda x: x.timestamp, reverse=True) # Return newest first for display

    def clear_history(self):
        self.entries = []
        self._save_history()

    def delete_entry(self, entry_index: int):
        # Assumes entries are passed in display order (newest first)
        # Need to convert index to internal (oldest first) or re-index.
        # Simpler: delete by recreating the list.
        display_order_entries = self.get_all_entries()
        if 0 <= entry_index < len(display_order_entries):
            entry_to_delete = display_order_entries[entry_index]
            self.entries = [e for e in self.entries if e.timestamp != entry_to_delete.timestamp or e.content != entry_to_delete.content]
            self._save_history()
            print("History entry deleted.")
        else:
            print("Invalid history entry index.")


# Global instance for easy access
history_db = HistoryDB()
from typing import List, Dict, Any, Optional, Tuple
import time

MENU_TREE = [
    {
        "id": "cat_needs",
        "title": "Needs Assistance",
        "items": [
            {"id": "water", "label": "Request Water", "spoken": "Request Water", "action": "request", "param": "water", "category": "NEEDS"},
            {"id": "food", "label": "Request Food", "spoken": "Request Food", "action": "request", "param": "food", "category": "NEEDS"},
            {"id": "pain", "label": "Pain or Discomfort", "spoken": "Report Pain or Discomfort", "action": "request", "param": "pain", "category": "NEEDS"},
            {"id": "washroom", "label": "Washroom Assistance", "spoken": "Washroom Assistance", "action": "request", "param": "washroom", "category": "NEEDS"},
            {"id": "help", "label": "General Help", "spoken": "General Help", "action": "request", "param": "help", "category": "NEEDS"},
        ]
    },
    {
        "id": "cat_emergency",
        "title": "Emergency",
        "items": [
            {"id": "emergency", "label": "Emergency Assistance", "spoken": "Request Emergency Assistance", "action": "request", "param": "emergency", "category": "EMERGENCY", "is_emergency": True},
        ]
    }
]

class MenuController:
    def __init__(self, timeout_sec: int = 15):
        self.menu_tree = MENU_TREE
        # Flat list for sequential navigation
        self.flat_items = []
        for cat in self.menu_tree:
            for it in cat["items"]:
                self.flat_items.append(it)
        
        self.active_index = 0
        self.last_interaction_time = time.time()
        self.timeout_sec = timeout_sec
        self.pending_confirmation: Optional[Dict[str, Any]] = None

    def get_current_item(self) -> Dict[str, Any]:
        return self.flat_items[self.active_index]

    def get_state(self) -> Dict[str, Any]:
        current = self.get_current_item()
        return {
            "active_index": self.active_index,
            "total_items": len(self.flat_items),
            "current_item": current,
            "pending_confirmation": self.pending_confirmation,
            "menu_tree": self.menu_tree,
            "flat_items": self.flat_items
        }

    def set_index(self, index: int) -> Dict[str, Any]:
        self.last_interaction_time = time.time()
        self.pending_confirmation = None
        if 0 <= index < len(self.flat_items):
            self.active_index = index
        return self.get_state()

    def navigate_next(self) -> Dict[str, Any]:
        self.last_interaction_time = time.time()
        self.pending_confirmation = None
        self.active_index = (self.active_index + 1) % len(self.flat_items)
        return self.get_state()

    def navigate_prev(self) -> Dict[str, Any]:
        self.last_interaction_time = time.time()
        self.pending_confirmation = None
        self.active_index = (self.active_index - 1 + len(self.flat_items)) % len(self.flat_items)
        return self.get_state()

    def select_current(self) -> Tuple[Dict[str, Any], bool, Optional[str]]:
        """
        Returns: (menu_state, executed, speech_text)
        """
        self.last_interaction_time = time.time()
        item = self.get_current_item()

        # If item is emergency and not yet confirmed, require confirmation step for safety!
        if item.get("is_emergency") and not self.pending_confirmation:
            self.pending_confirmation = {
                "item": item,
                "prompt": "Confirm Emergency Assistance? Select again within 5 seconds to activate."
            }
            return self.get_state(), False, "Confirm Emergency Assistance? Select again to activate."

        # Execute action
        self.pending_confirmation = None
        speech_text = f"Your selected option is {item['label']}."
        return self.get_state(), True, speech_text

    def cancel_or_back(self) -> Tuple[Dict[str, Any], str]:
        self.last_interaction_time = time.time()
        if self.pending_confirmation:
            self.pending_confirmation = None
            return self.get_state(), "Emergency request cancelled."
        else:
            self.active_index = 0
            return self.get_state(), "Navigation reset to main item."

menu_controller = MenuController()

"""State machine for maintaining scenario context across iterations."""

from typing import Dict, List, Optional
from dataclasses import dataclass, field
from .simulation import CashFlowModification


@dataclass
class ScenarioState:
    """Maintains state for iterative scenario modifications."""
    name: str = "default"
    modifications: List[CashFlowModification] = field(default_factory=list)
    history: List[Dict] = field(default_factory=list)
    
    def add_modification(self, mod: CashFlowModification):
        """Add a new modification, replacing any existing for same category."""
        # Remove existing mod for same category
        self.modifications = [
            m for m in self.modifications 
            if m.category != mod.category
        ]
        self.modifications.append(mod)
        
        # Record in history
        self.history.append({
            "action": "add",
            "modification": {
                "name": mod.name,
                "category": mod.category,
                "monthly_amount": mod.monthly_amount,
                "direction": mod.direction
            }
        })
    
    def remove_modification(self, category: str):
        """Remove a modification by category."""
        self.modifications = [
            m for m in self.modifications 
            if m.category != category
        ]
        self.history.append({"action": "remove", "category": category})
    
    def to_dict(self) -> Dict:
        """Serialize state to dictionary."""
        return {
            "name": self.name,
            "modifications": [
                {
                    "name": m.name,
                    "category": m.category,
                    "monthly_amount": m.monthly_amount,
                    "direction": m.direction,
                    "is_new": m.is_new
                }
                for m in self.modifications
            ],
            "history": self.history
        }

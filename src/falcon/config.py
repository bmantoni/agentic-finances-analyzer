"""Configuration for FALCON."""

from typing import Set

# Merchants that should be treated as income sources even if categorized as "Other Income"
# This is useful for employer bonuses, regular dividends, etc.
# Format: set of merchant name substrings (case-insensitive matching)
DEFAULT_INCOME_MERCHANTS: Set[str] = {
    "capital one",  # Employer payroll/bonuses
    "direct deposit",  # Regular deposits from employers
}

class Config:
    """Configuration settings for FALCON."""
    
    def __init__(self):
        self.income_merchants = DEFAULT_INCOME_MERCHANTS.copy()
    
    def is_income_merchant(self, merchant: str) -> bool:
        """Check if a merchant should be treated as an income source."""
        if not merchant:
            return False
        merchant_lower = merchant.lower()
        return any(inc_merchant in merchant_lower for inc_merchant in self.income_merchants)
    
    def add_income_merchant(self, merchant: str):
        """Add a merchant to the income whitelist."""
        self.income_merchants.add(merchant.lower().strip())
    
    def remove_income_merchant(self, merchant: str):
        """Remove a merchant from the income whitelist."""
        self.income_merchants.discard(merchant.lower().strip())

# Global config instance
_config = Config()

def get_config() -> Config:
    """Get the global config instance."""
    return _config

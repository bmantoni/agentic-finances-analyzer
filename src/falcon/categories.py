"""Category normalization for Fixed Core vs Discretionary classification."""

from typing import Dict, Set

# Categories that are actual fixed expenses
DEFAULT_FIXED_CATEGORIES: Set[str] = {
    "rent",
    "mortgage",
    "auto payment",
    "insurance",
    "child support and alimony",
    "gas & electric",
    "water",
    "garbage",
    "internet & cable",
    "phone",
    "taxes",
    "financial fees",
    "interest",
    "employee wages & contract labor",
    "office rent",
    "business utilities & communication",
}

# Categories that are discretionary/variable expenses
DEFAULT_DISCRETIONARY_CATEGORIES: Set[str] = {
    "restaurants & bars",
    "entertainment & recreation",
    "travel & vacation",
    "shopping",
    "clothing",
    "coffee shops",
    "food delivery",
    "gifts",
    "charity",
    "fitness",
    "personal",
    "electronics",
    "furniture & housewares",
    "home improvement",
    "pets",
    "dining",
    "business travel & meals",
    "public transit",
    "parking & tolls",
    "ride share",
    "taxi & ride shares",
    "cash & atm",
    "miscellaneous",
    "uncategorized",
    "medical",
    "education",
    "auto maintenance",
    "gas",
}

# Categories that represent recurring income (e.g., payroll, regular dividends)
DEFAULT_INCOME_CATEGORIES: Set[str] = {
    "paychecks",
}

# Categories that should be excluded from income/expense calculations
# These are transfers, debt payments, one-time deposits, etc.
# They don't represent actual recurring cash flow for budgeting purposes
# - Credit card payments: actual spending is in individual categories
# - Transfers: just moving money between accounts
# - Loan repayment: debt payoff, not new spending
# - Other Income (One-Time): one-time deposits from non-whitelisted sources
DEFAULT_EXCLUDED_CATEGORIES: Set[str] = {
    "credit card payment",
    "transfer",
    "loan repayment",
    "other income (one-time)",
}


class CategoryNormalizer:
    """Normalizes categories into Fixed Core vs Discretionary classifications."""
    
    def __init__(
        self,
        fixed_categories: Set[str] = None,
        discretionary_categories: Set[str] = None,
        income_categories: Set[str] = None,
        excluded_categories: Set[str] = None
    ):
        self.fixed = fixed_categories or DEFAULT_FIXED_CATEGORIES.copy()
        self.discretionary = discretionary_categories or DEFAULT_DISCRETIONARY_CATEGORIES.copy()
        self.income = income_categories or DEFAULT_INCOME_CATEGORIES.copy()
        self.excluded = excluded_categories or DEFAULT_EXCLUDED_CATEGORIES.copy()
    
    def classify(self, category: str) -> str:
        """
        Classify a category.
        
        Returns:
            'fixed' - Fixed core expenses
            'discretionary' - Discretionary/variable expenses  
            'income' - Income sources
            'excluded' - Transfer/payment categories (not actual spending)
        """
        category_lower = category.lower().strip()
        
        if category_lower in self.excluded:
            return "excluded"
        elif category_lower in self.fixed:
            return "fixed"
        elif category_lower in self.discretionary:
            return "discretionary"
        elif category_lower in self.income:
            return "income"
        else:
            # Default to discretionary for unknown categories
            return "discretionary"
    
    def add_fixed(self, category: str):
        """Add a category to fixed expenses."""
        cat = category.lower().strip()
        self.fixed.add(cat)
        self.discretionary.discard(cat)
        self.excluded.discard(cat)
    
    def add_discretionary(self, category: str):
        """Add a category to discretionary expenses."""
        cat = category.lower().strip()
        self.discretionary.add(cat)
        self.fixed.discard(cat)
        self.excluded.discard(cat)
    
    def add_excluded(self, category: str):
        """Add a category to excluded (transfer/payment) categories."""
        cat = category.lower().strip()
        self.excluded.add(cat)
        self.fixed.discard(cat)
        self.discretionary.discard(cat)
    
    def get_classification_map(self, categories) -> Dict[str, str]:
        """Get classification map for a list of categories."""
        return {cat: self.classify(cat) for cat in categories}

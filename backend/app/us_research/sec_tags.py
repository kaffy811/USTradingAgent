"""Reviewed standard US-GAAP concepts, in fallback priority order.

Do not substitute parent-attributable profit, restricted cash, debt, or cash-flow
components for the entity-wide concepts below. Custom/IFRS tags are unsupported.
"""
TAGS = {
    'revenue': ('RevenueFromContractWithCustomerExcludingAssessedTax', 'Revenues', 'SalesRevenueNet'),
    'net_income': ('NetIncomeLoss',),
    'cash': ('CashAndCashEquivalentsAtCarryingValue',),
    'liabilities': ('Liabilities',),
    'operating_cash_flow': ('NetCashProvidedByUsedInOperatingActivities',),
}
RAW_METRICS = tuple(TAGS)
INSTANT_METRICS = frozenset({'cash', 'liabilities'})

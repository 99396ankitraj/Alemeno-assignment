from datetime import date
from math import pow
from typing import Tuple

from .models import Customer, Loan


def calculate_approved_limit(monthly_income: int) -> int:
    limit = 36 * monthly_income
    # round to nearest lakh (100,000)
    lakh = 100000
    remainder = limit % lakh
    if remainder >= lakh / 2:
        limit = limit + (lakh - remainder)
    else:
        limit = limit - remainder
    return int(limit)


def calculate_monthly_installment(principal: float, annual_interest_rate: float, months: int) -> float:
    if months <= 0:
        return 0.0
    monthly_rate = annual_interest_rate / 12.0 / 100.0
    if monthly_rate == 0:
        return principal / months
    numerator = principal * monthly_rate * pow(1 + monthly_rate, months)
    denominator = pow(1 + monthly_rate, months) - 1
    return numerator / denominator


def get_current_emis_total(customer: Customer) -> float:
    active_loans = customer.loans.filter(is_active=True)
    return sum(loan.monthly_installment for loan in active_loans)


def compute_credit_score(customer: Customer) -> int:
    loans = list(customer.loans.all())
    if not loans:
        return 60

    total_loans = len(loans)
    on_time_ratio = sum(min(l.emis_paid_on_time, l.tenure) for l in loans) / max(sum(l.tenure for l in loans), 1)

    current_year = date.today().year
    current_year_loans = sum(1 for l in loans if l.start_date.year == current_year)

    total_approved_volume = sum(l.loan_amount for l in loans)

    # Baseline score components (heuristic)
    score = 0
    score += int(on_time_ratio * 40)  # 0-40
    score += max(0, 20 - min(total_loans, 20))  # fewer loans better up to 20
    score += min(current_year_loans * 5, 10)  # up to 10
    score += min(int(total_approved_volume / 1000000), 20)  # 1 point per 10L up to 20

    # If current debt exceeds approved limit => score 0
    if customer.current_debt > customer.approved_limit:
        return 0

    return max(0, min(100, score))


def corrected_interest_for_score(requested_rate: float, credit_score: int) -> Tuple[bool, float]:
    # returns (approved, corrected_rate)
    if credit_score > 50:
        return True, requested_rate
    if 30 < credit_score <= 50:
        return True, max(requested_rate, 12.0)
    if 10 < credit_score <= 30:
        return True, max(requested_rate, 16.0)
    return False, max(requested_rate, 16.0)


def repayments_left(loan: Loan) -> int:
    return max(0, loan.tenure - loan.emis_paid_on_time)







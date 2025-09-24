from celery import shared_task
from datetime import datetime
import math
import pandas as pd
from django.db import transaction

from .models import Customer, Loan
from .utils import calculate_approved_limit, calculate_monthly_installment


def _norm_columns(df: pd.DataFrame) -> pd.DataFrame:
    mapping = {c: str(c).strip().lower().replace(' ', '_').replace('-', '_') for c in df.columns}
    return df.rename(columns=mapping)


def _safe_int(value, default=0):
    if value is None:
        return default
    if isinstance(value, float) and (math.isnan(value) or math.isinf(value)):
        return default
    try:
        return int(value)
    except Exception:
        try:
            return int(float(value))
        except Exception:
            return default


def _safe_float(value, default=0.0):
    if value is None:
        return default
    if isinstance(value, float) and (math.isnan(value) or math.isinf(value)):
        return default
    try:
        return float(value)
    except Exception:
        return default


@shared_task
def ingest_initial_data(customers_path: str, loans_path: str) -> dict:
    created_customers = 0
    created_loans = 0
    with transaction.atomic():
        if customers_path:
            cdf_raw = pd.read_excel(customers_path)
            cdf = _norm_columns(cdf_raw)

            for _, row in cdf.iterrows():
                # Accept multiple possible header names
                cid = row.get('customer_id')
                first_name = row.get('first_name') or row.get('firstname') or ''
                last_name = row.get('last_name') or row.get('lastname') or ''
                age = _safe_int(row.get('age'), 0)
                phone_number = str(row.get('phone_number') or row.get('phone') or row.get('mobile') or '').strip()
                monthly_income = _safe_int(row.get('monthly_salary') if 'monthly_salary' in row else row.get('monthly_income'), 0)
                approved_limit = row.get('approved_limit')
                current_debt = _safe_int(row.get('current_debt'), 0)

                if not phone_number and (first_name == '' and last_name == ''):
                    continue  # skip empty rows

                if approved_limit is None or (isinstance(approved_limit, float) and math.isnan(approved_limit)):
                    approved_limit = calculate_approved_limit(monthly_income)
                else:
                    approved_limit = _safe_int(approved_limit, calculate_approved_limit(monthly_income))

                # If id isn't present, create without specifying id
                if cid is None or (isinstance(cid, float) and math.isnan(cid)):
                    customer = Customer.objects.create(
                        first_name=str(first_name),
                        last_name=str(last_name),
                        age=age,
                        phone_number=phone_number,
                        monthly_income=monthly_income,
                        approved_limit=approved_limit,
                        current_debt=current_debt,
                    )
                    created = True
                else:
                    customer, created = Customer.objects.update_or_create(
                        id=_safe_int(cid),
                        defaults={
                            'first_name': str(first_name),
                            'last_name': str(last_name),
                            'age': age,
                            'phone_number': phone_number,
                            'monthly_income': monthly_income,
                            'approved_limit': approved_limit,
                            'current_debt': current_debt,
                        }
                    )
                created_customers += int(created)

        if loans_path:
            ldf_raw = pd.read_excel(loans_path)
            ldf = _norm_columns(ldf_raw)
            for _, row in ldf.iterrows():
                customer_id = _safe_int(row.get('customer_id') or row.get('customer'), 0)
                if not customer_id:
                    continue
                try:
                    customer = Customer.objects.get(id=customer_id)
                except Customer.DoesNotExist:
                    continue

                start_date_val = row.get('start_date') or row.get('start')
                end_date_val = row.get('end_date') or row.get('end')
                start_date = pd.to_datetime(start_date_val).date() if start_date_val else datetime.utcnow().date()
                end_date = pd.to_datetime(end_date_val).date() if end_date_val else start_date

                tenure = _safe_int(row.get('tenure') or row.get('months'), 0)
                interest_rate = _safe_float(row.get('interest_rate') or row.get('roi'), 0.0)
                loan_amount = _safe_float(row.get('loan_amount') or row.get('amount'), 0.0)
                emi_col = row.get('monthly_repayment_(emi)') if 'monthly_repayment_(emi)' in row else row.get('monthly_repayment_emi')
                monthly_installment = _safe_float(emi_col, 0.0)
                if monthly_installment == 0.0 and loan_amount and tenure:
                    monthly_installment = float(calculate_monthly_installment(loan_amount, interest_rate, tenure))
                emis_paid_on_time = _safe_int(row.get('emis_paid_on_time') or row.get('emis_on_time') or 0, 0)

                loan_id = row.get('loan_id')
                defaults = {
                    'customer': customer,
                    'loan_amount': loan_amount,
                    'tenure': tenure,
                    'interest_rate': interest_rate,
                    'monthly_installment': monthly_installment,
                    'emis_paid_on_time': emis_paid_on_time,
                    'start_date': start_date,
                    'end_date': end_date,
                    'is_active': end_date >= datetime.utcnow().date(),
                }

                if loan_id is None or (isinstance(loan_id, float) and math.isnan(loan_id)):
                    Loan.objects.create(**defaults)
                else:
                    Loan.objects.update_or_create(id=_safe_int(loan_id), defaults=defaults)
                created_loans += 1

    return {'customers': created_customers, 'loans': created_loans}







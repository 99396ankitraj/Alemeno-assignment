from datetime import date, timedelta

from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.decorators import api_view
from rest_framework.response import Response

from .models import Customer, Loan
from .serializers import (
    RegisterRequestSerializer,
    CustomerSerializer,
    CheckEligibilityRequestSerializer,
    CheckEligibilityResponseSerializer,
    CreateLoanRequestSerializer,
    CreateLoanResponseSerializer,
    LoanItemSerializer,
)
from .utils import (
    calculate_approved_limit,
    calculate_monthly_installment,
    compute_credit_score,
    corrected_interest_for_score,
    get_current_emis_total,
    repayments_left,
)


@api_view(['POST'])
def register(request):
    serializer = RegisterRequestSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    data = serializer.validated_data
    approved_limit = calculate_approved_limit(data['monthly_income'])
    customer = Customer.objects.create(
        first_name=data['first_name'],
        last_name=data['last_name'],
        age=data['age'],
        monthly_income=data['monthly_income'],
        phone_number=data['phone_number'],
        approved_limit=approved_limit,
        current_debt=0,
    )
    return Response(CustomerSerializer(customer).data, status=status.HTTP_201_CREATED)


@api_view(['POST'])
def check_eligibility(request):
    serializer = CheckEligibilityRequestSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    data = serializer.validated_data
    customer = get_object_or_404(Customer, id=data['customer_id'])

    credit_score = compute_credit_score(customer)

    # Block if EMIs exceed 50% salary with new loan
    new_emi = calculate_monthly_installment(data['loan_amount'], data['interest_rate'], data['tenure'])
    total_emis = get_current_emis_total(customer) + new_emi
    if total_emis > 0.5 * customer.monthly_income:
        approval = False
    else:
        approval, corrected_rate = corrected_interest_for_score(data['interest_rate'], credit_score)
        new_emi = calculate_monthly_installment(data['loan_amount'], corrected_rate, data['tenure'])

    if not approval:
        corrected_rate = max(data['interest_rate'], 16.0)

    response = {
        'customer_id': customer.id,
        'approval': approval,
        'interest_rate': float(data['interest_rate']),
        'corrected_interest_rate': float(corrected_rate),
        'tenure': int(data['tenure']),
        'monthly_installment': float(new_emi),
    }
    return Response(CheckEligibilityResponseSerializer(response).data)


@api_view(['POST'])
def create_loan(request):
    serializer = CreateLoanRequestSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    data = serializer.validated_data
    customer = get_object_or_404(Customer, id=data['customer_id'])

    # Reuse eligibility logic
    eligibility_request = {
        'customer_id': customer.id,
        'loan_amount': data['loan_amount'],
        'interest_rate': data['interest_rate'],
        'tenure': data['tenure'],
    }
    elig_serializer = CheckEligibilityRequestSerializer(data=eligibility_request)
    elig_serializer.is_valid(raise_exception=True)
    elig_data = elig_serializer.validated_data

    credit_score = compute_credit_score(customer)
    proposed_emi = calculate_monthly_installment(elig_data['loan_amount'], elig_data['interest_rate'], elig_data['tenure'])
    total_emis = get_current_emis_total(customer) + proposed_emi
    approved, corrected_rate = corrected_interest_for_score(elig_data['interest_rate'], credit_score)
    if total_emis > 0.5 * customer.monthly_income:
        approved = False

    if not approved:
        response = {
            'loan_id': None,
            'customer_id': customer.id,
            'loan_approved': False,
            'message': 'Eligibility criteria not met',
            'monthly_installment': float(proposed_emi),
        }
        return Response(CreateLoanResponseSerializer(response).data, status=status.HTTP_400_BAD_REQUEST)

    monthly_installment = calculate_monthly_installment(elig_data['loan_amount'], corrected_rate, elig_data['tenure'])
    start_date = date.today()
    end_date = date(start_date.year + (elig_data['tenure'] // 12), start_date.month, start_date.day)
    loan = Loan.objects.create(
        customer=customer,
        loan_amount=elig_data['loan_amount'],
        tenure=elig_data['tenure'],
        interest_rate=corrected_rate,
        monthly_installment=monthly_installment,
        emis_paid_on_time=0,
        start_date=start_date,
        end_date=end_date,
        is_active=True,
    )

    response = {
        'loan_id': loan.id,
        'customer_id': customer.id,
        'loan_approved': True,
        'message': 'Loan approved',
        'monthly_installment': float(monthly_installment),
    }
    return Response(CreateLoanResponseSerializer(response).data, status=status.HTTP_201_CREATED)


@api_view(['GET'])
def view_loan(request, loan_id: int):
    loan = get_object_or_404(Loan, id=loan_id)
    customer = loan.customer
    data = {
        'loan_id': loan.id,
        'customer': {
            'id': customer.id,
            'first_name': customer.first_name,
            'last_name': customer.last_name,
            'phone_number': customer.phone_number,
            'age': customer.age,
        },
        'loan_amount': loan.loan_amount,
        'interest_rate': loan.interest_rate,
        'monthly_installment': loan.monthly_installment,
        'tenure': loan.tenure,
    }
    return Response(data)


@api_view(['GET'])
def view_loans_by_customer(request, customer_id: int):
    customer = get_object_or_404(Customer, id=customer_id)
    loans = customer.loans.filter(is_active=True)
    items = []
    for loan in loans:
        items.append({
            'loan_id': loan.id,
            'loan_amount': loan.loan_amount,
            'interest_rate': loan.interest_rate,
            'monthly_installment': loan.monthly_installment,
            'repayments_left': repayments_left(loan),
        })
    return Response(items)







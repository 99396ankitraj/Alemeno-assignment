## Credit Approval System (Django + DRF + Celery + Postgres)

### Quick start

1. Place the provided Excel files at project root as `customer_data.xlsx` and `loan_data.xlsx`.
2. Build and run:

```bash
docker compose up --build
```

3. Run initial migrations are handled automatically on startup. To ingest the initial Excel data, open a new terminal and run:

```bash
docker compose exec worker python -c "from core.tasks import ingest_initial_data; ingest_initial_data.delay('customer_data.xlsx','loan_data.xlsx')"
```

4. API base URL: `http://localhost:8000/api/`

### Endpoints

- POST `/api/register`
- POST `/api/check-eligibility`
- POST `/api/create-loan`
- GET `/api/view-loan/<loan_id>`
- GET `/api/view-loans/<customer_id>`

### Notes

- Uses compound interest EMI formula. Approved limit is `36 * monthly_income` rounded to nearest lakh.
- Eligibility applies credit score heuristics and EMI <= 50% of salary rule.




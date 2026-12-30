# RetainIQ

Customer churn prediction, revenue intelligence and retention platform.

**Live demo:** <https://retain-iq-eight.vercel.app> (the first load can take a minute or two while the free server wakes up)

RetainIQ helps subscription businesses see which customers are likely to leave, what drives the risk, and how much revenue is exposed, so that teams can contact the right customers first.

## Features

- **Churn prediction:** a probability and a Low, Medium or High risk category for every customer
- **Explainable results:** the main reasons behind each prediction
- **Revenue intelligence:** expected monthly loss, high-risk revenue and a ranked contact list
- **Customer management:** search, filters, CSV import and export, plan and prediction history
- **Retention assistant:** suggested actions and a draft message for each customer, always approved by a person
- **Segments and campaigns:** customer groups found with K-Means, and campaigns that keep estimates and real outcomes apart
- **Monitoring and reports:** data drift, model health, notifications and CSV reports
- **Secure access:** login with three roles (Admin, Analyst, Customer Success Manager) and an activity log
- **Dashboard:** interactive charts, light and dark themes, and a phone layout

## Tech stack

| Area | Technologies |
| --- | --- |
| Backend | Python 3.12, FastAPI, Pydantic, SQLAlchemy, Alembic |
| Machine learning | pandas, scikit-learn, XGBoost, SHAP |
| Frontend | React, TypeScript, Vite, Tailwind CSS, Recharts |
| Database | PostgreSQL (Supabase) |
| Security | JWT access tokens, rotating refresh tokens, Argon2 password hashing |
| Testing | Pytest, Vitest, Testing Library |

## Architecture

```mermaid
flowchart LR
    UI[React web app] -->|REST API| R[Routes]
    subgraph API[FastAPI backend]
        R --> S[Services]
        S --> D[Repositories]
        S --> M[ML module]
    end
    D --> DB[(PostgreSQL)]
    M --> F[Model files]
```

## Model results

Measured on 1,409 customers that were not used for training. Four models were compared, and Logistic Regression was selected because it scored best in cross-validation (PR-AUC) and is the easiest to explain.

| Metric | Score |
| --- | --- |
| ROC-AUC | 0.847 |
| PR-AUC | 0.664 |
| Recall | 0.821 |
| Precision | 0.490 |

The contact threshold favours recall: it finds 82% of the customers who left, and about half of the customers contacted would have stayed.

Full reports: [data analysis](docs/eda/EDA_RESULTS.md), [model training](docs/model/TRAINING_RESULTS.md), [test results](docs/model/TEST_RESULTS.md)

![Churn rate by feature](docs/eda/images/churn_by_feature.png)

## Getting started

**Requirements:** Python 3.12, Node.js 22 or newer, and a PostgreSQL database such as a free Supabase project. The commands are for Windows PowerShell.

**1. Install the backend and train the model**

```powershell
cd backend
py -3.12 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.venv\Scripts\python.exe -m app.cli all
```

**2. Connect the database**

Create the settings file, then add your connection string and password to `.env` in the project folder.

```powershell
.venv\Scripts\python.exe -m app.cli init-env
```

Create the tables, load the demo customers and add an administrator:

```powershell
.venv\Scripts\python.exe -m app.cli seed
.venv\Scripts\python.exe -m app.cli create-admin you@example.com "Your Name"
```

**3. Start RetainIQ** from the project folder

```powershell
.\start.cmd
```

It updates the tables, starts the API and opens the web app at <http://localhost:5173>. The API documentation is at <http://localhost:8000/docs>.

## Hosting

`render.yaml` describes the API for [Render](https://render.com), and `frontend/vercel.json` the website for [Vercel](https://vercel.com), with `frontend` as its root directory. The database stays on Supabase. Render asks for the connection string and password, which are never stored in this repository.

## Tests

Run the first command in `backend` and the second in `frontend`:

```powershell
.venv\Scripts\python.exe -m pytest
npm test
```

## Project structure

```text
backend/
  app/          API routes, services, repositories, database models and ML module
  alembic/      Database migrations
  tests/        Backend tests
frontend/
  src/          Pages, components and API client
docs/           Data analysis and model reports
```

## Dataset

[IBM Telco Customer Churn](https://www.kaggle.com/datasets/blastchar/telco-customer-churn), a public dataset of 7,043 customers. It is one snapshot without dates, so the results show associations, not causes. The application's demo customers come from the same dataset.

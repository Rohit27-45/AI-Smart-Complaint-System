# AI Smart Complaint System

An AI-powered complaint management system designed to automate complaint classification, urgency prediction, department assignment and complaint tracking using Artificial Intelligence and Machine Learning.

The system provides a secure and scalable platform for citizens, officers and administrators to manage complaints efficiently.

## Project Objectives

- Simplify complaint registration and management.
- Automatically classify complaints using machine learning.
- Predict complaint urgency and priority.
- Automate department and officer assignment.
- Enable real-time complaint status tracking.
- Provide role-based access control and secure authentication.
- Improve complaint resolution efficiency through analytics.

## Technology Stack

| Component | Technology |
|---|---|
| Programming Language | Python |
| Backend Framework | FastAPI |
| Database | MongoDB Atlas |
| Database Driver | PyMongo |
| Authentication | JWT |
| Password Hashing | bcrypt |
| Data Validation | Pydantic |
| Machine Learning | Scikit-learn (planned) |
| Deep Learning | PyTorch (if required) |
| API Testing | Swagger UI, HTTPX, FastAPI TestClient |
| Version Control | Git and GitHub |
| Development Environment | Visual Studio Code |

## Implemented Features

### User Authentication and Authorization

- Secure user registration and login.
- Password hashing using bcrypt.
- JWT-based authentication.
- Duplicate email prevention.
- Protected API endpoints.
- Role-based access control.
- Active account verification.

### Complaint Management

- Authenticated complaint submission.
- Automatic unique complaint tracking ID generation.
- Complaint retrieval based on user roles.
- Individual complaint retrieval.
- Pagination, filtering and sorting.
- Complaint status management.
- Validated status transitions.
- Resolution and rejection remarks.
- Complaint status history.
- Automatic timestamps.
- Atomic database updates.
- Complaint ownership verification.

### Security

- JWT signature and expiration verification.
- Unauthorized access prevention.
- Cross-user complaint access prevention.
- Officer assignment-based access restrictions.
- Unauthorized field manipulation prevention.
- Live user role and account status verification.
- Environment-based credential management.
- Concurrent status update protection.

## User Roles

| Role | Responsibilities |
|---|---|
| Citizen | Submit complaints and view personal complaints |
| Officer | View assigned complaints and update permitted complaint statuses |
| Administrator | View all complaints and perform authorized status updates |

## System Architecture

```mermaid
flowchart TD
    A[Citizen / Officer / Administrator] --> B[FastAPI REST API]
    B --> C[JWT Authentication]
    C --> D[Role-Based Access Control]
    D --> E[Request Validation]
    E --> F[Complaint Management Service]
    E --> G[Complaint Status Service]
    F --> H[Complaint Model]
    F --> I[Complaint ID Generator]
    H --> J[(MongoDB Atlas)]
    I --> J
    G --> J
```

## Complaint Lifecycle

```mermaid
flowchart LR
    A[Submitted] --> B[Assigned]
    B --> C[In Progress]
    C --> D[Resolved]
    D --> E[Closed]
    A --> F[Rejected]
    B --> F
```

Department and officer assignment functionality will be implemented in a later development phase.

## API Endpoints

### System Endpoints

| Method | Endpoint | Description |
|---|---|---|
| GET | `/` | Application welcome message |
| GET | `/health` | Application health check |
| GET | `/db-status` | Database connection status |

### Authentication Endpoints

| Method | Endpoint | Description |
|---|---|---|
| POST | `/auth/register` | Register a new user |
| POST | `/auth/login` | Authenticate user |
| GET | `/auth/me` | Retrieve authenticated user details |

### Complaint Endpoints

| Method | Endpoint | Description |
|---|---|---|
| POST | `/complaints/` | Submit a complaint |
| GET | `/complaints/my` | Retrieve personal complaints |
| GET | `/complaints/` | Retrieve role-based complaints |
| GET | `/complaints/{complaint_id}` | Retrieve an individual complaint |
| PATCH | `/complaints/{complaint_id}/status` | Update complaint status |

## Database Collections

| Collection | Purpose |
|---|---|
| `users` | User information, authentication and roles |
| `complaints` | Complaint information, ownership, status and history |
| `counters` | Atomic counters for unique complaint tracking IDs |

The database uses unique indexes and additional indexes to support efficient complaint retrieval, filtering and sorting.

## Project Structure

```text
AI-Smart-Complaint-System/
├── backend/
│   ├── app/
│   │   ├── config/
│   │   ├── core/
│   │   ├── database/
│   │   ├── ml/
│   │   ├── models/
│   │   ├── routes/
│   │   ├── schemas/
│   │   ├── services/
│   │   ├── utils/
│   │   ├── __init__.py
│   │   └── main.py
│   ├── tests/
│   │   ├── __init__.py
│   │   ├── test_complaint_schema.py
│   │   ├── test_complaint_model.py
│   │   ├── test_complaint_id_generator.py
│   │   ├── test_complaint_service.py
│   │   ├── test_complaint_api.py
│   │   ├── test_complaint_retrieval.py
│   │   ├── test_complaint_status.py
│   │   ├── test_complaint_security.py
│   │   └── run_all_complaint_tests.py
│   └── requirements.txt
├── .gitignore
└── README.md
```

## Installation and Setup

### 1. Clone the Repository

```bash
git clone https://github.com/Rohit27-45/AI-Smart-Complaint-System.git
cd AI-Smart-Complaint-System
```

### 2. Navigate to the Backend

```bash
cd backend
```

### 3. Create a Virtual Environment

```bash
python -m venv venv
```

### 4. Activate the Virtual Environment

Windows PowerShell:

```powershell
.\venv\Scripts\Activate.ps1
```

Linux or macOS:

```bash
source venv/bin/activate
```

### 5. Install Dependencies

```bash
python -m pip install -r requirements.txt
```

### 6. Configure Environment Variables

Create a `.env` file inside the backend directory.

Configure the MongoDB connection URI, database name, JWT secret key, JWT algorithm and token expiration settings according to `app/config/settings.py`.

Use your own MongoDB credentials and a securely generated JWT secret.

Never commit the `.env` file or actual credentials to version control.

### 7. Start the Backend Server

```bash
python -m uvicorn app.main:app --reload
```

### 8. Access API Documentation

- Swagger UI: http://127.0.0.1:8000/docs
- ReDoc: http://127.0.0.1:8000/redoc
- Backend API: http://127.0.0.1:8000

## Automated Testing

The complaint management subsystem has been verified using eight automated testing modules.

| Testing Module | Test Cases | Result |
|---|---:|---|
| Complaint Schema Validation | 20 | Passed |
| Complaint Model Validation | 15 | Passed |
| Complaint ID Generation | 15 | Passed |
| Complaint Submission Service | 21 | Passed |
| Complaint Submission API | 25 | Passed |
| Complaint Retrieval API | 39 | Passed |
| Complaint Status Management | 39 | Passed |
| RBAC and Ownership Verification | 50 | Passed |
| **Total** | **224** | **Passed** |

### Final Testing Results

- Automated test cases: 224
- Passed: 224
- Failed: 0
- Automated test pass rate: 100%
- Testing modules passed: 8/8
- Final manual Swagger tests passed: 10/10
- Application database integrity: Verified

### Run the Complete Test Suite

From the backend directory:

```bash
python -m tests.run_all_complaint_tests
```

The integration tests require MongoDB connectivity and create isolated temporary collections.

Temporary collections are retained for verification and must be reviewed and manually removed after testing. Do not delete the original application collections.

## Development Roadmap

- [x] Phase 1 — Project Planning and Environment Setup
- [x] Phase 2 — Backend and Database Setup
- [x] Phase 3 — User Authentication and Authorization
- [x] Phase 4 — Complaint Management System Implementation and Testing
- [ ] Phase 5 — AI Complaint Classification and Prioritization
- [ ] Phase 6 — Department Assignment and Complaint Tracking
- [ ] Phase 7 — Frontend Development
- [ ] Phase 8 — Analytics and Dashboard
- [ ] Phase 9 — Final System Testing and Deployment

## Upcoming AI Features

- Complaint text preprocessing.
- Machine learning-based complaint classification.
- Automated complaint priority prediction.
- Model training and performance evaluation.
- Prediction confidence estimation.
- AI model integration with FastAPI.
- Intelligent department assignment.
- Complaint analytics and reporting.

## Expected Benefits

- Reduced manual complaint classification.
- Faster identification of urgent complaints.
- Improved complaint resolution efficiency.
- Transparent complaint tracking.
- Secure and organized complaint management.
- Data-driven administrative decision-making.

## Developer

**Rohit L**

Computer Science and Engineering

Sahyadri College of Engineering and Management

GitHub: https://github.com/Rohit27-45

## Project Status

Under active development. The authentication and complaint management subsystems have been implemented and tested. The next development phase focuses on AI-based complaint classification and prioritization.
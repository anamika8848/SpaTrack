# SpaTrack – Spa Appointment & Invoicing Management System

SpaTrack is a web-based Spa Appointment and Invoicing Management System developed using Django and MySQL. It helps spa businesses manage appointments, customers, therapists, services, billing, expenses, purchases, and business reports through a centralized platform.

## Features

### User Management
- Role-based access for Admin, Staff, Therapist, and Customer.
- Customer registration and login.
- Customer profile management.
- Password management.

### Appointment Management
- Online appointment booking.
- Walk-in and phone booking by staff.
- Multiple services in a single appointment.
- Automatic therapist assignment based on availability and qualifications.
- Appointment scheduling and conflict prevention.
- Appointment calendar and status management.

### Therapist Management
- Therapist profiles and service qualifications.
- Working schedules and availability.
- Break and leave management.
- Leave approval by administrators.
- Therapist dashboards.

### Billing and Payments
- Invoice generation.
- Card payment simulation.
- Cash payment management.
- GST calculation (CGST 9% + SGST 9%).
- PDF invoices and printable receipts.

### Business Management
- Customer management.
- Service and package management.
- Supplier and purchase management.
- Expense tracking.
- Sales and profit/loss reports.
- Appointment and therapist reports.

## Technology Stack

| Category | Technologies |
|---|---|
| Backend | Python, Django |
| Frontend | HTML5, CSS3, JavaScript |
| Database | MySQL |
| PDF Generation | ReportLab |
| Version Control | Git, GitHub |

## User Roles

| Role | Responsibilities |
|---|---|
| Admin | Manage the entire spa operation, users, services, therapists, billing, and reports. |
| Staff | Manage customers, appointments, payments, purchases, and expenses. |
| Therapist | View assigned appointments and manage leave requests. |
| Customer | Register, manage profile, and book appointments online. |

## Project Structure

```text
SpaTrack/
│
├── accounts/
├── appointments/
├── billing/
├── catalog/
├── customers/
├── dashboard/
├── expenses/
├── landing/
├── purchases/
├── reports/
├── spa_settings/
├── therapists/
│
├── config/
├── static/
├── templates/
├── manage.py
└── README.md
```

## Installation and Setup

1. Clone the repository:

```bash
git clone https://github.com/anamika8848/SpaTrack.git
```

2. Navigate to the project directory:

```bash
cd SpaTrack
```

3. Create a virtual environment:

```bash
python -m venv venv
```

4. Activate the virtual environment:

Windows PowerShell:

```bash
.\venv\Scripts\Activate
```

5. Install the project dependencies using the project's dependency file, if provided.

6. Configure your MySQL database and Django environment settings.

7. Run database migrations:

```bash
python manage.py migrate
```

8. Start the development server:

```bash
python manage.py runserver
```

9. Open the application in your browser:

```text
http://127.0.0.1:8000/
```

## Important Notes

- Configure your own MySQL database before running the application.
- Keep secret keys, database passwords, and other credentials out of GitHub.
- The card payment functionality is a simulation and does not process real bank transactions.

## Developer

**Anamika K**  
MCA Graduate | Java Full Stack Developer

- GitHub: https://github.com/anamika8848
- Portfolio: https://anamikak-portfolio.netlify.app
- LinkedIn: https://linkedin.com/in/anamika--k/

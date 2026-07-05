# Resume Screening System

A modern, full-stack web application designed to help recruiters screen and evaluate candidate resumes against job descriptions. The system parses uploaded resumes (PDF, DOCX, TXT) and ranks them using a weighted keyword matching algorithm.

This version uses **MongoDB** as the database layer (via the official `pymongo` driver) for scalable, schema-free storage of jobs and screen evaluations. The web UI is constructed using **Python (Flask)** and **Bootstrap 5**.

---

## Key Features

- **Multi-Format Parsing**: Extracts text from `.pdf` (using `pypdf`), `.docx` (using `python-docx`), and plain `.txt` resumes.
- **Weighted Screening Algorithm**: Calculates matching scores out of 100 based on standard category weights:
  - **Skills**: 60% of total score
  - **Experience**: 25% of total score
  - **Education**: 15% of total score
- **Smart Keyword Analysis**: Specifically logs and highlights matched and missing keywords per category.
- **Modern Recruiter Dashboard**: Integrates statistics and visual analytics via Chart.js to track application pipelines.
- **Filters & Search**: Offers real-time search by candidate name/email and sorting by score (highest/lowest) and application date.
- **MongoDB Data Persistence**: Operates fully on MongoDB collections utilizing native nested documents and flexible schemas.
- **Resilient Offline Architecture**: Features an automated database connection checker. If MongoDB is offline, it displays an inline troubleshooter letting the user retry after starting the database.
- **Automatic Seed Data**: Populates MongoDB with 3 sample job openings on first run for immediate testing.

---

## Database Schema (MongoDB Collections)

The application automatically manages two collections under the `resume_screening_db` database:

### 1. `jobs` Collection
Stores descriptions of job openings and their corresponding screening keywords.
```json
{
  "_id": "ObjectId",
  "title": "String",
  "department": "String",
  "description": "String",
  "required_skills": "String (comma-separated)",
  "experience": "String (comma-separated)",
  "education": "String (comma-separated)",
  "created_at": "ISODate"
}
```

### 2. `resumes` Collection
Stores candidate details extracted from resumes and results of keyword matching evaluations.
```json
{
  "_id": "ObjectId",
  "job_id": "ObjectId (reference to jobs._id)",
  "name": "String",
  "email": "String",
  "phone": "String",
  "filename": "String (unique filename stored in uploads/)",
  "extracted_text": "String",
  "skills": ["Array of matched skills"],
  "experience": ["Array of matched experience keywords"],
  "education": ["Array of matched education keywords"],
  "score": "Double (Weighted match percentage)",
  "matched_skills": ["Array of matched skills"],
  "missing_skills": ["Array of missing skills"],
  "status": "String ('Pending' | 'Shortlisted' | 'Rejected')",
  "created_at": "ISODate"
}
```

---

## Project Directory Structure

```text
Resume Screening Agent/
├── app.py                  # Flask routes, screening algorithm, and parsing helpers
├── mongodb.py              # MongoDB connection manager and database CRUD operations
├── requirements.txt        # Project package dependencies (uses pymongo)
├── README.md               # Setup and usage documentation
├── uploads/                # Directory where uploaded resumes are securely stored (Auto-created)
├── static/
│   ├── css/
│   │   └── styles.css      # Premium dark-mode glassmorphic theme styling
│   └── js/
│     └── main.js           # Client side animations, chart setup, and drag-and-drop
└── templates/
    ├── base.html           # Main boilerplate layout (Bootstrap 5, fonts, and navbar)
    ├── dashboard.html      # Recruiters dashboard (statistics and pipelines graphs)
    ├── jobs.html           # Add and manage job profiles
    ├── screen.html         # Resume upload page (drag-and-drop Zone)
    ├── results.html        # Candidates matches listings, searches, and filters
    └── candidate_detail.html # Full details of resume evaluation (match highlights and actions)
```

---

## Installation & Setup Instructions

Ensure you have **Python 3.8+** and **MongoDB Community Server** installed on your system.

### 1. Start MongoDB Server
Ensure the MongoDB server is running locally on your computer:
- **Windows**: MongoDB usually runs as a Windows Service automatically. You can start it via Command Prompt as Administrator:
  ```cmd
  net start MongoDB
  ```
- **Default Port**: The application connects to `mongodb://localhost:27017/`. If your MongoDB URI is different, set the `MONGO_URI` environment variable before running the app.

### 2. Create and Activate a Virtual Environment
Navigate to the project root directory `c:\sarayu\Resume Screening Agent` in your terminal:
```powershell
# Create virtual environment
python -m venv venv

# Activate virtual environment
venv\Scripts\activate
```

### 3. Install Dependencies
Install all required libraries using `pip`:
```powershell
pip install -r requirements.txt
```

### 4. Run the Application
Start the Flask development server:
```powershell
python app.py
```

### 5. Access the Web UI
Open your browser and navigate to:
```text
http://127.0.0.1:5000
```
If MongoDB is offline, you will see a detailed error page. Once you start MongoDB, click **Retry Connection** to activate the application. The system will automatically seed the database with sample jobs on its first successful connection.

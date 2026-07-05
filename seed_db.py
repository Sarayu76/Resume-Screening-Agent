import os
import sys
from datetime import datetime, timezone

# Add project root to system path
sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import mongodb

def seed_database():
    print("Connecting to MongoDB...")
    client, db = mongodb.get_db_client()
    
    # Check if mock client was returned
    if type(client).__name__ != 'MongoClient':
        print("ERROR: Could not connect to a real MongoDB server. Please ensure MongoDB Community Server is installed and running.")
        return

    print("Connected successfully. Cleaning up old collections...")
    db.jobs.delete_many({})
    db.resumes.delete_many({})
    
    print("Seeding Job Openings...")
    
    # Seed Jobs
    jobs_data = [
        {
            "title": "Software Engineer",
            "department": "Engineering",
            "description": "Looking for a Software Engineer to develop clean, structured backend APIs.",
            "required_skills": "Python, Flask, SQL, Docker, AWS, Kubernetes",
            "experience": "Developer, 2 years",
            "education": "Bachelor, Computer Science",
            "created_at": datetime.now(timezone.utc).replace(tzinfo=None)
        },
        {
            "title": "Frontend UI Designer",
            "department": "Product Design",
            "description": "Design premium, responsive web layouts using Bootstrap and CSS.",
            "required_skills": "HTML, CSS, Bootstrap, React, Figma",
            "experience": "Designer",
            "education": "Bachelor, Design",
            "created_at": datetime.now(timezone.utc).replace(tzinfo=None)
        },
        {
            "title": "DevOps Architect",
            "department": "Operations",
            "description": "Orchestrate continuous deployment pipelines and cloud infrastructure.",
            "required_skills": "AWS, Docker, Kubernetes, Linux, Terraform, Git",
            "experience": "Senior",
            "education": "Bachelor, Computer Science",
            "created_at": datetime.now(timezone.utc).replace(tzinfo=None)
        }
    ]
    
    jobs_inserted = db.jobs.insert_many(jobs_data)
    job_ids = jobs_inserted.inserted_ids
    print(f"Successfully seeded {len(job_ids)} jobs.")
    
    # Seed Candidates for Software Engineer (first job)
    software_eng_job_id = job_ids[0]
    
    print("Seeding Candidates (Resumes)...")
    resumes_data = [
        {
            "job_id": software_eng_job_id,
            "name": "John Doe",
            "email": "john.doe@example.com",
            "phone": "+1-555-019-2834",
            "filename": "john_doe_resume.txt",
            "extracted_text": "John Doe. Software Engineer with experience in Python, Flask, SQL, and Docker.",
            "skills": ["Python", "Flask", "SQL", "Docker"],
            "education": ["Bachelor"],
            "experience": ["Developer"],
            "score": 80.0,
            "matched_skills": ["Python", "Flask", "SQL", "Docker"],
            "missing_skills": ["AWS", "Kubernetes"],
            "status": "Pending",
            "created_at": datetime.now(timezone.utc).replace(tzinfo=None)
        },
        {
            "job_id": software_eng_job_id,
            "name": "Alice Smith",
            "email": "alice.smith@example.com",
            "phone": "+1-222-333-4444",
            "filename": "alice_smith_resume.docx",
            "extracted_text": "Alice Smith. Developer specialized in Python, Git, and Frontend UI components.",
            "skills": ["Python", "Git"],
            "education": ["Bachelor"],
            "experience": ["Developer"],
            "score": 53.0,
            "matched_skills": ["Python"],
            "missing_skills": ["Flask", "SQL", "Docker", "AWS", "Kubernetes"],
            "status": "Shortlisted",
            "created_at": datetime.now(timezone.utc).replace(tzinfo=None)
        },
        {
            "job_id": software_eng_job_id,
            "name": "Bob Jones",
            "email": "bob.jones@example.com",
            "phone": "+1-999-888-7777",
            "filename": "bob_jones_resume.pdf",
            "extracted_text": "Bob Jones. Backend Developer with solid background in Python, Flask, SQL, Docker, and AWS.",
            "skills": ["Python", "Flask", "SQL", "Docker", "AWS"],
            "education": ["Bachelor"],
            "experience": ["Developer"],
            "score": 90.0,
            "matched_skills": ["Python", "Flask", "SQL", "Docker", "AWS"],
            "missing_skills": ["Kubernetes"],
            "status": "Rejected",
            "created_at": datetime.now(timezone.utc).replace(tzinfo=None)
        }
    ]
    
    db.resumes.insert_many(resumes_data)
    print("Successfully seeded candidates database.")
    print("\nDatabase Seeding Completed Successfully! You can now check MongoDB Compass.")

if __name__ == "__main__":
    seed_database()

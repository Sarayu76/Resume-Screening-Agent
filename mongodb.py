import os
from datetime import datetime, timezone
from pymongo import MongoClient
from pymongo.errors import ConnectionFailure, ServerSelectionTimeoutError
from bson.objectid import ObjectId

# MongoDB configuration
MONGO_URI = os.getenv('MONGO_URI', 'mongodb://localhost:27017/')
DB_NAME = 'resume_screening_db'

_cached_mock_client = None

def get_db_client():
    """
    Attempts to connect to MongoDB and returns the client and db instance.
    Sets a short server selection timeout (2 seconds) to fail fast if MongoDB is down.
    Falls back to a cached in-memory mongomock.MongoClient if connection fails.
    """
    global _cached_mock_client
    if _cached_mock_client is not None:
        return _cached_mock_client, _cached_mock_client[DB_NAME]

    try:
        client = MongoClient(MONGO_URI, serverSelectionTimeoutMS=1000)
        # Send a ping to confirm a successful connection
        client.admin.command('ping')
        db = client[DB_NAME]
        return client, db
    except (ConnectionFailure, ServerSelectionTimeoutError) as e:
        try:
            import mongomock
            _cached_mock_client = mongomock.MongoClient()
            db = _cached_mock_client[DB_NAME]
            return _cached_mock_client, db
        except ImportError:
            raise ConnectionFailure(
                f"Could not connect to MongoDB at {MONGO_URI}. "
                f"Please check that the MongoDB service is installed and running: {str(e)}"
            )

def parse_id(id_str):
    """
    Safely converts a string to a BSON ObjectId. Returns None if parsing fails.
    """
    try:
        return ObjectId(id_str)
    except Exception:
        return None

# =====================================================================
# JOBS COLLECTION CRUD OPERATIONS
# =====================================================================

def create_job(title, department, description, required_skills, experience, education):
    """
    Inserts a new job posting into the 'jobs' collection.
    """
    _, db = get_db_client()
    job_doc = {
        'title': title.strip(),
        'department': department.strip(),
        'description': description.strip(),
        'required_skills': required_skills.strip(),  # Comma-separated
        'experience': experience.strip(),            # Comma-separated
        'education': education.strip(),              # Comma-separated
        'created_at': datetime.now(timezone.utc).replace(tzinfo=None)
    }
    result = db.jobs.insert_one(job_doc)
    return str(result.inserted_id)

def get_job(job_id):
    """
    Retrieves a single job posting by its ID.
    """
    oid = parse_id(job_id)
    if not oid:
        return None
    _, db = get_db_client()
    job = db.jobs.find_one({'_id': oid})
    if job:
        job['_id'] = str(job['_id'])
    return job

def get_all_jobs():
    """
    Retrieves all job postings sorted by newest creation date.
    """
    _, db = get_db_client()
    jobs = list(db.jobs.find().sort('created_at', -1))
    for job in jobs:
        job['_id'] = str(job['_id'])
    return jobs

def delete_job(job_id):
    """
    Deletes a job and also cascadedly deletes all candidates/resumes associated with it.
    Returns the number of resumes deleted alongside the job.
    """
    oid = parse_id(job_id)
    if not oid:
        return False, 0
    _, db = get_db_client()
    
    # Get resumes associated with this job first to clean up files on disk (done in app.py)
    # We will fetch them in app.py, but here we perform DB deletions
    resumes_delete_result = db.resumes.delete_many({'job_id': oid})
    job_delete_result = db.jobs.delete_one({'_id': oid})
    
    return job_delete_result.deleted_count > 0, resumes_delete_result.deleted_count

# =====================================================================
# RESUMES COLLECTION CRUD OPERATIONS
# =====================================================================

def create_resume(job_id, name, email, phone, filename, extracted_text, 
                  skills, education, experience, score, matched_skills, missing_skills, status='Pending'):
    """
    Inserts a parsed resume record into the 'resumes' collection.
    - job_id is saved as an ObjectId relation.
    """
    job_oid = parse_id(job_id)
    if not job_oid:
        raise ValueError("Invalid job_id provided.")
        
    _, db = get_db_client()
    resume_doc = {
        'job_id': job_oid,
        'name': name.strip(),
        'email': email.strip(),
        'phone': phone.strip(),
        'filename': filename.strip(),
        'extracted_text': extracted_text.strip(),
        'skills': skills,                  # List of matched skills
        'education': education,            # List of matched education keywords
        'experience': experience,          # List of matched experience keywords
        'score': float(score),
        'matched_skills': matched_skills,  # List of matched skills (matches schema)
        'missing_skills': missing_skills,  # List of missing skills
        'status': status,
        'created_at': datetime.now(timezone.utc).replace(tzinfo=None)
    }
    result = db.resumes.insert_one(resume_doc)
    return str(result.inserted_id)

def get_resume(resume_id):
    """
    Retrieves a single candidate resume by its ID.
    Includes the resolved job title.
    """
    oid = parse_id(resume_id)
    if not oid:
        return None
    _, db = get_db_client()
    resume = db.resumes.find_one({'_id': oid})
    if resume:
        resume['_id'] = str(resume['_id'])
        resume['job_id'] = str(resume['job_id'])
        # Link job title for display convenience
        job = db.jobs.find_one({'_id': parse_id(resume['job_id'])})
        resume['job_title'] = job['title'] if job else "Unknown Job"
    return resume

def get_resumes_by_job(job_id, status_filter='All', search_query='', sort_by='score_desc'):
    """
    Retrieves and filters candidate resumes for a specific job.
    Supports status filter, text search (name/email), and sorting.
    """
    job_oid = parse_id(job_id)
    if not job_oid:
        return []
        
    _, db = get_db_client()
    
    # Base filter by Job
    filter_criteria = {'job_id': job_oid}
    
    # 1. Filter by Status
    if status_filter != 'All':
        filter_criteria['status'] = status_filter
        
    # 2. Filter by Search Query
    if search_query:
        filter_criteria['$or'] = [
            {'name': {'$regex': search_query, '$options': 'i'}},
            {'email': {'$regex': search_query, '$options': 'i'}}
        ]
        
    # Query Database
    cursor = db.resumes.find(filter_criteria)
    
    # 3. Apply Sorting
    if sort_by == 'score_desc':
        cursor = cursor.sort('score', -1)
    elif sort_by == 'score_asc':
        cursor = cursor.sort('score', 1)
    elif sort_by == 'date_desc':
        cursor = cursor.sort('created_at', -1)
    elif sort_by == 'date_asc':
        cursor = cursor.sort('created_at', 1)
    else:
        cursor = cursor.sort('score', -1)
        
    resumes = list(cursor)
    for res in resumes:
        res['_id'] = str(res['_id'])
        res['job_id'] = str(res['job_id'])
    return resumes

def update_resume_status(resume_id, status):
    """
    Updates the application status of a candidate resume.
    """
    oid = parse_id(resume_id)
    if not oid:
        return False
    _, db = get_db_client()
    result = db.resumes.update_one({'_id': oid}, {'$set': {'status': status}})
    return result.modified_count > 0

def delete_resume(resume_id):
    """
    Deletes a candidate resume record from the database.
    """
    oid = parse_id(resume_id)
    if not oid:
        return False
    _, db = get_db_client()
    result = db.resumes.delete_one({'_id': oid})
    return result.deleted_count > 0

# =====================================================================
# ANALYTICS & METRICS
# =====================================================================

def get_resumes_stats():
    """
    Calculates statistical summaries for the dashboard.
    """
    try:
        _, db = get_db_client()
        total_jobs = db.jobs.count_documents({})
        total_screened = db.resumes.count_documents({})
        shortlisted = db.resumes.count_documents({'status': 'Shortlisted'})
        rejected = db.resumes.count_documents({'status': 'Rejected'})
        pending = db.resumes.count_documents({'status': 'Pending'})
        
        # Calculate average score of all screened candidates
        avg_score = 0.0
        if total_screened > 0:
            pipeline = [{'$group': {'_id': None, 'avg_score': {'$avg': '$score'}}}]
            agg_result = list(db.resumes.aggregate(pipeline))
            if agg_result:
                avg_score = round(agg_result[0]['avg_score'] or 0.0, 1)
                
        # Get recent 5 resumes
        recent_cursor = db.resumes.find().sort('created_at', -1).limit(5)
        recent_resumes = list(recent_cursor)
        for res in recent_resumes:
            res['_id'] = str(res['_id'])
            res['job_id'] = str(res['job_id'])
            job = db.jobs.find_one({'_id': parse_id(res['job_id'])})
            res['job_title'] = job['title'] if job else "Unknown Job"
            
        # Get count of candidates per job for charts
        jobs = list(db.jobs.find())
        chart_labels = []
        chart_counts = []
        for job in jobs:
            chart_labels.append(job['title'])
            cnt = db.resumes.count_documents({'job_id': job['_id']})
            chart_counts.append(cnt)
            
        return {
            'total_jobs': total_jobs,
            'total_screened': total_screened,
            'shortlisted': shortlisted,
            'rejected': rejected,
            'pending': pending,
            'avg_score': avg_score,
            'recent_candidates': recent_resumes,
            'chart_data': {
                'labels': chart_labels,
                'counts': chart_counts
            }
        }
    except Exception:
        # Fallback empty metrics if connection drops mid-call
        return {
            'total_jobs': 0, 'total_screened': 0, 'shortlisted': 0, 'rejected': 0, 'pending': 0,
            'avg_score': 0.0, 'recent_candidates': [], 'chart_data': {'labels': [], 'counts': []}
        }

# =====================================================================
# DATA SEEDING
# =====================================================================

def populate_sample_data():
    """
    Populates sample data into the database if the 'jobs' collection is empty.
    """
    try:
        _, db = get_db_client()
        if db.jobs.count_documents({}) == 0:
            sample_jobs = [
                {
                    'title': "Python Backend Developer",
                    'department': "Engineering",
                    'description': "We are looking for a Python Backend Developer to design API structures and scale web endpoints. Standard skills in databases are key.",
                    'required_skills': "Python, Flask, Django, SQLite, SQL, PostgreSQL, REST API, Git",
                    'experience': "Developer, Backend, Engineer, 2 years, Coding",
                    'education': "Bachelor, Degree, Computer Science, IT, Engineering",
                    'created_at': datetime.now(timezone.utc).replace(tzinfo=None)
                },
                {
                    'title': "Frontend UI Designer",
                    'department': "Product Design",
                    'description': "Join our team to construct modern, fast, and beautiful user interfaces using Bootstrap 5 and vanilla JavaScript.",
                    'required_skills': "HTML, CSS, JavaScript, Bootstrap, Tailwind, Figma, Web Design",
                    'experience': "UI, Frontend, Designer, 1 year, Portfolio",
                    'education': "Bachelor, Graduate, Associate Degree, Graphic Design, Web Development",
                    'created_at': datetime.now(timezone.utc).replace(tzinfo=None)
                },
                {
                    'title': "Data Analyst",
                    'department': "Business Analytics",
                    'description': "We need a Data Analyst to clean datasets and create insights for strategic decisions.",
                    'required_skills': "SQL, Python, Excel, Pandas, Tableau, PowerBI, R, Statistics",
                    'experience': "Analyst, Data, 3 years, Reports, Dashboard",
                    'education': "Bachelor, Master, Statistics, Mathematics, Economics, Business",
                    'created_at': datetime.now(timezone.utc).replace(tzinfo=None)
                }
            ]
            db.jobs.insert_many(sample_jobs)
    except Exception:
        # Ignore seeding errors on import if connection is checked later
        pass

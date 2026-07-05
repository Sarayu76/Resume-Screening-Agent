import os
import re
import json
import uuid
from datetime import datetime
from flask import Flask, render_template, request, redirect, url_for, flash, jsonify, session
from werkzeug.utils import secure_filename

# Import MongoDB helper modules
import mongodb
import agent

# Initialize the Flask application
app = Flask(__name__)

# Application Configuration
app.config['SECRET_KEY'] = 'resume_screener_secret_key_12345'
app.config['UPLOAD_FOLDER'] = os.path.join(app.root_path, 'uploads')
app.config['MAX_CONTENT_LENGTH'] = 5 * 1024 * 1024  # 5 Megabytes
ALLOWED_EXTENSIONS = {'txt', 'pdf', 'docx'}

# Ensure the upload folder exists on startup
os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)

# Helper function to check if file extension is allowed
def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

@app.template_filter('clean_markdown')
def clean_markdown_filter(text):
    if not text:
        return ""
    # Strip markdown headers, lists, bold/italic, backticks
    text = re.sub(r'\*\*|__|\*|_', '', text)
    text = re.sub(r'#+\s+', '', text)
    text = re.sub(r'^\s*[-*+]\s+', '', text, flags=re.MULTILINE)
    text = re.sub(r'^\s*\d+\.\s+', '', text, flags=re.MULTILINE)
    text = text.replace('`', '')
    return text.strip()

# =====================================================================
# GRACEFUL DATABASE CONNECTION ERROR CHECKING
# =====================================================================

DB_ERROR_HTML = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Database Connection Error - Resume Screening System</title>
    <link href="https://cdn.jsdelivr.net/npm/bootstrap@5.3.0/dist/css/bootstrap.min.css" rel="stylesheet">
    <link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;600;700&display=swap" rel="stylesheet">
    <style>
        body {{
            background: radial-gradient(circle at top, #1e1b4b, #0f172a);
            color: #f8fafc;
            font-family: 'Inter', sans-serif;
            display: flex;
            align-items: center;
            justify-content: center;
            height: 100vh;
            margin: 0;
            padding: 1rem;
        }}
        .error-card {{
            background: rgba(30, 41, 59, 0.7);
            backdrop-filter: blur(16px);
            -webkit-backdrop-filter: blur(16px);
            border: 1px solid rgba(255, 255, 255, 0.08);
            border-radius: 20px;
            padding: 3rem;
            max-width: 650px;
            width: 100%;
            box-shadow: 0 20px 40px -15px rgba(0, 0, 0, 0.5);
            text-align: center;
        }}
        .icon-circle {{
            width: 80px;
            height: 80px;
            background: rgba(244, 63, 94, 0.15);
            border: 2px solid #f43f5e;
            border-radius: 50%;
            display: flex;
            align-items: center;
            justify-content: center;
            margin: 0 auto 2rem;
            color: #f43f5e;
            font-size: 2.5rem;
            font-weight: bold;
        }}
        h1 {{
            font-weight: 700;
            margin-bottom: 1rem;
            letter-spacing: -0.5px;
            background: linear-gradient(135deg, #ff80b5, #f43f5e);
            -webkit-background-clip: text;
            -webkit-text-fill-color: transparent;
        }}
        code {{
            background: #020617;
            color: #fda4af;
            padding: 1rem;
            border-radius: 10px;
            display: block;
            text-align: left;
            margin: 2rem 0;
            overflow-x: auto;
            font-size: 0.85rem;
            border: 1px solid rgba(255, 255, 255, 0.05);
            font-family: monospace;
        }}
        .btn-retry {{
            background: linear-gradient(135deg, #6366f1, #a855f7);
            border: none;
            color: white;
            padding: 0.8rem 2.5rem;
            border-radius: 10px;
            font-weight: 600;
            text-decoration: none;
            display: inline-block;
            transition: all 0.3s ease;
            box-shadow: 0 4px 14px 0 rgba(99, 102, 241, 0.4);
        }}
        .btn-retry:hover {{
            opacity: 0.95;
            transform: translateY(-2px);
            box-shadow: 0 6px 20px 0 rgba(99, 102, 241, 0.6);
            color: white;
        }}
    </style>
</head>
<body>
    <div class="error-card">
        <div class="icon-circle">!</div>
        <h1>MongoDB Connection Offline</h1>
        <p class="lead text-secondary">The system could not communicate with the MongoDB database server.</p>
        <p class="text-secondary small">Please ensure the MongoDB service is active on your host computer (default: <code>mongodb://localhost:27017/</code>).</p>
        <code>{error_msg}</code>
        <a href="" class="btn-retry">Retry Connection</a>
    </div>
</body>
</html>
"""

@app.before_request
def check_db_connection():
    """
    Intercepts HTTP requests to verify that MongoDB is online.
    Renders an inline database troubleshooter if MongoDB cannot be reached.
    """
    if request.path.startswith('/static'):
        return
        
    try:
        mongodb.get_db_client()
    except Exception as e:
        # Return elegant error page in case database server is down
        return DB_ERROR_HTML.format(error_msg=str(e))

# =====================================================================
# RESUME PARSING FUNCTIONS
# =====================================================================

def parse_txt(filepath):
    """
    Reads plain text from a text file, handling encoding errors gracefully.
    """
    try:
        with open(filepath, 'r', encoding='utf-8', errors='ignore') as f:
            return f.read()
    except Exception as e:
        raise Exception(f"Failed to read TXT file: {str(e)}")

def parse_pdf(filepath):
    """
    Uses pypdf to extract clean text from all pages of a PDF file.
    """
    from pypdf import PdfReader
    try:
        reader = PdfReader(filepath)
        text = ""
        for page in reader.pages:
            page_text = page.extract_text()
            if page_text:
                text += page_text + "\n"
        return text
    except Exception as e:
        raise Exception(f"Failed to parse PDF: {str(e)}")

def parse_docx(filepath):
    """
    Uses python-docx to extract text from paragraphs and tables in a Word document.
    """
    import docx
    try:
        doc = docx.Document(filepath)
        text = ""
        # Paragraphs text extraction
        for para in doc.paragraphs:
            text += para.text + "\n"
        # Tables text extraction
        for table in doc.tables:
            for row in table.rows:
                for cell in row.cells:
                    text += cell.text + " "
                text += "\n"
        return text
    except Exception as e:
        raise Exception(f"Failed to parse DOCX: {str(e)}")

def extract_contact_info(text, filename):
    """
    Uses heuristic analysis and regular expressions to retrieve contact data.
    """
    # 1. Email extraction
    email_match = re.search(r'[\w\.-]+@[\w\.-]+\.\w+', text)
    email = email_match.group(0) if email_match else "Not Found"
    
    # 2. Phone extraction
    phone_match = re.search(r'\+?\d{1,4}?[-.\s]?\(?\d{1,3}?\)?[-.\s]?\d{1,4}[-.\s]?\d{1,4}[-.\s]?\d{1,9}', text)
    phone = phone_match.group(0) if phone_match else "Not Found"
    
    # 3. Name extraction heuristic
    name = "Unknown Candidate"
    lines = [line.strip() for line in text.split('\n') if line.strip()]
    for line in lines[:5]:
        if '@' in line or any(char.isdigit() for char in line) or len(line.split()) > 4:
            continue
        clean_line = re.sub(r'[^a-zA-Z\s]', '', line).strip()
        if 1 < len(clean_line.split()) <= 4:
            name = clean_line
            break
            
    # Fallback to cleaned filename
    if name == "Unknown Candidate":
        base_name = filename.rsplit('.', 1)[0]
        base_name = re.sub(r'[^a-zA-Z\s_-]', '', base_name)
        base_name = base_name.replace('_', ' ').replace('-', ' ').strip()
        if base_name:
            name = ' '.join(word.capitalize() for word in base_name.split())
            
    return name, email, phone

# =====================================================================
# SCREENING & SCORING ALGORITHM
# =====================================================================

def search_keyword(keyword, text):
    """
    Searches for a keyword inside the text, ensuring word boundaries
    to prevent partial matches (e.g. 'c' matching in 'cloud').
    Specially crafted to support symbols like C++, C#, .NET.
    """
    keyword = keyword.lower().strip()
    if not keyword:
        return False
    text = text.lower()
    
    idx = text.find(keyword)
    while idx != -1:
        # Check preceding boundary
        before_ok = True
        if idx > 0:
            char_before = text[idx - 1]
            if char_before.isalnum():
                before_ok = False
                
        # Check succeeding boundary
        after_ok = True
        after_idx = idx + len(keyword)
        if after_idx < len(text):
            char_after = text[after_idx]
            if char_after.isalnum():
                after_ok = False
                
        if before_ok and after_ok:
            return True
        idx = text.find(keyword, idx + 1)
        
    return False

def screen_resume(resume_text, job):
    """
    Scores the resume matching candidate profiles against Job keywords.
    Weights: Skills (60%), Experience (25%), Education (15%).
    """
    skills_kw = [k.strip() for k in job.get('required_skills', '').split(',') if k.strip()]
    experience_kw = [k.strip() for k in job.get('experience', '').split(',') if k.strip()]
    education_kw = [k.strip() for k in job.get('education', '').split(',') if k.strip()]
    
    results = {
        'skills': {'matched': [], 'missing': []},
        'experience': {'matched': [], 'missing': []},
        'education': {'matched': [], 'missing': []}
    }
    
    # Process Skills
    for kw in skills_kw:
        if search_keyword(kw, resume_text):
            results['skills']['matched'].append(kw)
        else:
            results['skills']['missing'].append(kw)
            
    # Process Experience
    for kw in experience_kw:
        if search_keyword(kw, resume_text):
            results['experience']['matched'].append(kw)
        else:
            results['experience']['missing'].append(kw)
            
    # Process Education
    for kw in education_kw:
        if search_keyword(kw, resume_text):
            results['education']['matched'].append(kw)
        else:
            results['education']['missing'].append(kw)
            
    # Compute weighted score based on active keyword sets
    weights = {'skills': 0.60, 'experience': 0.25, 'education': 0.15}
    active_weights = 0.0
    weighted_score = 0.0
    
    if skills_kw:
        skills_score = (len(results['skills']['matched']) / len(skills_kw)) * 100
        weighted_score += skills_score * weights['skills']
        active_weights += weights['skills']
        
    if experience_kw:
        exp_score = (len(results['experience']['matched']) / len(experience_kw)) * 100
        weighted_score += exp_score * weights['experience']
        active_weights += weights['experience']
        
    if education_kw:
        edu_score = (len(results['education']['matched']) / len(education_kw)) * 100
        weighted_score += edu_score * weights['education']
        active_weights += weights['education']
        
    final_score = round(weighted_score / active_weights, 1) if active_weights > 0 else 0.0
    
    return final_score, results

# =====================================================================
# ROUTING & ENDPOINTS
# =====================================================================

@app.route('/')
def dashboard():
    """
    Homepage Dashboard. Displays pipelines metrics and database statistics.
    """
    stats = mongodb.get_resumes_stats()
    return render_template(
        'dashboard.html',
        total_jobs=stats['total_jobs'],
        total_screened=stats['total_screened'],
        shortlisted=stats['shortlisted'],
        rejected=stats['rejected'],
        pending=stats['pending'],
        avg_score=stats['avg_score'],
        recent_candidates=stats['recent_candidates'],
        chart_data=stats['chart_data']
    )

@app.route('/jobs', methods=['GET'])
def manage_jobs():
    """
    Lists job openings and displays the new job creation form.
    """
    jobs = mongodb.get_all_jobs()
    return render_template('jobs.html', jobs=jobs)

@app.route('/jobs/create', methods=['POST'])
def create_job_route():
    """
    Action to create a job document.
    """
    title = request.form.get('title', '').strip()
    department = request.form.get('department', '').strip()
    description = request.form.get('description', '').strip()
    skills = request.form.get('skills', '').strip()
    experience = request.form.get('experience', '').strip()
    education = request.form.get('education', '').strip()
    
    if not (title and department and description and skills):
        flash("Please fill in all required fields (Title, Department, Description, and Required Skills).", "warning")
        return redirect(url_for('manage_jobs'))
        
    try:
        mongodb.create_job(
            title=title,
            department=department,
            description=description,
            required_skills=skills,
            experience=experience,
            education=education
        )
        flash(f"Job posting '{title}' created successfully in MongoDB!", "success")
    except Exception as e:
        flash(f"Database Error: {str(e)}", "danger")
    return redirect(url_for('manage_jobs'))

@app.route('/jobs/delete/<string:job_id>', methods=['POST'])
def delete_job_route(job_id):
    """
    Deletes a job profile and clears its matching candidate files/resumes.
    """
    # Fetch job info to get candidate documents to clean files
    job = mongodb.get_job(job_id)
    if not job:
        flash("Job not found.", "danger")
        return redirect(url_for('manage_jobs'))
        
    # Get resumes associated with this job
    resumes = mongodb.get_resumes_by_job(job_id)
    for res in resumes:
        filepath = os.path.join(app.config['UPLOAD_FOLDER'], res['filename'])
        if os.path.exists(filepath):
            try:
                os.remove(filepath)
            except Exception as e:
                app.logger.error(f"Error removing file {filepath}: {str(e)}")
                
    try:
        success, count = mongodb.delete_job(job_id)
        if success:
            flash(f"Job '{job['title']}' and all its {count} screen records have been deleted.", "success")
        else:
            flash("Error occurred while deleting job.", "danger")
    except Exception as e:
        flash(f"Database Error: {str(e)}", "danger")
    return redirect(url_for('manage_jobs'))

@app.route('/jobs/<string:job_id>/screen', methods=['GET', 'POST'])
def screen_resumes_upload(job_id):
    """
    Handles upload, parsing, scoring, and saving of candidate resume files.
    """
    job = mongodb.get_job(job_id)
    if not job:
        flash("Job not found.", "danger")
        return redirect(url_for('manage_jobs'))
        
    if request.method == 'POST':
        files = request.files.getlist('resumes')
        if not files or files[0].filename == '':
            flash("No files selected for upload.", "warning")
            return redirect(request.url)
            
        success_count = 0
        error_messages = []
        
        for file in files:
            if file and allowed_file(file.filename):
                filename = secure_filename(file.filename)
                # Append a UUID prefix to guarantee filename uniqueness on disk
                unique_filename = f"{uuid.uuid4().hex}_{filename}"
                filepath = os.path.join(app.config['UPLOAD_FOLDER'], unique_filename)
                
                try:
                    file.save(filepath)
                    
                    ext = filename.rsplit('.', 1)[1].lower()
                    if ext == 'txt':
                        resume_text = parse_txt(filepath)
                    elif ext == 'pdf':
                        resume_text = parse_pdf(filepath)
                    elif ext == 'docx':
                        resume_text = parse_docx(filepath)
                    else:
                        raise Exception("Unsupported file format.")
                        
                    c_name, c_email, c_phone = extract_contact_info(resume_text, filename)
                    score, details = screen_resume(resume_text, job)
                    
                    # Store parsed resume details directly to MongoDB Resumes collection
                    mongodb.create_resume(
                        job_id=job_id,
                        name=c_name,
                        email=c_email,
                        phone=c_phone,
                        filename=unique_filename,
                        extracted_text=resume_text,
                        skills=details['skills']['matched'],
                        education=details['education']['matched'],
                        experience=details['experience']['matched'],
                        score=score,
                        matched_skills=details['skills']['matched'],
                        missing_skills=details['skills']['missing']
                    )
                    success_count += 1
                except Exception as e:
                    if os.path.exists(filepath):
                        os.remove(filepath)
                    error_messages.append(f"Could not parse '{file.filename}': {str(e)}")
            else:
                error_messages.append(f"Skipped '{file.filename}': Format is not allowed (Use PDF, DOCX, or TXT).")
                
        if success_count > 0:
            flash(f"Successfully screened {success_count} resumes.", "success")
        for err in error_messages:
            flash(err, "danger")
            
        return redirect(url_for('job_results', job_id=job_id))
        
    return render_template('screen.html', job=job)

@app.route('/jobs/<string:job_id>/results')
def job_results(job_id):
    """
    Renders the evaluation results. Supports status filtering and parameter sorting.
    """
    job = mongodb.get_job(job_id)
    if not job:
        flash("Job not found.", "danger")
        return redirect(url_for('manage_jobs'))
        
    status_filter = request.args.get('status', 'All')
    search_query = request.args.get('search', '').strip()
    sort_by = request.args.get('sort', 'score_desc')
    
    candidates = mongodb.get_resumes_by_job(
        job_id=job_id,
        status_filter=status_filter,
        search_query=search_query,
        sort_by=sort_by
    )
    
    return render_template(
        'results.html',
        job=job,
        candidates=candidates,
        status_filter=status_filter,
        search_query=search_query,
        sort_by=sort_by
    )

@app.route('/candidates/<string:candidate_id>')
def candidate_detail(candidate_id):
    """
    Retrieves and displays a detailed candidate evaluation scorecard.
    Dynamically computes missing experience/education keywords for UI visualization.
    """
    candidate = mongodb.get_resume(candidate_id)
    if not candidate:
        flash("Candidate not found.", "danger")
        return redirect(url_for('dashboard'))
        
    job = mongodb.get_job(candidate['job_id'])
    
    # Extract original keyword requirements
    skills_req = [k.strip() for k in job.get('required_skills', '').split(',') if k.strip()]
    experience_req = [k.strip() for k in job.get('experience', '').split(',') if k.strip()]
    education_req = [k.strip() for k in job.get('education', '').split(',') if k.strip()]
    
    # Dynamically extract missing items for experience and education
    experience_matched = candidate.get('experience', [])
    experience_missing = [
        kw for kw in experience_req 
        if kw.lower() not in [m.lower() for m in experience_matched]
    ]
    
    education_matched = candidate.get('education', [])
    education_missing = [
        kw for kw in education_req 
        if kw.lower() not in [m.lower() for m in education_matched]
    ]
    
    return render_template(
        'candidate_detail.html',
        candidate=candidate,
        skills_matched=candidate.get('skills', []),
        skills_missing=candidate.get('missing_skills', []),
        experience_matched=experience_matched,
        experience_missing=experience_missing,
        education_matched=education_matched,
        education_missing=education_missing
    )

@app.route('/candidates/<string:candidate_id>/status', methods=['POST'])
def update_candidate_status(candidate_id):
    """
    Updates the status pipeline indicator (e.g. Shortlisted, Rejected).
    """
    new_status = request.form.get('status')
    if new_status in ['Pending', 'Shortlisted', 'Rejected']:
        try:
            if mongodb.update_resume_status(candidate_id, new_status):
                flash(f"Candidate status updated to {new_status}.", "success")
            else:
                flash("Failed to update status.", "danger")
        except Exception as e:
            flash(f"Database Error: {str(e)}", "danger")
    else:
        flash("Invalid status modification request.", "danger")
        
    return redirect(url_for('candidate_detail', candidate_id=candidate_id))

@app.route('/candidates/<string:candidate_id>/delete', methods=['POST'])
def delete_candidate(candidate_id):
    """
    Removes a candidate document and deletes their physical resume from the upload folder.
    """
    candidate = mongodb.get_resume(candidate_id)
    if not candidate:
        flash("Candidate record not found.", "danger")
        return redirect(url_for('dashboard'))
        
    job_id = candidate['job_id']
    name = candidate['name']
    
    # Remove local file
    filepath = os.path.join(app.config['UPLOAD_FOLDER'], candidate['filename'])
    if os.path.exists(filepath):
        try:
            os.remove(filepath)
        except Exception as e:
            app.logger.error(f"Failed to delete resume file {filepath}: {str(e)}")
            
    try:
        if mongodb.delete_resume(candidate_id):
            flash(f"Candidate '{name}' has been successfully deleted.", "success")
        else:
            flash("Error deleting candidate record.", "danger")
    except Exception as e:
        flash(f"Database Error: {str(e)}", "danger")
        
    return redirect(url_for('job_results', job_id=job_id))

@app.route('/chat/upload', methods=['POST'])
def chat_upload_route():
    """
    Uploads and parses a resume via chatbot attach button.
    Saves parsed candidate data in session and prompts for job selection.
    """
    file = request.files.get('file')
    if not file or file.filename == '':
        return jsonify({'reply': "No file uploaded.", 'action': 'error'})
        
    if not allowed_file(file.filename):
        return jsonify({'reply': "Unsupported format. Please upload PDF, DOCX, or TXT.", 'action': 'error'})
        
    filename = secure_filename(file.filename)
    unique_filename = f"{uuid.uuid4().hex}_{filename}"
    filepath = os.path.join(app.config['UPLOAD_FOLDER'], unique_filename)
    
    try:
        file.save(filepath)
        
        ext = filename.rsplit('.', 1)[1].lower()
        if ext == 'txt':
            resume_text = parse_txt(filepath)
        elif ext == 'pdf':
            resume_text = parse_pdf(filepath)
        elif ext == 'docx':
            resume_text = parse_docx(filepath)
            
        c_name, c_email, c_phone = extract_contact_info(resume_text, filename)
        
        # Save parsed data in session
        session['uploaded_resume'] = {
            'name': c_name,
            'email': c_email,
            'phone': c_phone,
            'filename': unique_filename,
            'text': resume_text
        }
        
        # Retrieve active jobs to present as selections
        jobs = mongodb.get_all_jobs()
        if not jobs:
            return jsonify({
                'reply': f"I parsed the resume for **{c_name}**, but there are no active jobs in the database. Please create a job profile first.",
                'action': 'prompt_job_selection'
            })
            
        # Build numbered selection list
        job_options = []
        for idx, job in enumerate(jobs, 1):
            job_options.append(f"{idx}. **{job['title']}**")
            
        reply = (
            f"📥 **Resume Uploaded & Parsed Successfully!**\n\n"
            f"Candidate: **{c_name}**\n"
            f"Email: *{c_email}*\n\n"
            f"Please select the target position to screen this candidate for (type the number or title):\n"
            + "\n".join(job_options)
        )
        
        return jsonify({
            'reply': reply,
            'action': 'prompt_job_selection',
            'result': {'candidate_name': c_name}
        })
        
    except Exception as e:
        if os.path.exists(filepath):
            os.remove(filepath)
        return jsonify({'reply': f"Error parsing resume: {str(e)}", 'action': 'error'})

@app.route('/chat', methods=['POST'])
def chat_route():
    """
    POST API Endpoint for Agentic Recruiter chatbot.
    Receives JSON: {"message": "..."}
    Returns JSON: {"reply": "...", "action": "...", "result": {...}}
    """
    data = request.get_json() or {}
    message = data.get('message', '').strip()
    
    if not message:
        return jsonify({
            'reply': "Please send a message to start conversing.",
            'action': 'help',
            'result': None
        }), 400
        
    # Get conversational session context from flask session
    session_context = session.get('agent_context', {
        'last_candidate_name': None,
        'last_candidate_id': None,
        'last_job_title': None,
        'last_job_id': None,
        'last_search_query': None,
        'last_action': None
    })
    
    # Check if we have an uploaded resume pending job selection in the session
    uploaded_resume = session.get('uploaded_resume')
    if uploaded_resume:
        jobs = mongodb.get_all_jobs()
        matched_job = None
        
        # Try matching by number first (e.g. "1" or "2")
        msg_digits = re.findall(r'\b\d+\b', message)
        if msg_digits:
            opt_idx = int(msg_digits[0]) - 1
            if 0 <= opt_idx < len(jobs):
                matched_job = jobs[opt_idx]
                
        # Try matching by title fuzzy regex
        if not matched_job:
            for job in jobs:
                if re.search(r'\b' + re.escape(job['title'].lower()) + r'\b', message.lower()):
                    matched_job = job
                    break
                    
        if matched_job:
            # Found matching job! Run screen candidate
            score, details = screen_resume(uploaded_resume['text'], matched_job)
            
            # Store in MongoDB
            resume_id = mongodb.create_resume(
                job_id=matched_job['_id'],
                name=uploaded_resume['name'],
                email=uploaded_resume['email'],
                phone=uploaded_resume['phone'],
                filename=uploaded_resume['filename'],
                extracted_text=uploaded_resume['text'],
                skills=details['skills']['matched'],
                education=details['education']['matched'],
                experience=details['experience']['matched'],
                score=score,
                matched_skills=details['skills']['matched'],
                missing_skills=details['skills']['missing']
            )
            
            # Clear session uploaded resume
            session.pop('uploaded_resume', None)
            
            # Hydrate candidate details for evaluation formatter
            cand_doc = {
                '_id': resume_id,
                'name': uploaded_resume['name'],
                'email': uploaded_resume['email'],
                'phone': uploaded_resume['phone'],
                'filename': uploaded_resume['filename'],
                'score': score,
                'skills': details['skills']['matched'],
                'missing_skills': details['skills']['missing'],
                'status': 'Pending',
                'job_id': matched_job['_id'],
                'job_title': matched_job['title']
            }
            
            # Use candidate evaluation formatter
            client, db = mongodb.get_db_client()
            reply = agent.evaluate_candidate_tool(cand_doc, db)
            
            # Update conversational memory context
            session_context['last_candidate_name'] = cand_doc['name']
            session_context['last_candidate_id'] = str(resume_id)
            session_context['last_job_title'] = matched_job['title']
            session_context['last_job_id'] = str(matched_job['_id'])
            session_context['last_action'] = 'screen_uploaded_resume'
            session['agent_context'] = session_context
            
            # Flash success notification
            flash(f"Resume screening complete for candidate '{cand_doc['name']}'!", "success")
            
            return jsonify({
                'reply': reply,
                'action': 'screen_candidate_success',
                'result': cand_doc
            })
        else:
            # Prompt again
            job_options = [f"{idx}. **{j['title']}**" for idx, j in enumerate(jobs, 1)]
            reply = (
                "I couldn't match your selection to any of our active jobs. "
                "Please type the number or title of the job to screen the candidate for:\n\n"
                + "\n".join(job_options)
            )
            return jsonify({
                'reply': reply,
                'action': 'prompt_job_selection',
                'result': None
            })
            
    # Run the agent orchestrator
    response = agent.handle_agent_chat(
        message=message,
        session_context=session_context,
        upload_folder=app.config['UPLOAD_FOLDER']
    )
    
    # Save the updated agent context back to the session
    session['agent_context'] = response.get('context')
    
    return jsonify({
        'reply': response.get('reply'),
        'action': response.get('action'),
        'result': response.get('result')
    })

# Request Entity Size Error handler
@app.errorhandler(413)
def request_entity_too_large(error):
    flash("The selected file exceeds the 5MB upload size limit.", "danger")
    return redirect(request.referrer or url_for('dashboard'))

# =====================================================================
# SYSTEM STARTUP
# =====================================================================

# Automatic Database Seeding
mongodb.populate_sample_data()

# Start the development server
if __name__ == '__main__':
    app.run(debug=True)

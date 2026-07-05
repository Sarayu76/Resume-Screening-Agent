import os
import re
from datetime import datetime, timezone
import mongodb
import ai_service

# =====================================================================
# INTENT ROUTING LAYER
# =====================================================================

def detect_intent(message):
    return ai_service.detect_intent(message)

def extract_entities(message):
    return ai_service.extract_entities(message)

def route_to_tool(intent, entities, session_context, message=""):
    """
    Intelligent router mapping NLU intents to MongoDB query tools.
    Resolves conversational pronouns (he/him/his) and stores/retrieves context memory.
    """
    client, db = mongodb.get_db_client()
    
    candidate_name = entities.get('candidate_name')
    job_title = entities.get('job_title')
    skills = entities.get('skills')
    
    # 1. Resolve candidate pronouns / missing names from conversational memory
    candidate_intents = ['search_candidate', 'candidate_missing_skills', 'explain_candidate_score', 'summarize_candidate', 'shortlist_candidate', 'reject_candidate']
    if intent in candidate_intents:
        if not candidate_name or candidate_name.lower() in ['him', 'his', 'he', 'them', 'they']:
            resolved_name = session_context.get('last_candidate_name')
            if resolved_name:
                candidate_name = resolved_name
            else:
                # Find first candidate in database as a fallback if context is fresh/empty
                first_res = db.resumes.find_one()
                if first_res:
                    candidate_name = first_res['name']
                else:
                    return "Which candidate's scorecard details would you like to review? Please specify a name.", None
                    
        # Query candidate doc directly from MongoDB
        cand_doc = db.resumes.find_one({'name': {'$regex': candidate_name, '$options': 'i'}})
        if not cand_doc:
            return f"I couldn't find a candidate named {candidate_name}.", None
            
        # Update conversational memory
        session_context['last_candidate_name'] = cand_doc['name']
        session_context['last_candidate_id'] = str(cand_doc['_id'])
        session_context['last_job_id'] = str(cand_doc['job_id'])
        
        # Hydrate candidate doc details with job title
        cand_doc['_id'] = str(cand_doc['_id'])
        cand_doc['job_id'] = str(cand_doc['job_id'])
        job = db.jobs.find_one({'_id': mongodb.parse_id(cand_doc['job_id'])})
        cand_doc['job_title'] = job['title'] if job else "Unknown Job"
        
    # =================================================================
    # INTENT TOOL LIBRARY DISPATCH
    # =================================================================
    
    # Greeting Welcome Message
    if intent == 'greeting':
        reply = (
            "Hello! I am your **Agentic AI Recruiter Assistant**. I can help you manage jobs, "
            "screen candidates, update pipeline stages, and analyze matches. \n\n"
            "Here are some examples of what you can ask me:\n"
            "* **Job Management**: `List all jobs`, `Create a job DevOps Engineer`, `Delete job Python Developer`\n"
            "* **Candidate Screening**: `Rank candidates for job Python Backend`, `Explain candidate John Doe score`\n"
            "* **Candidate Status**: `Shortlist candidate John Doe`, `Reject candidate Jane Smith`\n"
            "* **Searches & Analytics**: `Search candidates with SQL`, `Show hiring summary statistics`\n\n"
            "What would you like to work on first?"
        )
        return reply, None
        
    # Unknown Fallback instruction guide
    elif intent == 'unknown':
        reply = (
            "I'm sorry, I didn't recognize that command. I can list jobs, rank candidates, "
            "search skills, update candidate stages, or show pipeline report statistics.\n\n"
            "Try asking: `list jobs`, `rank candidates`, or `show hiring summary`."
        )
        return reply, None

    # A. list_jobs
    elif intent == 'list_jobs':
        jobs = list(db.jobs.find().sort('created_at', -1))
        for j in jobs:
            j['_id'] = str(j['_id'])
        
        if not jobs:
            return "There are currently no active job openings in the system.", None
            
        reply = "Here are the **active job openings** in MongoDB:\n\n"
        for idx, job in enumerate(jobs, 1):
            reply += f"{idx}. **{job['title']}** ({job['department']}) | ID: `{job['_id']}`\n"
            reply += f"   *Skills Required:* {job['required_skills']}\n"
        return reply, jobs
        
    # B. create_job
    elif intent == 'create_job':
        title = job_title or "Software Engineer"
        skills_str = ", ".join(skills) if skills else "Python, Flask, Git"
        
        job_doc = {
            'title': title,
            'department': "Engineering",
            'description': f"AI Recruiter created profile for {title}.",
            'required_skills': skills_str,
            'experience': "Developer",
            'education': "Bachelor",
            'created_at': datetime.now(timezone.utc).replace(tzinfo=None)
        }
        result = db.jobs.insert_one(job_doc)
        job_doc['_id'] = str(result.inserted_id)
        
        # Save last job context
        session_context['last_job_title'] = job_doc['title']
        session_context['last_job_id'] = str(job_doc['_id'])
        
        reply = (
            f"✅ **Job Created successfully!**\n\n"
            f"Title: **{job_doc['title']}**\n"
            f"Department: *{job_doc['department']}*\n"
            f"Required Skills: `{job_doc['required_skills']}`\n"
            f"Job ID: `{job_doc['_id']}`"
        )
        return reply, job_doc

    # C. delete_job
    elif intent == 'delete_job':
        if not job_title:
            first_job = db.jobs.find_one()
            if first_job:
                job_title = first_job['title']
            else:
                return "No job openings exist to delete.", None
                
        job = db.jobs.find_one({'title': {'$regex': job_title, '$options': 'i'}})
        if not job:
            return f"Job profile '{job_title}' not found.", None
            
        # Cascading deletes
        db.resumes.delete_many({'job_id': job['_id']})
        db.jobs.delete_one({'_id': job['_id']})
        
        # Wipe deleted context
        if session_context.get('last_job_id') == str(job['_id']):
            session_context['last_job_title'] = None
            session_context['last_job_id'] = None
            
        reply = f"🗑️ **Job Deleted Successfully!**\n\nI have removed the job posting and cascaded deletions to remove all matching candidates."
        return reply, {'title': job_title}

    # D. search_candidate
    elif intent == 'search_candidate':
        status_badge = f"<span class='status-badge status-{cand_doc['status'].lower()}'>{cand_doc['status']}</span>"
        reply = (
            f"Yes, I found candidate **{cand_doc['name']}** in the database:\n"
            f"*   *Email:* {cand_doc['email']}\n"
            f"*   *Target Position:* {cand_doc['job_title']} (Match Score: **{int(cand_doc['score'])}%**)\n"
            f"*   *Status:* {status_badge}\n"
            f"*   *Action:* [Open scorecard details scorecard](/candidates/{cand_doc['_id']})"
        )
        return reply, cand_doc

    # E. candidate_score / explain_candidate_score
    elif intent == 'candidate_score':
        reply = f"Candidate **{cand_doc['name']}** has an algorithm match score of **{int(cand_doc['score'])}%** for the *{cand_doc['job_title']}* position."
        return reply, cand_doc
        
    elif intent == 'explain_candidate_score':
        reply = explain_score_tool(cand_doc, db)
        return reply, cand_doc

    # F. candidate_missing_skills
    elif intent == 'candidate_missing_skills':
        reply = missing_skills_tool(cand_doc)
        return reply, cand_doc

    # G. summarize_candidate
    elif intent == 'summarize_candidate':
        reply = summarize_candidate_tool(cand_doc)
        return reply, cand_doc

    # H. shortlist_candidate
    elif intent == 'shortlist_candidate':
        db.resumes.update_one({'_id': mongodb.parse_id(cand_doc['_id'])}, {'$set': {'status': 'Shortlisted'}})
        cand_doc['status'] = 'Shortlisted'
        status_badge = f"<span class='status-badge status-shortlisted'>Shortlisted</span>"
        reply = f"Candidate **{cand_doc['name']}** has been successfully moved to **{status_badge}** for the *{cand_doc['job_title']}* position."
        return reply, cand_doc

    # I. reject_candidate
    elif intent == 'reject_candidate':
        db.resumes.update_one({'_id': mongodb.parse_id(cand_doc['_id'])}, {'$set': {'status': 'Rejected'}})
        cand_doc['status'] = 'Rejected'
        status_badge = f"<span class='status-badge status-rejected'>Rejected</span>"
        reply = f"Candidate **{cand_doc['name']}** has been successfully moved to **{status_badge}** for the *{cand_doc['job_title']}* position."
        return reply, cand_doc

    # J. search_skill
    elif intent == 'search_skill':
        skill_query = skills[0] if skills else None
        if not skill_query:
            words = [w for w in message.split() if len(w) > 3 and w.lower() not in {'search', 'find', 'candidates', 'resume', 'with', 'for', 'skill', 'skills', 'show'}]
            if words:
                skill_query = words[0].capitalize()
            else:
                return "Please specify a skill keyword to search.", None
                
        # Save last search query
        session_context['last_search_query'] = skill_query
        
        reply = search_skill_tool(skill_query, db)
        return reply, {'skill_query': skill_query}

    # K. average_score
    elif intent == 'average_score':
        reply = average_resume_score_tool(db)
        return reply, None

    # L. top_candidate
    elif intent == 'top_candidate':
        reply = top_candidate_tool(db)
        return reply, None

    # M. rank_candidates
    elif intent == 'rank_candidates':
        if not job_title:
            job = db.jobs.find_one()
        else:
            job = db.jobs.find_one({'title': {'$regex': job_title, '$options': 'i'}})
            
        if not job:
            return f"I couldn't find a job opening for '{job_title}'.", None
            
        cursor = db.resumes.find({'job_id': job['_id']}).sort('score', -1)
        candidates = list(cursor)
        for res in candidates:
            res['_id'] = str(res['_id'])
            res['job_id'] = str(res['job_id'])
            
        reply = f"### 📊 Candidate Rankings for **{job['title']}**\n"
        reply += "Here is the ranked pipeline list based on the screening algorithm:\n\n"
        for idx, cand in enumerate(candidates, 1):
            status_badge = f"<span class='status-badge status-{cand['status'].lower()}'>{cand['status']}</span>"
            reply += f"{idx}. **{cand['name']}** - **Score: {int(cand['score'])}%** | {status_badge}\n"
            reply += f"   *Email:* {cand['email']} | [View Scorecard](/candidates/{cand['_id']})\n"
        return reply, candidates

    # compare_candidates
    elif intent == 'compare_candidates':
        names = entities.get('candidate_names', []) if entities else []
        if not names or len(names) < 2:
            extracted_names = re.findall(r'\b[A-Z][a-z]+(?:\s+[A-Z][a-z]+)*\b', message)
        else:
            extracted_names = names
            
        cleaned_names = []
        for n in extracted_names:
            clean_n = re.sub(r'^(?:compare|versus|vs|and)\s+', '', n, flags=re.IGNORECASE).strip()
            clean_n = re.sub(r'\s+(?:compare|versus|vs|and)$', '', clean_n, flags=re.IGNORECASE).strip()
            if clean_n and clean_n.lower() not in {'compare', 'versus', 'vs', 'and'}:
                cleaned_names.append(clean_n)
                
        if len(cleaned_names) >= 2:
            names = cleaned_names[:2]
        else:
            return "Please specify two candidate names to compare (e.g. 'Compare John Doe and Jane Smith').", None
                
        cand1 = db.resumes.find_one({'name': {'$regex': names[0], '$options': 'i'}})
        cand2 = db.resumes.find_one({'name': {'$regex': names[1], '$options': 'i'}})
        
        if not cand1 and not cand2:
            return f"I couldn't find candidates named '{names[0]}' or '{names[1]}'.", None
        elif not cand1:
            return f"I couldn't find a candidate named '{names[0]}'.", None
        elif not cand2:
            return f"I couldn't find a candidate named '{names[1]}'.", None
            
        for cand in [cand1, cand2]:
            cand['_id'] = str(cand['_id'])
            cand['job_id'] = str(cand['job_id'])
            job = db.jobs.find_one({'_id': mongodb.parse_id(cand['job_id'])})
            cand['job_title'] = job['title'] if job else "Unknown Job"
            
        result_data = {
            'candidate_1': cand1,
            'candidate_2': cand2
        }
        
        reply = (
            f"Comparing candidates **{cand1['name']}** and **{cand2['name']}**:\n\n"
            f"*   **{cand1['name']}**: Match Score: {int(cand1['score'])}% ({cand1['job_title']})\n"
            f"*   **{cand2['name']}**: Match Score: {int(cand2['score'])}% ({cand2['job_title']})\n"
        )
        return reply, result_data

    # N. hiring_summary
    elif intent == 'hiring_summary':
        total_jobs = db.jobs.count_documents({})
        total_screened = db.resumes.count_documents({})
        shortlisted = db.resumes.count_documents({'status': 'Shortlisted'})
        rejected = db.resumes.count_documents({'status': 'Rejected'})
        pending = db.resumes.count_documents({'status': 'Pending'})
        
        avg_score = 0.0
        if total_screened > 0:
            pipeline = [{'$group': {'_id': None, 'avg_score': {'$avg': '$score'}}}]
            agg_result = list(db.resumes.aggregate(pipeline))
            if agg_result:
                avg_score = round(agg_result[0]['avg_score'] or 0.0, 1)
                
        stats = {
            'total_jobs': total_jobs,
            'total_screened': total_screened,
            'shortlisted': shortlisted,
            'rejected': rejected,
            'pending': pending,
            'avg_score': avg_score
        }
        avg_fit = "High Fit" if avg_score >= 70 else ("Moderate Fit" if avg_score >= 40 else "Low Fit")
        
        reply = "### 📈 Hiring Pipeline Statistics Report\n\n"
        reply += f"*   **Active Job Openings**: {total_jobs}\n"
        reply += f"*   **Total Candidates Screened**: {total_screened}\n"
        reply += f"*   **Shortlisted Candidates**: {shortlisted} "
        if total_screened > 0:
            reply += f"({int(shortlisted / total_screened * 100)}% of pipeline)\n"
        else:
            reply += "\n"
        reply += f"*   **Pending Review**: {pending}\n"
        reply += f"*   **Rejected Applicants**: {rejected}\n"
        reply += f"*   **Average Algorithm Score**: **{avg_score}%** ({avg_fit})\n"
        return reply, stats

    # O. search_experience
    elif intent == 'search_experience':
        words = [w for w in message.split() if w.isdigit() or w.lower() in {'year', 'years', 'senior', 'junior', 'lead', 'intern'}]
        keyword = words[0] if words else "Developer"
        reply = search_experience_tool(keyword, db)
        return reply, {'keyword': keyword}

    # P. search_education
    elif intent == 'search_education':
        words = [w for w in message.split() if w.lower() in {'bachelor', 'master', 'phd', 'degree', 'university', 'college', 'bs', 'ms'}]
        degree = words[0].capitalize() if words else "Bachelor"
        reply = search_education_tool(degree, db)
        return reply, {'degree': degree}

    # Q. job_statistics
    elif intent == 'job_statistics':
        title = job_title or "Software Engineer"
        reply = job_statistics_tool(title, db)
        return reply, {'job_title': title}

    return "Intent tool router path unrecognized.", None

# =====================================================================
# ADVANCED TOOL IMPLEMENTATION DEFINITIONS
# =====================================================================

def evaluate_candidate_tool(cand_doc, db):
    """
    Generates a rich, structured AI candidate evaluation report dynamically.
    """
    import re
    name = cand_doc['name']
    score = int(cand_doc['score'])
    matched = cand_doc.get('skills', [])
    missing = cand_doc.get('missing_skills', [])
    job_title = cand_doc.get('job_title', 'Software Engineer')
    
    # Strengths
    strengths_text = "\n".join([f"✔ {s}" for s in matched]) if matched else "*None*"
    
    # Missing Skills
    missing_text = "\n".join([f"✖ {s}" for s in missing]) if missing else "*None*"
    
    # Recommendation
    if score >= 85:
        recommendation = "Proceed to Technical Interview"
    elif score >= 75:
        recommendation = "Shortlist"
    elif score >= 60:
        recommendation = "Keep Under Review"
    else:
        recommendation = "Reject"
        
    # Hiring Confidence
    if score >= 80:
        confidence = "High"
    elif score >= 60:
        confidence = "Medium"
    else:
        confidence = "Low"
        
    # Analysis
    exp_summary = cand_doc.get('experience_summary', '').strip()
    if not exp_summary:
        resume_text = cand_doc.get('resume_text', '')
        match_exp = re.search(r'(\d+)\s+years?\s+of\s+(?:experience|developer|coding)', resume_text, re.IGNORECASE)
        if match_exp:
            exp_summary = f"{match_exp.group(1)} years of experience"
        else:
            exp_summary = "relevant background in software development"
            
    edu_summary = cand_doc.get('education_summary', '').strip()
    if not edu_summary:
        edu_summary = "relevant educational qualifications"
        
    # Context-aware percentile recommendation
    rec_parts = []
    all_cands = list(db.resumes.find({'job_id': mongodb.parse_id(cand_doc['job_id'])}).sort('score', -1))
    if all_cands:
        try:
            idx = [str(c['_id']) for c in all_cands].index(str(cand_doc['_id']))
            pct = (idx + 1) / len(all_cands)
            if pct <= 0.15 or len(all_cands) == 1:
                rec_parts.append(f"{name} is among the top 10% of candidates.")
        except ValueError:
            pass
            
    if len(missing) == 2:
        rec_parts.append("Candidate is missing only two required skills.")
        
    rec_suffix = " ".join(rec_parts)
    
    analysis_parts = []
    analysis_parts.append(f"{name} has a solid background with {exp_summary} and holds {edu_summary}.")
    if matched:
        analysis_parts.append(f"Demonstrates strong technical capabilities in {', '.join(matched)}.")
    if missing:
        analysis_parts.append(f"To optimize fit for the {job_title} role, the candidate would benefit from additional exposure to {', '.join(missing)}.")
    else:
        analysis_parts.append(f"Fully meets the technical skill requirements for the {job_title} position.")
        
    if rec_suffix:
        analysis_parts.append(rec_suffix)
        
    analysis_text = " ".join(analysis_parts)
    
    reply = (
        "📋 Candidate Evaluation\n\n"
        f"Candidate: {name}\n\n"
        f"Overall Match: {score}%\n\n"
        "Strengths\n"
        f"{strengths_text}\n\n"
        "Missing Skills\n"
        f"{missing_text}\n\n"
        "Analysis\n"
        f"{analysis_text}\n\n"
        "Recommendation\n"
        f"{recommendation}\n\n"
        "Hiring Confidence\n"
        f"{confidence}"
    )
    return reply

def explain_score_tool(cand_doc, db):
    return evaluate_candidate_tool(cand_doc, db)

def missing_skills_tool(cand_doc):
    """
    Lists missing required skills and appends smart recommendations.
    """
    missing = cand_doc.get('missing_skills', [])
    if not missing:
        return f"Candidate {cand_doc['name']} has matched all required skills! Recommendation: Proceed to Technical Interview."
        
    reply = f"Candidate {cand_doc['name']} is missing the following required skills:\n\n"
    for s in missing:
        reply += f"✖ {s}\n"
        
    rec_parts = []
    if len(missing) == 2:
        rec_parts.append("Candidate is missing only two required skills.")
    if cand_doc['score'] >= 80:
        rec_parts.append("Proceed to Technical Interview.")
    else:
        rec_parts.append("Recommend screening call.")
    recommendation = " ".join(rec_parts)
    
    reply += f"\nRecommendation:\n{recommendation}"
    return reply

def average_resume_score_tool(db):
    total = db.resumes.count_documents({})
    if total == 0:
        return "No candidates screened yet."
    pipeline = [{'$group': {'_id': None, 'avg': {'$avg': '$score'}}}]
    res = list(db.resumes.aggregate(pipeline))
    avg = round(res[0]['avg'] or 0.0, 1)
    return f"The average screening score across all evaluated candidates is **{avg}%**."

def top_candidate_tool(db):
    top = db.resumes.find_one(sort=[('score', -1)])
    if not top:
        return "No candidates evaluated yet."
    
    job = db.jobs.find_one({'_id': mongodb.parse_id(top['job_id'])})
    job_title = job['title'] if job else "Unknown Job"
    
    return (
        f"The top candidate is **{top['name']}** with a match score of **{int(top['score'])}%** "
        f"for the *{job_title}* role.\n\n"
        f"Recommendation:\n{top['name']} is among the top 10% of candidates. Proceed to Technical Interview."
    )

def summarize_candidate_tool(cand_doc):
    # Retrieve DB client dynamically to feed evaluate helper
    client, db = mongodb.get_db_client()
    return evaluate_candidate_tool(cand_doc, db)

def search_skill_tool(skill, db):
    candidates = list(db.resumes.find({'skills': {'$regex': f"^{skill}$", '$options': 'i'}}).sort('score', -1))
    if not candidates:
        return f"No candidates were found matching the **{skill}** skill filter."
    reply = f"Found **{len(candidates)}** candidate(s) with **{skill}** skill:\n\n"
    for idx, cand in enumerate(candidates, 1):
        reply += f"{idx}. **{cand['name']}** (Score: {int(cand['score'])}%, Status: {cand['status']})\n"
    return reply

def search_experience_tool(keyword, db):
    candidates = list(db.resumes.find({'experience_summary': {'$regex': keyword, '$options': 'i'}}).sort('score', -1))
    if not candidates:
        # Fallback to general resume search
        candidates = list(db.resumes.find({'resume_text': {'$regex': keyword, '$options': 'i'}}).sort('score', -1))
    if not candidates:
        return f"No candidates found matching experience keyword **'{keyword}'**."
    reply = f"Found **{len(candidates)}** candidate(s) matching experience **'{keyword}'**:\n\n"
    for idx, cand in enumerate(candidates, 1):
        reply += f"{idx}. **{cand['name']}** (Score: {int(cand['score'])}%)\n"
    return reply

def search_education_tool(degree, db):
    candidates = list(db.resumes.find({'education_summary': {'$regex': degree, '$options': 'i'}}).sort('score', -1))
    if not candidates:
        candidates = list(db.resumes.find({'resume_text': {'$regex': degree, '$options': 'i'}}).sort('score', -1))
    if not candidates:
        return f"No candidates found matching education keyword **'{degree}'**."
    reply = f"Found **{len(candidates)}** candidate(s) matching education **'{degree}'**:\n\n"
    for idx, cand in enumerate(candidates, 1):
        reply += f"{idx}. **{cand['name']}** (Score: {int(cand['score'])}%)\n"
    return reply

def job_statistics_tool(title, db):
    job = db.jobs.find_one({'title': {'$regex': title, '$options': 'i'}})
    if not job:
        return f"Job role '{title}' was not found in the database."
    total = db.resumes.count_documents({'job_id': job['_id']})
    shortlisted = db.resumes.count_documents({'job_id': job['_id'], 'status': 'Shortlisted'})
    avg = 0.0
    if total > 0:
        pipeline = [{'$match': {'job_id': job['_id']}}, {'$group': {'_id': None, 'avg': {'$avg': '$score'}}}]
        res = list(db.resumes.aggregate(pipeline))
        if res:
            avg = round(res[0]['avg'] or 0.0, 1)
    return (
        f"### Statistics for **{job['title']}**\n"
        f"*   **Total Applicants Screened:** {total}\n"
        f"*   **Average Score:** {avg}%\n"
        f"*   **Shortlisted Count:** {shortlisted}\n"
    )

# =====================================================================
# CHAT HANDLER INTERACTION LOOP
# =====================================================================

def handle_agent_chat(message, session_context=None, upload_folder=None):
    """
    Upgraded conversational chat interaction pipeline.
    Maintains memory stacks (last candidate, last job, last search, last action).
    """
    if session_context is None:
        session_context = {
            'last_candidate_name': None,
            'last_candidate_id': None,
            'last_job_title': None,
            'last_job_id': None,
            'last_search_query': None,
            'last_action': None
        }
        
    # 1. Parse using Gemini NLU (if configured & online) with rule-based fallback
    parsed = None
    if ai_service.is_gemini_available():
        try:
            parsed = ai_service.parse_message_with_gemini(message, session_context)
        except Exception as e:
            print(f"Gemini parsing failed, using rule-based NLU fallback: {e}")
            
    if parsed and isinstance(parsed, dict) and 'intent' in parsed:
        intent = parsed['intent']
        entities = parsed.get('entities', {})
    else:
        # Fallback to legacy rule-based classification
        intent = detect_intent(message)
        entities = extract_entities(message)
        
    # 2. Route & execute direct MongoDB tool (returns raw layout or query database data)
    reply, result_data = route_to_tool(intent, entities, session_context, message)
    
    # 3. Generate conversational recruiter-style response via Gemini
    if ai_service.is_gemini_available():
        try:
            final_reply = ai_service.generate_conversational_response(
                message=message,
                intent=intent,
                result_data=result_data if result_data is not None else reply,
                session_context=session_context
            )
        except Exception as e:
            print(f"Gemini response generation failed, using database raw output: {e}")
            final_reply = reply
    else:
        final_reply = reply
        
    # 4. Save last intent action executed
    session_context['last_action'] = intent
    
    return {
        'reply': final_reply,
        'action': intent,
        'result': result_data,
        'context': session_context
    }

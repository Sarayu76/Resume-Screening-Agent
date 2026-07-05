import os
import re
import json
import google.generativeai as genai
from dotenv import load_dotenv

# Load environment variables from .env
load_dotenv()

# Configure Gemini API client safely
api_key = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
if api_key and api_key.strip() != "your_gemini_api_key_here":
    genai.configure(api_key=api_key.strip())
    model = genai.GenerativeModel('gemini-1.5-flash')
else:
    model = None

def is_gemini_available():
    return model is not None

def generate_response(prompt):
    """
    Directly query the Gemini API with the given prompt.
    """
    if not model:
        raise ValueError("Gemini API key is not configured or placeholder remains.")
    try:
        response = model.generate_content(prompt)
        return response.text
    except Exception as e:
        raise Exception(f"Gemini generation error: {str(e)}")

def parse_message_with_gemini(message, session_context=None):
    """
    Uses Gemini to classify intent and extract entities from the user message,
    utilizing conversational memory context to resolve pronouns.
    """
    if not is_gemini_available():
        return None
        
    if session_context is None:
        session_context = {}
        
    last_candidate_name = session_context.get('last_candidate_name') or 'None'
    last_job_title = session_context.get('last_job_title') or 'None'
    last_search_query = session_context.get('last_search_query') or 'None'
    last_action = session_context.get('last_action') or 'None'
    
    prompt = (
        "You are the NLU parser for an AI Recruiter Assistant. "
        "Analyze the user message and return a valid JSON object matching this schema:\n"
        "{\n"
        "  \"intent\": \"<intent_name>\",\n"
        "  \"entities\": {\n"
        "    \"candidate_name\": \"<candidate_name_or_null>\",\n"
        "    \"job_title\": \"<job_title_or_null>\",\n"
        "    \"skills\": [\"<skill_1>\", ...],\n"
        "    \"experience\": \"<experience_kw_or_null>\",\n"
        "    \"education\": \"<education_kw_or_null>\",\n"
        "    \"candidate_names\": [\"<name_1>\", \"<name_2>\", ...]\n"
        "  }\n"
        "}\n\n"
        "Supported Intents:\n"
        "- list_jobs: List all active job openings.\n"
        "- create_job: Create a new job. User must specify job specifications.\n"
        "- delete_job: Delete a job opening.\n"
        "- search_candidate: Find if a candidate exists by name.\n"
        "- candidate_details: Get scorecard details or resume overview for a candidate.\n"
        "- candidate_missing_skills: Explain missing skills for a candidate.\n"
        "- explain_candidate_score: Explain candidate's match score details.\n"
        "- average_score: Calculate average match score for all candidates or a specific job.\n"
        "- top_candidate: Identify the top/best scoring candidate.\n"
        "- shortlist_candidate: Shortlist a candidate.\n"
        "- reject_candidate: Reject a candidate.\n"
        "- hiring_summary: Generate hiring pipeline statistics report.\n"
        "- search_skill: Search candidates by technical skill keyword.\n"
        "- search_experience: Search candidates by years of experience/role keywords.\n"
        "- search_education: Search candidates by degrees/education keywords.\n"
        "- job_statistics: Get statistics for a specific job title.\n"
        "- compare_candidates: Compare two candidates by name.\n"
        "- greeting: General welcome/hello/help request.\n"
        "- unknown: Any prompt that doesn't fit the above.\n\n"
        "Conversational Memory Context:\n"
        f"- last_candidate_name: {last_candidate_name}\n"
        f"- last_job_title: {last_job_title}\n"
        f"- last_search_query: {last_search_query}\n"
        f"- last_action: {last_action}\n\n"
        "Guidelines for Context & Pronouns:\n"
        "1. If the user refers to 'him', 'his', 'he', 'them', 'they', 'the candidate', 'this candidate' and a candidate exists in context, "
        "resolve it to the last_candidate_name and populate the candidate_name entity with that name.\n"
        "2. If the user asks 'Explain the score' or 'What are his missing skills?' without naming a candidate, "
        "look at the last_candidate_name in context and populate the candidate_name entity with it.\n"
        "3. If the user asks to compare two candidates, set intent to 'compare_candidates' and populate 'candidate_names' with both names.\n\n"
        "Input Message:\n"
        f"\"{message}\"\n\n"
        "IMPORTANT: Output ONLY valid raw JSON. Do not write anything else. Do not use code block fences."
    )
    
    try:
        response = model.generate_content(
            prompt,
            generation_config={"response_mime_type": "application/json"}
        )
        text = response.text.strip()
        if text.startswith("```json"):
            text = text[7:]
        if text.endswith("```"):
            text = text[:-3]
        data = json.loads(text.strip())
        return data
    except Exception as e:
        print(f"Gemini parsing failed: {e}")
        return None

def generate_conversational_response(message, intent, result_data, session_context=None):
    """
    Uses Gemini to formulate a natural, professional recruiter-style reply
    based on the execution results from MongoDB.
    """
    if not is_gemini_available():
        return str(result_data)
        
    if session_context is None:
        session_context = {}
        
    last_candidate_name = session_context.get('last_candidate_name') or 'None'
    last_job_title = session_context.get('last_job_title') or 'None'
    
    prompt = (
        "You are the voice of an Agentic AI Recruiter Assistant. Your task is to formulate a professional, "
        "recruiter-style response to the user's query.\n\n"
        f"User Query: \"{message}\"\n"
        f"Identified Action: {intent}\n"
        f"MongoDB / Backend Result Data: {json.dumps(result_data, default=str)}\n\n"
        "Conversational Memory Context:\n"
        f"- Last candidate in discussion: {last_candidate_name}\n"
        f"- Last job profile in discussion: {last_job_title}\n\n"
        "Instructions:\n"
        "1. Generate a natural, helpful conversational response using the MongoDB result data.\n"
        "2. Keep the response professional, friendly, and recruiter-focused.\n"
        "3. If the backend results contain errors or candidate-not-found details, explain them politely.\n"
        "4. CRUCIAL: If the intent is summarize_candidate, explain_candidate_score, or you are evaluating a candidate, you MUST format the response exactly as follows:\n\n"
        "📋 Candidate Evaluation\n\n"
        "Candidate:\n"
        "<Name>\n\n"
        "Overall Match:\n"
        "<Score>%\n\n"
        "Strengths\n\n"
        "✔ <Skill 1>\n"
        "✔ <Skill 2>\n"
        "✔ <Skill 3>\n\n"
        "Missing Skills\n\n"
        "✖ <Skill 1>\n"
        "✖ <Skill 2>\n\n"
        "Analysis\n\n"
        "<A professional paragraph explaining why the candidate received this score based on their skills, experience, and education.>\n\n"
        "Recommendation\n\n"
        "<Proceed to Technical Interview, Shortlist, Keep Under Review, or Reject based on score.>\n\n"
        "Hiring Confidence\n\n"
        "<High / Medium / Low based on score.>\n\n"
        "Do not deviate from this layout structure when summarizing or explaining a candidate's score scorecard."
    )
    
    try:
        response = model.generate_content(prompt)
        return response.text.strip()
    except Exception as e:
        return f"{result_data}\n\n*(Note: Gemini response generator unavailable: {str(e)})*"

# =====================================================================
# RULE-BASED BACKUP/FALLBACK CLASSIFIERS
# =====================================================================

def detect_intent(message):
    """
    Classifies recruiter queries into structured intents using rule-based filters.
    """
    msg_lower = message.lower().strip()
    
    # 1. Greetings
    greetings = ['hello', 'hi', 'hey', 'greetings', 'howdy', 'good morning', 'good afternoon', 'good evening', 'welcome']
    for gr in greetings:
        if re.search(r'\b' + re.escape(gr) + r'\b', msg_lower):
            return 'greeting'
            
    # 2. Advanced recruiter intents
    if re.search(r'\b(create|add|new|post)\s+(?:a\s+)?(?:job|position)\b', msg_lower):
        return 'create_job'
    if re.search(r'\b(delete|remove|cancel)\s+(?:a\s+)?(?:job|position)\b', msg_lower):
        return 'delete_job'
    if re.search(r'\b(list|show|get|what)\s+(?:all\s+|active\s+|current\s+)?(?:jobs|positions|openings|listings)\b', msg_lower):
        return 'list_jobs'
    if re.search(r'\bshortlist\b', msg_lower):
        return 'shortlist_candidate'
    if re.search(r'\breject\b', msg_lower):
        return 'reject_candidate'
    if re.search(r'\bmissing\s+skills\b', msg_lower) or (re.search(r'\bskills\b', msg_lower) and re.search(r'\bmissing\b', msg_lower)):
        return 'candidate_missing_skills'
    if re.search(r'\bexplain\s+(?:the\s+)?score\b', msg_lower) or re.search(r'\bscore\s+explanation\b', msg_lower):
        return 'explain_candidate_score'
    if re.search(r'\baverage\s+(?:resume\s+)?score\b', msg_lower) or re.search(r'\bmean\s+score\b', msg_lower) or re.search(r'\boverall\s+score\b', msg_lower):
        return 'average_score'
    if re.search(r'\b(best|top|highest)\s+candidate\b', msg_lower) or re.search(r'\bwho\s+is\s+the\s+best\b', msg_lower):
        return 'top_candidate'
    if re.search(r'\bsummarize\b', msg_lower) or re.search(r'\bsummary\s+of\b', msg_lower) or re.search(r'\btell\s+me\s+about\b', msg_lower):
        return 'summarize_candidate'
    if re.search(r'\b(is\s+there\s+any\s+resume|find\s+resume|search\s+candidate|look\s+up\s+candidate|do\s+we\s+have|who\s+is)\b', msg_lower):
        return 'search_candidate'
        
    if re.search(r'\b(compare|comparison|versus|vs)\b', msg_lower):
        return 'compare_candidates'
        
    if re.search(r'\b(candidates?\s+with|find\s+candidates|show\s+candidates|developers|designers|engineers|analysts)\b', msg_lower) or any(s in msg_lower for s in ['python', 'flask', 'django', 'javascript', 'html', 'css', 'bootstrap', 'react', 'sql', 'mongodb', 'aws', 'docker', 'kubernetes']):
        if re.search(r'\b(find|show|list|search|who\s+has|who\s+knows|who\s+have|with)\b', msg_lower):
            return 'search_skill'
            
    if re.search(r'\b(report|summary|stats|statistics|overview|metrics|numbers|count)\b', msg_lower):
        return 'hiring_summary'
    if re.search(r'\bexperience\b', msg_lower):
        return 'search_experience'
    if re.search(r'\b(education|degree|bachelor|master|phd)\b', msg_lower):
        return 'search_education'
    if re.search(r'\b(job\s+stats|statistics\s+for)\b', msg_lower):
        return 'job_statistics'
        
    return 'unknown'

def extract_entities(message):
    """
    Extracts entities using regex checks as rule-based fallback.
    """
    entities = {
        'candidate_name': None,
        'job_title': None,
        'skills': [],
        'experience': None,
        'education': None,
        'candidate_names': []
    }
    msg_lower = message.lower()
    
    # 1. Extract known skills
    known_skills = ['python', 'flask', 'django', 'javascript', 'html', 'css', 'bootstrap', 
                    'tailwind', 'react', 'node', 'sql', 'postgresql', 'sqlite', 'mongodb', 'git', 'aws', 'docker', 'kubernetes', 'tableau', 'excel', 'pandas']
    for skill in known_skills:
        if re.search(r'\b' + re.escape(skill) + r'\b', msg_lower):
            entities['skills'].append(skill.capitalize())
            
    # 2. Extract Candidate Name
    name_patterns = [
        r'\b(?:about|for|candidate|summarize|shortlist|reject|score\s+of|details\s+on|name|named|who\s+is|of|for)\s+([a-zA-Z]+(?:\s+[a-zA-Z]+){0,2})\b',
        r'\b([a-zA-Z]+(?:\s+[a-zA-Z]+){0,2})\s+(?:scorecard|details|resume)\b'
    ]
    for pattern in name_patterns:
        match = re.search(pattern, message)
        if match:
            extracted_name = match.group(1).strip()
            if extracted_name.lower().startswith('candidate '):
                extracted_name = extracted_name[10:].strip()
            elif extracted_name.lower().startswith('candidate'):
                extracted_name = extracted_name[9:].strip()
            if extracted_name.lower().startswith('the '):
                extracted_name = extracted_name[4:].strip()
                
            ignore_words = {'job', 'jobs', 'candidate', 'candidates', 'resume', 'resumes', 'scorecard', 'details', 
                            'status', 'report', 'hiring', 'shortlist', 'reject', 'pending', 'review', 'score', 
                            'average', 'mean', 'explain', 'the', 'what', 'is', 'who', 'show', 'best', 'top'}
            name_parts = [w.lower() for w in extracted_name.split()]
            has_ignore = any(p in ignore_words for p in name_parts)
            if not has_ignore and len(name_parts) <= 3:
                entities['candidate_name'] = extracted_name
                break
                
    # 3. Extract candidate_names for comparison heuristically
    comparison_names = re.findall(r'\b[A-Z][a-z]+(?:\s+[A-Z][a-z]+)*\b', message)
    if len(comparison_names) >= 2:
        entities['candidate_names'] = comparison_names[:2]

    # 4. Extract Job Titles
    create_match = re.search(r'\b(?:create|add|new|post|delete|remove|cancel)\s+(?:a\s+)?(?:job|position)\s+([a-zA-Z\s]+?)\s+(?:with|skills|in|dept|department|from|at)\b', message, re.IGNORECASE)
    if create_match:
        entities['job_title'] = create_match.group(1).strip()
    else:
        create_match_end = re.search(r'\b(?:create|add|new|post|delete|remove|cancel)\s+(?:a\s+)?(?:job|position)\s+([a-zA-Z\s]+)$', message, re.IGNORECASE)
        if create_match_end:
            entities['job_title'] = create_match_end.group(1).strip()
        else:
            job_patterns = [
                r'\b(?:python\s+backend\s+developer|frontend\s+ui\s+designer|data\s+analyst|devops\s+engineer)\b',
                r'\b(?:developer|designer|analyst|engineer|manager)\b'
            ]
            for pattern in job_patterns:
                match = re.search(pattern, msg_lower)
                if match:
                    entities['job_title'] = match.group(0).strip()
                    break
                    
    return entities

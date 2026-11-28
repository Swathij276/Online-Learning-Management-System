import json
import os
import re
from django.core.cache import cache

from courses.models import Course, Enrollment, QuizResult
from progress.models import DailyProgress

MAX_HISTORY_WINDOW = 8
MAX_DOC_CHARS = 6000
RATE_LIMIT_MAX_REQUESTS = 20
RATE_LIMIT_WINDOW_SECONDS = 60

VALID_MODES = {
    'learn',
    'exam_prep',
    'quiz',
    'study_planner',
    'doubt_solver',
    'notes_summarizer',
    'assignment',
    'flashcards',
}

MODE_INSTRUCTIONS = {
    'learn': (
        "Mode: Study Tutor (Learn Mode). Teach the concept clearly in simple language using this structure:\n"
        "### Simple Definition\n### Detailed Explanation\n### Example\n### Key Points to Remember\n### Short Summary"
    ),
    'exam_prep': (
        "Mode: Exam Preparation Mode. Provide structured, exam-oriented academic answers.\n"
        "Support 2-mark, 5-mark, or 10-mark formats when asked (default to 5-mark structured format with Definitions, Key Points, Example, and Potential Exam Questions)."
    ),
    'quiz': (
        "Mode: MCQ Generator (Quiz Mode). Generate an interactive quiz WITHOUT revealing answers in the intro.\n"
        "Return ONLY valid JSON with this exact schema:\n"
        '{"intro": "Short quiz intro", "questions": [{"id": 1, "type": "mcq", "question": "...", "options": ["Option A", "Option B", "Option C", "Option D"], "correct_answer": "Option A", "explanation": "..."}]}\n'
        "Support mcq, true_false, or short types matching the requested difficulty."
    ),
    'study_planner': (
        "Mode: Study Planner Mode. Build a realistic, day-by-day or time-blocked study schedule "
        "including breaks and revision sessions based on the student's actual courses, pending topics, and stated hours/exam dates."
    ),
    'doubt_solver': (
        "Mode: Doubt Solver Mode. Solve the academic problem step-by-step with clear reasoning, "
        "formulas for math, and well-formatted fenced code blocks with explanations for programming."
    ),
    'notes_summarizer': (
        "Mode: Notes Summarizer Mode. Organize the material into:\n"
        "### Revision Bullet Points\n### Important Definitions\n### Key Concepts\n### Quick Review"
    ),
    'assignment': (
        "Mode: Assignment Assistant Mode. Guide the student on understanding the prompt, structuring their answer, "
        "planning project work, and improving drafts without blindly completing graded work for them."
    ),
    'flashcards': (
        "Mode: Flashcards Mode. Generate 5 to 8 concise Question-and-Answer flashcards for active recall revision.\n"
        "Format each flashcard clearly as:\n"
        "**Card 1**\n- **Q:** ...\n- **A:** ..."
    ),
}


def check_rate_limit(user_id):
    """Return True if request is within per-user rate limit, False if exceeded."""
    key = f"ai_assistant_rl_{user_id}"
    count = cache.get(key, 0)
    if count >= RATE_LIMIT_MAX_REQUESTS:
        return False
    cache.set(key, count + 1, timeout=RATE_LIMIT_WINDOW_SECONDS)
    return True


def get_accessible_courses(user):
    if user.is_principal_role or user.is_superuser:
        return Course.objects.all().select_related('teacher').prefetch_related('units__topics', 'resources')
    if user.is_teacher_role:
        return Course.objects.filter(teacher=user).select_related('teacher').prefetch_related('units__topics', 'resources')
    enrolled_ids = Enrollment.objects.filter(student=user).values_list('course_id', flat=True)
    return Course.objects.filter(id__in=enrolled_ids).select_related('teacher').prefetch_related('units__topics', 'resources')


def extract_document_text_from_bytes(filename, raw_bytes):
    """Safely extract text from .pdf, .txt, or .docx bytes. Returns (text, extracted_ok, error_msg)."""
    ext = os.path.splitext(filename or '')[1].lower()
    if ext not in ('.pdf', '.txt', '.docx'):
        return '', False, f"Unsupported document format '{ext}'. Please upload PDF, TXT, or DOCX."

    try:
        if ext == '.txt':
            try:
                text = raw_bytes.decode('utf-8')
            except UnicodeDecodeError:
                text = raw_bytes.decode('latin-1', errors='ignore')
            cleaned = text.strip()[:MAX_DOC_CHARS]
            return cleaned, bool(cleaned), '' if cleaned else 'The text file appears to be empty.'

        if ext == '.pdf':
            import pymupdf
            doc = pymupdf.open(stream=raw_bytes, filetype='pdf')
            pages = [page.get_text('text') for page in doc]
            doc.close()
            cleaned = '\n'.join(pages).strip()[:MAX_DOC_CHARS]
            return cleaned, bool(cleaned), '' if cleaned else 'No selectable text found in the PDF.'

        if ext == '.docx':
            import io
            import docx
            document = docx.Document(io.BytesIO(raw_bytes))
            paragraphs = [p.text for p in document.paragraphs if p.text.strip()]
            cleaned = '\n'.join(paragraphs).strip()[:MAX_DOC_CHARS]
            return cleaned, bool(cleaned), '' if cleaned else 'The DOCX document appears to be empty.'
    except Exception:
        return '', False, f"Could not extract text from '{filename}'."

    return '', False, 'Unsupported file.'


def extract_course_material_excerpt(courses, question):
    """Find and extract text from the most relevant uploaded CourseResource in accessible courses."""
    words = {w.lower().strip(".,?!:;()[]\"'") for w in question.split() if len(w) > 2}
    for course in courses:
        for res in course.resources.all()[:10]:
            title_desc = f"{res.title} {res.description}".lower()
            if words and not any(w in title_desc for w in words):
                continue
            if res.file and os.path.exists(res.file.path):
                try:
                    with open(res.file.path, 'rb') as f:
                        text, ok, _ = extract_document_text_from_bytes(res.filename, f.read())
                    if ok:
                        return res.title, text[:2500]
                except OSError:
                    continue
    return None, ''


def build_lms_context(user, courses):
    """Build grounded LMS context from real database records only."""
    lines = [f"User Role: {user.effective_role} | Username: {user.username}"]
    if not courses:
        lines.append("Courses: None currently enrolled or assigned.")
        return "\n".join(lines)

    for c in courses:
        pct = c.get_completion_percentage()
        lines.append(
            f"- Course: {c.course_name} ({c.course_code or c.class_name}), "
            f"Faculty: {c.teacher.username}, Progress: {pct}% "
            f"({c.get_completed_topics_count()}/{c.get_total_topics()} topics)"
        )
        for u in c.units.all():
            topics = [f"{t.topic_name} [{'Done' if t.is_completed else 'Pending'}]" for t in u.topics.all()]
            if topics:
                lines.append(f"  Unit '{u.unit_name}': {', '.join(topics)}")
        res_list = [r.title for r in c.resources.all()[:5]]
        if res_list:
            lines.append(f"  Uploaded Materials: {', '.join(res_list)}")

    if user.is_student_role:
        results = QuizResult.objects.filter(student=user).select_related('quiz__course').order_by('-uploaded_at')[:5]
        if results:
            lines.append("Recent Quiz Scores:")
            for r in results:
                lines.append(f"  - {r.quiz.course.course_name} / {r.quiz.title}: {r.marks_obtained}/{r.quiz.max_marks}")

    return "\n".join(lines)


def _infer_topic(question, previous_topic):
    q_clean = question.strip()
    follow_up_cues = (
        'example', 'more', '5 marks', '2 marks', '10 marks', 'detail',
        'summarize', 'explain it', 'that', 'this', 'quiz me', 'why', 'how',
    )
    lower = q_clean.lower()
    if previous_topic and (len(q_clean.split()) <= 6 or any(cue in lower for cue in follow_up_cues)):
        return previous_topic
    return q_clean[:120]


def _build_fallback_quiz(topic_label, courses, difficulty='medium'):
    """Build structured interactive quiz questions grounded in real course topics when LLM is unavailable."""
    topics = []
    for c in courses:
        for u in c.units.all():
            for t in u.topics.all():
                topics.append((c.course_name, u.unit_name, t))

    questions = []
    if topics:
        for idx, (cname, uname, t) in enumerate(topics[:3], start=1):
            questions.append({
                'id': idx,
                'type': 'mcq',
                'question': f"[{cname}] Which unit covers the topic '{t.topic_name}'?",
                'options': [uname, 'Database Administration', 'Compiler Design', 'Hardware Architecture']
                if uname not in ('Database Administration', 'Compiler Design', 'Hardware Architecture')
                else [uname, 'General Computing', 'Network Security', 'Cloud Storage'],
                'correct_answer': uname,
                'explanation': f"'{t.topic_name}' is part of '{uname}' in {cname}.",
            })
    else:
        questions = [
            {
                'id': 1,
                'type': 'mcq',
                'question': f"Which approach best helps master '{topic_label}'?",
                'options': [
                    'Understanding core definitions, examples, and practicing problems',
                    'Memorizing without understanding examples',
                    'Skipping foundational concepts',
                    'Avoiding revision completely',
                ],
                'correct_answer': 'Understanding core definitions, examples, and practicing problems',
                'explanation': 'Active recall with definitions, examples, and problem-solving builds lasting mastery.',
            },
            {
                'id': 2,
                'type': 'true_false',
                'question': f"True or False: Reviewing key concepts and practicing questions improves retention for {topic_label}.",
                'options': ['True', 'False'],
                'correct_answer': 'True',
                'explanation': 'Active testing and spaced revision significantly improve long-term retention.',
            },
        ]

    return {
        'intro': f"Practice Quiz on **{topic_label}** (Difficulty: {difficulty.capitalize()}). Attempt each question and submit to see your score and explanations.",
        'questions': questions,
    }


def _build_fallback_response(user, question, mode, courses, current_topic, doc_title='', doc_text='', difficulty='medium'):
    """Graceful, mode-aware academic fallback when GEMINI_API_KEY is unset or provider is unavailable."""
    topic_label = current_topic or question
    words = {w.lower().strip(".,?!:;()[]\"'") for w in topic_label.split() if len(w) > 2}

    matched_topics = []
    for c in courses:
        for u in c.units.all():
            for t in u.topics.all():
                if any(w in t.topic_name.lower() or w in u.unit_name.lower() for w in words):
                    matched_topics.append((c.course_name, u.unit_name, t))

    course_ids = [c.id for c in courses]
    logs = DailyProgress.objects.filter(topic__unit__course_id__in=course_ids).select_related('topic__unit__course').order_by('-date')[:20]
    matched_notes = [l for l in logs if any(w in f"{l.topic.topic_name} {l.notes or ''}".lower() for w in words)]

    if mode == 'quiz':
        quiz_data = _build_fallback_quiz(topic_label, courses, difficulty=difficulty)
        return quiz_data['intro'], {'quiz_data': quiz_data}

    if mode == 'study_planner':
        lines = ["### Personalized Study Plan\nBased on your current LMS courses:"]
        for c in courses:
            pending = [t.topic_name for u in c.units.all() for t in u.topics.all() if not t.is_completed]
            pct = c.get_completion_percentage()
            lines.append(f"- **{c.course_name}** ({pct}% complete): Focus on {', '.join(pending[:3]) or 'Revision & practice'}")
        lines.append("\n### Recommended Daily Block\n- **45 min**: Core concept review\n- **10 min**: Short break\n- **35 min**: Practice problems / past questions\n- **20 min**: Flashcard & summary revision")
        return "\n".join(lines), {}

    if doc_text:
        snippet = doc_text[:1200].strip()
        return (
            f"### Extracted Content from **{doc_title or 'Uploaded Document'}**\n\n"
            f"{snippet}\n\n"
            "### Key Study Takeaway\n"
            "Review the highlighted definitions above and test yourself using **Quiz Mode**. "
            "*(Note: Configure `GEMINI_API_KEY` on the server for full AI-synthesized explanations.)*"
        ), {'source_document': doc_title}

    parts = []
    if mode == 'exam_prep':
        parts.append(f"### Exam-Oriented Answer: {topic_label}\n")
        parts.append("**Definition:** State the formal definition clearly in 2–3 lines.")
        parts.append("**Key Points:**\n- Core principle and architecture\n- Practical example or diagram\n- Advantages and limitations")
    elif mode == 'notes_summarizer':
        parts.append(f"### Revision Notes: {topic_label}\n- **Core Concept:** Focus on the main mechanism and purpose.\n- **Key Terms:** Identify definitions and real-world applications.")
    elif mode == 'assignment':
        parts.append(f"### Assignment Guide: {topic_label}\n1. **Understand the Prompt:** Break down required deliverables.\n2. **Outline:** Introduction → Core Analysis → Example → Conclusion.\n3. **Verify:** Check against your course rubric.")
    elif mode == 'flashcards':
        parts.append(
            f"### Revision Flashcards: {topic_label}\n"
            f"**Card 1**\n- **Q:** What is the core definition of {topic_label}?\n- **A:** Summarize its main purpose and key mechanism.\n\n"
            f"**Card 2**\n- **Q:** Give one practical example or use case of {topic_label}.\n- **A:** Connect the concept to a syllabus topic or real-world scenario."
        )
    else:
        parts.append(f"### Academic Overview: {topic_label}\n")

    if matched_topics:
        parts.append("\n### Matched Syllabus Topics in Your Courses")
        for cname, uname, t in matched_topics[:5]:
            parts.append(f"- **{cname}** › {uname} › {t.topic_name} ({'Completed' if t.is_completed else 'Pending'})")
    if matched_notes:
        parts.append("\n### Faculty Lecture Notes")
        for l in matched_notes[:3]:
            parts.append(f"- **{l.topic.topic_name}** ({l.date}): {l.notes or 'Covered in lecture'}")

    if not matched_topics and not matched_notes:
        cnames = ', '.join(c.course_name for c in courses) or 'your enrolled courses'
        parts.append(f"\nGrounded in LMS courses ({cnames}). Configure `GEMINI_API_KEY` in server environment variables for full generative AI tutoring, or use **Ask Faculty** for instructor help.")

    return "\n".join(parts), {}


def _parse_quiz_json(raw_text):
    cleaned = raw_text.strip()
    match = re.search(r'\{.*\}', cleaned, re.DOTALL)
    if not match:
        return None
    try:
        parsed = json.loads(match.group(0))
        if isinstance(parsed, dict) and isinstance(parsed.get('questions'), list) and parsed['questions']:
            return parsed
    except json.JSONDecodeError:
        return None
    return None


def generate_ai_reply(
    *,
    user,
    conversation,
    question,
    mode='learn',
    courses=None,
    doc_title='',
    doc_text='',
    difficulty='medium',
):
    """Generate a context-aware academic assistant reply and return (content, metadata, provider_mode)."""
    if mode not in VALID_MODES:
        mode = 'learn'

    courses = list(courses if courses is not None else get_accessible_courses(user))
    current_topic = _infer_topic(question, conversation.current_topic)

    # Check if course materials have relevant text when no explicit document was uploaded
    if not doc_text:
        matched_res_title, matched_res_text = extract_course_material_excerpt(courses, question)
        if matched_res_text:
            doc_title = matched_res_title
            doc_text = matched_res_text

    lms_context = build_lms_context(user, courses)
    recent_msgs = list(conversation.messages.order_by('-created_at', '-id')[:MAX_HISTORY_WINDOW])
    recent_msgs.reverse()

    history_lines = []
    for m in recent_msgs:
        label = 'Student' if m.role == 'user' else 'Tutor'
        history_lines.append(f"{label}: {m.content[:600]}")

    system_prompt = (
        "You are an intelligent, honest AI Academic Assistant inside an LMS.\n"
        "- Give accurate, easy-to-understand academic answers with clear examples.\n"
        "- Explain difficult concepts step by step without unnecessarily lengthy filler.\n"
        "- Never invent course details, student marks, enrolled courses, or exam dates not present in Verified LMS Context.\n"
        "- Ask for clarification if a student's question is ambiguous.\n"
        "- Clearly distinguish verified LMS information from general academic knowledge.\n"
        "- Use Markdown headings, bullet points, numbered steps, formulas, and fenced code blocks where helpful.\n"
        f"{MODE_INSTRUCTIONS.get(mode, MODE_INSTRUCTIONS['learn'])}"
    )
    if mode == 'quiz':
        system_prompt += f"\nRequested Quiz Difficulty: {difficulty}."

    context_sections = [
        system_prompt,
        f"Current Topic Context: {current_topic}",
        f"Verified LMS Context:\n{lms_context}",
    ]
    if doc_text:
        context_sections.append(f"Extracted Document Content ({doc_title}):\n{doc_text}")
    system_message = "\n\n".join(context_sections)

    chat_messages = [{'role': 'system', 'content': system_message}]
    for m in recent_msgs:
        chat_messages.append({
            'role': 'user' if m.role == 'user' else 'assistant',
            'content': m.content[:1200],
        })
    chat_messages.append({'role': 'user', 'content': question})

    provider_notice = ''
    groq_api_key = os.getenv('GROQ_API_KEY', '').strip()
    groq_model = os.getenv('GROQ_MODEL', 'openai/gpt-oss-20b').strip() or 'openai/gpt-oss-20b'

    if groq_api_key:
        try:
            from groq import (
                APIConnectionError,
                APIStatusError,
                APITimeoutError,
                AuthenticationError,
                Groq,
                RateLimitError,
            )

            client = Groq(api_key=groq_api_key, timeout=30.0)
            completion = client.chat.completions.create(
                model=groq_model,
                messages=chat_messages,
                temperature=0.4,
                max_tokens=2048,
            )
            raw_text = (completion.choices[0].message.content or '').strip() if completion.choices else ''
            if raw_text:
                conversation.current_topic = current_topic
                conversation.mode = mode
                conversation.save(update_fields=['current_topic', 'mode', 'updated_at'])

                if mode == 'quiz':
                    quiz_data = _parse_quiz_json(raw_text)
                    if quiz_data:
                        meta = {'quiz_data': quiz_data}
                        if doc_title:
                            meta['source_document'] = doc_title
                        return quiz_data.get('intro', 'Here is your practice quiz:'), meta, 'groq'

                meta = {'source_document': doc_title} if doc_title else {}
                return raw_text, meta, 'groq'
            provider_notice = 'AI provider returned an empty response; showing LMS study fallback.'
        except AuthenticationError:
            provider_notice = 'AI provider authentication failed; please contact the administrator.'
        except RateLimitError:
            provider_notice = 'AI rate limit reached; showing LMS study fallback. Please retry shortly.'
        except APITimeoutError:
            provider_notice = 'AI request timed out; showing LMS study fallback.'
        except APIConnectionError:
            provider_notice = 'Unable to reach AI provider; showing LMS study fallback.'
        except APIStatusError:
            provider_notice = 'AI provider returned an unexpected error; showing LMS study fallback.'
        except Exception:
            provider_notice = 'AI service is temporarily unavailable; showing LMS study fallback.'

    # Optional secondary provider fallback if GEMINI_API_KEY is configured
    gemini_api_key = os.getenv('GEMINI_API_KEY', '').strip()
    gemini_model = os.getenv('AI_MODEL', 'gemini-2.5-flash').strip() or 'gemini-2.5-flash'
    if gemini_api_key:
        try:
            from google import genai
            prompt_sections = [system_message]
            if history_lines:
                prompt_sections.append("Recent Conversation:\n" + "\n".join(history_lines))
            prompt_sections.append(f"Current User Message: {question}")
            client = genai.Client(api_key=gemini_api_key)
            response = client.models.generate_content(model=gemini_model, contents="\n\n".join(prompt_sections))
            raw_text = (getattr(response, 'text', '') or '').strip()
            if raw_text:
                conversation.current_topic = current_topic
                conversation.mode = mode
                conversation.save(update_fields=['current_topic', 'mode', 'updated_at'])

                if mode == 'quiz':
                    quiz_data = _parse_quiz_json(raw_text)
                    if quiz_data:
                        meta = {'quiz_data': quiz_data}
                        if doc_title:
                            meta['source_document'] = doc_title
                        return quiz_data.get('intro', 'Here is your practice quiz:'), meta, 'gemini'
                meta = {'source_document': doc_title} if doc_title else {}
                return raw_text, meta, 'gemini'
        except Exception:
            pass

    # Graceful fallback when provider key is not configured or provider errors/times out
    conversation.current_topic = current_topic
    conversation.mode = mode
    conversation.save(update_fields=['current_topic', 'mode', 'updated_at'])

    content, meta = _build_fallback_response(
        user=user,
        question=question,
        mode=mode,
        courses=courses,
        current_topic=current_topic,
        doc_title=doc_title,
        doc_text=doc_text,
        difficulty=difficulty,
    )
    if provider_notice:
        meta['provider_notice'] = provider_notice
    return content, meta, 'syllabus_assistant'


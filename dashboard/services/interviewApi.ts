/**
 * API Service for AI Technical Interviewer.
 * Connects to the FastAPI backend running at http://127.0.0.1:8000.
 */

export const API_BASE = process.env.NEXT_PUBLIC_INTERVIEW_API_BASE ?? "http://127.0.0.1:8000";

export interface QuestionPayload {
  question_number: number;
  question: string;
  difficulty: string;
  topic?: string;
  subtopic?: string;
  question_type?: string;
}

export interface InterviewStartResponse {
  interview_id: number;
  greeting: string;
  question_number: number;
  question: string;
  difficulty: string;
  status: string;
  topic?: string;
  subtopic?: string;
  question_type?: string;
}

export interface InterviewAnswerResponse {
  interview_id: number;
  status: string;
  question_number: number;
  score: number;
  evaluation: string;
  next_question: QuestionPayload | null;
  assessment_available: boolean;
  answered_question?: boolean | null;
  answer_relevance?: string;
  topic?: string;
  subtopic?: string;
  strengths?: string[];
  weaknesses?: string[];
  missing_concepts?: string[];
  next_focus?: string;
  interviewer_acknowledgement?: string;
  next_selection_reason?: string;
}

export interface InterviewAssessmentResponse {
  id: number;
  interview_id: number;
  overall_score: number | null;
  technical_level: string;
  recommendation: string;
  strongest_topics: string | string[];
  weakest_topics: string | string[];
  key_strengths: string | string[];
  key_weaknesses: string | string[];
  strengths: string;
  weaknesses: string;
  technical_summary: string;
  improvement_plan: string | string[];
  created_at: string;
}

export interface InterviewTurn {
  id: number;
  question_number: number;
  question: string;
  candidate_answer: string;
  difficulty: string;
  topic?: string;
  subtopic?: string;
  score: number | null;
  evaluation: string;
}

export interface InterviewStateResponse {
  id: number;
  candidate_name: string;
  status: string;
  current_question_number: number;
  max_questions: number;
  current_difficulty: string;
  started_at: string | null;
  completed_at: string | null;
  current_question: QuestionPayload | null;
  turns: InterviewTurn[];
}

/**
 * Checks if the backend is healthy and reachable.
 */
export async function checkHealth(): Promise<boolean> {
  try {
    const res = await fetch(`${API_BASE}/health`, { method: "GET", cache: "no-store" });
    if (!res.ok) return false;
    const data = await res.json();
    return data.status === "ok";
  } catch {
    return false;
  }
}

/**
 * Starts a new technical interview session.
 */
export async function startInterview(candidateName: string, maxQuestions: number = 5): Promise<InterviewStartResponse> {
  const res = await fetch(`${API_BASE}/api/interview/start`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ candidate_name: candidateName, max_questions: maxQuestions }),
  });
  if (!res.ok) {
    const text = await res.text();
    throw new Error(text || `Failed to start interview: status ${res.status}`);
  }
  return res.json();
}

/**
 * Submits the candidate's answer for the current question.
 */
export async function submitAnswer(interviewId: number, answerText: string): Promise<InterviewAnswerResponse> {
  const res = await fetch(`${API_BASE}/api/interview/${interviewId}/answer`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ answer: answerText }),
  });
  if (!res.ok) {
    const text = await res.text();
    throw new Error(text || `Failed to submit answer: status ${res.status}`);
  }
  return res.json();
}

/**
 * Fetches the complete assessment after interview completes.
 */
export async function getAssessment(interviewId: number): Promise<InterviewAssessmentResponse> {
  const res = await fetch(`${API_BASE}/api/interview/${interviewId}/assessment`, {
    method: "GET",
    cache: "no-store",
  });
  if (!res.ok) {
    const text = await res.text();
    throw new Error(text || `Failed to fetch assessment: status ${res.status}`);
  }
  return res.json();
}

/**
 * Fetches the current interview state.
 */
export async function getInterviewState(interviewId: number): Promise<InterviewStateResponse> {
  const res = await fetch(`${API_BASE}/api/interview/${interviewId}`, {
    method: "GET",
    cache: "no-store",
  });
  if (!res.ok) {
    const text = await res.text();
    throw new Error(text || `Failed to fetch state: status ${res.status}`);
  }
  return res.json();
}

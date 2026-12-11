export interface Evidence { text: string; source: string; verification: string }
export interface Skill { id: string; name: string; status: string; evidence: Evidence[] }
export interface Preference { locations: string[]; remote: boolean; hours_per_week: number; weights: Record<string, number> }
export interface Profile { name: string; headline: string; location: string; summary: string; experience_years: number; education: string[]; experience: string[]; projects: string[]; certifications: string[]; target_roles: string[]; skills: Skill[]; preferences: Preference }
export interface User { id: string; name: string; email: string }
export interface Match { score: number; components: Record<string, { score: number | null; weight: number; explanation: string }>; skills: { name: string; required: boolean; status: string; evidence: Evidence[] }[]; matched: string[]; missing: string[]; next_steps: string[]; note: string; comparison: { exact_keyword_coverage: number; ontology_coverage: number; text_similarity: number; method: string } }
export interface Job { id: string; title: string; company: string; location: string; job_type: string; description: string; source: string; url: string; saved: boolean; min_experience: number; match: Match | null; requirements: { name: string; required: boolean }[] }
export interface Run { id: string; trigger: string; status: string; created_at: string; events: { agent: string; status: string; time: string; summary: unknown }[]; error: string | null }
export interface Gap { id: string; name: string; job_id: string; job_title: string; company: string; status: string; priority: string; recommendation: string }
export interface Readiness { score: number; profile_completion: number; components: { name: string; score: number; explanation: string }[]; note: string }
export interface Application { id: string; job_id: string; job: Job; resume_version_id: string | null; status: string; notes: string; interview_at: string | null; follow_up_at: string | null; materials: Record<string, string>; events: { id: string; text: string; created_at: string }[] }
export interface Overview { readiness: Readiness; counts: Record<string, number>; learning: { total: number; completed: number }; recommendations: Job[]; gaps: Gap[]; applications: Application[]; activity: Run[]; notifications: { id: string; message: string }[] }
export interface Resume { id: string; filename: string; text: string; created_at: string; analysis: { quality?: number; skills?: Skill[]; checks?: Record<string, boolean>; suggestions?: string[]; note?: string; inference?: { mode: string } } }
export interface ResumeVersion { id: string; content: string; suggestions: string[]; created_at: string }
export interface Module { id: string; week: number; skill: string; objective: string; prerequisites: string[]; resources: { title: string; url: string; specific: boolean }[]; exercise: string; hours: number; criteria: string; quiz: { question: string }; progress: { completed: boolean; evidence: string; assessment: { reflection: string } } | null }
export interface Roadmap { id: string; title: string; modules: Module[] }
export interface Rubric { score: number; dimensions: Record<string, number>; method: string; disclaimer: string; concepts_to_review: string[] }
export interface Question { id: string; question: string; skill: string; answer: { answer: string } | null; feedback: { rubric: Rubric; feedback: string } | null }
export interface Interview { id: string; role: string; category: string; difficulty: string; status: string; created_at: string; questions?: Question[]; evaluation: { score?: number; dimensions?: Record<string, number>; review_skills?: string[]; note?: string } }

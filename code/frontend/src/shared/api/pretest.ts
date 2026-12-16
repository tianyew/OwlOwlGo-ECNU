import { request, type QuizResult, type SavedProgress } from './learning';

export type PretestAnswer = number | string | null;

export interface HskDiagnosis {
  placement?: { headline: string; basis: string; writing_focus: string | null };
  summary: string;
  priority: string;
  tasks: {
    code: string;
    level: number;
    skill: 'reading' | 'writing';
    title: string;
    numbers: number[];
    answered: number;
    correct: number | null;
    observation: string | null;
    practice: string | null;
  }[];
}

export interface PretestQuestion {
  id: string;
  skill: 'reading' | 'writing';
  level: number;
  kind: 'choice' | 'fill' | 'open';
  material: string;
  prompt: string;
  prompt_en?: string;
  options?: string[];
  max_length?: number;
}

export interface PretestReport {
  id: string;
  created_at: string;
  version: string;
  standard: string;
  scope: string;
  scoring_version: string;
  reading_min_fraction: [number, number];
  reading: { level: number; bands: { level: number; correct: number; total: number }[] };
  writing: { basic_correct: number; basic_total: number; open_submitted: number };
  advice: string[];
  diagnosis?: HskDiagnosis;
  items: (PretestQuestion & {
    response: PretestAnswer;
    outcome: 'correct' | 'incorrect' | 'review' | 'skipped';
    explanation?: string;
    answer?: number;
    accepted?: string[];
    criteria?: string[];
    sample?: string;
    reference: string;
  })[];
  feedback: {
    version: string;
    items: {
      question_id: string;
      checks: { criterion_id?: string; met: boolean; quote: string }[];
      suggestion: string;
    }[];
  } | null;
}

export interface PretestAttempt {
  id: string;
  revision: number;
  current: number;
  answers: Record<string, PretestAnswer>;
  version: string;
  standard: string;
  scope: string;
  questions: PretestQuestion[];
  result: PretestReport | null;
}

export interface PretestSummary {
  id: string;
  answered: number;
  total: number;
  completed: boolean;
  reading_level: number | null;
}

interface HistoryEntry {
  id: string;
  created_at: string | null;
  scope: string;
  version: string;
}

export interface HistoryReport { result: PretestReport | null; legacy: QuizResult | null }

const attemptPath = (id: string) => `pretest/attempts/${encodeURIComponent(id)}`;
const reportPath = (id: string) => `pretest/history/${encodeURIComponent(id)}`;

export const pretestApi = {
  current: () => request<{ attempt: PretestAttempt | null; progress: SavedProgress; scope: string; total: number }>('pretest/current'),
  start: () => request<PretestAttempt>('pretest/current', 'POST'),
  draft: (id: string, revision: number, current: number, answers: Record<string, PretestAnswer>) =>
    request<PretestAttempt>(`${attemptPath(id)}/draft`, 'PUT', { revision, current, answers }),
  submit: (id: string, revision: number) =>
    request<{ attempt: PretestAttempt; progress: SavedProgress }>(`${attemptPath(id)}/submit`, 'POST', { revision }),
  history: () => request<HistoryEntry[]>('pretest/history'),
  report: (id: string) => request<HistoryReport>(reportPath(id)),
  feedback: (id: string) => request<PretestReport>(`${reportPath(id)}/feedback`, 'POST'),
  diagnose: (id: string) => request<HskDiagnosis>(`${reportPath(id)}/diagnosis`, 'POST'),
};

export function readingLabel(level: number | null) {
  return level ? `阅读达到${'一二三四'[level - 1]}级参考任务` : '一级阅读证据暂不足';
}

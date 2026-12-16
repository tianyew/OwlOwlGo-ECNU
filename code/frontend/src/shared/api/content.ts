import { AuthError } from './auth';

async function parse(response: Response) {
  const result = await response.json().catch(() => null);
  if (!response.ok) {
    throw new AuthError(typeof result?.detail === 'string' ? result.detail : '题库服务暂不可用，请重试。', response.status);
  }
  return result;
}

function get(path: string) {
  return fetch(`${import.meta.env.BASE_URL}api/v1/content/${path}`, { credentials: 'same-origin' }).then(parse);
}

function send(path: string, method: string, body?: object) {
  return fetch(`${import.meta.env.BASE_URL}api/v1/content/${path}`, {
    method,
    credentials: 'same-origin',
    headers: body ? { 'Content-Type': 'application/json' } : undefined,
    body: body ? JSON.stringify(body) : undefined,
  }).then(parse);
}

export interface ImportSummary {
  id: string;
  status: string;
  total: number;
  importable: number;
  error_count: number;
  duplicate_count: number;
  missing_material: number;
  pending_review?: number;
  can_confirm: boolean;
  duplicate_of?: string;
}

export interface BankQuestion {
  id: string;
  version: number;
  prompt: string;
  options?: string[];
  answer?: number;
  explanation?: string;
  review_status: string;
  published: boolean;
  standard_id?: string;
  level?: string;
  skill?: string;
  question_type?: string;
  syllabus_reference?: string;
  knowledge_points?: string;
  topic_ids?: string[];
  unit_ids?: string[];
  source_kind?: string;
  batch_id?: string;
  disable_reason?: string;
}

export const contentApi = {
  access: async () => {
    const response = await fetch(`${import.meta.env.BASE_URL}api/v1/content/access`, { credentials: 'same-origin' });
    return parse(response) as Promise<{ can_import: boolean; can_manage?: boolean }>;
  },
  templateUrl: `${import.meta.env.BASE_URL}api/v1/content/question-template`,
  importQuestions: async (file: File, requestId: string, zip?: File) => {
    const body = new FormData();
    body.append('request_id', requestId);
    body.append('questions', file);
    if (zip) body.append('materials', zip);
    const response = await fetch(`${import.meta.env.BASE_URL}api/v1/content/imports`, { method: 'POST', credentials: 'same-origin', body });
    return parse(response) as Promise<ImportSummary>;
  },
  listImports: () => get('imports') as Promise<{ items: ImportSummary[] }>,
  getImport: async (id: string) => {
    const response = await fetch(`${import.meta.env.BASE_URL}api/v1/content/imports/${encodeURIComponent(id)}`, { credentials: 'same-origin' });
    return parse(response);
  },
  errors: async (id: string) => {
    const response = await fetch(`${import.meta.env.BASE_URL}api/v1/content/imports/${encodeURIComponent(id)}/errors`, { credentials: 'same-origin' });
    return parse(response) as Promise<{ issues: { row: number; field: string; message: string }[] }>;
  },
  confirm: async (id: string) => {
    const response = await fetch(`${import.meta.env.BASE_URL}api/v1/content/imports/${encodeURIComponent(id)}/confirm`, {
      method: 'POST', credentials: 'same-origin',
    });
    return parse(response) as Promise<{ id: string; status: string; imported_count: number; published: boolean }>;
  },
  listQuestions: (query: Record<string, string>) => {
    const params = new URLSearchParams(query);
    return get(`questions?${params.toString()}`) as Promise<{ items: BankQuestion[]; total: number }>;
  },
  review: (id: string, action: 'approve' | 'return', expected_version: number, comment = '') =>
    send(`questions/${encodeURIComponent(id)}/review`, 'POST', { action, expected_version, comment }),
  publish: (id: string, expected_version: number) =>
    send(`questions/${encodeURIComponent(id)}/publish`, 'POST', { expected_version }),
  disable: (id: string, reason: string) =>
    send(`questions/${encodeURIComponent(id)}/disable`, 'POST', { reason }),
  patchQuestion: (id: string, expected_version: number, question: Record<string, unknown>) =>
    send(`questions/${encodeURIComponent(id)}`, 'PATCH', { expected_version, question }),
  submitReview: (id: string, expected_version: number, requestId: string) =>
    send(`questions/${encodeURIComponent(id)}/submit-review`, 'POST', { expected_version, request_id: requestId }),
  discard: (id: string) => send(`questions/${encodeURIComponent(id)}`, 'DELETE'),
  coverage: () => get('coverage'),
  generate: (body: Record<string, unknown>) => send('question-generations', 'POST', body),
  getGeneration: (id: string) => get(`question-generations/${encodeURIComponent(id)}`),
  listUnits: () => get('units') as Promise<{ items: { unit_id: string; title: string; topic_id: string; review_status: string; duration_minutes: number }[] }>,
  updateUnit: (unitId: string, review_status: 'pending' | 'approved' | 'disabled') =>
    send(`units/${encodeURIComponent(unitId)}`, 'PATCH', { review_status }),
};

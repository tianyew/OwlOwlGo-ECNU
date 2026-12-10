// @vitest-environment happy-dom
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { createApp, h, reactive, type App } from 'vue';
import StudyCompanion from '../src/features/companion/StudyCompanion.vue';
import LearningJourney from '../src/features/assessment/LearningJourney.vue';
import type { CompanionContext } from '../src/features/companion/demo';
import { companionApi, type AssistantFeedback, type AssistantSession, type PracticeEventBody } from '../src/shared/api/companion';
import { learningApi } from '../src/shared/api/learning';
import { AuthError } from '../src/shared/api/auth';
import { click, installLearning, settle, topics, withAssessment } from './learning-fixtures';

let app: App;
let host: HTMLDivElement;
let model: { context: CompanionContext };
let stored: AssistantSession | null;
const clone = <T,>(value: T): T => JSON.parse(JSON.stringify(value)) as T;
function contextFixture(): CompanionContext {
  return { key: 'travel-lesson', scene: 'lesson', label: '旅游出行 · 礼貌问路与方位', signedIn: true,
    unitId: 'travel-0', contentVersion: 1, formal: false, lesson: topics[0].units[0], mistakes: [] };
}
function sessionFixture(): AssistantSession {
  return { session_id: 'session-one', unit_id: 'travel-0', content_version: 1, revision: 0,
    status: 'active', current_question_id: 'sample-one', updated_at: '2026-12-02T00:00:00Z',
    sample: true, source: 'assistant-sample-v1', lesson: { title: '礼貌问路', goal: '询问地点' },
    questions: [{ id: 'sample-one', version: 1, prompt: '如何礼貌问路？', options: ['表达一', '表达二'], knowledge_points: ['礼貌问路'] }],
    question_states: { 'sample-one': { attempt_count: 0, wrong_streak: 0, hint_level: 0,
      last_is_correct: null, selected_index: null, last_feedback: null } },
    events: [], pending_event: null, invitation: null };
}
function result(body: PracticeEventBody, source: 'ai' | 'template' = 'ai') {
  const session = clone(stored!);
  const state = session.question_states[body.question_id];
  if (body.action === 'answer') { state.attempt_count++; state.selected_index = body.selected_index!; state.last_is_correct = false; state.wrong_streak++; state.hint_level = Math.max(1, state.hint_level); }
  const feedback = ['answer', 'pause', 'select_question'].includes(body.action) ? null : {
    text: '结合本课内容，先辨认句子的交流目的。', level: body.action === 'explain' ? 4 : body.action === 'hint' ? Math.max(2, Math.min(3, state.hint_level + 1)) : state.hint_level,
    source, reason: source === 'ai' ? 'generated' : 'timeout', model: source === 'ai' ? 'test-model' : null,
    prompt_version: 'v1', policy_version: 'v1', template_version: source === 'template' ? 'sample-v1' : null, content_kind: body.action,
  };
  if (feedback) { state.hint_level = feedback.level; state.last_feedback = feedback; }
  if (body.action === 'pause') session.status = 'paused';
  session.events.push({ ...body, status: 'succeeded', feedback, created_at: session.updated_at });
  session.revision++; stored = session;
  return { event_id: body.event_id, session: clone(session), feedback, pending: false };
}
function panel() { return document.body.querySelector('.study-companion') as HTMLElement; }
function ragResult(body: PracticeEventBody, status: 'used' | 'empty' | 'unavailable') {
  const value = result(body);
  const feedback: AssistantFeedback = { ...value.feedback!, retrieval: {
    status, reason: null, sources: status !== 'used' ? [] : [{
      chunk_id: 'teaching:v1:0', document_id: 'teaching', title: '礼貌问路教学资料',
      source: '团队课程资料', license: '项目内使用', content_version: 1, score: 0.9,
    }],
  } };
  value.session.events.at(-1)!.feedback = feedback;
  value.session.question_states[body.question_id].last_feedback = feedback;
  stored = value.session;
  return { ...value, feedback };
}
function dialog() { return panel().querySelector('[role="dialog"]') as HTMLElement; }
function editor() { return panel().querySelector('textarea') as HTMLTextAreaElement; }
async function mount(context = contextFixture()) {
  model = reactive({ context });
  app = createApp({ render: () => h(StudyCompanion, { context: model.context }) });
  app.mount(host); await settle();
}
async function open() { await click(panel(), 'AI 伴学'); }
async function type(value: string) { editor().value = value; editor().dispatchEvent(new Event('input', { bubbles: true })); await settle(); }
beforeEach(() => {
  stored = null; host = document.createElement('div'); document.body.appendChild(host);
  vi.spyOn(companionApi, 'current').mockImplementation(async () => ({ session: clone(stored) }));
  vi.spyOn(companionApi, 'read').mockImplementation(async () => clone(stored!));
  vi.spyOn(companionApi, 'start').mockImplementation(async () => {
    stored ??= sessionFixture(); stored.status = 'active'; return clone(stored);
  });
  vi.spyOn(companionApi, 'preferences').mockResolvedValue({ version: 0, proactive_hints: false });
  vi.spyOn(companionApi, 'savePreferences').mockImplementation(async body => ({ ...body, version: body.version + 1 }));
  vi.spyOn(companionApi, 'event').mockImplementation(async (_, body) => result(body));
});
afterEach(() => { app?.unmount(); host.remove(); vi.restoreAllMocks(); vi.unstubAllGlobals(); });

it('opens on request, restores without generation, and restores focus on Escape', async () => {
  await mount(); expect(dialog()).toBeNull(); await open();
  expect(dialog().textContent).toContain('不计正式成绩');
  expect(companionApi.current).toHaveBeenCalledOnce();
  expect(companionApi.start).not.toHaveBeenCalled(); expect(companionApi.event).not.toHaveBeenCalled();
  expect(document.activeElement).toBe(editor());
  editor().dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true })); await settle();
  expect(dialog()).toBeNull(); expect(document.activeElement).toBe(panel().querySelector('.companion-launcher'));
});

it('requests lesson teaching and labels AI and fallback responses', async () => {
  await mount(); await open(); await click(dialog(), '讲讲本课句型');
  expect(companionApi.start).toHaveBeenCalledOnce();
  expect(vi.mocked(companionApi.event).mock.calls[0][1]).toMatchObject({ action: 'chat', message: '请结合本课内容讲讲核心句型。' });
  expect(dialog().textContent).toContain('AI 生成');
  vi.mocked(companionApi.event).mockImplementationOnce(async (_, body) => result(body, 'template'));
  await click(dialog(), '换个例句');
  expect(dialog().querySelector('.companion-message-assistant:last-child')?.textContent).toContain('备用提示');
  expect(dialog().textContent).not.toContain('交互示例');
});

it('displays saved RAG citations and restores them without another generation', async () => {
  vi.mocked(companionApi.event).mockImplementation(async (_, body) => ragResult(body, 'used'));
  await mount(); await open(); await click(dialog(), '讲讲本课句型');
  expect(dialog().textContent).toContain('参考资料 · 1 条');
  expect(dialog().textContent).toContain('礼貌问路教学资料');
  expect(dialog().textContent).toContain('团队课程资料 · 第 1 版');
  expect(dialog().querySelector('.companion-sources')?.tagName).toBe('DETAILS');
  (dialog().querySelector('[aria-label="收起 AI 伴学"]') as HTMLButtonElement).click();
  await settle(); await open();
  expect(dialog().textContent).toContain('礼貌问路教学资料');
  expect(companionApi.event).toHaveBeenCalledOnce();
});

it.each(['empty', 'unavailable'] as const)('distinguishes RAG %s from cited teaching', async status => {
  vi.mocked(companionApi.event).mockImplementation(async (_, body) => ragResult(body, status));
  await mount(); await open(); await click(dialog(), '讲讲本课句型');
  expect(dialog().textContent).toContain(status === 'empty' ? '知识库暂无匹配资料' : '知识库暂不可用');
  expect(dialog().querySelector('.companion-sources')).toBeNull();
  expect(dialog().textContent).toContain('结合本课内容');
});

it('runs ungraded practice and requires an explicit complete-explanation action', async () => {
  await mount(); await open(); await click(dialog(), '独立练习');
  const radio = dialog().querySelector('input[type="radio"]') as HTMLInputElement;
  radio.checked = true; radio.dispatchEvent(new Event('change', { bubbles: true })); await settle();
  await click(dialog(), '确认选择'); expect(dialog().textContent).toContain('这次还不正确');
  await click(dialog(), '给我提示'); expect(dialog().textContent).toContain('帮助级别 2');
  await click(dialog(), '再提示'); expect(dialog().textContent).toContain('帮助级别 3');
  await click(dialog(), '完整讲解'); expect(dialog().textContent).toContain('帮助级别 4');
  expect(vi.mocked(companionApi.event).mock.calls.at(-1)![1].action).toBe('explain');
  await click(dialog(), '保存并返回'); expect(dialog().querySelector('.companion-practice')).toBeNull();
});

it('preserves input and retries the same event after an unknown network result', async () => {
  await mount(); await open(); vi.mocked(companionApi.event).mockRejectedValueOnce(new Error('操作未确认'));
  await type('本课怎么使用礼貌表达？');
  dialog().querySelector('form')!.dispatchEvent(new Event('submit', { bubbles: true, cancelable: true })); await settle();
  expect(editor().value).toBe('本课怎么使用礼貌表达？');
  expect(dialog().querySelectorAll('.companion-message')).toHaveLength(0);
  const original = clone(vi.mocked(companionApi.event).mock.calls[0][1]);
  await click(dialog(), '重试原操作');
  expect(vi.mocked(companionApi.event).mock.calls[1][1]).toEqual(original);
  expect(editor().value).toBe(''); expect(dialog().querySelectorAll('.companion-message-assistant')).toHaveLength(1);
});

it('keeps the confirmed proactive preference when saving fails', async () => {
  await mount(); await open();
  vi.mocked(companionApi.savePreferences).mockRejectedValueOnce(new Error('设置保存失败'));
  const toggle = dialog().querySelector('input[type="checkbox"]') as HTMLInputElement;
  expect(toggle.checked).toBe(false);
  toggle.checked = true; toggle.dispatchEvent(new Event('change', { bubbles: true })); await settle();
  expect(toggle.checked).toBe(false); expect(dialog().textContent).toContain('设置保存失败');
  toggle.checked = true; toggle.dispatchEvent(new Event('change', { bubbles: true })); await settle();
  expect(toggle.checked).toBe(true);
});

it('drops a late reply when formal assessment begins on the same page', async () => {
  let resolve!: (value: ReturnType<typeof result>) => void;
  vi.mocked(companionApi.event).mockImplementationOnce(() => new Promise(done => { resolve = done; }));
  await mount(); await open(); await click(dialog(), '讲讲本课句型');
  const operation = vi.mocked(companionApi.event).mock.calls[0][1];
  model.context = { ...contextFixture(), formal: true }; await settle();
  resolve(result(operation)); await settle();
  expect(dialog().textContent).toContain('正式测验中暂不提供解题帮助');
  expect(dialog().querySelectorAll('.companion-message')).toHaveLength(0); expect(editor()).toBeNull();
});

it('does not call the assistant API for guests or formal tests', async () => {
  await mount({ ...contextFixture(), signedIn: false }); await open();
  expect(dialog().textContent).toContain('请先登录');
  model.context = { ...contextFixture(), scene: 'posttest', formal: true }; await settle();
  expect(dialog().textContent).toContain('正式测验中');
  expect(companionApi.current).not.toHaveBeenCalled(); expect(companionApi.event).not.toHaveBeenCalled();
});

it('respects Chinese composition and Shift+Enter and renders text safely', async () => {
  await mount(); await open(); await type('<img src=x onerror=alert(1)>');
  editor().dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter', isComposing: true, bubbles: true }));
  editor().dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter', shiftKey: true, bubbles: true })); await settle();
  expect(companionApi.event).not.toHaveBeenCalled();
  editor().dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter', bubbles: true, cancelable: true })); await settle();
  expect(dialog().querySelector('.companion-message-user')?.textContent).toContain('<img');
  expect(dialog().querySelector('img')).toBeNull();
});

it('restores saved replies after reopening without another model request', async () => {
  await mount(); await open(); await click(dialog(), '情境练习');
  (dialog().querySelector('[aria-label="收起 AI 伴学"]') as HTMLButtonElement).click(); await settle(); await open();
  expect(dialog().textContent).toContain('结合本课内容'); expect(companionApi.event).toHaveBeenCalledOnce();
});

it('leaves progress and formal grading untouched in the journey', async () => {
  const store = installLearning(); withAssessment(store.saved, 'travel'); store.saved.state.onboarding_complete = true;
  app = createApp(LearningJourney, { userId: 'assistant-tester' }); app.mount(host); await settle();
  await click(host, '继续学习');
  const before = JSON.stringify(store.saved); const saved = vi.mocked(learningApi.save).mock.calls.length;
  await open(); await click(dialog(), '换个例句');
  expect(JSON.stringify(store.saved)).toBe(before); expect(learningApi.save).toHaveBeenCalledTimes(saved);
  expect(learningApi.submit).not.toHaveBeenCalled();
});

it.each([0, 1])('allows course chat with an unanswered draft at page %s and blocks after an answer', async current => {
  const store = installLearning(); withAssessment(store.saved, 'travel'); store.saved.state.onboarding_complete = true;
  store.saved.state.drafts['unit-travel-0'] = { content_version: 1, current, answers: [] };
  app = createApp(LearningJourney, { userId: 'assistant-tester' }); app.mount(host); await settle();
  await click(host, '继续学习'); await open();
  expect(editor()).not.toBeNull();
  expect(dialog().textContent).not.toContain('正式测验中暂不提供解题帮助');
  await click(dialog(), '讲讲本课句型');
  expect(companionApi.event).toHaveBeenCalledOnce();
  (host.querySelector('.practice-question input[type="radio"]') as HTMLInputElement).click();
  await settle();
  expect(dialog().textContent).toContain('正式测验中暂不提供解题帮助');
  expect(editor()).toBeNull();
});

it('lets a learner continue after a confirmed generation failure without a fallback', async () => {
  await mount(); await open();
  vi.mocked(companionApi.event).mockImplementationOnce(async (_, body) => {
    stored!.events.push({ ...body, status: 'failed', feedback: null, created_at: stored!.updated_at });
    throw new AuthError('暂时无法生成', 503);
  });
  await click(dialog(), '讲讲本课句型');
  expect(dialog().textContent).toContain('暂时无法生成');
  await click(dialog(), '独立练习');
  const radio = dialog().querySelector('input[type="radio"]') as HTMLInputElement;
  radio.checked = true; radio.dispatchEvent(new Event('change', { bubbles: true })); await settle();
  await click(dialog(), '确认选择');
  expect(vi.mocked(companionApi.event).mock.calls.at(-1)![1].action).toBe('answer');
});

it('hides proactive invitations immediately when disabled and never generates automatically', async () => {
  stored = sessionFixture();
  stored.question_states['sample-one'].wrong_streak = 2;
  stored.question_states['sample-one'].hint_level = 1;
  await mount(); await open(); await click(dialog(), '独立练习');
  const toggle = dialog().querySelector('input[type="checkbox"]') as HTMLInputElement;
  toggle.checked = true; toggle.dispatchEvent(new Event('change', { bubbles: true })); await settle();
  expect(dialog().textContent).toContain('需要一点提示吗？');
  toggle.checked = false; toggle.dispatchEvent(new Event('change', { bubbles: true })); await settle();
  expect(dialog().textContent).not.toContain('需要一点提示吗？');
  expect(companionApi.event).not.toHaveBeenCalled();
});

it('recovers an interrupted event after remount and replays the original ID', async () => {
  stored = sessionFixture();
  const original: PracticeEventBody = { event_id: 'original-event', revision: 0,
    question_id: 'sample-one', action: 'hint' };
  stored.events.push({ ...original, status: 'failed', feedback: null, created_at: stored.updated_at });
  await mount(); await open();
  expect(companionApi.event).not.toHaveBeenCalled();
  await click(dialog(), '重试原操作');
  expect(vi.mocked(companionApi.event).mock.calls[0][1]).toEqual(original);
});

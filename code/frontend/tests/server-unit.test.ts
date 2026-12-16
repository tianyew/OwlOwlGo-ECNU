// @vitest-environment happy-dom
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { createApp, type App } from 'vue';
import ServerUnitQuiz from '../src/features/assessment/ServerUnitQuiz.vue';
import { learningApi } from '../src/shared/api/learning';
import { quizFixture, resultFixture, savedFixture, settle, click } from './learning-fixtures';
let app: App;
let host: HTMLDivElement;
const quizId = 'unit-travel-0';
function response() {
  return { result: resultFixture(quizId, [
    { question_id: 'travel-0-expression', selected_index: 0 },
    { question_id: 'travel-0-position', selected_index: 0 },
  ], 50), progress: savedFixture() };
}
async function mount(submit = vi.fn().mockResolvedValue(response()), disabled = false, signedIn = true) {
  host = document.createElement('div'); document.body.appendChild(host);
  app = createApp(ServerUnitQuiz, { quizId, submit, disabled, signedIn }); app.mount(host); await settle();
  return submit;
}
function chooseBoth() { for (const fieldset of host.querySelectorAll('.practice-question')) (fieldset.querySelector('input') as HTMLInputElement).click(); }
beforeEach(() => { vi.spyOn(learningApi, 'quiz').mockResolvedValue(quizFixture(quizId)); });
afterEach(() => { app?.unmount(); host?.remove(); vi.restoreAllMocks(); });
it('requires all answers and displays the returned score and feedback', async () => {
  const submit = await mount();
  expect((host.querySelector('button.primary') as HTMLButtonElement).disabled).toBe(true);
  expect(host.textContent).not.toContain('“左边”是方位词');
  chooseBoth(); await settle(); await click(host, '提交答案');
  expect(submit).toHaveBeenCalledOnce();
  expect(submit.mock.calls[0][0]).toBe(quizId);
  expect(host.querySelector('.quiz-result')?.textContent).toContain('50 分');
  expect(host.textContent).toContain('“左边”是方位词');
  expect(host.textContent).toContain('本次尚未通过');
  expect((host.querySelector('.practice-question') as HTMLFieldSetElement).disabled).toBe(true);
});
it('keeps choices and the retry key after a lost response and uses a new key for a new attempt', async () => {
  const submit = vi.fn().mockRejectedValueOnce(new Error('连接失败')).mockResolvedValue(response());
  await mount(submit); chooseBoth(); await settle(); await click(host, '提交答案');
  expect(host.textContent).toContain('连接失败'); expect(host.querySelectorAll('input:checked')).toHaveLength(2);
  await click(host, '提交答案');
  const key = submit.mock.calls[0][1].submission_id;
  expect(submit.mock.calls[1][1].submission_id).toBe(key);
  await click(host, '重新练习'); chooseBoth(); await settle(); await click(host, '提交答案');
  expect(submit.mock.calls[2][1].submission_id).not.toBe(key);
});
it('restores latest feedback and a previously earned completion without submitting', async () => {
  vi.mocked(learningApi.quiz).mockResolvedValue({ ...quizFixture(quizId), result: response().result, unit_completed: true });
  const submit = await mount();
  expect(host.textContent).toContain('50 分'); expect(host.textContent).toContain('本单元已完成');
  expect(host.querySelectorAll('input:checked')).toHaveLength(2); expect(submit).not.toHaveBeenCalled();
});
it('retries question loading and blocks submitting while parent progress is unsaved', async () => {
  vi.mocked(learningApi.quiz).mockRejectedValueOnce(new Error('加载失败'));
  const submit = await mount(vi.fn(), true);
  expect(host.textContent).toContain('加载失败'); await click(host, '重新加载题目'); chooseBoth(); await settle();
  expect((host.querySelector('button.primary') as HTMLButtonElement).disabled).toBe(true); expect(submit).not.toHaveBeenCalled();
});
it('lets guests browse without creating an official submission', async () => {
  const submit = await mount(vi.fn(), false, false);
  expect(host.textContent).toContain('登录后可提交');
  expect((host.querySelector('.practice-question') as HTMLFieldSetElement).disabled).toBe(true);
  expect(submit).not.toHaveBeenCalled();
});

it('loads the selected lesson paper, saves its own draft and shows sources after grading', async () => {
  const lessonId = 'a'.repeat(64);
  const quiz = { ...quizFixture(quizId), lesson_id: lessonId, attempt_id: 'paper-id',
    question_source: 'rag_ai' as const };
  const open = vi.spyOn(learningApi, 'lessonQuiz').mockResolvedValue(quiz);
  const save = vi.spyOn(learningApi, 'saveLessonDraft').mockResolvedValue({});
  const graded = response();
  graded.result.items[0].knowledge_point = '车站';
  graded.result.items[0].reference = { title: 'HSK', version: 1, chunk_id: 'chunk-1',
    document_id: 'hsk-task-1', page: '【HSK 1级｜任务｜PDF 第6页】' };
  const submit = vi.fn().mockResolvedValue(graded);
  host = document.createElement('div'); document.body.appendChild(host);
  app = createApp(ServerUnitQuiz, { quizId, lessonId, submit, signedIn: true, disabled: false });
  app.mount(host); await settle();
  expect(open).toHaveBeenCalledWith(quizId, lessonId);
  expect(learningApi.quiz).not.toHaveBeenCalled();
  expect(host.textContent).toContain('AI 个性化小测');
  expect(host.textContent).not.toContain('PDF 第6页');
  chooseBoth(); await settle();
  expect(save).toHaveBeenLastCalledWith('paper-id', expect.objectContaining({
    answers: expect.arrayContaining([expect.objectContaining({ question_id: quiz.questions[1].id })]),
  }));
  await click(host, '提交答案');
  expect(submit).toHaveBeenCalledWith(quizId, expect.objectContaining({ lesson_id: lessonId }));
  expect(host.textContent).toContain('PDF 第6页');
});

// @vitest-environment happy-dom
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { createApp, type App } from 'vue';
import LearningJourney from '../src/features/assessment/LearningJourney.vue';
import { learningApi } from '../src/shared/api/learning';
import { planApi } from '../src/shared/api/planning';
import { installLearning, withAssessment, topics, settle, click, answerQuiz } from './learning-fixtures';
let app: App;
let host: HTMLDivElement;
let store: ReturnType<typeof installLearning>;
beforeEach(() => { store = installLearning(); host = document.createElement('div'); document.body.appendChild(host); });
afterEach(() => { app?.unmount(); host.remove(); vi.restoreAllMocks(); });
it('uses server quizzes for every unit and post-test in all four directions', async () => {
  withAssessment(store.saved, 'travel'); store.saved.state.onboarding_complete = true;
  app = createApp(LearningJourney, { userId: 'tester' }); app.mount(host); await settle();
  await click(host, '继续学习');
  for (const topic of topics) {
    if (topic.id !== 'travel') {
      await click(host, '修改学习方向');
      (host.querySelector(`input[value="${topic.id}"]`) as HTMLInputElement).click(); await settle();
      await click(host, '生成安排');
      await click(host, '接受计划');
      if (topic.id !== 'daily') {
        expect(host.textContent).toContain('确认切换到这份安排');
        await click(host, '确认切换');
      }
    }
    for (const [index, unit] of topic.units.entries()) {
      expect(host.textContent).toContain(unit.example);
      await answerQuiz(host, unit.quiz_id);
      expect(host.querySelector('.quiz-result')?.textContent).toContain('100 分');
      if (index < 4) await click(host, '下一单元');
    }
    expect(host.textContent).toContain('本方向已完成 5 / 5');
    await click(host, '开始后测'); await answerQuiz(host, topic.posttest_id);
    await click(host, '查看学习报告');
    expect(host.querySelector('.report-score')?.textContent).toContain('100');
    expect(host.textContent).toContain('本次学习小结');
    expect(host.textContent).toContain('本次答对 5 / 5 道');
    expect(host.querySelectorAll('.profile-table td')).toHaveLength(42);
    expect(host.textContent).not.toContain('固定示例');
    await click(host, '回到学习规划');
  }
  expect(learningApi.submit).toHaveBeenCalledTimes(24);
});
it('lets a guest preview the server curriculum without producing scores or profile evidence', async () => {
  app = createApp(LearningJourney); app.mount(host); await settle();
  await click(host, '先浏览学习方向');
  (host.querySelector('input[value="poetry"]') as HTMLInputElement).click(); await settle();
  await click(host, '登录继续');
  expect(host.textContent).toContain('请先登录后再生成安排');
  expect(host.querySelectorAll('.topic-card')).toHaveLength(4);
  expect(learningApi.save).not.toHaveBeenCalled(); expect(learningApi.submit).not.toHaveBeenCalled();
});

it('keeps guest navigation read-only while exposing the course overview', async () => {
  app = createApp(LearningJourney); app.mount(host); await settle();
  const nav = host.querySelector('.workspace-nav') as HTMLElement;
  const profile = [...nav.querySelectorAll('button')].find(button => button.textContent?.includes('学习画像'))!;
  expect(profile.disabled).toBe(true);
  await click(nav, '学习首页');
  expect(host.querySelectorAll('.discover-card')).toHaveLength(4);
  expect(host.textContent).toContain('游客浏览模式');
  await click(nav, '学习方向');
  expect(host.querySelectorAll('.topic-card')).toHaveLength(4);
  await click(nav, '我的学习');
  expect(host.textContent).toContain('登录后可以参加前测');
  expect(learningApi.save).not.toHaveBeenCalled();
  expect(learningApi.submit).not.toHaveBeenCalled();
});

it('opens every lesson from the learning path while preserving completed units', async () => {
  withAssessment(store.saved, 'travel'); store.saved.state.onboarding_complete = true;
  store.saved.state.completed.travel = [0, 2];
  app = createApp(LearningJourney, { userId: 'tester' }); app.mount(host); await settle();
  expect(host.querySelectorAll('.learning-path .path-completed')).toHaveLength(2);
  expect(host.querySelector('.learning-path [aria-current="step"]')?.textContent).toContain(topics[0].units[1].title);
  for (const [index, unit] of topics[0].units.entries()) {
    (host.querySelectorAll('.learning-path .home-unit')[index] as HTMLButtonElement).click(); await settle();
    expect(host.querySelector('.unit-page-heading')?.textContent).toContain(unit.title);
    await click(host.querySelector('.workspace-nav') as HTMLElement, '学习首页');
  }
  expect(store.saved.state.completed.travel).toEqual([0, 2]);
  expect(learningApi.submit).not.toHaveBeenCalled();
});
it('keeps the accepted plan until the learner confirms a new arrangement', async () => {
  withAssessment(store.saved, 'travel'); store.saved.state.onboarding_complete = true;
  app = createApp(LearningJourney, { userId: 'tester' }); app.mount(host); await settle();
  await click(host.querySelector('.workspace-nav') as HTMLElement, '学习方向');
  (host.querySelector('input[value="poetry"]') as HTMLInputElement).click(); await settle();
  await click(host, '生成安排');
  expect(host.textContent).toContain('尚未生效');
  expect(store.saved.state.topic).toBe('travel');
  await click(host, '取消');
  expect(host.textContent).toContain(topics[0].units[0].title);
});

it('explains a failed AI request and retries with a fresh request ID', async () => {
  withAssessment(store.saved, 'travel'); store.saved.state.onboarding_complete = true;
  vi.mocked(planApi.explain).mockResolvedValueOnce({
    status: 'fallback', source: 'rule', summary: '规则安排依然有效。', failure_reason: 'invalid_generation',
    unit_reasons: [], change_reasons: [], model: null, prompt_version: 'plan-explain-v2',
  });
  app = createApp(LearningJourney, { userId: 'tester' }); app.mount(host); await settle();
  await click(host.querySelector('.workspace-nav') as HTMLElement, '学习方向');
  await click(host, '生成安排');
  expect(host.textContent).toContain('未通过内容或引用校验');
  expect(planApi.explain).toHaveBeenCalledOnce();
  vi.mocked(planApi.explain).mockResolvedValueOnce({
    status: 'ready', source: 'ai', summary: '先介绍自己，再逐步练习生活场景。',
    unit_reasons: [], change_reasons: [], model: 'test-model', prompt_version: 'plan-explain-v2',
  });
  await click(host, '重新生成 AI 说明');
  expect(host.textContent).toContain('AI 生成说明');
  expect(host.textContent).toContain('先介绍自己');
  const calls = vi.mocked(planApi.explain).mock.calls;
  expect(calls).toHaveLength(2);
  expect(calls[1][0]).toBe(calls[0][0]); expect(calls[1][1]).not.toBe(calls[0][1]);
  expect(planApi.accept).not.toHaveBeenCalled();
});

it('shows a retry action when the explanation request itself fails', async () => {
  withAssessment(store.saved, 'travel'); store.saved.state.onboarding_complete = true;
  vi.mocked(planApi.explain).mockRejectedValueOnce(new Error('请求未确认'));
  app = createApp(LearningJourney, { userId: 'tester' }); app.mount(host); await settle();
  await click(host.querySelector('.workspace-nav') as HTMLElement, '学习方向');
  await click(host, '生成安排');
  expect(host.textContent).toContain('请求未确认');
  await click(host, '重试说明请求');
  expect(planApi.explain).toHaveBeenCalledTimes(2);
  expect(host.textContent).not.toContain('请求未确认');
});

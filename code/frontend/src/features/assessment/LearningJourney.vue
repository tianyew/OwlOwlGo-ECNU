<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, ref, watch } from 'vue';
import type { Diagnosis } from '../../shared/api/curriculum';
import { planApi, preferenceApi, newRequestId, type LearningPreferences, type StudyPlan, type CourseEdition, type SelfLevel } from '../../shared/api/planning';
import { useLearningProgress } from './useLearningProgress';
import ReviewQueue from './ReviewQueue.vue';
import { learningApi, type ReviewItem, type StageReport } from '../../shared/api/learning';
import PhoneticsDemo from '../phonetics/PhoneticsDemo.vue';
import ReadingWritingPretest from '../pretest/ReadingWritingPretest.vue';
import PretestHistory from '../pretest/PretestHistory.vue';
import { readingLabel } from '../../shared/api/pretest';
import HomeDashboard from '../home/HomeDashboard.vue';
import ServerUnitQuiz from './ServerUnitQuiz.vue';
import CourseLibrary from './CourseLibrary.vue';
import StudyFocus from './StudyFocus.vue';
import GeneratedLesson from './GeneratedLesson.vue';
import LearningAnalysis from './LearningAnalysis.vue';
import LearnerProfile from './LearnerProfile.vue';
import FinalReport from './FinalReport.vue';
import AppIcon from '../../shared/components/AppIcon.vue';
import StudyCompanion from '../companion/StudyCompanion.vue';
import type { CompanionContext, CompanionQuizContext } from '../companion/demo';
const props = defineProps<{ userId?: string; displayName?: string }>();
const emit = defineEmits<{ savingChange: [value: boolean] }>();
const signedIn = computed(() => Boolean(props.userId));
const {
  state, choices, results, profile, topicCompletion, analysis, assessment, pretest, assessmentDone,
  acceptPretest, syncPretestProgress, updatePretest,
  loading, loadError, saving, grading, dirty, saveFailed, conflict, saveMessage,
  analyzing, analysisError, blocked: progressBlocked, busy, restoredKey, revision,
  restore, flushSave, submitQuiz, updateDraft, resetAssessment, runAnalysis, apply,
} = useLearningProgress(() => props.userId);
const view = ref<'home' | 'journey' | 'report' | 'profile' | 'review' | 'library'>(props.userId ? 'home' : 'journey');
const pretestBusy = ref(false);
const legacyPretest = computed(() => Boolean(assessment.value || state.value.drafts.assessment));
const navigationBusy = computed(() => grading.value || pretestBusy.value || planBusy.value || prefBusy.value);
const outcome = ref<'plan' | 'posttest' | 'final'>('plan');
const openedUnit = ref(0);
const readingId = ref<string>();
const lessonPreview = ref(false);
const readingUnit = ref<string>();
function trackLesson(id: string | undefined, preview: boolean, unitId?: string) {
  readingId.value = id; lessonPreview.value = preview; readingUnit.value = unitId;
}
const topicDraft = ref('');
const quizViewKey = ref(0);
const catalogTopic = computed(() => choices.value.find(topic => topic.id === state.value.topic));
const liveFocus = computed(() => {
  const active = profile.value?.directions?.[state.value.topic ?? ''];
  const start = profile.value?.baseline;
  return active ?? (start ? { guidance: start.guidance, review: null } : undefined);
});
const plan = computed(() => {
  const topic = catalogTopic.value, active = currentPlan.value;
  if (!topic || active?.topic_id !== topic.id || !active.units.length) return topic;
  const units = active.units.flatMap(u => topic.units.filter(item => item.id === u.unit_id));
  return units.length ? { ...topic, units } : topic;
});
const doneIndices = computed(() => {
  const done = state.value.completed[state.value.topic ?? ''] ?? [];
  return plan.value?.units.flatMap((unit, i) =>
    done.includes(catalogTopic.value!.units.indexOf(unit)) ? [i] : []) ?? [];
});
function startIndex(course?: StudyPlan | CourseEdition | null) {
  if (!course) return 0;
  const last = plan.value?.units.findIndex(u => u.id === course?.last_unit_id) ?? -1;
  if (last >= 0) return last;
  return Math.max(0, plan.value?.units.findIndex((_, i) => !doneIndices.value.includes(i)) ?? 0);
}
const postResult = computed(() => plan.value ? results.value[plan.value.posttest_id] : undefined);
const stageReport = ref<StageReport>();
const reportId = ref('');
const reportError = ref('');
const reportLoading = ref(false);
const history = ref<Awaited<ReturnType<typeof learningApi.posttestHistory>>>();
const historyError = ref('');
const historyLoading = ref(false);
const reviewOrigin = ref<'profile' | 'journey'>('profile');
const previewItem = ref<ReviewItem>();
const findCourse = (item: ReviewItem) => choices.value.find(topic => topic.id === item.topic_id)
  ?.units.find(unit => unit.id === item.unit_id || unit.quiz_id === `unit-${item.unit_id}`);
const previewCourse = computed(() => previewItem.value ? findCourse(previewItem.value) : undefined);
let reportRequest = 0;
let disposed = false;
onBeforeUnmount(() => { disposed = true; emit('savingChange', false); });

async function openStageReport(id: string) {
  const requestId = ++reportRequest;
  reportId.value = id;
  stageReport.value = undefined;
  reportError.value = '';
  reportLoading.value = true;
  outcome.value = 'final';
  view.value = 'journey';
  try {
    const report = await learningApi.report(id);
    if (requestId === reportRequest && !disposed) stageReport.value = report;
  } catch (reason) {
    if (requestId === reportRequest && !disposed) {
      reportError.value = reason instanceof Error ? reason.message : '报告加载失败。';
    }
  } finally {
    if (requestId === reportRequest && !disposed) reportLoading.value = false;
  }
}
async function loadPosttestHistory() {
  historyLoading.value = true;
  historyError.value = '';
  try {
    history.value = await learningApi.posttestHistory();
  } catch (reason) {
    historyError.value = reason instanceof Error ? reason.message : '历史后测加载失败。';
  } finally {
    historyLoading.value = false;
  }
}
function openReview(origin: 'profile' | 'journey') {
  reviewOrigin.value = origin;
  previewItem.value = undefined;
  view.value = 'review';
}
const diagnosis = computed<Diagnosis | undefined>(() => assessment.value ? {
  score: assessment.value.score, correct: assessment.value.correct,
  advice: assessment.value.score >= 80 ? '可结合主题例句继续巩固本次规则。' : '建议复习前测错题，再结合主题例句练习。',
} : undefined);
const preferences = ref<LearningPreferences>({ version: 0, goal: '', self_reported_level: 'unknown', daily_minutes: null });
const prefDraft = ref({ goal: '', self_reported_level: 'unknown' as SelfLevel, daily_minutes: null as number | null });
const prefError = ref('');
const prefBusy = ref(false);
const candidate = ref<StudyPlan | null>(null);
const currentPlan = ref<StudyPlan | null>(null);
const editions = ref<CourseEdition[]>([]);
const libraryError = ref('');
const repeatPlan = ref<CourseEdition>();
const positionError = ref('');
let positionWrite = Promise.resolve();
const candidateBase = ref(0);
const confirmSwitch = ref(false);
function savePosition() {
  const active = currentPlan.value;
  const uid = plan.value?.units[openedUnit.value]?.id;
  if (!uid || !active?.version || active.topic_id !== plan.value?.id) return;
  const version = active.version;
  active.last_unit_id = uid;
  positionWrite = positionWrite.then(async () => {
    try {
      await planApi.position(active.plan_id, version, uid);
      positionError.value = '';
    } catch { positionError.value = '上次学习位置未保存，请刷新后重新打开课程。'; }
  });
}
const previewing = ref(false);
const planBusy = ref(false);
const planError = ref('');
const explanationBusy = ref(false);
const explanationError = ref('');
let explanationGeneration = 0;
const blocked = computed(() => progressBlocked.value || planBusy.value || prefBusy.value);
const heading = ref<HTMLElement>();
const workspace = ref<HTMLElement>();
const recordTools = ref<HTMLElement>();
const showRecordTools = computed(() => navActive.value === 'profile' || (view.value === 'journey' && outcome.value === 'final'));
const navActive = computed(() => view.value === 'library' ? 'library' : view.value === 'home' ? 'home' : ['profile', 'report', 'review'].includes(view.value) ? 'profile' : state.value.stage === 'topics' ? 'topics' : 'learn');
const pageTitle = computed(() => ({ library: '我的课程', home: '学习首页', profile: '学习记录', topics: '探索学习方向', learn: '我的学习' })[navActive.value]);
const completedCount = computed(() => doneIndices.value.length);
const companionQuiz = ref<CompanionQuizContext | null>(null);
const companionQuizId = computed(() => {
  if (view.value !== 'journey' || state.value.stage === 'topics') return null;
  if (state.value.stage === 'assessment') return legacyPretest.value ? 'assessment' : null;
  if (outcome.value === 'posttest') return plan.value?.posttest_id ?? null;
  if (outcome.value === 'plan') return plan.value?.units[openedUnit.value]?.quiz_id ?? null;
  return null;
});
function updateCompanionQuiz(value: CompanionQuizContext) {
  if (value.quizId === companionQuizId.value) companionQuiz.value = value;
}
watch([companionQuizId, restoredKey], () => { companionQuiz.value = null; }, { flush: 'sync' });
const companionContext = computed<CompanionContext>(() => {
  let scene: CompanionContext['scene'] = 'welcome';
  if (!loading.value && !loadError.value) {
    scene = view.value === 'library' || view.value === 'home' ? 'home' : view.value === 'profile' ? 'profile'
      : view.value === 'report' ? 'report' : state.value.stage === 'assessment' ? 'assessment'
      : state.value.stage === 'topics' ? 'topics' : outcome.value === 'posttest' ? 'posttest'
      : outcome.value === 'final' ? 'report' : 'lesson';
  }
  const unit = scene === 'lesson' ? plan.value?.units[openedUnit.value] : undefined;
  const unitDraft = unit ? state.value.drafts[unit.quiz_id] : undefined;
  const quiz = companionQuiz.value?.quizId === companionQuizId.value ? companionQuiz.value : null;
  const submitted = quiz?.submitted ?? false;
  const result = quiz && submitted ? results.value[quiz.quizId] : undefined;
  const recent = signedIn.value ? Object.values(results.value).sort((a, b) =>
    (Date.parse(b.created_at ?? '') || 0) - (Date.parse(a.created_at ?? '') || 0)) : [];
  const review = quiz ? (submitted && result ? [result] : [])
    : ['home', 'profile', 'report'].includes(scene) ? recent : [];
  const labels = { welcome: '学习空间', home: '学习首页', topics: '选择学习方向',
    assessment: legacyPretest.value ? '拼音与声调前测' : '中文读写前测', posttest: `${plan.value?.title ?? ''} · 方向后测`,
    lesson: `${plan.value?.title ?? ''} · 第 ${openedUnit.value + 1} 单元`,
    profile: '我的学习画像', report: view.value === 'report' ? '前测报告' : '阶段学习报告' };
  return {
    key: `${scene}:${unit?.id ?? ''}:${quiz?.question.id ?? companionQuizId.value ?? ''}:${submitted ? result?.submission_id ?? 'result' : 'practice'}`,
    scene, label: unit ? `${labels.lesson} · ${unit.title}` : labels[scene], signedIn: signedIn.value,
    unitId: unit?.id, contentVersion: 1,
    formal: scene === 'assessment' || scene === 'posttest'
      || Boolean(unitDraft && unitDraft.answers.length > 0),
    lesson: unit ? { title: unit.title, goal: unit.goal, grammar: unit.grammar, example: unit.example, words: unit.words } : undefined,
    question: quiz?.question, submitted,
    mistakes: review.flatMap(item => item.items.filter(q => !q.is_correct).map(q => ({
      prompt: q.prompt, selected: q.options[q.selected_index], correct: q.options[q.correct_index], explanation: q.explanation,
    }))).slice(0, 3),
    profile: signedIn.value && profile.value ? { evidenceCount: profile.value.evidence_count,
      repeatCount: profile.value.repeat_count, focusAreas: profile.value.focus_areas, nextSteps: profile.value.next_steps } : undefined,
  };
});
function resumeLearning() { view.value = 'journey'; outcome.value = 'plan'; void focusHeading(); }
function goLearning() {
  if (plan.value) openPlan(openedUnit.value);
  else { state.value.stage = 'assessment'; resumeLearning(); }
}
function openProfile() { view.value = 'profile'; void focusHeading(); }
watch([view, () => state.value.stage, outcome], () => { void focusHeading(); });
watch(restoredKey, () => { topicDraft.value = state.value.topic ?? ''; void loadPlanning(); });
watch([busy, pretestBusy], ([savingProgress, savingPretest]) => emit('savingChange', savingProgress || savingPretest));
async function restart() {
  if (!window.confirm('重新测评会清空当前前测和方向设置。已提交的报告和学习记录会保留。确定继续吗？')) return;
  if (await resetAssessment()) {
    topicDraft.value = ''; view.value = 'journey'; outcome.value = 'plan';
  }
}
async function focusHeading() { await nextTick(); (heading.value ?? workspace.value)?.focus(); window.scrollTo({ top: 0 }); }
function selectTopic() { repeatPlan.value = undefined; confirmSwitch.value = false; outcome.value = 'plan'; state.value.stage = 'topics'; view.value = 'journey'; previewing.value = false; void focusHeading(); }
async function loadPlanning() {
  if (!props.userId) return;
  try {
    preferences.value = await preferenceApi.get();
    if (preferences.value.version > 0) {
      prefDraft.value = {
        goal: preferences.value.goal,
        self_reported_level: preferences.value.self_reported_level,
        daily_minutes: preferences.value.daily_minutes,
      };
    }
    const snapshot = await planApi.current();
    const changed = currentPlan.value?.version !== snapshot.plan?.version;
    currentPlan.value = snapshot.plan;
    if (changed || view.value !== 'journey' || !plan.value?.units[openedUnit.value]) {
      openedUnit.value = startIndex(snapshot.plan);
    }
    if (snapshot.candidate?.status === 'candidate') candidate.value = snapshot.candidate;
  } catch { /* planning is additive; progress restore still succeeds */ }
}
const prefDirty = computed(() =>
  prefDraft.value.goal.trim() !== preferences.value.goal
  || prefDraft.value.self_reported_level !== preferences.value.self_reported_level
  || prefDraft.value.daily_minutes !== preferences.value.daily_minutes,
);
async function savePreferences() {
  if (prefBusy.value || !signedIn.value) return false;
  prefError.value = '';
  if (!prefDraft.value.goal.trim() || prefDraft.value.daily_minutes == null) {
    prefError.value = '请填写学习目标和每天可用时间。'; return false;
  }
  prefBusy.value = true;
  try {
    preferences.value = await preferenceApi.save({
      version: preferences.value.version,
      goal: prefDraft.value.goal,
      self_reported_level: prefDraft.value.self_reported_level,
      daily_minutes: prefDraft.value.daily_minutes,
    });
    prefDraft.value.goal = preferences.value.goal;
    return true;
  } catch (reason) {
    prefError.value = reason instanceof Error ? reason.message : '保存设置失败。';
    return false;
  } finally { prefBusy.value = false; }
}
const diagnosisId = computed(() =>
  assessment.value?.submission_id ?? (pretest.value?.completed ? pretest.value.id : null),
);
async function generateArrangement() {
  if (!topicDraft.value || blocked.value) return;
  planError.value = '';
  if (!signedIn.value) { planError.value = '请先登录后再生成安排。'; return; }
  if (!diagnosisId.value) { planError.value = '请先完成前测后再生成安排。'; return; }
  if (prefDirty.value || preferences.value.version === 0) {
    const saved = await savePreferences();
    if (!saved) return;
  }
  planBusy.value = true;
  try {
    const current = await planApi.current();
    currentPlan.value = current.plan;
    candidateBase.value = current.plan?.version ?? 0;
    confirmSwitch.value = false;
    const created = await planApi.propose({
      request_id: newRequestId(),
      topic_id: topicDraft.value,
      diagnosis_id: diagnosisId.value,
      preferences_version: preferences.value.version,
      base_plan_version: current.plan?.version ?? 0,
    });
    candidate.value = created;
    previewing.value = true;
    void loadExplanation(created.plan_id);
    void focusHeading();
  } catch (reason) {
    planError.value = reason instanceof Error ? reason.message : '无法生成安排。';
  } finally { planBusy.value = false; }
}
async function loadExplanation(planId: string) {
  const stamp = ++explanationGeneration;
  explanationBusy.value = true;
  explanationError.value = '';
  try {
    const explanation = await planApi.explain(planId, newRequestId());
    if (stamp === explanationGeneration && candidate.value?.plan_id === planId) {
      candidate.value = { ...candidate.value, explanation };
    }
  } catch (reason) {
    if (stamp === explanationGeneration && candidate.value?.plan_id === planId) {
      explanationError.value = reason instanceof Error ? reason.message : '本次说明请求未完成，请重试。';
    }
  } finally { if (stamp === explanationGeneration) explanationBusy.value = false; }
}
function explanationFailure(reason?: string) {
  const messages: Record<string, string> = {
    not_configured: '学习规划的 AI 模型尚未配置。',
    timeout: '本次 AI 说明请求超时，可以重试。',
    rate_limited: 'AI 服务请求过于频繁，请稍后重试。',
    incomplete_response: 'AI 返回的说明未生成完整，可以重试。',
    invalid_response: 'AI 服务返回格式异常，可以重试。',
    invalid_generation: 'AI 说明未通过内容或引用校验，可以重试。',
    provider_unavailable: 'AI 服务暂时无法完成请求，可以稍后重试。',
  };
  return messages[reason ?? ''] ?? '这次未生成 AI 说明，可以重试；下方规则说明可供参考。';
}
async function openLibrary() {
  if (blocked.value) return;
  view.value = 'library'; libraryError.value = ''; planError.value = ''; repeatPlan.value = undefined;
  planBusy.value = true;
  try {
    await positionWrite;
    editions.value = await planApi.library();
  } catch (reason) {
    libraryError.value = reason instanceof Error ? reason.message : '课程库读取失败。';
  } finally { planBusy.value = false; }
}
function configureTopic(id: string) {
  topicDraft.value = id;
  const last = editions.value.find(p => p.topic_id === id);
  if (last) prefDraft.value = { goal: last.goal, daily_minutes: last.daily_minutes, self_reported_level: last.self_reported_level };
  selectTopic();
}
async function confirm() {
  if (!signedIn.value) return generateArrangement();
  if (!topicDraft.value || blocked.value) return;
  planBusy.value = true; planError.value = '';
  try {
    await positionWrite;
    editions.value = await planApi.library();
    repeatPlan.value = editions.value.find(p => p.topic_id === topicDraft.value);
  } catch (reason) {
    planError.value = reason instanceof Error ? reason.message : '无法确认已有课程，请重试。';
    return;
  } finally { planBusy.value = false; }
  if (!repeatPlan.value) await generateArrangement();
}
function resumeTitle(target: CourseEdition) {
  const topic = choices.value.find(t => t.id === target.topic_id);
  const next = target.units.find(u => u.unit_id === target.last_unit_id)
    ?? target.units.find(u => !state.value.completed[target.topic_id]?.includes(
      topic?.units.findIndex(t => t.id === u.unit_id) ?? -1));
  return next?.title ?? '单元复习';
}
async function resumeCourse(target: CourseEdition) {
  if (blocked.value || !target.compatible) return;
  if (target.active && currentPlan.value?.plan_id === target.plan_id) {
    repeatPlan.value = undefined; previewing.value = false;
    openPlan(startIndex(target)); return;
  }
  const original = currentPlan.value;
  const name = choices.value.find(t => t.id === target.topic_id)?.title;
  if (!window.confirm('确认切换到「' + name + '」第 ' + target.edition + ' 版？\n'
    + target.goal + ' · 每天 ' + target.daily_minutes + ' 分钟\n'
    + '从「' + resumeTitle(target) + '」继续，沿用已保存的正文。\n'
    + (original ? '当前计划「' + original.goal + '」和成绩会保留。' : ''))) return;
  await switchCourse(target.plan_id, true);
}
async function acceptCandidate() {
  if (!candidate.value || blocked.value) return;
  if (currentPlan.value && !confirmSwitch.value) { confirmSwitch.value = true; return; }
  await switchCourse(candidate.value.plan_id, false);
}
async function switchCourse(id: string, restoring: boolean) {
  planBusy.value = true; planError.value = '';
  try {
    await positionWrite;
    if (positionError.value) { planError.value = positionError.value; return; }
    const activate = restoring ? planApi.restore : planApi.accept;
    const response = await activate(id, {
      request_id: newRequestId(), confirm_switch: restoring || confirmSwitch.value,
      base_plan_version: restoring ? currentPlan.value?.version ?? 0 : candidateBase.value,
      revision: revision.value,
    });
    await apply(response.progress);
    currentPlan.value = response.plan;
    candidate.value = null; repeatPlan.value = undefined; confirmSwitch.value = false;
    previewing.value = false;
    topicDraft.value = response.plan.topic_id;
    openPlan(startIndex(response.plan));
  } catch (reason) {
    planError.value = reason instanceof Error ? reason.message : '切换安排失败。';
  } finally { planBusy.value = false; }
}
function cancelCandidate() {
  candidate.value = null; confirmSwitch.value = false;
  previewing.value = false;
  planError.value = '';
  if (state.value.topic) { state.value.stage = 'plan'; outcome.value = 'plan'; goHome(); }
  else { goHome(); }
}
function returnToTopics() { previewing.value = false; selectTopic(); }

function openUnitById(unitId: string) {
  const index = plan.value?.units.findIndex(unit => unit.id === unitId) ?? -1;
  if (index >= 0) openPlan(index);
}
function changeTopic() { planError.value = ''; topicDraft.value = state.value.topic ?? topicDraft.value; outcome.value = 'plan'; selectTopic(); }
function goHome() { view.value = 'home'; void focusHeading(); }
function openPlan(index = startIndex(currentPlan.value)) {
  if (!plan.value) return;
  previewing.value = false; confirmSwitch.value = false; repeatPlan.value = undefined;
  openedUnit.value = index; savePosition(); state.value.stage = 'plan'; outcome.value = 'plan'; view.value = 'journey'; void focusHeading();
}
function turnUnit(index: number) { if (plan.value && index >= 0 && index < plan.value.units.length) { openedUnit.value = index; savePosition(); void focusHeading(); } }
function openPost() { outcome.value = 'posttest'; view.value = 'journey'; void focusHeading(); }
function retryPost() {
  if (!plan.value) return;
  updateDraft(plan.value.posttest_id, { content_version: 1, current: 0, answers: [] });
  quizViewKey.value++; openPost();
}
function finishSetup() { state.value.onboarding_complete = true; goHome(); }
</script>
<template>
  <div v-if="loading" class="workspace-loading" role="status"><span class="loading-orbit" aria-hidden="true"></span><h2>正在准备你的学习空间</h2><p>正在加载学习内容与进度…</p><div class="skeleton-lines" aria-hidden="true"><i></i><i></i><i></i></div></div>
  <div v-else-if="loadError" class="workspace-loading load-error" role="alert"><AppIcon name="book" /><h2>学习内容暂时没有加载成功</h2><p>{{ loadError }}</p><p class="muted">请检查网络连接后重试，已保存的学习记录仍会保留。</p><button class="primary" @click="restore">重新加载进度</button></div>
  <div v-else class="learning-workspace">
    <aside class="learning-sidebar" aria-label="学习导航">
      <div class="sidebar-intro"><strong>学习空间</strong></div>
      <nav class="workspace-nav" aria-label="主导航">
        <button :aria-current="navActive === 'home' ? 'page' : undefined" :disabled="navigationBusy" @click="goHome"><AppIcon name="home" /><span>学习首页</span></button>
        <button :aria-current="navActive === 'learn' ? 'page' : undefined" :disabled="navigationBusy" @click="goLearning"><AppIcon name="book" /><span>我的学习</span><span class="nav-dot" v-if="(state.drafts.assessment || pretest) && !assessmentDone"></span></button>
        <button :aria-current="navActive === 'topics' ? 'page' : undefined" :disabled="navigationBusy || (signedIn && !assessmentDone)" :title="signedIn && !assessmentDone ? '完成前测后选择学习方向' : '浏览四个学习方向'" @click="changeTopic"><AppIcon name="compass" /><span>学习方向</span></button>
        <button :aria-current="navActive === 'profile' ? 'page' : undefined" :disabled="navigationBusy || !signedIn" @click="openProfile"><AppIcon name="chart" /><span>学习画像</span></button>
        <button v-if="signedIn" :aria-current="navActive === 'library' ? 'page' : undefined" :disabled="navigationBusy || blocked" @click="openLibrary"><AppIcon name="library" /><span>我的课程</span></button>
      </nav>
      <p v-if="!signedIn" class="sidebar-hint">登录后可保存学习记录。</p>
      <p v-else-if="!assessmentDone" class="sidebar-hint">完成前测后解锁学习方向。</p>
      <div v-if="plan" class="sidebar-plan"><AppIcon :name="plan.id" /><strong>{{ plan.title }}</strong><p>{{ completedCount }} / {{ plan.units.length }} 个单元已完成</p><progress :value="completedCount" :max="plan.units.length" aria-label="当前方向完成进度"></progress></div>
      <details class="sidebar-help">
        <summary><AppIcon name="bulb" /><strong>学习小贴士</strong><AppIcon name="chevron" class="help-chevron" /></summary>
        <div class="sidebar-help-content"><p>先读例句，再做练习。提交后查看解析，答错可以重练。</p><p>离开前，确认页面显示「进度已保存」。</p></div>
      </details>
    </aside>
    <div ref="workspace" class="workspace-main" tabindex="-1">
      <div class="workspace-toolbar"><strong>{{ pageTitle }}</strong>
        <div v-show="showRecordTools" ref="recordTools" class="record-tools"></div>
        <span class="sync-indicator" :class="{ warning: saveFailed, pending: dirty || saving || grading || pretestBusy }" role="status"><span aria-hidden="true">{{ saveFailed ? '!' : dirty || saving || grading || pretestBusy ? '◌' : '✓' }}</span>{{ !signedIn ? '游客浏览模式' : saveFailed ? '进度尚未保存' : grading ? '正在提交作答…' : pretestBusy ? '读写草稿请见前测页' : dirty || saving ? '正在保存进度…' : '进度已保存' }}</span></div>
    <div v-if="saveFailed" class="save-status" role="alert">{{ saveMessage }} <button v-if="!conflict && dirty" class="secondary" @click="flushSave">重试保存</button><button class="secondary" @click="restore">重新加载已保存进度</button></div>
    <p v-if="positionError" role="alert" class="account-error">{{ positionError }}</p>
    <fieldset class="journey-controls" :disabled="grading" style="border: 0; padding: 0; margin: 0; min-width: 0">
    <HomeDashboard v-if="view === 'home'" :display-name="displayName" :topics="choices" :setup-complete="state.onboarding_complete" :assessment-done="assessmentDone" :answers-count="pretest?.answered ?? state.drafts.assessment?.answers.length ?? 0" :assessment-total="pretest?.total ?? (legacyPretest ? 8 : undefined)" :reading-diagnosis="pretest?.completed ? readingLabel(pretest.reading_level) : undefined" :plan="plan" :accepted-plan="currentPlan" :completed="doneIndices" :diagnosis="diagnosis" @setup="resumeLearning" @learn="openPlan" @plan="openPlan()" @analysis="view = 'report'" @profile="openProfile" @direction="changeTopic" @posttest="openPost" />
    <template v-else-if="view === 'library'">
      <p v-if="libraryError" role="alert" class="account-error">{{ libraryError }} <button class="secondary" @click="openLibrary">重试</button></p>
      <p v-if="planError" role="alert" class="account-error">{{ planError }}</p>
      <p v-if="planBusy" role="status">正在读取课程…</p>
      <CourseLibrary v-if="!libraryError && (!planBusy || editions.length)" :topics="choices" :editions="editions"
        :completed="state.completed" :disabled="blocked" :diagnosed="assessmentDone"
        @resume="resumeCourse" @create="configureTopic" @refresh="openLibrary" />
    </template>
    <template v-else-if="view === 'review'">
      <section v-if="previewCourse" class="journey-panel">
        <button class="text-button" @click="previewItem = undefined">← 返回错题</button>
        <h1 class="record-heading">{{ previewCourse.title }}</h1>
        <article class="record-box course-snapshot">
          <span class="record-tag"><AppIcon name="book" />原课程预览 · 只读</span>
          <h2>{{ previewCourse.goal }}</h2>
          <div class="word-chips"><span v-for="word in previewCourse.words.split('；')" :key="word">{{ word }}</span></div>
          <div class="record-hint"><strong>{{ previewCourse.grammar }}</strong><br>{{ previewCourse.example }}</div>
          <h3>情境对话</h3>
          <p v-for="(line, index) in previewCourse.dialogue" :key="index" class="speech" :class="{ reply: index % 2 }">{{ line }}</p>
        </article>
        <p class="record-copy">如需正式学习，请返回学习规划并确认学习方向。</p>
      </section>
      <ReviewQueue v-show="!previewCourse" :course-available="item => Boolean(findCourse(item))" @practiced="profile = $event"
        :topic-name="item => choices.find(t => t.id === item.topic_id)?.title ?? '拼音前测'"
        @back="view = reviewOrigin" @course="previewItem = $event" @assessment="view = 'report'" />
    </template>
    <section v-else-if="view === 'profile' && profile" class="journey-panel">
      <button class="text-button" @click="goHome">← 返回首页</button>
      <h1 class="record-heading">我的学习画像</h1>
      <LearnerProfile :profile="profile" @review="openReview('profile')" @assessment="goLearning" @continue="plan ? openPlan() : selectTopic()" />
      <section class="record-box record-history">
        <h2 class="record-title"><AppIcon name="calendar" />历史后测报告
          <button class="text-button" :disabled="historyLoading" @click="loadPosttestHistory">{{ historyLoading ? '正在加载…' : history ? '刷新记录' : '查询历史后测' }}</button>
        </h2>
        <p v-if="historyError" role="alert">{{ historyError }}</p>
        <p v-else-if="history && !history.length" class="record-copy">暂无正式后测记录。</p>
        <ul v-else-if="history">
          <li v-for="item in history" :key="item.submission_id">
            <button class="record-link" @click="openStageReport(item.submission_id)">
              <span class="record-emblem" :data-tone="item.topic"><AppIcon :name="item.topic || 'book'" /></span>
              <span class="row-copy"><strong>{{ choices.find(topic => topic.id === item.topic)?.title ?? '方向后测' }}</strong>
                <small>{{ item.created_at ? new Date(item.created_at).toLocaleString('zh-CN', { dateStyle:'medium', timeStyle:'short' }) : '时间未知' }}</small>
              </span>
              <b>{{ item.score }} 分</b><AppIcon name="arrow" />
            </button>
          </li>
        </ul>
      </section>
    </section>
    <PretestHistory v-else-if="view === 'report'" :current-id="pretest?.completed ? pretest.id : undefined" :legacy="assessment" @back="goHome">
      <template #legacy-analysis><LearningAnalysis :analysis="analysis" :assessment="assessment" :analyzing="analyzing" :error="analysisError" :signed-in="signedIn" :waiting="blocked" @retry="runAnalysis" /></template>
    </PretestHistory>
    <template v-else>
      <button v-if="signedIn" class="text-button back-home" :disabled="navigationBusy" @click="goHome">← 返回首页</button>
      <nav class="journey-steps" aria-label="学习流程"><span :aria-current="state.stage === 'assessment' ? 'step' : undefined">01 前测与诊断</span><span :aria-current="state.stage === 'topics' ? 'step' : undefined">02 选择方向</span><span :aria-current="state.stage === 'plan' && outcome === 'plan' ? 'step' : undefined">03 学习规划</span><span :aria-current="outcome === 'posttest' ? 'step' : undefined">04 后测</span><span :aria-current="outcome === 'final' ? 'step' : undefined">05 学习报告</span></nav>
      <ReadingWritingPretest v-if="state.stage === 'assessment' && outcome !== 'final' && signedIn && !legacyPretest" :key="restoredKey" :disabled="blocked" :sync-progress="syncPretestProgress" @complete="selectTopic" @restart="restart" @history="view = 'report'" @busy="pretestBusy = $event" @draft="updatePretest" @submitted="acceptPretest" />
      <PhoneticsDemo v-else-if="state.stage === 'assessment' && outcome !== 'final' && legacyPretest" :key="restoredKey" :signed-in="signedIn" :disabled="blocked" :draft="state.drafts.assessment" :result="assessment" :submit="submitQuiz" @draft="updateDraft" @context="updateCompanionQuiz" @complete="selectTopic" @restart="restart" @history="view = 'report'" @browse="selectTopic"><template #analysis><LearningAnalysis :analysis="analysis" :assessment="assessment" :analyzing="analyzing" :error="analysisError" :signed-in="signedIn" :waiting="blocked" @retry="runAnalysis" /></template></PhoneticsDemo>
      <section v-else-if="state.stage === 'assessment' && outcome !== 'final'" class="journey-panel"><h1>中文读写前测</h1><p>登录后可以参加前测，保存答题进度和诊断报告。</p><button class="secondary" @click="selectTopic">先浏览学习方向 →</button></section>
      <section v-else-if="outcome === 'final'" class="journey-panel">
        <p v-if="reportLoading" role="status">正在加载本次后测报告…</p>
        <div v-else-if="reportError" role="alert">
          {{ reportError }}
          <button class="secondary" @click="openStageReport(reportId)">重试</button>
          <button class="secondary" @click="openPost">返回后测</button>
        </div>
        <FinalReport v-else-if="stageReport"
          :topic="choices.find(topic => topic.id === stageReport?.result.topic)?.title ?? '方向后测'"
          :result="stageReport.result" :summary="stageReport.summary" :assessment="assessment" :completed="stageReport.completed_units"
          :topic-complete="stageReport.topic_completion" :profile="stageReport.profile"
          :can-retry="stageReport.result.topic === plan?.id"
          @plan="openPlan()" @retry="retryPost" @review="openReview('journey')" />
        <button v-else class="secondary" @click="openPost">请先完成后测</button>
      </section>
      <section v-else-if="outcome === 'posttest' && plan" class="journey-panel"><h1 ref="heading" tabindex="-1">{{ plan.title }} · 后测</h1><p>回顾当前方向的词句与情境，完成本卷全部题目后提交。</p><ServerUnitQuiz :key="plan.posttest_id + restoredKey + quizViewKey" :quiz-id="plan.posttest_id" :signed-in="signedIn" :disabled="blocked" :draft="state.drafts[plan.posttest_id]" :submit="submitQuiz" @draft="updateDraft" @context="updateCompanionQuiz" /><div class="question-actions"><button class="secondary" @click="openPlan()">返回学习规划</button><button v-if="postResult && !state.drafts[plan.posttest_id]" class="primary" @click="openStageReport(postResult.submission_id)">查看学习报告 →</button></div></section>
      <section v-else class="journey-panel">
        <div class="section-heading"><div><h1 ref="heading" tabindex="-1">{{ previewing ? '候选学习安排 · 尚未生效' : state.stage === 'topics' ? '想用汉语探索什么？' : plan?.title + ' · 学习规划' }}</h1></div></div>
        <aside v-if="pretest?.completed" class="diagnosis-summary"><strong>{{ readingLabel(pretest.reading_level) }}</strong><button class="text-button" @click="view = 'report'">查看读写前测报告</button></aside>
        <aside v-else-if="diagnosis" class="diagnosis-summary"><strong>本次前测 {{ diagnosis.score }} / 100</strong><p>{{ diagnosis.advice }}</p></aside>
        <p v-if="planError" class="account-error" role="alert">{{ planError }}</p>
        <template v-if="previewing && candidate">
          <p>这份安排还没有生效。首页仍显示原来的学习计划。</p>
          <p>方向：{{ choices.find(topic => topic.id === candidate?.topic_id)?.title }} · 目标：{{ candidate?.goal }} · 每天 {{ candidate?.daily_minutes }} 分钟</p>
          <StudyFocus v-if="candidate.study_focus" :focus="candidate.study_focus" preview />
          <p v-if="explanationBusy">正在生成说明…</p>
          <article v-if="candidate.explanation" class="plan-explanation">
            <strong>{{ candidate.explanation.source === 'ai' ? 'AI 生成说明' : '规则说明' }}</strong>
            <p v-if="candidate.explanation.source === 'rule'">{{ explanationFailure(candidate.explanation.failure_reason) }}</p>
            <p>{{ candidate.explanation.summary }}</p>
            <button v-if="candidate.explanation.source === 'rule'" class="secondary" :disabled="explanationBusy || blocked" @click="loadExplanation(candidate.plan_id)">重新生成 AI 说明</button>
          </article>
          <p v-if="explanationError" class="account-error" role="alert">{{ explanationError }}</p>
          <button v-if="explanationError && !candidate.explanation" class="secondary" :disabled="explanationBusy || blocked" @click="loadExplanation(candidate.plan_id)">重试说明请求</button>
          <ol class="plan-days">
            <li v-for="day in candidate.days" :key="day.day_index">第 {{ day.day_index }} 天 · {{ day.total_minutes }} 分钟
              <span v-for="unitId in day.unit_ids" :key="unitId">{{ candidate?.units.find(unit => unit.unit_id === unitId)?.title }}（{{ candidate?.units.find(unit => unit.unit_id === unitId)?.duration_minutes }} 分钟）</span>
            </li>
          </ol>
          <div v-if="currentPlan" class="plan-explanation">
            <strong>{{ confirmSwitch ? '确认切换到这份安排？' : '与当前计划对比' }}</strong>
            <p>当前 · {{ currentPlan.goal }} · 每天 {{ currentPlan.daily_minutes }} 分钟</p>
            <p v-for="d in candidate.diff" :key="d.change_id">{{ d.text }}</p>
            <p>从「{{ candidate.units.find(u => !u.already_completed)?.title }}」开始。原计划、正文和成绩会保留。</p>
            <p>沿用正文 · {{ candidate.units.filter(u => candidate?.inherited_lessons?.[u.unit_id]).map(u => u.title).join('、') || '无' }}</p>
            <p>打开时生成 · {{ candidate.units.filter(u => !candidate?.inherited_lessons?.[u.unit_id]).map(u => u.title).join('、') || '无' }}</p>
          </div>
          <div class="question-actions plan-actions" role="group" aria-label="候选学习安排操作">
            <button v-if="!confirmSwitch" class="primary" :disabled="blocked" @click="acceptCandidate">接受计划</button>
            <button v-else class="secondary" :disabled="blocked" @click="cancelCandidate">保留原计划</button>
            <button class="secondary" :disabled="blocked" @click="returnToTopics">返回修改</button>
            <button v-if="confirmSwitch" class="primary" :disabled="blocked" @click="acceptCandidate">确认切换</button>
            <button v-else class="plan-cancel" :disabled="blocked" @click="cancelCandidate">取消</button>
          </div>
        </template>
        <template v-else-if="state.stage === 'topics'"><p>选择一个感兴趣的方向，以语言学习为主线。点选卡片不会替换已生效的计划。</p><p v-if="plan" class="muted">当前生效方向：{{ plan.title }}</p><fieldset class="topic-grid"><legend class="sr-only">学习方向</legend><label v-for="topic in choices" :key="topic.id" :data-topic="topic.id" class="topic-card" :class="{ selected: topicDraft === topic.id, current: plan?.id === topic.id }"><input v-model="topicDraft" :disabled="planBusy" @change="repeatPlan = undefined" type="radio" name="topic" :value="topic.id"><span class="topic-symbol"><AppIcon :name="topic.id" /></span><strong>{{ topic.title }}</strong><p>{{ topic.description }}</p><span class="topic-card-meta">{{ topic.units.length }} 个单元 <span>{{ topicDraft === topic.id ? '✓ 已选择' : plan?.id === topic.id ? '当前计划' : '' }}</span></span></label></fieldset>
          <section v-if="repeatPlan && repeatPlan.topic_id === topicDraft" class="plan-explanation" aria-label="发现已有课程">
            <h2>这个方向已有课程</h2>
            <p>第 {{ repeatPlan.edition }} 版 · {{ repeatPlan.goal }} · 每天 {{ repeatPlan.daily_minutes }} 分钟</p>
            <p>已完成 {{ state.completed[repeatPlan.topic_id]?.length ?? 0 }}/{{ repeatPlan.units.length }} 个单元。预览新安排不会替换原课程。</p>
            <p v-if="repeatPlan.compatible">继续原课程将打开「{{ resumeTitle(repeatPlan) }}」。</p>
            <p v-if="!repeatPlan.compatible">前测或大纲已变化。旧版仍可在“我的课程”回看。</p>
            <div class="question-actions">
              <button v-if="repeatPlan.compatible" class="primary" :disabled="blocked" @click="resumeCourse(repeatPlan)">继续原课程</button>
              <button class="secondary" :disabled="blocked" @click="repeatPlan = undefined; generateArrangement()">预览新安排</button>
              <button class="text-button" :disabled="blocked" @click="repeatPlan = undefined">取消</button>
            </div>
          </section>
          <form v-if="signedIn && !repeatPlan" class="preference-form" @submit.prevent="savePreferences">
            <label>学习目标<input v-model="prefDraft.goal" maxlength="200" :disabled="prefBusy" placeholder="例如：学会旅行问路"></label>
            <label>自报水平<select v-model="prefDraft.self_reported_level" :disabled="prefBusy"><option value="unknown">不确定</option><option value="beginner">初学</option><option value="basic">有基础</option><option value="intermediate">中级</option></select></label>
            <label>每天分钟<input v-model.number="prefDraft.daily_minutes" type="number" min="10" max="120" step="1" :disabled="prefBusy" placeholder="10–120"></label>
            <button class="secondary" type="submit" :disabled="prefBusy || blocked">{{ prefBusy ? '正在保存…' : '保存设置' }}</button>
            <p v-if="prefError" class="account-error">{{ prefError }}</p>
          </form>
          <div v-if="!repeatPlan" class="question-actions"><button class="secondary" :disabled="blocked" @click="restart">重新前测</button><button v-if="!signedIn" class="primary" :disabled="!topicDraft" @click="confirm">登录继续</button><button v-else class="primary" :disabled="!topicDraft || blocked || !assessmentDone" @click="confirm">{{ planBusy ? '正在生成…' : '生成安排' }}</button></div></template>
        <template v-else-if="plan">
          <div v-if="!state.onboarding_complete && signedIn" class="setup-finish"><div><strong>你的第一份学习规划已准备好。</strong></div><button class="primary" :disabled="blocked" @click="finishSetup">完成设置，进入首页 →</button></div>
          <p>本方向已完成 {{ doneIndices.length }} / {{ plan.units.length }} 个单元<span v-if="currentPlan"> · 计划版本 {{ currentPlan.edition ?? currentPlan.version }}</span></p><details class="context-help"><summary>学习安排</summary><p>{{ currentPlan?.goal || plan.description }}</p><ol v-if="currentPlan"><li v-for="day in currentPlan.days" :key="day.day_index">第 {{ day.day_index }} 天（{{ day.total_minutes }} 分钟）<button v-for="unitId in day.unit_ids" :key="unitId" class="text-button" type="button" @click="openUnitById(unitId)">{{ currentPlan?.units.find(unit => unit.unit_id === unitId)?.title }}</button></li></ol><p v-else>{{ plan.schedule }}</p></details><p v-if="topicCompletion[plan.id]">本方向已完成，欢迎继续复习。</p>
          <nav class="pagination" aria-label="学习单元分页"><button class="secondary" :disabled="openedUnit === 0" @click="turnUnit(openedUnit - 1)">← 上一单元</button><span>第 {{ openedUnit + 1 }} / {{ plan.units.length }} 单元</span><button class="secondary" :disabled="openedUnit === plan.units.length - 1" @click="turnUnit(openedUnit + 1)">下一单元 →</button></nav>
          <ol class="unit-list"><li v-for="{ unit, index } in [{ unit: plan.units[openedUnit], index: openedUnit }]" :key="plan.id + index"><article class="unit-page"><header class="unit-page-heading"><span class="unit-number">{{ doneIndices.includes(index) ? '✓' : index + 1 }}</span><span><strong>{{ unit.title }}</strong></span><span>{{ doneIndices.includes(index) ? '已完成 · 复习' : '开始学习' }}</span></header><div class="unit-detail"><StudyFocus v-if="liveFocus && !lessonPreview" :focus="liveFocus" />
          <GeneratedLesson @reading="trackLesson" :key="unit.id" :plan-version="currentPlan?.version ?? undefined" :unit="unit" :plan-id="currentPlan?.topic_id === plan.id ? currentPlan.plan_id : undefined" :signed-in="signedIn" /><p v-if="lessonPreview" role="status">选择新版或保留原文后可继续作答。</p><ServerUnitQuiz v-if="readingUnit === unit.id" v-show="!lessonPreview" :key="unit.quiz_id + restoredKey + (readingId ?? '')" :lesson-id="readingId" :quiz-id="unit.quiz_id" :signed-in="signedIn" :disabled="blocked" :draft="state.drafts[unit.quiz_id]"  :submit="submitQuiz" :focus="liveFocus" @draft="updateDraft" @context="updateCompanionQuiz" /></div></article></li></ol>
          <nav class="pagination" aria-label="单元底部分页"><button class="secondary" :disabled="openedUnit === 0" @click="turnUnit(openedUnit - 1)">← 上一单元</button><span>第 {{ openedUnit + 1 }} / {{ plan.units.length }} 单元</span><button v-if="openedUnit < plan.units.length - 1" class="primary" @click="turnUnit(openedUnit + 1)">下一单元 →</button><button v-else class="primary" @click="openPost">进入后测 →</button></nav>
          <article class="posttest-entry"><div><h2>学习之后，看看掌握了多少。</h2><p>可先尝试后测了解待复习内容；方向完成需要五个单元均通过，且曾通过方向后测。</p></div><button class="primary" @click="openPost">{{ postResult ? '查看后测结果' : '开始后测' }} →</button></article>
          <nav class="plan-tools" aria-label="学习管理">
            <button class="plan-tool" @click="changeTopic"><AppIcon name="compass" /><span>修改学习方向</span></button>
            <button v-if="signedIn" class="plan-tool plan-tool-profile" @click="openProfile"><AppIcon name="chart" /><span>查看学习画像</span></button>
            <button class="plan-tool plan-tool-reset" :disabled="blocked" @click="restart"><AppIcon name="restart" /><span>重新前测</span></button>
          </nav>
        </template>
      </section>
    </template>
    </fieldset>
    </div>
  </div>
  <StudyCompanion
    v-if="view !== 'library' && (view !== 'journey' || outcome !== 'posttest') && (!signedIn || view !== 'journey' || state.stage !== 'assessment' || legacyPretest)"
    :dock="showRecordTools ? recordTools : undefined"
    :context="companionContext"
  />
</template>

<style scoped>
.record-tools { margin-left:auto; }
.workspace-toolbar { flex-wrap:wrap; }
.course-snapshot h2 { margin:16px 0; font-size:21px; }
.course-snapshot h3 { margin-top:22px; }
.word-chips { display:flex; gap:8px; flex-wrap:wrap; margin-bottom:18px; }
.word-chips span,.speech { padding:9px 14px; background:var(--canvas); border-radius:12px; }
.speech { width:fit-content; max-width:85%; margin:12px 0; }
.speech.reply { margin-left:auto; background:#e5f7ef; }
@media (max-width: 900px) {
  .workspace-nav:has(button:nth-child(5)) { grid-template-columns: repeat(5,minmax(0,1fr)); }
  .workspace-nav button { flex-direction: column; padding-inline: 2px; }
}
</style>

<script setup lang="ts">
import { computed, ref } from 'vue';
import { pretestApi, readingLabel, type PretestReport } from '../../shared/api/pretest';
const props = defineProps<{ report: PretestReport; canAnalyze: boolean }>();
const feedback = ref(props.report.feedback);
const analyzing = ref(false);
const error = ref('');
const feedbackById = computed(() => Object.fromEntries(
  (feedback.value?.items ?? []).map(item => {
    const checks = item.checks.filter(check => check.criterion_id);
    return [item.question_id, {
      suggestion: item.suggestion,
      checks,
      byCriterion: new Map(checks.map(check => [check.criterion_id, check])),
    }];
  }),
));
const rubricByQuestion = computed(() => Object.fromEntries(
  props.report.items.map(item => [item.id, (item.criteria ?? []).map((label, index) => {
    const id = `criterion-${index + 1}`;
    return { id, label, check: feedbackById.value[item.id]?.byCriterion.get(id) };
  })]),
));
const writingTasks = computed(() => props.report.items.filter(item => item.kind === 'open'));
const outcomeLabels = { correct: '答对', incorrect: '待巩固', skipped: '已跳过', review: '开放作答' };

async function analyze() {
  analyzing.value = true;
  error.value = '';
  try {
    feedback.value = (await pretestApi.feedback(props.report.id)).feedback;
  } catch (reason) {
    error.value = (reason as Error).message;
  } finally {
    analyzing.value = false;
  }
}
</script>

<template>
  <div class="reading-writing-report">
    <p class="muted">依据 {{ report.standard }} · {{ report.scope }}</p>
    <div class="pretest-summary">
      <article>
        <h2>阅读</h2>
        <strong>{{ readingLabel(report.reading.level) }}</strong>
        <ul>
          <li v-for="band in report.reading.bands" :key="band.level">
            {{ ['一', '二', '三', '四'][band.level - 1] }}级任务 {{ band.correct }} / {{ band.total }}
          </li>
        </ul>
        <small>每档答对至少 {{ report.reading_min_fraction[0] }} / {{ report.reading_min_fraction[1] }}，且较低各档都达到时，计为达到该档。本结果用于学习诊断。</small>
      </article>
      <article>
        <h2>写作</h2>
        <strong>基础书写 {{ report.writing.basic_correct }} / {{ report.writing.basic_total }}</strong>
        <ul>
          <li v-for="task in writingTasks" :key="task.id">
            {{ task.level === 3 ? '句子表达' : '段落表达' }} ·
            {{ task.outcome === 'skipped' ? '已跳过' : feedbackById[task.id]?.checks.length
              ? `AI 参考反馈 ${feedbackById[task.id].checks.filter(check => check.met).length} / ${task.criteria?.length} 个要点已有证据`
              : feedbackById[task.id] ? '已保存 AI 建议，可查看逐题作答' : '已作答，可对照评分要点' }}
          </li>
        </ul>
      </article>
    </div>
    <h2>接下来怎么练</h2>
    <ul><li v-for="tip in report.advice" :key="tip">{{ tip }}</li></ul>
    <div v-if="canAnalyze && !feedback && report.writing.open_submitted" class="pretest-feedback">
      <p>可让 AI 按题目要点复核开放写作。请求时会发送你在这两类题中的开放作答。</p>
      <button class="secondary" :disabled="analyzing" @click="analyze">{{ analyzing ? '正在分析…' : '获取 AI 写作反馈' }}</button>
      <p v-if="error" role="alert">{{ error }}</p>
    </div>
    <h2>逐题作答</h2>
    <details v-for="(item, index) in report.items" :key="item.id" class="context-help">
      <summary>第 {{ index + 1 }} 题 · {{ item.skill === 'reading' ? '阅读' : '写作' }} · {{ outcomeLabels[item.outcome] }}</summary>
      <p class="pretest-material">{{ item.material }}</p>
      <div class="pretest-prompt">
        <p>{{ item.prompt }}</p>
        <p v-if="item.prompt_en" class="pretest-prompt-en" lang="en">{{ item.prompt_en }}</p>
      </div>
      <p class="pretest-response"><strong>你的答案</strong> {{ item.response === null ? '已跳过' : typeof item.response === 'number' ? item.options?.[item.response] : item.response }}</p>
      <p v-if="item.explanation">{{ item.explanation }}</p>
      <template v-if="item.criteria">
        <strong>评分要点</strong>
        <ul>
          <li v-for="{ id, label, check } in rubricByQuestion[item.id]" :key="id">
            {{ label }}
            <template v-if="check">
              · {{ check.met ? '已有证据' : '可再补充' }}
              <q v-if="check.quote">{{ check.quote }}</q>
            </template>
          </li>
        </ul>
        <p v-if="feedbackById[item.id]">{{ feedbackById[item.id].suggestion }}</p>
        <p><strong>参考示例</strong> {{ item.sample }}</p>
      </template>
      <small>{{ item.reference }}</small>
    </details>
  </div>
</template>

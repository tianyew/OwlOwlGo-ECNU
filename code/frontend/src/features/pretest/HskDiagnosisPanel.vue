<script setup lang="ts">
import { computed, onMounted, ref } from 'vue';
import { pretestApi, type PretestReport } from '../../shared/api/pretest';

const props = defineProps<{ report: PretestReport; automatic?: boolean; canAnalyze: boolean }>();
const diagnosis = ref(props.report.diagnosis);
const hasAnswers = computed(() => props.report.items.some(row => row.outcome !== 'skipped'));
const pending = ref(false);
const error = ref('');
const priority = computed(() => diagnosis.value?.tasks.find(task => task.code === diagnosis.value?.priority));
const outcome = { correct: '答对', incorrect: '答错', review: '开放作答', skipped: '跳过' };

async function generate() {
  if (!props.canAnalyze || !hasAnswers.value || diagnosis.value || pending.value) return;
  pending.value = true;
  error.value = '';
  try {
    diagnosis.value = await pretestApi.diagnose(props.report.id);
  } catch (reason) {
    error.value = (reason as Error).message;
  } finally {
    pending.value = false;
  }
}

onMounted(() => { if (props.automatic) void generate(); });
</script>

<template>
  <section v-if="diagnosis || canAnalyze" class="record-box hsk-panel" aria-label="HSK 读写综合诊断">
    <h2 class="record-title">HSK 读写综合诊断 <span v-if="diagnosis" class="record-tag">DeepSeek</span></h2>
    <template v-if="diagnosis">
      <p>{{ diagnosis.summary }}</p>
      <div v-if="priority" class="next-practice">
        <strong>优先练习 · HSK {{ priority.level }} 级参考任务</strong>
        <h3>{{ priority.title }}</h3>
        <p>{{ priority.practice }}</p>
      </div>
      <p class="muted">级别对应本卷的参考任务，不能换算为正式 HSK 成绩。本次未测听力与口语。</p>
      <details v-for="task in diagnosis.tasks" :key="task.code" :open="task.code === diagnosis.priority">
        <summary>
          <b>{{ task.skill === 'reading' ? '阅读' : '写作' }} · HSK {{ task.level }} 级</b>
          {{ task.title }}
          <small>{{ task.answered ? (task.correct === null ? '开放作答' : '答对 ' + task.correct + ' / ' + task.answered) : '暂无作答证据' }}</small>
        </summary>
        <div class="evidence">
          <span v-for="n in task.numbers" :key="n" class="record-tag" :data-tone="report.items[n-1].outcome">
            第 {{ n }} 题 · {{ outcome[report.items[n-1].outcome] }}
          </span>
        </div>
        <p v-if="task.observation">{{ task.observation }}</p>
        <p v-if="task.practice && task.code !== diagnosis.priority"><strong>试一试　</strong>{{ task.practice }}</p>
        <small v-for="source in new Set(task.numbers.map(n => report.items[n-1].reference))" :key="source">{{ source }}</small>
      </details>
    </template>
    <p v-else-if="!hasAnswers" class="muted">本次全部跳过，暂无可分析的读写作答。</p>
    <p v-else-if="pending" role="status">成绩已保存。DeepSeek 正在综合分析 {{ report.items.length }} 道题，你可以继续学习，稍后从前测报告查看。</p>
    <template v-else>
      <p v-if="error" role="alert">{{ error }}</p>
      <p class="muted">生成时会将全卷题目、作答和判分结果发送给 DeepSeek。</p>
      <button type="button" class="secondary" @click="generate">{{ error ? '重试综合诊断' : '生成 HSK 综合诊断' }}</button>
    </template>
  </section>
</template>

<style scoped>
.hsk-panel { margin:20px 0; line-height:1.65; }
.hsk-panel p { margin:8px 0 12px; }
.next-practice { border-radius:14px; background:var(--accent-soft); padding:16px 18px; }
.next-practice strong, summary b { font-size:14px; color:var(--accent-edge); }
.next-practice h3 { margin:4px 0; font-size:18px; }
.next-practice p { margin:4px 0 0; }
details { border-top:1px solid var(--line); padding:12px 0; }
summary { cursor:pointer; }
summary b { margin-right:12px; }
small { display:block; color:var(--muted); }
.evidence { display:flex; gap:6px; flex-wrap:wrap; margin:10px 0; }
</style>

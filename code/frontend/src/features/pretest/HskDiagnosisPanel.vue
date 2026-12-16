<script setup lang="ts">
import { computed, onMounted, ref } from 'vue';
import { pretestApi, type HskDiagnosis, type PretestReport } from '../../shared/api/pretest';

const props = defineProps<{ report: PretestReport; automatic?: boolean; canAnalyze: boolean }>();
const diagnosis = defineModel<HskDiagnosis>('diagnosis');
const placement = computed(() => diagnosis.value?.placement);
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
    <h2 class="record-title">HSK 3.0 读写综合诊断</h2>
    <template v-if="diagnosis">
      <h3 v-if="placement" class="estimate">{{ placement.headline }}</h3>
      <p>{{ diagnosis.summary }}</p>
      <p v-if="placement" class="basis">{{ placement.basis }}</p>
      <div v-if="priority" class="next-practice">
        <strong>下一步优先加强</strong>
        <h3>{{ priority.title }}</h3>
        <p>{{ priority.practice }}</p>
        <p v-if="placement?.writing_focus" class="writing-focus">写完后再检查一遍，是否做到“{{ placement.writing_focus }}”？</p>
      </div>
      <p class="muted">估计仅供选择学习任务。本次未测听力和口语，不能换算为正式 HSK 成绩。</p>
      <details class="task-list">
        <summary>查看 {{ diagnosis.tasks.length }} 组读写任务的分析与练习</summary>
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
      </details>
    </template>
    <p v-else-if="!hasAnswers" class="muted">本次全部跳过，暂无可分析的读写作答。</p>
    <p v-else-if="pending" role="status">成绩已保存。正在综合分析 {{ report.items.length }} 道题，你可以继续学习，稍后从前测报告查看。</p>
    <template v-else>
      <p v-if="error" role="alert">{{ error }}</p>
      <p class="muted">生成时会将全卷题目、作答和判分结果发送至 AI 服务。</p>
      <button type="button" class="secondary" @click="generate">{{ error ? '重试综合诊断' : '生成 HSK 综合诊断' }}</button>
    </template>
  </section>
</template>

<style scoped>
.hsk-panel { margin:20px 0; line-height:1.65; }
.hsk-panel p { margin:8px 0 12px; }
.estimate { margin:0; color:var(--accent-edge); font-size:clamp(21px,3vw,28px); line-height:1.4; }
.basis { color:var(--muted); font-size:15px; }
.task-list > summary { font-weight:650; color:var(--accent-edge); }
.task-list[open] > summary { margin-bottom:12px; }
.next-practice .writing-focus { margin-top:10px; font-size:15px; }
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

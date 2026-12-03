<script setup lang="ts">
import { ref } from 'vue';
import { contentApi, type BankQuestion, type ImportSummary } from '../../shared/api/content';
import { newRequestId } from '../../shared/api/planning';
const emit = defineEmits<{ close: [] }>();
type Tab = 'upload' | 'batches' | 'generate' | 'review' | 'published' | 'coverage' | 'units';
const tab = ref<Tab>('upload');
const csv = ref<File | null>(null);
const zip = ref<File | null>(null);
const busy = ref(false);
const error = ref('');
const summary = ref<ImportSummary | null>(null);
const issues = ref<{ row: number; field: string; message: string }[]>([]);
const confirmed = ref('');
const batches = ref<ImportSummary[]>([]);
const pending = ref<BankQuestion[]>([]);
const published = ref<BankQuestion[]>([]);
const coverage = ref<Record<string, unknown> | null>(null);
const units = ref<{ unit_id: string; title: string; topic_id: string; review_status: string; duration_minutes: number }[]>([]);
const generation = ref<{ generation_id?: string; status?: string; candidates?: { candidate_id: string; version: number; review_status: string; question: BankQuestion }[] } | null>(null);
const genCount = ref(2);
const genPoints = ref('问路;方位');
const genRef = ref('HSK 3.0 一等词汇 / 问路');
function pick(event: Event, kind: 'csv' | 'zip') {
  const file = (event.target as HTMLInputElement).files?.[0] ?? null;
  if (kind === 'csv') csv.value = file;
  else zip.value = file;
}
async function run(action: () => Promise<void>) {
  if (busy.value) return;
  busy.value = true; error.value = '';
  try { await action(); }
  catch (reason) { error.value = reason instanceof Error ? reason.message : '操作失败，请重试。'; }
  finally { busy.value = false; }
}
async function check() {
  if (!csv.value) return;
  await run(async () => {
    confirmed.value = '';
    const result = await contentApi.importQuestions(csv.value!, newRequestId(), zip.value ?? undefined);
    summary.value = result;
    issues.value = result.can_confirm ? [] : (await contentApi.errors(result.id)).issues;
  });
}
async function confirm() {
  if (!summary.value?.can_confirm) return;
  await run(async () => {
    const result = await contentApi.confirm(summary.value!.id);
    confirmed.value = `已导入 ${result.imported_count} 题，待内容审核。生成成功不会自动发布。`;
  });
}
async function loadReviewQueue() {
  const waiting = (await contentApi.listQuestions({ review_status: 'pending' })).items;
  const approved = (await contentApi.listQuestions({ review_status: 'approved' })).items.filter((item) => !item.published);
  return [...waiting, ...approved];
}
async function openTab(next: Tab) {
  tab.value = next;
  if (next === 'batches') await run(async () => { batches.value = (await contentApi.listImports()).items; });
  if (next === 'review') await run(async () => { pending.value = await loadReviewQueue(); });
  if (next === 'published') await run(async () => { published.value = (await contentApi.listQuestions({ published: 'true' })).items; });
  if (next === 'coverage') await run(async () => { coverage.value = await contentApi.coverage(); });
  if (next === 'units') await run(async () => { units.value = (await contentApi.listUnits()).items; });
}
async function review(item: BankQuestion, action: 'approve' | 'return') {
  const comment = action === 'return' ? window.prompt('退回原因', '请补充大纲依据') || '' : '';
  if (action === 'return' && !comment) return;
  await run(async () => {
    await contentApi.review(item.id, action, item.version, comment);
    pending.value = await loadReviewQueue();
  });
}
async function publish(item: BankQuestion) {
  await run(async () => {
    await contentApi.publish(item.id, item.version);
    pending.value = await loadReviewQueue();
  });
}
async function disable(item: BankQuestion) {
  const reason = window.prompt('停用原因', '内容需修订') || '';
  if (!reason) return;
  await run(async () => {
    await contentApi.disable(item.id, reason);
    published.value = (await contentApi.listQuestions({ published: 'true' })).items;
  });
}
async function generate() {
  await run(async () => {
    generation.value = await contentApi.generate({
      request_id: newRequestId(),
      standard_id: 'hsk-3.0-draft',
      level: '1',
      skill: 'reading',
      question_type: 'single_choice',
      knowledge_points: genPoints.value.split(/[;；,，]/).map((item) => item.trim()).filter(Boolean),
      syllabus_references: [genRef.value],
      count: genCount.value,
      topic_ids: ['travel'],
      unit_ids: ['travel-0'],
    });
  });
}
async function sendDraft(item: { candidate_id: string; version: number }) {
  await run(async () => {
    await contentApi.submitReview(item.candidate_id, item.version, newRequestId());
    generation.value = generation.value
      ? { ...generation.value, candidates: generation.value.candidates?.map((row) => row.candidate_id === item.candidate_id ? { ...row, review_status: 'pending' } : row) }
      : generation.value;
  });
}
async function dropDraft(item: { candidate_id: string }) {
  await run(async () => {
    await contentApi.discard(item.candidate_id);
    generation.value = generation.value
      ? { ...generation.value, candidates: generation.value.candidates?.filter((row) => row.candidate_id !== item.candidate_id) }
      : generation.value;
  });
}
async function setUnit(unitId: string, review_status: 'pending' | 'approved' | 'disabled') {
  await run(async () => {
    await contentApi.updateUnit(unitId, review_status);
    units.value = (await contentApi.listUnits()).items;
  });
}
</script>
<template>
  <section class="journey-panel question-bank">
    <button class="text-button" @click="emit('close')">← 返回学习</button>
    <h1>题库管理</h1>
    <p>导入和 AI 生成都只进入待审核。未审核题目不会出现在新的单元小测里；目录样例只在该单元还没有任何已发布题时使用。</p>
    <div class="bank-tabs">
      <button v-for="item in [
        ['upload','上传题库'],['batches','我的批次'],['generate','AI 候选题'],
        ['review','待审核'],['published','已发布'],['coverage','覆盖统计'],['units','课程审核'],
      ] as const" :key="item[0]" :class="{ active: tab === item[0] }" @click="openTab(item[0])">{{ item[1] }}</button>
    </div>
    <p v-if="error" class="account-error" role="alert">{{ error }}</p>
    <p v-if="busy" role="status">正在处理…</p>

    <template v-if="tab === 'upload'">
      <p>下载模板后按一行一题整理。检查通过才能确认导入；导入后进入待审核，不会直接进入正式题库。</p>
      <p><a class="text-button" :href="contentApi.templateUrl">下载 UTF-8 CSV 模板</a></p>
      <label>题目 CSV<input type="file" accept=".csv,text/csv" @change="pick($event, 'csv')"></label>
      <label>素材 ZIP（可选）<input type="file" accept=".zip,application/zip" @change="pick($event, 'zip')"></label>
      <div class="question-actions">
        <button class="primary" :disabled="!csv || busy" @click="check">{{ busy ? '正在检查…' : '检查文件' }}</button>
        <button class="secondary" :disabled="!summary?.can_confirm || busy" @click="confirm">确认导入待审核</button>
      </div>
      <p v-if="confirmed" role="status">{{ confirmed }}</p>
      <dl v-if="summary" class="import-summary">
        <div><dt>总题数</dt><dd>{{ summary.total }}</dd></div>
        <div><dt>可导入</dt><dd>{{ summary.importable }}</dd></div>
        <div><dt>错误</dt><dd>{{ summary.error_count }}</dd></div>
        <div><dt>重复</dt><dd>{{ summary.duplicate_count }}</dd></div>
        <div><dt>缺素材</dt><dd>{{ summary.missing_material }}</dd></div>
      </dl>
      <ul v-if="issues.length" class="import-issues">
        <li v-for="issue in issues" :key="issue.row + issue.field">第 {{ issue.row }} 行 · {{ issue.field }}：{{ issue.message }}</li>
      </ul>
    </template>

    <template v-else-if="tab === 'batches'">
      <p v-if="!batches.length">还没有导入批次。</p>
      <table v-else class="bank-table">
        <thead><tr><th>批次</th><th>状态</th><th>总题</th><th>错误</th><th>待审</th></tr></thead>
        <tbody>
          <tr v-for="item in batches" :key="item.id">
            <td>{{ item.id.slice(0, 8) }}</td><td>{{ item.status }}</td><td>{{ item.total }}</td>
            <td>{{ item.error_count }}</td><td>{{ item.pending_review ?? 0 }}</td>
          </tr>
        </tbody>
      </table>
    </template>

    <template v-else-if="tab === 'generate'">
      <p>候选草稿不能直接发布，也不计入已发布覆盖。没有模型密钥时使用规则模板，仍须人工审核。</p>
      <label>考点<input v-model="genPoints"></label>
      <label>大纲依据<input v-model="genRef"></label>
      <label>数量<input v-model.number="genCount" type="number" min="1" max="8"></label>
      <button class="primary" :disabled="busy" @click="generate">生成候选题</button>
      <ul v-if="generation?.candidates?.length" class="import-issues" style="color: inherit;">
        <li v-for="item in generation.candidates" :key="item.candidate_id">
          <strong>{{ item.question.prompt }}</strong>
          <span> · {{ item.review_status }}</span>
          <div class="question-actions">
            <button class="secondary" :disabled="item.review_status !== 'draft' || busy" @click="sendDraft(item)">送审</button>
            <button class="text-button" :disabled="item.review_status !== 'draft' || busy" @click="dropDraft(item)">丢弃</button>
          </div>
        </li>
      </ul>
    </template>

    <template v-else-if="tab === 'review'">
      <p>通过或退回须由非作者操作。通过后仍要显式发布。</p>
      <article v-for="item in pending" :key="item.id" class="plan-explanation">
        <p><strong>{{ item.prompt }}</strong></p>
        <p>答案：{{ item.options?.[item.answer ?? -1] }} · {{ item.syllabus_reference }}</p>
        <p>{{ item.explanation }}</p>
        <div class="question-actions">
          <button class="primary" :disabled="busy" @click="review(item, 'approve')">通过</button>
          <button class="secondary" :disabled="busy" @click="review(item, 'return')">退回</button>
          <button class="secondary" :disabled="busy || item.review_status !== 'approved'" @click="publish(item)">发布</button>
        </div>
      </article>
      <p v-if="!pending.length">当前没有待审核题目。已通过待发布的题请在筛选后发布；可切换到已发布页查看。</p>
    </template>

    <template v-else-if="tab === 'published'">
      <article v-for="item in published" :key="item.id" class="plan-explanation">
        <p><strong>{{ item.prompt }}</strong></p>
        <p>{{ item.standard_id }} · 等级 {{ item.level }} · {{ item.skill }}</p>
        <button class="secondary" :disabled="busy" @click="disable(item)">停用</button>
      </article>
      <p v-if="!published.length">还没有已发布题目。</p>
    </template>

    <template v-else-if="tab === 'coverage'">
      <p>{{ coverage?.note }}</p>
      <p>已发布去重 {{ coverage?.published_count ?? 0 }} 题；待审 {{ coverage?.pending_count ?? 0 }}；草稿 {{ coverage?.draft_count ?? 0 }}。</p>
      <p v-if="Array.isArray(coverage?.gaps)">缺口格子 {{ coverage.gaps.length }} 个（未定目标，不能签收内容完成）。</p>
    </template>

    <template v-else>
      <p>新学习安排只纳入已审核课程。停用后不会编进下一份计划。</p>
      <table class="bank-table">
        <thead><tr><th>单元</th><th>状态</th><th>时长</th><th></th></tr></thead>
        <tbody>
          <tr v-for="item in units" :key="item.unit_id">
            <td>{{ item.title }}</td>
            <td>{{ item.review_status }}</td>
            <td>{{ item.duration_minutes }} 分钟</td>
            <td>
              <button class="text-button" @click="setUnit(item.unit_id, 'approved')">通过</button>
              <button class="text-button" @click="setUnit(item.unit_id, 'disabled')">停用</button>
            </td>
          </tr>
        </tbody>
      </table>
    </template>
  </section>
</template>

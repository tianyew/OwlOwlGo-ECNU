<script setup lang="ts">
import { computed, ref } from 'vue';
import { readingLabel } from '../../shared/api/pretest';
import type { LearnerProfile } from '../../shared/api/learning';
import AppIcon from '../../shared/components/AppIcon.vue';

const props = defineProps<{ profile: LearnerProfile }>();
const emit = defineEmits<{ review: []; assessment: []; continue: [] }>();
const metrics = computed(() => [
  { title: '正式提交', value: props.profile.submission_count, icon: 'book', unit: '次' },
  { title: '不同题目', value: props.profile.evidence_count, icon: 'list', unit: '道', tone: 'daily' },
  { title: '重复练习', value: props.profile.repeat_count, icon: 'restart', unit: '次', tone: 'campus' },
]);
const selectedTopic = ref('');
const topics = computed(() => [...new Set(props.profile.knowledge_points.map(p => p.topic_title).filter(Boolean))]);
const points = computed(() => props.profile.knowledge_points.filter(
  p => !selectedTopic.value || p.topic_title === selectedTopic.value));
function status(value: string) {
  return ({ unmeasured: '尚未测评', insufficient: '证据不足', emerging: '初步证据', stable: '证据较多' } as Record<string, string>)[value] ?? value;
}
</script>
<template>
  <section class="learner-profile">
    <dl class="profile-counts" aria-label="作答记录">
      <div v-for="stat in metrics" :key="stat.title" class="record-box">
        <dt><span class="record-emblem" :data-tone="stat.tone"><AppIcon :name="stat.icon" /></span>{{ stat.title }}</dt>
        <dd>{{ stat.value }}<small>{{ stat.unit }}</small></dd>
      </div>
    </dl>
    <section class="record-box action-row">
      <div>
        <h3 class="record-title"><AppIcon name="target" />下一步练习</h3>
        <p class="record-copy" v-if="!profile.submission_count && !profile.baseline">完成前测，了解自己的学习起点。</p>
        <p class="record-copy" v-else>{{ profile.has_review_items ? '先回顾最近答错的题，看看哪些地方还需要巩固。' : '目前没有待复习错题，可以继续学习。' }}</p>
      </div>
      <button v-if="!profile.submission_count && !profile.baseline" class="primary" @click="emit('assessment')">开始前测</button>
      <template v-else>
        <button v-if="profile.has_review_items" class="primary" @click="emit('review')">去复习 <AppIcon name="arrow" /></button>
        <button :class="profile.has_review_items ? 'secondary' : 'primary'" @click="emit('continue')">继续学习</button>
      </template>
    </section>
    <section v-if="profile.directions && Object.keys(profile.directions).length">
      <h2 class="record-title">各方向最近表现</h2>
      <div class="directions">
        <article v-for="(item, key) in profile.directions" :key="key" class="record-box">
          <h3 class="record-title"><span class="record-emblem" :data-tone="key"><AppIcon :name="String(key)" /></span>{{ item.title }}</h3>
          <div class="ratio">最近答对 <strong>{{ item.distinct - item.remaining }} / {{ item.distinct }} 道</strong></div>
          <span class="record-bar green"><i :style="{width: 100 * (item.distinct - item.remaining) / item.distinct + '%'}"></i></span>
          <p class="record-copy">已改对 {{ item.corrected }} 道 · 待复习 {{ item.remaining }} 道</p>
          <p v-if="item.review" class="record-hint"><strong>练习 · {{ item.review.skill }}</strong><br>{{ item.review.task }}</p>
          <p v-else class="record-hint">{{ item.guidance }}</p>
        </article>
      </div>
    </section>
    <section v-if="profile.baseline" class="record-box">
      <h3 class="record-title"><AppIcon name="book" />读写前测起点</h3>
      <div class="baseline">
        <div><span>阅读</span><strong>{{ profile.baseline.reading_answered ? readingLabel(profile.baseline.reading_level) : '阅读题未作答' }}</strong></div>
        <div><span>基础书写</span><strong>答对 {{ profile.baseline.basic_correct }} / {{ profile.baseline.basic_total }} 题</strong></div>
        <div><span>开放写作 · 未计分</span><strong>已提交 {{ profile.baseline.open_submitted }} 题</strong></div>
        <div><span>全卷跳过</span><strong>{{ profile.baseline.skipped }} 题</strong></div>
      </div>
      <p class="record-hint"><AppIcon name="bulb" />{{ profile.baseline.guidance }}</p>
    </section>
    <section v-if="profile.knowledge_points.length" class="record-box">
      <div class="point-head">
        <h3 class="record-title"><AppIcon name="chart" />知识点正确率</h3>
        <select v-if="topics.length > 1" v-model="selectedTopic" aria-label="按学习方向筛选知识点">
          <option value="">全部方向</option><option v-for="topic in topics" :key="topic">{{ topic }}</option>
        </select>
      </div>
      <p class="record-copy">按最近正确率从低到高排列。同一道题重做只更新最近表现，变式练习单独统计。</p>
      <div class="knowledge">
        <div v-for="point in points" :key="point.point_id ?? point.name" class="point" :class="{ weak: (point.latest_score ?? 0) < 70 }">
          <small>{{ point.topic_title }} · {{ point.point_kind === 'word' ? '词汇运用' : point.point_kind === 'category' ? '题型' : '考点' }}</small>
          <div class="ratio"><strong>{{ point.name }}</strong><b>最近 {{ point.latest_score }}%</b></div>
          <span class="record-bar"><i :style="{width: point.latest_score + '%'}"></i></span>
          <small>首次作答 {{ point.score }}% · {{ point.evidence_count }} 道不同题目 · {{ status(point.evidence_status) }}</small>
          <div v-if="point.practice_count" class="variant-stat"><AppIcon name="target" /> 变式练习答对 {{ point.practice_correct }} / {{ point.practice_count }} 题</div>
        </div>
      </div>
      <details v-if="profile.category_scores?.length">
        <summary>按题型查看最近表现</summary>
        <p v-for="category in profile.category_scores" :key="category.name" class="ratio">
          <span>{{ category.name }}</span><strong>{{ category.latest_correct }} / {{ category.evidence_count }} 题</strong>
        </p>
      </details>
    </section>
    <section v-if="profile.evidence_count || !profile.baseline" class="record-box">
      <h3 class="record-title"><AppIcon name="list" />能力矩阵</h3>
      <div class="matrix" tabindex="0" role="region" aria-label="能力矩阵，可横向滚动">
        <table class="profile-table">
          <caption>首次作答正确率 · — 表示尚未测评</caption>
          <thead><tr><th scope="col">能力维度</th><th v-for="cell in profile.matrix[0]?.cells" :key="cell.bloom" scope="col">{{ cell.name }}</th></tr></thead>
          <tbody><tr v-for="dimension in profile.matrix" :key="dimension.dimension">
            <th scope="row">{{ dimension.name }}</th>
            <td v-for="cell in dimension.cells" :key="cell.bloom" :class="{ empty: cell.score === null, good: (cell.score ?? 0) >= 80 }">
              <strong>{{ cell.score === null ? '—' : cell.score + '%' }}</strong>
              <small :class="{ 'sr-only': cell.score === null }">{{ status(cell.evidence_status) }} · {{ cell.evidence_count }} 题</small>
            </td>
          </tr></tbody>
        </table>
      </div>
      <details class="record-copy"><summary>如何理解学习画像</summary><p>{{ profile.scope }}</p><p>矩阵统计各方向的正式作答和旧版拼音前测。读写前测单独展示。1 道为证据不足，2–4 道为初步证据，5 道及以上为证据较多。</p></details>
    </section>
  </section>
</template>

<style scoped>
.learner-profile { display:grid; grid-template-columns:minmax(0,1fr); gap:20px; container-type:inline-size; }
.profile-counts,.directions,.knowledge,.baseline { display:grid; gap:16px; margin:0; }
.profile-counts { grid-template-columns:repeat(3,minmax(0,1fr)); }
.profile-counts > div,.profile-counts dt,.action-row,.ratio { display:flex; gap:12px; align-items:center; }
.profile-counts > div { justify-content:space-between; flex-wrap:wrap; padding:18px; }
.profile-counts dt,.baseline span,.knowledge small { color:var(--muted); font-size:14px; }
.profile-counts dd { font-size:28px; font-weight:750; margin:0; line-height:1.3; }
.profile-counts small { font-size:13px; font-weight:500; margin-left:4px; }
.action-row { flex-wrap:wrap; border-color:var(--accent-line); background:linear-gradient(105deg,#eef7ff,white); }
.action-row > div { margin-right:auto; }
.action-row h3,.action-row p { margin:0; }
.action-row button { font-size:14px; padding:10px 16px; }
.action-row button .app-icon { width:17px; height:17px; }
.directions { grid-template-columns:repeat(auto-fit,minmax(min(340px,100%),1fr)); }
.knowledge { grid-template-columns:repeat(auto-fit,minmax(min(245px,100%),1fr)); gap:22px 32px; }
.ratio { justify-content:space-between; font-size:15px; }
.ratio b { color:var(--accent-edge); font-size:14px; }
.point-head,.variant-stat { display:flex; align-items:center; gap:8px; flex-wrap:wrap; }
.point-head { justify-content:space-between; }
.point-head select { padding:8px 12px; border:1px solid #d2e1ef; border-radius:10px; background:white; color:inherit; font:inherit; }
.point { min-width:0; padding:14px; background:#f5f9ff; border-radius:16px; overflow-wrap:anywhere; }
.point .ratio { margin:6px 0; flex-wrap:wrap; }
.point.weak { background:#fff8ed; }
.point.weak b { color:#985213; }
.point.weak .record-bar i { background:#ec9a3e; }
.variant-stat { color:#17674f; font-size:14px; margin-top:8px; }
.variant-stat svg { width:16px; height:16px; }
.record-bar { margin:8px 0; }
.baseline { grid-template-columns:1.6fr repeat(3,1fr); }
.baseline strong { display:block; font-size:16px; margin-top:4px; }
.matrix { overflow-x:auto; }
.profile-table { width:100%; min-width:670px; border-spacing:5px; text-align:center; }
.profile-table caption,.profile-table th:first-child { text-align:left; }
.profile-table th { font-size:14px; padding:6px; }
.profile-table td { padding:9px 3px; border-radius:9px; background:#fff4de; color:#905212; }
.profile-table td.good { background:#dcf6ec; color:#076649; }
.profile-table td.empty { background:#f4f6f9; color:#8493a7; }
.profile-table small { display:block; font-size:11px; }
summary { margin-top:14px; cursor:pointer; }
@container (max-width:810px) {
  .profile-counts { gap:8px; }
  .profile-counts > div { display:block; padding:12px 4px; text-align:center; }
  .profile-counts dt { flex-direction:column; gap:4px; font-size:13px; }
  .profile-counts dd { font-size:23px; }
  .baseline { grid-template-columns:1fr 1fr; }
}
</style>

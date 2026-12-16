<script setup lang="ts">
import type { LearnerProfile as Profile, QuizResult, StageReport } from '../../shared/api/learning';
import AppIcon from '../../shared/components/AppIcon.vue';
import LearnerProfile from './LearnerProfile.vue';
defineProps<{ topic: string; summary?: StageReport['summary']; result: QuizResult; assessment?: QuizResult; completed: number; topicComplete: boolean; profile: Profile; canRetry?: boolean }>();
const emit = defineEmits<{ plan: []; retry: []; review: [] }>();
</script>
<template>
  <section class="final-report">
    <h1 class="record-heading">{{ topic }} · 学习回顾</h1>
    <div class="result-band">
      <div class="score-ring" :style="{ '--score': result.score + '%' }">
        <strong class="report-score">{{ result.score }}<small> / 100</small></strong>
      </div>
      <div>
        <span class="record-tag"><AppIcon name="chart" />本次方向后测</span>
        <h2>{{ topicComplete ? '本方向已完成' : '继续巩固本方向' }}</h2>
        <p>答对 {{ result.correct }} / {{ result.total }} 题 · 当前累计完成 {{ completed }} / 5 个单元</p>
        <span class="segments" aria-hidden="true"><i v-for="n in 5" :key="n" :class="{ filled: n <= completed }"></i></span>
        <small>方向完成条件为 5 个单元均通过，且曾通过方向后测。</small>
      </div>
    </div>
    <p v-if="assessment" class="record-copy">本轮拼音与声调前测 {{ assessment.score }} / 100。前后测内容不同，分数分别展示。</p>
    <p v-if="result.created_at" class="record-copy">提交于 {{ new Date(result.created_at).toLocaleString('zh-CN', { dateStyle:'medium', timeStyle:'short' }) }}</p>
    <article v-if="summary" class="record-box">
      <h2 class="record-title"><AppIcon name="target" />本次学习小结</h2>
      <div v-if="summary.new_total" class="summary-line">
        <span>本方向此前小测没做过的题，本次答对 {{ summary.new_correct }} / {{ summary.new_total }} 道。</span>
        <span class="record-bar"><i :style="{ width: 100 * summary.new_correct / summary.new_total + '%' }"></i></span>
      </div>
      <div v-if="summary.missed_total" class="summary-line">
        <span>小测错题再次出现 {{ summary.missed_total }} 道，已答对 {{ summary.recovered }} 道。</span>
        <span class="record-bar green"><i :style="{ width: 100 * summary.recovered / summary.missed_total + '%' }"></i></span>
      </div>
      <p class="record-hint"><AppIcon name="bulb" /><template v-if="summary.review">建议巩固「{{ summary.review.skill }}」。{{ summary.review.task }}</template>
        <template v-else>本次全部答对。试着换一个情境，独立运用本方向学过的表达。</template>
      </p>
    </article>
    <h2 class="record-title accumulated">当前累计学习画像</h2>
    <LearnerProfile :profile="profile" @review="emit('review')" @continue="emit('plan')" />
    <div class="question-actions"><button class="secondary" @click="emit('review')">去复习</button><button class="secondary" @click="emit('plan')">回到学习规划</button><button v-if="canRetry" class="primary" @click="emit('retry')">重新进行后测 →</button></div>
    <p v-if="!canRetry">如需重做这个方向的后测，请先在学习规划中选择该方向。</p>
  </section>
</template>


<style scoped>
.result-band { display:flex; flex-wrap:wrap; padding:clamp(18px,3vw,36px); align-items:center; gap:24px; border-radius:20px; background:linear-gradient(110deg,#e0efff,#eff8ff); }
.score-ring { width:142px; aspect-ratio:1; padding:11px; border-radius:50%; background:conic-gradient(var(--accent) var(--score), #cbdff6 0); }
.score-ring .report-score { display:grid; place-content:center; background:white; border-radius:50%; height:100%; text-align:center; font-size:38px; }
.score-ring small { font-size:14px; letter-spacing:normal; }
.result-band > div + div { flex:1 1 245px; }
.result-band h2 { font-size:23px; margin:6px 0; }
.result-band p { margin:0; font-size:15px; }
.segments { display:flex; gap:5px; margin:12px 0 6px; max-width:370px; }
.segments i { flex:1; height:8px; border-radius:6px; background:#cbdff6; }
.segments .filled { background:var(--accent); }
.summary-line { display:flex; flex-wrap:wrap; align-items:center; gap:10px; margin:12px 0; font-size:15px; }
.summary-line .record-bar { flex:1 1 120px; }
.accumulated { margin-top:28px; }
@media (max-width:600px) { .score-ring { margin:auto; } }
</style>

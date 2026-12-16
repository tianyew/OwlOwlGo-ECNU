<script setup lang="ts">
import { computed, onMounted, ref } from 'vue';
import { learningApi, type LearnerProfile, type ReviewItem } from '../../shared/api/learning';
import AppIcon from '../../shared/components/AppIcon.vue';
import ReviewArt from './ReviewArt.vue';
import VariantExercise from './VariantExercise.vue';

defineProps<{ courseAvailable: (item: ReviewItem) => boolean; topicName: (item: ReviewItem) => string }>();
const emit = defineEmits<{ back: []; course: [ReviewItem]; assessment: []; practiced: [LearnerProfile] }>();
const items = ref<ReviewItem[]>([]);
const current = ref(0);
const selected = computed(() => items.value[current.value]);
const loading = ref(true);
const error = ref('');
const targeted = ref(true);
const list = ref<HTMLElement>();
const date = new Intl.DateTimeFormat('zh-CN', { month: 'short', day: 'numeric' });
function choose(index: number) {
  current.value = index;
  const button = list.value?.children[index] as HTMLElement | undefined;
  if (button && list.value) {
    const offset = button.offsetTop - (list.value.clientHeight - button.offsetHeight) / 2;
    list.value.scrollTop = Math.max(0, offset);
  }
}
async function load(mode = targeted.value) {
  if (loading.value && items.value.length) return;
  targeted.value = mode;
  loading.value = true;
  error.value = '';
  try {
    items.value = (await learningApi.review(mode)).items;
    current.value = 0;
  } catch (reason) {
    error.value = reason instanceof Error ? reason.message : '错题加载失败。';
  } finally { loading.value = false; }
}
onMounted(() => load());
</script>

<template>
  <section class="review-page">
    <button class="text-button" @click="emit('back')">← 返回学习记录</button>
    <div class="review-banner">
      <div>
        <h1>错题复习</h1>
        <p>{{ targeted ? '优先复习最近容易出错的知识点' : '从最近答错的题目开始复习' }} · 最多 10 道</p>
      </div>
      <ReviewArt />
    </div>
    <div class="review-toolbar">
      <div class="mode" role="group" aria-label="复习排序">
        <button :disabled="loading" :aria-pressed="targeted" @click="!targeted && load(true)"><AppIcon name="target" />针对性复习</button>
        <button :disabled="loading" :aria-pressed="!targeted" @click="targeted && load(false)"><AppIcon name="list" />全部错题</button>
      </div>
      <span v-if="!loading && !error">本组 {{ items.length }} 道题</span>
    </div>
    <p v-if="loading" class="record-box blank" role="status">正在加载错题…</p>
    <div v-else-if="error" class="record-box blank" role="alert">{{ error }} <button class="secondary" @click="load()">重试</button></div>
    <div v-else-if="!items.length" class="record-box blank">
      <AppIcon name="check" /><h2>目前没有待复习的错题</h2><p>后续测验中答错的题会出现在这里。</p>
    </div>
    <div v-else-if="selected" class="review-work">
      <nav ref="list" class="question-list" aria-label="错题列表">
        <button v-for="(item, i) in items" :key="item.source_question_id"
          :aria-label="'第 ' + (i + 1) + ' 题 ' + item.prompt" :aria-current="current === i ? 'step' : undefined"
          @click="current = i">
          <span class="number">{{ i + 1 }}</span>
          <span class="entry">
            <strong>{{ item.prompt }}</strong>
            <span class="meta"><span>{{ topicName(item) }}</span>
              <span v-if="item.variant_status === 'answered'">已练变式</span>
              <time v-if="item.last_submitted_at" :datetime="item.last_submitted_at" :title="new Date(item.last_submitted_at).toLocaleString()">{{ date.format(new Date(item.last_submitted_at)) }}</time>
            </span>
          </span>
        </button>
      </nav>
      <article class="record-box question-detail">
        <div class="review-top">
          <span class="record-tag" :data-tone="selected.topic_id"><AppIcon :name="selected.topic_id || 'book'" />{{ topicName(selected) }}</span>
          <span>{{ selected.category }}</span>
          <span class="step">{{ current + 1 }} / {{ items.length }}</span>
        </div>
        <div :key="JSON.stringify([selected.submission_id, selected.source_question_id])">
          <h2 aria-live="polite">{{ selected.prompt }}</h2>
          <p v-if="selected.example" class="material">{{ selected.example }}</p>
          <div class="answers">
            <div class="miss"><span><AppIcon name="close" />你的答案</span><strong>{{ selected.options[selected.selected_index] }}</strong></div>
            <div class="hit"><span><AppIcon name="check" />正确答案</span><strong>{{ selected.options[selected.correct_index] }}</strong></div>
          </div>
          <section class="explain">
            <h3><AppIcon name="bulb" />答案解析</h3>
            <p>{{ selected.explanation.replace(/。{2,}/g, '。') }}</p>
            <details v-if="selected.reason"><summary>为什么推荐这道题？</summary><p>{{ selected.reason }}</p></details>
          </section>
          <VariantExercise v-if="selected.practice_available" :item="selected"
            @ready="selected.variant_status = 'ready'"
            @practiced="selected.variant_status = 'answered'; emit('practiced', $event)" />
        </div>
        <div class="review-actions">
          <button v-if="courseAvailable(selected)" class="text-button" @click="emit('course', selected)"><AppIcon name="book" />查看原课程</button>
          <button v-else-if="selected.quiz_id === 'assessment'" class="text-button" @click="emit('assessment')"><AppIcon name="book" />查看前测报告</button>
          <div v-if="items.length > 1" class="pager">
            <button class="secondary" :disabled="current === 0" @click="choose(current - 1)">上一题</button>
            <button v-if="current < items.length - 1" class="primary" @click="choose(current + 1)">下一题 <AppIcon name="arrow" /></button>
            <button v-else class="primary" @click="emit('back')">返回记录</button>
          </div>
        </div>
      </article>
    </div>
  </section>
</template>

<style scoped>
.review-page { container-type:inline-size; padding:6px 0 60px; overflow-wrap:anywhere; }
.review-banner,.review-toolbar,.mode,.mode button,.meta,.review-top,.answers span,.explain h3,.review-actions,.pager { display:flex; align-items:center; }
.review-banner,.review-toolbar,.meta { justify-content:space-between; }
.review-banner { padding:0 clamp(20px,3cqw,38px); margin-top:8px; border-radius:22px; background:linear-gradient(110deg,#e2f2ff,#edf5ff 64%,#d4eaff); overflow:hidden; }
.review-banner h1 { font-size:clamp(26px,3.3cqw,34px); margin:0; line-height:1.35; }
.review-banner p { font-size:14px; color:#435e7a; margin:7px 0 0; }
.review-banner svg { width:225px; height:122px; flex:none; }
.review-toolbar { margin:20px 0 16px; color:var(--muted); font-size:14px; }
.mode { padding:4px; background:#e7ecf2; border-radius:14px; gap:3px; }
.mode button { gap:7px; border:0; padding:9px 16px; border-radius:11px; font-weight:650; color:#506078; background:none; }
.mode button[aria-pressed=true] { background:white; color:var(--accent-edge); box-shadow:0 2px 5px #243d601a; }
.mode .app-icon,.explain .app-icon { width:19px; height:19px; }
.review-work { display:grid; grid-template-columns:minmax(252px,31%) minmax(0,1fr); gap:20px; align-items:start; }
.question-list { display:grid; position:relative; max-height:595px; gap:10px; overflow:auto; padding:4px; margin:-4px; scrollbar-width:thin; }
.question-list button { border:1px solid #dfe5ed; border-radius:16px; padding:16px; background:white; color:var(--ink); display:flex; align-items:flex-start; gap:12px; text-align:left; }
.question-list button:hover { border-color:var(--accent-line); }
.question-list [aria-current] { background:var(--accent-soft); border-color:var(--accent); box-shadow:inset 0 0 0 .5px var(--accent); color:var(--accent-edge); }
.number { display:grid; place-items:center; flex:none; color:#54667b; background:#edf1f6; width:29px; height:29px; border-radius:10px; font-size:14px; font-weight:750; }
[aria-current] .number { background:var(--accent); color:white; }
.entry { flex:1; min-width:0; }
.entry strong { display:-webkit-box; -webkit-line-clamp:2; -webkit-box-orient:vertical; overflow:hidden; font-size:15px; line-height:1.55; }
.meta { color:var(--muted); margin-top:9px; font-size:12px; gap:5px; }
.question-detail { min-width:0; padding:clamp(20px,3cqw,34px); }
.review-top { gap:10px; font-size:13px; color:var(--muted); flex-wrap:wrap; }
.step { margin-left:auto; font-variant-numeric:tabular-nums; font-weight:650; }
.question-detail h2 { font-size:clamp(20px,2.25cqw,25px); line-height:1.5; margin:20px 0; }
.material { white-space:pre-wrap; }
.answers { display:grid; grid-template-columns:1fr 1fr; gap:14px; }
.answers > div { padding:17px; border-radius:15px; border:1px solid; }
.answers .miss { color:#b93b3c; background:#fff4f2; border-color:#ffdad5; }
.answers .hit { color:#087450; background:#edfbf4; border-color:#bdebd6; }
.answers span { font-size:13px; gap:7px; font-weight:650; }
.answers .app-icon,.blank .app-icon { background:#df5d59; color:white; width:19px; height:19px; padding:3px; stroke-width:3; border-radius:50%; }
.answers .hit .app-icon,.blank .app-icon { background:#18a977; }
.answers strong { display:block; font-size:18px; margin-top:9px; }
.explain { padding:18px 0; }
.explain h3 { gap:7px; font-size:16px; margin:0; }
.explain .app-icon { color:#cc8300; }
.explain p { font-size:15px; margin:8px 0; line-height:1.8; }
.explain details { margin:10px 0 0; padding:0; color:var(--muted); font-size:13px; }
.explain summary { cursor:pointer; padding:0; }
.question-detail .review-actions { border-top:1px solid var(--line); padding:18px 0 0; gap:12px; flex-wrap:wrap; margin:0; }
.pager { margin-left:auto; gap:10px; }
.pager button { padding:9px 16px; min-height:40px; font-size:14px; }
.pager .app-icon { width:16px; height:16px; }
.blank { padding:36px; text-align:center; }
.blank .app-icon { width:46px; height:46px; padding:10px; }
@container (max-width: 810px) {
  .review-work { grid-template-columns: minmax(0,1fr); gap:14px; }
  .question-list { display:flex; flex-wrap:wrap; gap:7px; }
  .question-list button { padding:0; border-radius:11px; }
  .number { width:38px; height:38px; background:transparent; }
  .entry { display:none; }
}
@container (max-width: 560px) {
  .review-banner { padding:18px 16px; }
  .review-banner svg { width:28%; height:auto; }
  .review-banner p { font-size:12px; }
  .review-toolbar { margin:14px 0; }
  .review-toolbar > span { display:none; }
  .mode { width:100%; }
  .mode button { flex:1; justify-content:center; padding:9px 3px; gap:4px; font-size:13px; }
  .question-detail { padding:16px; }
  .answers { grid-template-columns:1fr; gap:9px; }
  .answers > div { padding:12px; }
  .answers strong { font-size:16px; margin-top:4px; }
  .pager { width:100%; }
  .pager button { flex:1; }
}
</style>

<script setup lang="ts">
import { onMounted, ref } from 'vue';
import { learningApi, type LearnerProfile, type ReviewItem, type ReviewVariant } from '../../shared/api/learning';
import AppIcon from '../../shared/components/AppIcon.vue';

const props = defineProps<{ item: ReviewItem }>();
const emit = defineEmits<{ ready: []; practiced: [LearnerProfile] }>();
const variant = ref<ReviewVariant>();
const choice = ref<number>();
const busy = ref(false);
const error = ref('');

async function open() {
  if (busy.value) return;
  busy.value = true; error.value = '';
  try {
    const data = await learningApi.openVariant(props.item);
    variant.value = data;
    choice.value = data.result?.selected_index;
    if (!data.result) emit('ready');
  } catch (reason) {
    error.value = reason instanceof Error ? reason.message : '新题暂时无法加载，请稍后重试。';
  } finally { busy.value = false; }
}
async function submit() {
  if (!variant.value || variant.value.result || choice.value === undefined || busy.value) return;
  busy.value = true; error.value = '';
  try {
    const response = await learningApi.answerVariant(variant.value.id, choice.value);
    variant.value = response.variant;
    emit('practiced', response.profile);
  } catch (reason) {
    error.value = reason instanceof Error ? reason.message : '提交未确认，请重试。';
  } finally { busy.value = false; }
}
onMounted(() => {
  if (props.item.variant_status === 'ready' || props.item.variant_status === 'answered') void open();
});
</script>

<template>
  <section class="transfer" aria-label="AI 变式练习" :aria-busy="busy">
    <div class="transfer-title">
      <span class="symbol"><AppIcon name="target" /></span>
      <div><h3>换个情境练一题</h3>
        <small>AI 变式练习 · {{ item.point?.name || item.category }} · 不计入正式成绩</small></div>
    </div>
    <button v-if="!variant" class="primary start" :disabled="busy" @click="open">
      {{ busy ? '正在准备练习…' : error ? '重新加载' : '开始练习' }} <AppIcon name="arrow" />
    </button>
    <template v-else>
      <fieldset :disabled="busy || Boolean(variant.result)">
        <legend>{{ variant.prompt }}</legend>
        <label v-for="(option, index) in variant.options" :key="index"
          :class="{ chosen: choice === index, hit: variant.result?.correct_index === index,
                    miss: variant.result && choice === index && !variant.result.is_correct }">
          <input v-model="choice" type="radio" :name="variant.id" :value="index">
          <span>{{ option }}</span>
          <AppIcon v-if="variant.result?.correct_index === index" name="check" />
          <AppIcon v-else-if="variant.result && choice === index" name="close" />
        </label>
      </fieldset>
      <button v-if="!variant.result" class="primary" :disabled="choice === undefined || busy" @click="submit">
        {{ busy ? '正在核对…' : '提交练习' }}
      </button>
      <div v-else class="feedback" role="status">
        <strong>{{ variant.result.is_correct ? '答对了！' : '正确答案是「' + variant.options[variant.result.correct_index] + '」' }}</strong>
        <p>{{ variant.result.explanation }}</p>
        <small>已记入知识点练习记录。原题在正式测验中答对后移出错题列表。</small>
      </div>
    </template>
    <p v-if="error" role="alert">{{ error }}</p>
  </section>
</template>

<style scoped>
.transfer { margin:20px 0; padding:18px; border:1px solid #c9def6; border-radius:18px; background:#f4f9ff; overflow-wrap:anywhere; }
.transfer-title,.symbol,label { display:flex; align-items:center; gap:12px; }
.transfer h3,.transfer p { margin:0; }
.transfer small { color:#4b6583; line-height:1.7; }
.symbol { width:40px; height:40px; flex:none; justify-content:center; color:#0965bf; background:#e0efff; border-radius:13px; }
.transfer .start { margin-top:16px; }
fieldset { min-width:0; padding:0; margin:18px 0; border:0; }
legend { padding:0; font-weight:650; line-height:1.65; }
label { margin-top:10px; padding:12px; border:2px solid #dde7f2; background:white; border-radius:13px; cursor:pointer; }
input { width:18px; height:18px; margin:0; accent-color:#076bcd; flex:none; }
label span { flex:1; }
label.chosen { border-color:#2982ec; }
label.hit { background:#e4f8ef; border-color:#62b897; color:#126348; }
label.miss { background:#fff3ed; border-color:#ebac8d; color:#96411a; }
.feedback { display:grid; gap:5px; line-height:1.7; }
.transfer [role=alert] { margin-top:12px; color:#923317; }
</style>

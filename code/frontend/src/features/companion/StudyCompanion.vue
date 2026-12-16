<script setup lang="ts">
import { nextTick, ref, toRef, watch } from 'vue';
import AppIcon from '../../shared/components/AppIcon.vue';
import OwlAvatar from './OwlAvatar.vue';
import CompanionMemorySettings from './CompanionMemorySettings.vue';
import type { CompanionContext } from './demo';
import { useCompanion } from './useCompanion';
import { useCompanionFloating } from './useCompanionFloating';

const props = defineProps<{ context: CompanionContext; dock?: HTMLElement }>();
const open = ref(false);
const launcher = ref<HTMLButtonElement>();
const editor = ref<HTMLTextAreaElement>();
const restorer = ref<HTMLButtonElement>();
const { hidden, dragging, widgetStyle, panelStyle, pointerDown, pointerMove, pointerEnd,
  consumeClick, moveKey, setHidden } = useCompanionFloating();
const { session, input, practice, busy, error, preferences, preferencesReady, savingPreferences,
  selected, pending, allowed, blockedReason, question, questionState, waiting, messages,
  act, send, startPractice, togglePreferences, retry, reload } = useCompanion(toRef(props, 'context'), open);
async function close() { open.value = false; await nextTick(); launcher.value?.focus(); }
async function toggle() {
  if (open.value) return close();
  open.value = true; await nextTick(); editor.value?.focus();
}
function launcherClick(event: MouseEvent) { if (!consumeClick(event)) void toggle(); }
async function hide() {
  open.value = false; setHidden(true);
  await nextTick(); restorer.value?.focus();
}
async function show() {
  setHidden(false);
  await nextTick(); launcher.value?.focus();
}
function keydown(event: KeyboardEvent) {
  if (event.key !== 'Enter' || event.shiftKey || event.isComposing || event.keyCode === 229) return;
  event.preventDefault(); void send();
}
watch(busy, async value => {
  if (!value && open.value && (document.activeElement === document.body || document.activeElement === launcher.value)) {
    await nextTick(); editor.value?.focus();
  }
});
</script>

<template>
  <Teleport v-if="dock" :to="dock">
    <button v-if="hidden" ref="restorer" class="companion-inline" type="button" aria-label="显示 AI 伴学" @click="show">显示伴学</button>
    <button v-else ref="launcher" class="companion-inline" type="button" :aria-expanded="open"
      :aria-label="open ? '收起 AI 伴学' : '打开 AI 伴学：小鸮'" aria-controls="study-companion-panel" @click="toggle">
      <span><OwlAvatar /></span>AI 伴学
    </button>
  </Teleport>
  <Teleport to="body">
    <div class="study-companion" :class="{ 'companion-dragging': dragging }" :style="widgetStyle">
      <button v-if="hidden && !dock" ref="restorer" type="button" class="companion-restore" aria-label="显示 AI 伴学" @click="show">‹ 伴学</button>
      <template v-else>
      <section v-if="open" id="study-companion-panel" class="companion-panel" :style="panelStyle" role="dialog" aria-modal="false" aria-labelledby="study-companion-title" @keydown.esc.stop.prevent="close">
        <header class="companion-header">
          <span class="companion-header-avatar"><OwlAvatar /></span>
          <div class="companion-heading"><h2 id="study-companion-title">小鸮 <span>AI 伴学</span></h2><p>一个问题，一小步。</p></div>
          <button type="button" class="companion-hide-text" aria-label="隐藏伴学悬浮形象" @click="hide">隐藏</button>
          <button type="button" class="companion-icon-button" aria-label="收起 AI 伴学" @click="close">×</button>
        </header>
        <div class="companion-context"><AppIcon name="book" /><span>{{ context.label }}</span></div>
        <div v-if="!allowed" class="companion-notice" role="status">{{ blockedReason }}</div>
        <template v-else>
          <div class="companion-notice"><strong>本课重点</strong>：{{ session?.lesson.goal || context.lesson?.goal || '可以随时回到本课继续学习' }}</div>
          <label class="companion-preferences"><input type="checkbox" :checked="preferences.proactive_hints" :disabled="!preferencesReady || savingPreferences" @change="togglePreferences" />允许主动提示 <small>连续答错时只邀请求助</small></label>
        </template>
        <div class="companion-transcript">
          <CompanionMemorySettings v-if="allowed" :key="context.key" :disabled="waiting" @changed="reload" />
          <p v-if="allowed && !messages.length">可以聊中文、日常生活或其他问题，也能一起练习本课内容。</p>
          <section v-if="allowed && practice && question && session" class="companion-practice" aria-label="独立练习">
            <h3>独立练习 <small>不计正式成绩</small></h3>
            <nav class="companion-question-map" aria-label="练习题目"><button v-for="(item, index) in session.questions" :key="item.id" type="button" :aria-current="item.id === question.id ? 'step' : undefined" :disabled="waiting" @click="act('select_question', '', item.id)">{{ index + 1 }}</button></nav>
            <fieldset :disabled="waiting"><legend>{{ question.prompt }}</legend><label v-for="(option, index) in question.options" :key="index"><input v-model="selected" type="radio" :value="index" :name="question.id" />{{ option }}</label></fieldset>
            <p v-if="questionState?.last_is_correct !== null" role="status">{{ questionState?.last_is_correct ? '回答正确，可以再试试用自己的话表达。' : '这次还不正确，可以再试一次或主动求助。' }}</p>
            <p v-if="preferences.proactive_hints && (questionState?.wrong_streak ?? 0) >= 2 && (questionState?.hint_level ?? 0) < 4" role="status">需要一点提示吗？</p>
            <p>当前帮助级别：{{ questionState?.hint_level ?? 0 }} / 4</p>
            <div class="companion-actions"><button type="button" :disabled="selected === null || waiting" @click="act('answer')">确认选择</button><button type="button" :disabled="waiting" @click="act('pause')">保存并返回</button></div>
          </section>
          <div class="companion-messages" role="log" aria-label="伴学对话" aria-live="polite" tabindex="0">
            <template v-for="message in messages" :key="message.id">
              <article class="companion-message companion-message-user"><span class="companion-message-author">你</span><p>{{ message.question }}</p></article>
              <article class="companion-message companion-message-assistant"><span class="companion-message-author">小鸮 · {{ message.feedback.source === 'ai' ? 'AI 生成' : '备用提示' }}<template v-if="message.feedback.content_kind !== 'chat'"> · 帮助级别 {{ message.feedback.level }}</template></span><p>{{ message.feedback.text }}</p>
                <details v-if="message.feedback.retrieval?.status === 'used' && message.feedback.retrieval.sources.length" class="companion-sources">
                  <summary>参考资料 · {{ message.feedback.retrieval.sources.length }} 条</summary>
                  <ul><li v-for="source in message.feedback.retrieval.sources" :key="source.chunk_id"><strong>{{ source.title }}</strong><br>{{ source.source }} · 第 {{ source.content_version }} 版</li></ul>
                </details>
                <small v-else-if="message.feedback.retrieval?.status === 'empty'" class="companion-rag-note">知识库暂无匹配资料，本次未使用知识库资料。</small>
                <small v-else-if="message.feedback.retrieval?.status === 'unavailable'" class="companion-rag-note">知识库暂不可用，本次未使用知识库资料。</small>
                <small v-else-if="message.feedback.retrieval?.status === 'filtered'" class="companion-rag-note">本次未使用知识库资料。</small>
              </article>
            </template>
          </div>
          <p v-if="allowed && (busy || session?.pending_event)" role="status">{{ session?.pending_event || pending ? '正在确认生成结果…' : '正在读取练习记录…' }}</p>
          <div v-if="error" class="companion-error" role="alert"><p>{{ error }}</p><button type="button" :disabled="busy" @click="retry">{{ pending ? '重试原操作' : '重试读取' }}</button><button type="button" :disabled="busy" @click="reload">重新读取记录</button></div>
        </div>
        <div v-if="allowed" class="companion-bottom">
          <div class="companion-actions" aria-label="伴学快捷提问">
            <button type="button" :disabled="waiting || !session" @click="act('new_topic')">开始新话题</button>
            <button v-if="!practice" type="button" :disabled="waiting" @click="startPractice">独立练习</button>
            <button v-if="!practice" type="button" :disabled="waiting" @click="act('chat', '请结合本课内容讲讲核心句型。')">讲讲本课句型</button>
            <button v-if="practice" type="button" :disabled="waiting" @click="act('hint')">{{ (questionState?.hint_level ?? 0) >= 2 ? '再提示' : '给我提示' }}</button>
            <button v-if="practice" type="button" :disabled="waiting" @click="act('explain')">完整讲解</button>
            <button type="button" :disabled="waiting" @click="act('example')">换个例句</button>
            <button type="button" :disabled="waiting" @click="act('scenario')">情境练习</button>
          </div>
          <form class="companion-composer" @submit.prevent="send"><label class="sr-only" for="companion-question-input">向小鸮提问</label><textarea id="companion-question-input" ref="editor" v-model="input" maxlength="1000" rows="2" placeholder="聊聊你的问题，或问问本课内容…" :disabled="waiting" @keydown="keydown"></textarea><button type="submit" class="companion-send" :disabled="!input.trim() || waiting" aria-label="发送提问"><AppIcon name="arrow" /></button></form>
          <div class="companion-footer"><span>练习记录自动保存 · {{ input.length }}/1000</span></div>
        </div>
      </section>
      <div v-if="!dock" class="companion-dock">
        <button ref="launcher" type="button" class="companion-launcher" :class="{ 'companion-launcher-open': open }" :aria-label="open ? '收起 AI 伴学' : '打开 AI 伴学：小鸮'" :aria-expanded="open" aria-describedby="companion-move-help" aria-controls="study-companion-panel" title="点击聊天，拖动移动" @pointerdown="pointerDown" @pointermove="pointerMove" @pointerup="pointerEnd" @pointercancel="pointerEnd" @lostpointercapture="pointerEnd" @keydown="moveKey" @click="launcherClick"><span class="companion-launcher-owl"><OwlAvatar :waving="!open && !dragging" /></span><span class="companion-launcher-label">AI 伴学</span></button>
        <button type="button" class="companion-hide" aria-label="隐藏 AI 伴学" title="隐藏小鸮" @click="hide">×</button>
        <span id="companion-move-help" class="sr-only">可拖动调整位置，也可聚焦后用方向键移动；右上角可隐藏。</span>
      </div>
      </template>
    </div>
  </Teleport>
</template>

<style scoped>
.companion-sources, .companion-rag-note { display: block; margin-top: 7px; font-size: 11px; line-height: 1.6; color: #657386; overflow-wrap: anywhere; }
.companion-sources summary { cursor: pointer; }
.companion-sources ul { padding-left: 18px; }
.companion-sources li { margin: 7px 0; }
.companion-notice { padding: 10px 16px; background: #f4f9ff; color: #456; font-size: 12px; line-height: 1.6; }
.companion-preferences { display: flex; align-items: center; flex-wrap: wrap; gap: 6px; padding: 10px 16px; font-size: 12px; }
.companion-preferences small { color: #657386; }
.companion-practice { border: 1px solid #cfe1f3; border-radius: 12px; padding: 12px; margin-bottom: 16px; }
.companion-practice h3 { margin-top: 0; font-size: 15px; }.companion-practice h3 small { font-size: 11px; font-weight: 400; }
.companion-practice fieldset { border: 0; padding: 0; }.companion-practice legend { line-height: 1.7; }
.companion-practice fieldset label { display: flex; align-items: flex-start; gap: 6px; padding: 8px 0; font-size: 13px; }
.companion-practice p { font-size: 12px; line-height: 1.6; }.companion-question-map { display: flex; gap: 8px; margin-bottom: 10px; }
.companion-question-map button, .companion-error button { padding: 6px 10px; border: 1px solid #cfe1f3; border-radius: 8px; background: #f4f9ff; }
.companion-question-map button[aria-current] { background: #0071e3; color: white; }
.companion-error { padding: 10px; background: #fff5ed; border-radius: 10px; font-size: 12px; line-height: 1.6; }
.companion-error button { margin: 3px; }.companion-panel button:disabled { cursor: default; opacity: .55; }
.study-companion { --companion-blue: #0071e3; position: fixed; z-index: 60; color: #293544; font-family: inherit; }
.companion-inline { display:flex; align-items:center; gap:5px; padding:2px 10px 2px 5px; min-height:36px; border-radius:12px; border:1px solid var(--accent-line); color:var(--accent-edge); font-weight:650; background:white; font-size:13px; }
.companion-inline:is(:hover,[aria-expanded=true]) { background:var(--accent-soft); }
.companion-inline span { width:30px; height:30px; }
.companion-dock { position: relative; width: fit-content; }
.companion-launcher { display: flex; flex-direction: column; align-items: center; justify-content: center; position: relative; width: 80px; height: 90px; padding: 0; border: 0; background: transparent; color: #0057b3; filter: drop-shadow(0 5px 9px #154d8624); touch-action: none; user-select: none; -webkit-user-select: none; cursor: grab; }
.companion-launcher:active, .companion-dragging .companion-launcher { cursor: grabbing; transform: none; }
.companion-hide { position: absolute; right: -5px; top: -5px; display: grid; place-items: center; width: 28px; height: 28px; padding: 0; border: 1px solid #cfe1f3; border-radius: 50%; color: #657386; background: white; font-size: 18px; box-shadow: 0 2px 6px #254e7914; }
.companion-hide:hover { color: #0071e3; background: #edf6ff; }
.companion-hide-text { min-height: 36px; padding: 6px; border: 0; background: transparent; color: #657386; font-size: 12px; }
.companion-restore { position: fixed; right: 0; bottom: max(20px, env(safe-area-inset-bottom)); min-height: 38px; padding: 7px 10px; border: 1px solid #cfe1f3; border-right: 0; border-radius: 12px 0 0 12px; color: #2568a8; background: #f4f9ff; font-size: 12px; box-shadow: 0 2px 8px #254e7912; }
.companion-launcher-owl { display: block; width: 76px; height: 76px; }
.companion-launcher-label { position: relative; margin-top: -7px; padding: 4px 12px; border: 2px solid #b9d9f6; border-radius: 999px; background: white; font-size: 12px; font-weight: 750; white-space: nowrap; box-shadow: 0 2px 0 #d3e7fa; }
.companion-launcher-open .companion-launcher-label { color: white; background: var(--companion-blue); border-color: var(--companion-blue); }
.companion-panel { position: fixed; z-index: 2; display: flex; flex-direction: column; overflow: hidden; background: white; border: 2px solid #b9d9f6; border-radius: 24px; box-shadow: 0 12px 45px #254e792b, 0 4px 0 #d3e7fa; }
.companion-header { display: flex; align-items: center; gap: 10px; flex-shrink: 0; padding: 16px 18px 12px; background: #f4f9ff; }
.companion-header-avatar { width: 48px; height: 48px; flex-shrink: 0; }
.companion-heading { flex: 1; min-width: 0; }.companion-heading h2 { margin: 0; font-size: 19px; letter-spacing: 0; }.companion-heading h2 span { margin-left: 5px; color: #0071e3; font-size: 12px; font-weight: 650; }.companion-heading p { margin: 4px 0 0; color: #657386; font-size: 12px; }
.companion-icon-button { display: grid; place-items: center; width: 36px; height: 36px; padding: 8px; flex-shrink: 0; border: 1px solid #e1e6ec; border-radius: 11px; color: #657386; background: white; }.companion-icon-button svg { width: 18px; height: 18px; }.companion-icon-button:hover { color: #0071e3; background: #edf6ff; }
.companion-demo-note { display: flex; align-items: center; gap: 6px; padding: 9px 18px; flex-shrink: 0; background: #fff8e9; color: #82632a; font-size: 11px; line-height: 1.5; }.companion-demo-note strong { white-space: nowrap; font-weight: 650; }.companion-demo-dot { width: 6px; height: 6px; background: #d8aa4d; border-radius: 50%; flex-shrink: 0; }
.companion-context { display: flex; align-items: center; gap: 7px; flex-shrink: 0; padding: 11px 18px; border-bottom: 1px solid #edf0f4; color: #657386; font-size: 12px; line-height: 1.5; }.companion-context .app-icon { width: 15px; height: 15px; flex-shrink: 0; }.companion-context span { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.companion-transcript { flex: 1; min-height: 0; padding: 18px; overflow-y: auto; overscroll-behavior: contain; scrollbar-width: thin; }
.companion-welcome { padding: 6px 2px 16px; text-align: center; }.companion-welcome-owl { width: 64px; height: 64px; margin: 0 auto 10px; }.companion-welcome p { margin: 0 auto; max-width: 280px; color: #4a5c70; font-size: 14px; line-height: 1.8; }.companion-question { display: block; margin-top: 12px; padding: 10px; border-radius: 12px; background: #f5f8fc; color: #657386; font-size: 12px; line-height: 1.7; text-align: left; }
.companion-messages { display: flex; flex-direction: column; gap: 15px; }.companion-messages:empty { display: none; }
.companion-message { max-width: 96%; }.companion-message-author { display: block; margin-bottom: 5px; color: #758496; font-size: 10px; }.companion-message p { margin: 0; padding: 12px 14px; border: 1px solid #e1e6ec; border-radius: 3px 15px 15px 15px; background: #f7f9fc; font-size: 13px; line-height: 1.8; white-space: pre-wrap; overflow-wrap: anywhere; }
.companion-message-user { align-self: flex-end; }.companion-message-user .companion-message-author { text-align: right; }.companion-message-user p { border-color: #d2e6fa; background: #edf6ff; color: #145997; border-radius: 15px 3px 15px 15px; }
.companion-bottom { padding: 12px 14px 10px; flex-shrink: 0; border-top: 1px solid #edf0f4; background: white; }
.companion-actions { display: flex; flex-wrap: wrap; gap: 7px; margin-bottom: 11px; }.companion-actions button { display: inline-flex; align-items: center; gap: 5px; padding: 7px 9px; border: 1px solid #cfe1f3; border-radius: 10px; color: #2568a8; background: #f4f9ff; font-size: 11px; font-weight: 600; line-height: 1.5; }.companion-actions button:hover { background: #e6f2ff; border-color: #98c4ec; }.companion-actions .app-icon { width: 13px; height: 13px; flex-shrink: 0; }
.companion-composer { display: flex; align-items: flex-end; gap: 8px; padding: 10px; border: 1.5px solid #dbe3ed; border-radius: 14px; background: #fafbfe; }.companion-composer:focus-within { border-color: #0071e3; box-shadow: 0 0 0 2px #0071e312; }
.companion-composer textarea { flex: 1; min-width: 0; max-height: 100px; padding: 2px; resize: vertical; border: 0; outline: 0; color: #293544; background: transparent; font: inherit; font-size: 13px; line-height: 1.6; }.companion-composer textarea::placeholder { color: #8795a6; }
.companion-send { display: grid; place-items: center; width: 34px; height: 34px; padding: 7px; flex-shrink: 0; border: 1px solid #0071e3; border-radius: 11px; color: white; background: #0071e3; }.companion-send .app-icon { width: 18px; height: 18px; transform: rotate(-90deg); }.companion-send:disabled { opacity: 1; border-color: #e1e6ec; color: #98a5b3; background: #e9eef4; }
.companion-footer { display: flex; align-items: center; justify-content: space-between; gap: 6px; margin-top: 8px; color: #8995a4; font-size: 10px; }.companion-footer button { min-height: 28px; padding: 3px 0 3px 6px; border: 0; color: #657386; background: transparent; font-size: 10px; }
.study-companion button:focus-visible, .companion-messages:focus-visible { outline: 3px solid #0071e3; outline-offset: 3px; }
@media (max-width: 600px) {
  .companion-launcher { width: 66px; height: 80px; }.companion-launcher-owl { width: 66px; height: 66px; }.companion-launcher-label { font-size: 11px; padding: 4px 10px; }
  .companion-panel { border-radius: 21px; }
  .companion-transcript { padding: 14px; }.companion-header { padding: 12px 14px 10px; }.companion-welcome-owl { width: 52px; height: 52px; }
  .companion-composer textarea { font-size: 16px; }
}
@media (max-height: 550px) { .companion-welcome-owl { display: none; }.companion-header-avatar { width: 36px; height: 36px; }.companion-context { padding-top: 6px; padding-bottom: 6px; }.companion-demo-note { padding-top: 5px; padding-bottom: 5px; } }
@media (prefers-reduced-motion: reduce) { .companion-launcher:hover { transform: none; }.study-companion button { transition: none; } }
</style>

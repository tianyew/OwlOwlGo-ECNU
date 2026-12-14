import { computed, onBeforeUnmount, ref, watch, type Ref } from 'vue';
import { companionApi, type AssistantPreferences, type AssistantSession, type PracticeEventBody } from '../../shared/api/companion';
import type { CompanionContext } from './demo';
import { AuthError } from '../../shared/api/auth';

const labels: Record<PracticeEventBody['action'], string> = {
  hint: '给我提示', explain: '完整讲解', example: '换个例句', scenario: '情境练习',
  chat: '提问', answer: '确认选择', select_question: '切换练习题', pause: '暂停练习',
  new_topic: '开始新话题',
};
export function useCompanion(context: Ref<CompanionContext>, open: Ref<boolean>) {
  const session = ref<AssistantSession | null>(null);
  const input = ref('');
  const practice = ref(false);
  const busy = ref(false);
  const error = ref('');
  const preferences = ref<AssistantPreferences>({ version: 0, proactive_hints: false });
  const preferencesReady = ref(false);
  const savingPreferences = ref(false);
  const selected = ref<number | null>(null);
  const pending = ref<{ sessionId: string; body: PracticeEventBody } | null>(null);
  const retryableFailure = ref(false);
  let generation = 0;
  let startRequest = crypto.randomUUID();
  let timer: ReturnType<typeof setTimeout> | undefined;
  let disposed = false;
  const allowed = computed(() => context.value.signedIn && !context.value.formal && Boolean(context.value.unitId));
  const blockedReason = computed(() => !context.value.signedIn ? '请先登录，再使用小鸮。'
    : context.value.formal ? '正式测验中暂不提供解题帮助，请独立完成作答。'
    : !context.value.unitId ? '进入任一课程单元后，可以向小鸮提问。' : '');
  const question = computed(() => session.value?.questions.find(q => q.id === session.value?.current_question_id));
  const questionState = computed(() => question.value ? session.value?.question_states[question.value.id] : undefined);
  const waiting = computed(() => busy.value || Boolean(session.value?.pending_event) || Boolean(pending.value && !retryableFailure.value));
  const messages = computed(() => (session.value?.events ?? [])
    .filter(e => e.question_id === session.value?.current_question_id
      && (e.context_segment ?? 0) === (session.value?.context_segment ?? 0)
      && e.status === 'succeeded' && e.feedback)
    .map(e => ({ id: e.event_id, question: e.message || labels[e.action], feedback: e.feedback! })));

  function valid(stamp: number) { return !disposed && stamp === generation; }
  function stopPoll() { if (timer) clearTimeout(timer); timer = undefined; }
  function accept(value: AssistantSession) {
    session.value = value;
    selected.value = value.question_states[value.current_question_id]?.selected_index ?? null;
  }
  function recoverPending(value: AssistantSession) {
    const event = [...value.events].reverse().find(e => e.status !== 'succeeded' && e.revision === value.revision);
    if (!pending.value && event) pending.value = { sessionId: value.session_id, body: {
      event_id: event.event_id, revision: event.revision, question_id: event.question_id, action: event.action,
      ...(event.action === 'chat' ? { message: event.message } : {}),
      ...(event.action === 'answer' ? { selected_index: event.selected_index } : {}),
    } };
    if (event?.status === 'failed') {
      retryableFailure.value = true;
      error.value ||= '上次生成未完成，可以重试原操作或继续练习。';
    }
  }
  function report(reason: unknown) {
    error.value = reason instanceof Error ? reason.message : '本次操作未确认，请重试。';
  }
  function schedulePoll(stamp: number) {
    stopPoll();
    if (valid(stamp) && open.value && session.value?.pending_event) {
      timer = setTimeout(() => { void poll(stamp); }, 800);
    }
  }
  async function poll(stamp: number) {
    if (!session.value || !valid(stamp)) return;
    try {
      const value = await companionApi.read(session.value.session_id);
      if (!valid(stamp)) return;
      accept(value);
      recoverPending(value);
      if (!value.pending_event) {
        const event = value.events.find(e => e.event_id === pending.value?.body.event_id);
        if (event?.status === 'succeeded') { pending.value = null; input.value = ''; }
        else if (event?.status === 'failed') { retryableFailure.value = true; error.value = '上次生成未完成，可以重试原操作或继续练习。'; }
      }
      schedulePoll(stamp);
    } catch (reason) { if (valid(stamp)) report(reason); }
  }
  async function restore() {
    if (!allowed.value) return;
    const stamp = generation;
    busy.value = true; error.value = '';
    try {
      const [value, prefs] = await Promise.all([companionApi.current(context.value.unitId!), companionApi.preferences()]);
      if (!valid(stamp)) return;
      if (value.session) {
        accept(value.session);
        recoverPending(value.session);
        const event = value.session.events.find(e => e.event_id === pending.value?.body.event_id);
        if (event?.status === 'succeeded') { pending.value = null; input.value = ''; }
      }
      preferences.value = prefs; preferencesReady.value = true;
      schedulePoll(stamp);
    } catch (reason) { if (valid(stamp)) report(reason); }
    finally { if (valid(stamp)) busy.value = false; }
  }
  async function ensureSession(stamp: number) {
    if (session.value?.status === 'active') return session.value;
    const value = await companionApi.start(startRequest, context.value.unitId!, context.value.contentVersion ?? 1);
    if (!valid(stamp)) return null;
    accept(value);
    return value;
  }
  async function execute() {
    if (!pending.value || !allowed.value || busy.value) return;
    const stamp = generation;
    const operation = pending.value;
    busy.value = true; error.value = ''; retryableFailure.value = false;
    try {
      const result = await companionApi.event(operation.sessionId, operation.body);
      if (!valid(stamp)) return;
      accept(result.session);
      if (!result.pending) {
        pending.value = null; input.value = '';
        if (operation.body.action === 'pause' || operation.body.action === 'new_topic') practice.value = false;
        if (operation.body.action === 'pause') startRequest = crypto.randomUUID();
      }
      schedulePoll(stamp);
    } catch (reason) {
      if (valid(stamp)) {
        report(reason);
        // A confirmed failed generation must not prevent further independent answers.
        if (reason instanceof AuthError && reason.status === 503) {
          try {
            const value = await companionApi.read(operation.sessionId);
            if (valid(stamp)) {
              accept(value);
              retryableFailure.value = value.events.some(e => e.event_id === operation.body.event_id && e.status === 'failed');
            }
          } catch { /* Keep an unknown operation locked until it can be read/replayed. */ }
        }
      }
    }
    finally { if (valid(stamp)) busy.value = false; }
  }
  async function act(action: PracticeEventBody['action'], message = '', questionId?: string) {
    if (!allowed.value || waiting.value) return;
    const stamp = generation;
    busy.value = true; error.value = '';
    try {
      const current = await ensureSession(stamp);
      if (!current || !valid(stamp)) return;
      pending.value = { sessionId: current.session_id, body: {
        event_id: crypto.randomUUID(), revision: current.revision,
        question_id: questionId ?? current.current_question_id, action,
        ...(action === 'chat' ? { message } : {}),
        ...(action === 'answer' && selected.value !== null ? { selected_index: selected.value } : {}),
      } };
    } catch (reason) { if (valid(stamp)) report(reason); }
    finally { if (valid(stamp)) busy.value = false; }
    if (valid(stamp)) await execute();
  }
  async function startPractice() {
    if (!allowed.value || waiting.value) return;
    const stamp = generation;
    busy.value = true; error.value = '';
    try { if (await ensureSession(stamp) && valid(stamp)) practice.value = true; }
    catch (reason) { if (valid(stamp)) report(reason); }
    finally { if (valid(stamp)) busy.value = false; }
  }
  async function send() {
    const message = input.value.trim().slice(0, 1000);
    if (message) await act('chat', message);
  }
  async function togglePreferences(event: Event) {
    const element = event.target as HTMLInputElement;
    const target = element.checked;
    element.checked = preferences.value.proactive_hints;
    if (!preferencesReady.value || savingPreferences.value) return;
    const stamp = generation;
    savingPreferences.value = true; error.value = '';
    try {
      const value = await companionApi.savePreferences({ version: preferences.value.version, proactive_hints: target });
      if (valid(stamp)) preferences.value = value;
    } catch (reason) { if (valid(stamp)) report(reason); }
    finally { if (valid(stamp)) savingPreferences.value = false; }
  }
  async function reload() {
    if (pending.value) {
      const stamp = generation;
      try {
        const value = await companionApi.read(pending.value.sessionId);
        if (!valid(stamp)) return;
        const event = value.events.find(e => e.event_id === pending.value?.body.event_id);
        accept(value);
        if (!value.pending_event && (event?.status === 'succeeded' || value.revision !== pending.value.body.revision)) {
          pending.value = null;
        }
      } catch (reason) { if (valid(stamp)) report(reason); return; }
    }
    await restore();
  }
  function retry() { if (pending.value) void execute(); else void restore(); }
  watch(() => [context.value.key, context.value.formal, context.value.unitId,
    context.value.contentVersion, context.value.signedIn].join('|'), () => {
    generation++; stopPoll(); session.value = null; pending.value = null; retryableFailure.value = false;
    practice.value = false; input.value = ''; error.value = ''; busy.value = false;
    preferencesReady.value = false; savingPreferences.value = false; startRequest = crypto.randomUUID();
    if (open.value) void restore();
  });
  watch(open, value => { if (value) void restore(); else stopPoll(); });
  onBeforeUnmount(() => { disposed = true; generation++; stopPoll(); });
  return { session, input, practice, busy, error, preferences, preferencesReady, savingPreferences,
    selected, pending, allowed, blockedReason, question, questionState, waiting, messages,
    act, send, startPractice, togglePreferences, retry, reload };
}

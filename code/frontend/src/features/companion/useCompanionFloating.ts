import { computed, onBeforeUnmount, onMounted, ref } from 'vue';

const STORAGE_KEY = 'owlowlgo:companion-floating:v1';
const GAP = 16;
type Placement = { x: number; y: number; hidden: boolean };
const clamp = (value: number, min: number, max: number) => Math.max(min, Math.min(max, value));

function readPlacement(): Placement {
  try {
    const raw = window.localStorage.getItem(STORAGE_KEY);
    const value = raw && raw.length < 512 ? JSON.parse(raw) : null;
    if (value?.version === 1 && Number.isFinite(value.x) && Number.isFinite(value.y)
      && typeof value.hidden === 'boolean') {
      return { x: clamp(value.x, 0, 1), y: clamp(value.y, 0, 1), hidden: value.hidden };
    }
  } catch { /* Restricted storage does not prevent dragging or hiding this session. */ }
  return { x: 1, y: 1, hidden: false };
}

function visibleViewport() {
  const viewport = window.visualViewport;
  const style = window.getComputedStyle(document.documentElement);
  const inset = (side: string) => parseFloat(style.getPropertyValue(`--companion-safe-${side}`)) || 0;
  return { x: (viewport?.offsetLeft ?? 0) + inset('left'), y: (viewport?.offsetTop ?? 0) + inset('top'),
    width: (viewport?.width || window.innerWidth) - inset('left') - inset('right'),
    height: (viewport?.height || window.innerHeight) - inset('top') - inset('bottom') };
}

/** Device-local presentation preferences, independent of learner memory and model calls. */
export function useCompanionFloating() {
  const placement = ref(readPlacement());
  const viewport = ref(visibleViewport());
  const layoutWidth = ref(window.innerWidth);
  const dragging = ref(false);
  const widgetSize = computed(() => layoutWidth.value <= 600
    ? { width: 66, height: 80 } : { width: 80, height: 90 });
  const travel = computed(() => ({
    width: Math.max(0, viewport.value.width - widgetSize.value.width - GAP * 2),
    height: Math.max(0, viewport.value.height - widgetSize.value.height - GAP * 2),
  }));
  const point = computed(() => ({
    x: viewport.value.x + GAP + placement.value.x * travel.value.width,
    y: viewport.value.y + GAP + placement.value.y * travel.value.height,
  }));
  const widgetStyle = computed(() => ({ left: `${point.value.x}px`, top: `${point.value.y}px` }));
  const panelStyle = computed(() => {
    const view = viewport.value;
    const width = Math.min(390, view.width - GAP * 2);
    const height = Math.min(610, view.height - GAP * 2);
    const left = point.value.x + widgetSize.value.width / 2 > view.x + view.width / 2
      ? point.value.x + widgetSize.value.width - width : point.value.x;
    let top = point.value.y - height - 12;
    if (top < view.y + GAP && point.value.y + widgetSize.value.height + height + 12
      <= view.y + view.height - GAP) top = point.value.y + widgetSize.value.height + 12;
    return { left: `${clamp(left, view.x + GAP, view.x + view.width - width - GAP)}px`,
      top: `${clamp(top, view.y + GAP, view.y + view.height - height - GAP)}px`,
      width: `${width}px`, height: `${height}px` };
  });
  let gesture: { id: number; x: number; y: number; left: number; top: number;
    target: HTMLButtonElement } | undefined;
  let suppressClick = false;

  function save() {
    try { window.localStorage.setItem(STORAGE_KEY, JSON.stringify({ version: 1, ...placement.value })); }
    catch { /* Keep working when storage is unavailable or full. */ }
  }
  function move(x: number, y: number) {
    placement.value.x = travel.value.width ? clamp((x - viewport.value.x - GAP) / travel.value.width, 0, 1) : 0;
    placement.value.y = travel.value.height ? clamp((y - viewport.value.y - GAP) / travel.value.height, 0, 1) : 0;
  }
  function pointerDown(event: PointerEvent) {
    if (event.button !== 0 || event.isPrimary === false) return;
    gesture = { id: event.pointerId, x: event.clientX, y: event.clientY,
      left: point.value.x, top: point.value.y, target: event.currentTarget as HTMLButtonElement };
    dragging.value = false; suppressClick = false;
    try { gesture.target.setPointerCapture?.(event.pointerId); } catch { /* Capture may be unavailable. */ }
  }
  function pointerMove(event: PointerEvent) {
    if (!gesture || gesture.id !== event.pointerId) return;
    const dx = event.clientX - gesture.x;
    const dy = event.clientY - gesture.y;
    if (!dragging.value && Math.hypot(dx, dy) < 6) return;
    dragging.value = true;
    move(gesture.left + dx, gesture.top + dy);
  }
  function pointerEnd(event: PointerEvent) {
    if (!gesture || gesture.id !== event.pointerId) return;
    suppressClick = dragging.value || event.type === 'pointercancel';
    const target = gesture.target;
    gesture = undefined;
    dragging.value = false;
    try { target.releasePointerCapture?.(event.pointerId); } catch { /* Already released. */ }
    save();
  }
  function consumeClick(event: MouseEvent) {
    const consumed = suppressClick && event.detail !== 0;
    suppressClick = false;
    return consumed;
  }
  function moveKey(event: KeyboardEvent) {
    const directions: Record<string, [number, number]> = {
      ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1],
    };
    const delta = directions[event.key];
    if (!delta) return;
    event.preventDefault();
    const step = event.shiftKey ? 40 : 16;
    move(point.value.x + delta[0] * step, point.value.y + delta[1] * step);
    save();
  }
  function setHidden(value: boolean) { placement.value.hidden = value; save(); }
  function resize() {
    viewport.value = visibleViewport();
    layoutWidth.value = window.innerWidth;
    // Placement is normalized, so resizing keeps the launcher inside the visible viewport.
    gesture = undefined; dragging.value = false;
  }
  const visualViewport = window.visualViewport;
  onMounted(() => {
    resize();
    window.addEventListener('resize', resize);
    visualViewport?.addEventListener('resize', resize);
    visualViewport?.addEventListener('scroll', resize);
  });
  onBeforeUnmount(() => {
    window.removeEventListener('resize', resize);
    visualViewport?.removeEventListener('resize', resize);
    visualViewport?.removeEventListener('scroll', resize);
  });
  return { hidden: computed(() => placement.value.hidden), dragging, widgetStyle, panelStyle,
    pointerDown, pointerMove, pointerEnd, consumeClick, moveKey, setHidden };
}

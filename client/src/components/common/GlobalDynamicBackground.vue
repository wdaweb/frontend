<template>
  <div class="fixed inset-0 pointer-events-none z-0 overflow-hidden select-none">
    <!-- 1. 底層 WebGL 3D 宇宙星雲與恆星微粒（桌機）；手機與「減少動態效果」改用靜態漸層，不載入 three.js -->
    <div v-if="useStaticBackground" class="static-nebula absolute inset-0" aria-hidden="true"></div>
    <canvas v-else ref="canvasRef" class="w-full h-full block absolute inset-0"></canvas>
    <!-- 2. 頂層 Awwwards 級 360° 天球仰望偶發流星光學層 -->
    <canvas ref="meteorCanvasRef" class="w-full h-full block absolute inset-0 pointer-events-none"></canvas>
  </div>
</template>

<script setup lang="ts">
import { ref, watch, onMounted, onUnmounted } from 'vue'
import { useRoute } from 'vue-router'
import { useThemeStore } from '@/stores/useThemeStore'
import type { ThreeNebulaEngine } from '@/engines/background/threeNebulaEngine'
import { MeteorCanvasSystem } from '@/engines/background/meteorCanvasSystem'

const canvasRef = ref<HTMLCanvasElement | null>(null)
const meteorCanvasRef = ref<HTMLCanvasElement | null>(null)
const store = useThemeStore()
const route = useRoute()

let threeEngine: ThreeNebulaEngine | null = null
let meteorSystem: MeteorCanvasSystem | null = null

let animId: number | null = null
let isMobileDevice = false
let prefersReducedMotion = false
let isPageHidden = false

// 手機或開啟「減少動態效果」時不載入 three.js（約 124 KB gzip），改用靜態漸層，避免低階手機卡頓與耗電
const useStaticBackground = ref(false)
// 桌機 3D 星雲限制為每秒 30 張，肉眼差異極小但 GPU／主執行緒負擔約減半；流星維持全速以保持流暢
const NEBULA_FRAME_INTERVAL_MS = 1000 / 30 - 1
let lastNebulaRender = 0

function updateDeviceCapabilities() {
  if (typeof window === 'undefined') return
  isMobileDevice = window.innerWidth < 768 || /Android|iPhone|iPad|iPod/i.test(navigator.userAgent)
  prefersReducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches
}

function handleMouseMove(e: MouseEvent) {
  threeEngine?.handleMouseMove(e)
}

function handleResize() {
  updateDeviceCapabilities()
  const w = window.innerWidth
  const h = window.innerHeight
  const dpr = threeEngine ? threeEngine.getOptimalDpr() : 1

  threeEngine?.resize(w, h, dpr)
  meteorSystem?.resize(w, h, dpr)
}

function handleVisibilityChange() {
  if (typeof document === 'undefined') return
  if (document.hidden) {
    isPageHidden = true
    if (animId) {
      cancelAnimationFrame(animId)
      animId = null
    }
  } else {
    isPageHidden = false
    threeEngine?.resetClock()
    if (!animId && !prefersReducedMotion) {
      renderLoop()
    }
  }
}

let lastTimestamp = 0
let lowFpsFrames = 0
let isComponentMounted = true
let threeInitTimer: ReturnType<typeof setTimeout> | null = null

// 非同步動態加載 Three.js 星雲物理引擎 (首屏極速秒開，延遲非阻塞加載 500kB 3D 核心)
async function initThreeNebulaAsync() {
  if (!isComponentMounted || !canvasRef.value || threeEngine) return
  try {
    const { ThreeNebulaEngine } = await import('@/engines/background/threeNebulaEngine')
    if (!isComponentMounted || !canvasRef.value) return
    threeEngine = new ThreeNebulaEngine({
      canvas: canvasRef.value,
      store,
      getIsMobile: () => isMobileDevice,
      getPrefersReducedMotion: () => prefersReducedMotion
    })
    threeEngine.init()
    const w = window.innerWidth
    const h = window.innerHeight
    const dpr = threeEngine.getOptimalDpr()
    threeEngine.resize(w, h, dpr)
  } catch (err) {
    console.warn('Three.js 背景星雲異步載入提示:', err)
  }
}

function renderLoop(timestamp: number = performance.now()) {
  if (isPageHidden) return
  animId = requestAnimationFrame(renderLoop)

  const rawDt = lastTimestamp ? (timestamp - lastTimestamp) / 1000 : 0.016
  const dt = Math.min(rawDt, 0.1)
  lastTimestamp = timestamp

  // 動態 FPS 感知調頻：若偵測到連續掉幀 (如手機劇烈滾動或低階省電模式)，隔幀渲染以保護主執行緒
  if (rawDt > 0.033) {
    lowFpsFrames = Math.min(lowFpsFrames + 1, 10)
  } else if (lowFpsFrames > 0) {
    lowFpsFrames--
  }

  // 1. 渲染 3D 宇宙星雲 (平滑保護機制)
  if (threeEngine && timestamp - lastNebulaRender >= NEBULA_FRAME_INTERVAL_MS
    && (lowFpsFrames < 4 || (Math.floor(timestamp / 16) % 2 === 0))) {
    lastNebulaRender = timestamp
    threeEngine.render()
  }

  // 2. 尊重無障礙「減少動態效果」偏好：若開啟則跳過高頻流星與波動物理演算
  if (!prefersReducedMotion) {
    meteorSystem?.updateAndRenderMeteors(dt)
  }
}

watch(
  () => store.nebulaFeatures.scrollParallax,
  (enabled) => {
    threeEngine?.setScrollParallaxEnabled(enabled)
  }
)

watch(
  () => route?.path,
  () => {
    setTimeout(() => {
      threeEngine?.refreshScrollTrigger()
    }, 150)
  }
)

onMounted(() => {
  if (!meteorCanvasRef.value) return

  isComponentMounted = true
  updateDeviceCapabilities()
  useStaticBackground.value = isMobileDevice || prefersReducedMotion

  // 1. 輕量 2D Canvas 流星系統 0ms 瞬間掛載，享受秒開極速
  meteorSystem = new MeteorCanvasSystem({
    canvas: meteorCanvasRef.value,
    store,
    getIsMobile: () => isMobileDevice
  })

  const w = window.innerWidth
  const h = window.innerHeight
  const dpr = Math.min(window.devicePixelRatio || 1, 2)
  meteorSystem.resize(w, h, dpr)

  if (typeof document !== 'undefined' && 'fonts' in document) {
    document.fonts.load('bold 14px "JetBrains Mono"').catch(() => {})
  }

  window.addEventListener('resize', handleResize)
  window.addEventListener('mousemove', handleMouseMove, { passive: true })
  document.addEventListener('visibilitychange', handleVisibilityChange)

  // 「減少動態效果」：完全不啟動動畫迴圈（流星本來就不繪製，3D 星雲也不載入）
  if (!prefersReducedMotion) {
    renderLoop()
  }

  // 2. 桌機才載入 Three.js 3D 星雲：利用 requestIdleCallback 或微延遲非阻塞載入
  if (useStaticBackground.value) {
    // 手機與減少動態效果：維持靜態漸層
  } else if (typeof window !== 'undefined' && 'requestIdleCallback' in window) {
    (window as any).requestIdleCallback(() => initThreeNebulaAsync(), { timeout: 1200 })
  } else {
    threeInitTimer = setTimeout(() => initThreeNebulaAsync(), 200)
  }
})

onUnmounted(() => {
  isComponentMounted = false
  if (threeInitTimer) {
    clearTimeout(threeInitTimer)
    threeInitTimer = null
  }

  window.removeEventListener('resize', handleResize)
  window.removeEventListener('mousemove', handleMouseMove)
  document.removeEventListener('visibilitychange', handleVisibilityChange)

  if (animId) {
    cancelAnimationFrame(animId)
    animId = null
  }

  threeEngine?.dispose()
  threeEngine = null

  meteorSystem?.dispose()
  meteorSystem = null
})
</script>

<style scoped>
/* 靜態星雲：以多層徑向漸層模擬 3D 星雲的青、藍、紫色雲氣，不需任何 JavaScript 或 GPU 運算 */
.static-nebula {
  background:
    radial-gradient(ellipse 55% 40% at 18% 22%, rgb(6 182 212 / 0.16), transparent 70%),
    radial-gradient(ellipse 50% 45% at 82% 30%, rgb(59 130 246 / 0.14), transparent 70%),
    radial-gradient(ellipse 45% 40% at 70% 78%, rgb(139 92 246 / 0.14), transparent 70%),
    radial-gradient(ellipse 40% 35% at 25% 80%, rgb(168 85 247 / 0.10), transparent 70%),
    radial-gradient(ellipse 60% 50% at 50% 50%, rgb(2 132 199 / 0.06), transparent 75%);
}
/* 靜態星點：以極小的徑向漸層點綴，保留星空感 */
.static-nebula::after {
  content: '';
  position: absolute;
  inset: 0;
  background:
    radial-gradient(2px 2px at 33.1% 16.5%, rgb(255 255 255 / 0.35), transparent),
    radial-gradient(1.5px 1.5px at 80.8% 11.0%, rgb(243 232 255 / 0.35), transparent),
    radial-gradient(1.5px 1.5px at 22.6% 10.3%, rgb(255 255 255 / 0.35), transparent),
    radial-gradient(1.5px 1.5px at 10.7% 42.8%, rgb(255 255 255 / 0.35), transparent),
    radial-gradient(1px 1px at 62.5% 58.0%, rgb(243 232 255 / 0.9), transparent),
    radial-gradient(1px 1px at 40.1% 95.7%, rgb(255 255 255 / 0.9), transparent),
    radial-gradient(1px 1px at 29.8% 15.8%, rgb(165 243 252 / 0.9), transparent),
    radial-gradient(1px 1px at 55.8% 67.5%, rgb(243 232 255 / 0.9), transparent),
    radial-gradient(1.5px 1.5px at 63.3% 37.8%, rgb(243 232 255 / 0.35), transparent),
    radial-gradient(2px 2px at 7.7% 21.8%, rgb(165 243 252 / 0.9), transparent),
    radial-gradient(1.5px 1.5px at 76.6% 46.7%, rgb(165 243 252 / 0.6), transparent),
    radial-gradient(1px 1px at 25.8% 19.3%, rgb(243 232 255 / 0.35), transparent),
    radial-gradient(1px 1px at 30.8% 49.5%, rgb(165 243 252 / 0.75), transparent),
    radial-gradient(1.5px 1.5px at 60.5% 9.0%, rgb(255 255 255 / 0.75), transparent),
    radial-gradient(1.5px 1.5px at 74.7% 16.6%, rgb(255 255 255 / 0.75), transparent),
    radial-gradient(1.5px 1.5px at 94.4% 9.5%, rgb(165 243 252 / 0.9), transparent),
    radial-gradient(1.5px 1.5px at 34.7% 35.6%, rgb(165 243 252 / 0.9), transparent),
    radial-gradient(1px 1px at 8.6% 11.0%, rgb(243 232 255 / 0.75), transparent),
    radial-gradient(2px 2px at 65.8% 7.8%, rgb(243 232 255 / 0.6), transparent),
    radial-gradient(1.5px 1.5px at 57.5% 67.4%, rgb(243 232 255 / 0.6), transparent),
    radial-gradient(1px 1px at 39.0% 66.2%, rgb(165 243 252 / 0.75), transparent),
    radial-gradient(1px 1px at 18.1% 13.2%, rgb(165 243 252 / 0.5), transparent),
    radial-gradient(1.5px 1.5px at 14.4% 25.8%, rgb(255 255 255 / 0.75), transparent),
    radial-gradient(1px 1px at 18.0% 40.6%, rgb(165 243 252 / 0.5), transparent),
    radial-gradient(1.5px 1.5px at 84.9% 28.7%, rgb(243 232 255 / 0.6), transparent),
    radial-gradient(1px 1px at 86.9% 93.9%, rgb(255 255 255 / 0.35), transparent),
    radial-gradient(1px 1px at 16.5% 65.2%, rgb(243 232 255 / 0.75), transparent),
    radial-gradient(1px 1px at 19.5% 29.1%, rgb(243 232 255 / 0.75), transparent),
    radial-gradient(1px 1px at 37.4% 56.4%, rgb(243 232 255 / 0.9), transparent),
    radial-gradient(1.5px 1.5px at 64.9% 73.0%, rgb(165 243 252 / 0.9), transparent),
    radial-gradient(1.5px 1.5px at 40.2% 39.8%, rgb(255 255 255 / 0.75), transparent),
    radial-gradient(1.5px 1.5px at 20.3% 96.5%, rgb(255 255 255 / 0.5), transparent),
    radial-gradient(1px 1px at 34.6% 7.0%, rgb(255 255 255 / 0.9), transparent),
    radial-gradient(1.5px 1.5px at 53.5% 93.1%, rgb(255 255 255 / 0.35), transparent);
}
</style>

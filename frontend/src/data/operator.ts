/** 当前值班员：顶栏可改，全页面共享，刷新后仍在。确认权限以它为准。 */
import { ref, watch } from 'vue'

const STORAGE_KEY = 'bee.operator'

function load(): string {
  try {
    const saved = localStorage.getItem(STORAGE_KEY)
    if (saved && saved.trim()) return saved
  } catch {
    /* 隐私模式下读不到就用默认值 */
  }
  return '应用开发组'
}

export const currentOperator = ref(load())

watch(currentOperator, (value) => {
  try {
    localStorage.setItem(STORAGE_KEY, value)
  } catch {
    /* 写不进去也不影响当次使用 */
  }
})

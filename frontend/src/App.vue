<template>
  <div class="app-shell">
    <aside class="app-side">
      <h1 class="app-title">智慧蜂场采蜜管理平台</h1>
      <nav class="nav-list">
        <RouterLink v-for="item in navItems" :key="item.path" :to="item.path" class="nav-item">
          {{ item.label }}
        </RouterLink>
      </nav>
    </aside>
    <main class="app-main">
      <header class="app-head">
        <span class="head-desc">蜂农、采蜜队长和品控员共同管理蜂场选址、蜂群迁移与蜂蜜采收，确保每一批次蜂蜜从蜜源到灌装全程可追踪。</span>
        <label class="head-user">
          当前值班：
          <input v-model="currentOperator" class="operator-input" data-testid="operator-input" />
        </label>
      </header>
      <!-- 按地址强制重挂载：切到别的工段时工作台整体换新，
           表格、登记、查询都跟着新模块走，旧页残留字段和在途回执不会带过去 -->
      <RouterView :key="$route.fullPath" />
    </main>
  </div>
</template>

<script setup lang="ts">
import { currentOperator } from '@/data/operator'

const navItems = [{ label: "运营概览", path: "/" }, { label: "蜂场选址", path: "/apiary_site" }, { label: "蜂群管理", path: "/colony" }, { label: "转场调度", path: "/migration" }, { label: "花期监测", path: "/floral_period" }, { label: "病害防治", path: "/disease_ctrl" }, { label: "蜂蜜采收", path: "/honey_extract" }, { label: "过滤工段", path: "/filter_station" }, { label: "浓缩工序", path: "/concentrate" }, { label: "蜂蜜调配", path: "/blending_honey" }, { label: "灌装产线", path: "/filling_line" }, { label: "标签审核", path: "/label_design" }, { label: "质量检测", path: "/quality_lab" }, { label: "成品仓储", path: "/warehouse_honey" }, { label: "溯源批次", path: "/trace_honey" }, { label: "有机认证", path: "/cert_organic" }, { label: "发运交付", path: "/shipment_honey" }, { label: "客诉反馈", path: "/customer_fb" }, { label: "设备维护", path: "/equip_maint" }]
</script>

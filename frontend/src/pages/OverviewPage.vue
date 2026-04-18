<script setup>
import { onMounted, watch, ref } from "vue";
import api from "../api/client";
import { state } from "../state";

const dashboard = ref(null);
const loading = ref(false);

async function loadDashboard() {
  if (!state.activeProjectId) return;
  loading.value = true;
  try {
    const { data } = await api.get(`/projects/${state.activeProjectId}/dashboard`);
    dashboard.value = data;
  } finally {
    loading.value = false;
  }
}

watch(() => state.activeProjectId, loadDashboard);
onMounted(loadDashboard);
</script>

<template>
  <div class="page">
    <div class="page-header">
      <div>
        <h2>项目概览</h2>
        <p>查看任务总量、阻塞项、逾期项和最近一次周报。</p>
      </div>
      <el-button @click="loadDashboard">刷新</el-button>
    </div>

    <el-skeleton :loading="loading" animated>
      <template #template>
        <el-skeleton-item variant="rect" style="width: 100%; height: 120px" />
      </template>

      <template #default>
        <div v-if="dashboard" class="stats-grid">
          <el-card class="stat-card"><div class="stat-value">{{ dashboard.stats.total_tasks }}</div><div class="stat-label">总任务</div></el-card>
          <el-card class="stat-card"><div class="stat-value">{{ dashboard.stats.pending_confirmation }}</div><div class="stat-label">待确认</div></el-card>
          <el-card class="stat-card"><div class="stat-value">{{ dashboard.stats.overdue_count }}</div><div class="stat-label">逾期</div></el-card>
          <el-card class="stat-card"><div class="stat-value">{{ dashboard.stats.blocker_count }}</div><div class="stat-label">阻塞</div></el-card>
        </div>

        <el-row :gutter="16">
          <el-col :span="12">
            <el-card>
              <template #header>最近任务</template>
              <el-table :data="dashboard?.recent_tasks || []" size="small">
                <el-table-column prop="title" label="任务" min-width="220" show-overflow-tooltip />
                <el-table-column prop="owner" label="负责人" width="120" />
                <el-table-column prop="status" label="状态" width="110" />
              </el-table>
            </el-card>
          </el-col>
          <el-col :span="12">
            <el-card>
              <template #header>最近周报</template>
              <div v-if="dashboard?.latest_report">
                <p class="summary">{{ dashboard.latest_report.summary }}</p>
                <ul class="plain-list">
                  <li v-for="item in dashboard.latest_report.next_actions" :key="item.text">{{ item.text }}</li>
                </ul>
              </div>
              <el-empty v-else description="还没有周报，去周报页生成一份。" />
            </el-card>
          </el-col>
        </el-row>
      </template>
    </el-skeleton>
  </div>
</template>

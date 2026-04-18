<script setup>
import { computed, onMounted, ref, watch } from "vue";
import { ElMessage } from "element-plus";
import api from "../api/client";
import { state } from "../state";

const tasks = ref([]);
const syncRecords = ref([]);
const syncing = ref(false);

const readyTaskIds = computed(() =>
  tasks.value.filter((item) => ["todo", "in_progress", "blocked", "done"].includes(item.status) && !item.needs_review).map((item) => item.id)
);

const failedTaskIds = computed(() =>
  tasks.value.filter((item) => item.sync_status === "failed").map((item) => item.id)
);

async function loadData() {
  if (!state.activeProjectId) return;
  const [taskResp, syncResp] = await Promise.all([
    api.get(`/projects/${state.activeProjectId}/tasks`),
    api.get(`/projects/${state.activeProjectId}/sync-records`),
  ]);
  tasks.value = taskResp.data;
  syncRecords.value = syncResp.data;
}

async function syncTasks(taskIds, force = false) {
  if (!taskIds.length) {
    ElMessage.info("没有可同步的任务");
    return;
  }
  syncing.value = true;
  try {
    await api.post(`/projects/${state.activeProjectId}/tasks/sync`, { task_ids: taskIds, force });
    ElMessage.success("同步请求已完成");
    await loadData();
  } finally {
    syncing.value = false;
  }
}

watch(() => state.activeProjectId, loadData);
onMounted(loadData);
</script>

<template>
  <div class="page">
    <div class="page-header">
      <div>
        <h2>飞书同步</h2>
        <p>只同步已确认任务，失败记录支持重试。</p>
      </div>
      <div class="inline-tools">
        <el-button :loading="syncing" @click="syncTasks(failedTaskIds, true)">重试失败项</el-button>
        <el-button type="primary" :loading="syncing" @click="syncTasks(readyTaskIds)">同步已确认任务</el-button>
      </div>
    </div>

    <el-row :gutter="16">
      <el-col :span="12">
        <el-card>
          <template #header>可同步任务</template>
          <el-table :data="tasks.filter((item) => ['todo', 'in_progress', 'blocked', 'done'].includes(item.status))" size="small">
            <el-table-column prop="title" label="任务" min-width="220" show-overflow-tooltip />
            <el-table-column prop="status" label="状态" width="100" />
            <el-table-column prop="sync_status" label="同步状态" width="120" />
            <el-table-column prop="external_id" label="飞书 ID" min-width="150" show-overflow-tooltip />
          </el-table>
        </el-card>
      </el-col>
      <el-col :span="12">
        <el-card>
          <template #header>同步日志</template>
          <el-table :data="syncRecords" size="small">
            <el-table-column prop="task_id" label="任务 ID" min-width="140" show-overflow-tooltip />
            <el-table-column prop="sync_status" label="状态" width="100" />
            <el-table-column prop="error_message" label="错误信息" min-width="220" show-overflow-tooltip />
          </el-table>
        </el-card>
      </el-col>
    </el-row>
  </div>
</template>

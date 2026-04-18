<script setup>
import { computed, onMounted, ref, watch } from "vue";
import { ElMessage } from "element-plus";
import api from "../api/client";
import { state } from "../state";

const report = ref(null);
const generating = ref(false);
const pushing = ref(false);

const llmHint = computed(() => {
  const provider = state.modelSettings?.active_provider || "qwen";
  return `默认由 ReporterAgent 调用当前主模型（${provider}）生成周报；如果模型不可用，会回退到本地规则摘要。`;
});

function formatError(error, fallback) {
  const detail = error?.response?.data?.detail || error?.message || "";
  if (detail.includes("Missing Lark report webhook")) {
    return "还没有配置 LARK_REPORT_WEBHOOK，所以暂时无法把周报推送到飞书群。";
  }
  return detail || fallback;
}

async function loadLatest() {
  if (!state.activeProjectId) return;
  try {
    const { data } = await api.get(`/projects/${state.activeProjectId}/dashboard`);
    report.value = data.latest_report;
  } catch (error) {
    ElMessage.error(formatError(error, "加载周报失败"));
  }
}

async function generateReport() {
  generating.value = true;
  try {
    const { data } = await api.post(`/projects/${state.activeProjectId}/reports/weekly`, {});
    report.value = data;
    ElMessage.success("周报已生成");
  } catch (error) {
    ElMessage.error(formatError(error, "生成周报失败"));
  } finally {
    generating.value = false;
  }
}

async function pushReport() {
  if (!report.value) {
    ElMessage.warning("请先生成周报");
    return;
  }
  pushing.value = true;
  try {
    const { data } = await api.post(`/projects/${state.activeProjectId}/reports/weekly/push`, {
      report_id: report.value.id,
    });
    report.value = data;
    ElMessage.success("已推送到飞书");
  } catch (error) {
    ElMessage.error(formatError(error, "推送飞书失败"));
  } finally {
    pushing.value = false;
  }
}

watch(() => state.activeProjectId, loadLatest);
onMounted(loadLatest);
</script>

<template>
  <div class="page">
    <div class="page-header">
      <div>
        <h2>周报生成</h2>
        <p>只基于已确认任务生成周报，并保留引用来源。</p>
      </div>
      <div class="inline-tools">
        <el-button :loading="pushing" @click="pushReport">推送飞书</el-button>
        <el-button type="primary" :loading="generating" @click="generateReport">生成周报</el-button>
      </div>
    </div>

    <el-alert :title="llmHint" type="info" :closable="false" show-icon />

    <el-card v-if="report">
      <div class="report-section">
        <h3>摘要</h3>
        <p>{{ report.summary }}</p>
      </div>

      <div class="report-grid">
        <div>
          <h3>本周完成</h3>
          <ul v-if="report.done.length" class="plain-list">
            <li v-for="item in report.done" :key="item.text">{{ item.text }}</li>
          </ul>
          <p v-else class="summary">暂无完成项</p>
        </div>

        <div>
          <h3>进行中</h3>
          <ul v-if="report.in_progress.length" class="plain-list">
            <li v-for="item in report.in_progress" :key="item.text">{{ item.text }}</li>
          </ul>
          <p v-else class="summary">暂无进行中事项</p>
        </div>

        <div>
          <h3>阻塞项</h3>
          <ul v-if="report.blockers.length" class="plain-list">
            <li v-for="item in report.blockers" :key="item.text">{{ item.text }}</li>
          </ul>
          <p v-else class="summary">暂无阻塞项</p>
        </div>

        <div>
          <h3>下周行动</h3>
          <ul v-if="report.next_actions.length" class="plain-list">
            <li v-for="item in report.next_actions" :key="item.text">{{ item.text }}</li>
          </ul>
          <p v-else class="summary">暂无下周行动</p>
        </div>
      </div>

      <el-divider />
      <h3>引用</h3>
      <div class="citation-list">
        <div v-for="citation in report.citations" :key="citation">{{ citation }}</div>
      </div>
    </el-card>

    <el-empty v-else description="还没有周报，点击右上角生成即可。" />
  </div>
</template>
